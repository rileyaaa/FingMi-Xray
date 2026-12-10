#pragma once

#include <jni.h>
#include <mpv/stream_cb.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <limits>
#include <memory>
#include <mutex>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace fm593_stream {

inline constexpr char protocol[] = "fm593owned";
inline constexpr std::string_view prefix = "fm593owned://";

inline bool valid_token(std::string_view token) noexcept {
    if (token.size() != 32) return false;
    return std::all_of(token.begin(), token.end(), [](char c) {
        return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
    });
}

class JniThread {
    JavaVM *vm_;
    JNIEnv *env_ = nullptr;
    bool attached_ = false;
public:
    explicit JniThread(JavaVM *vm) noexcept : vm_(vm) {
        auto result = vm_->GetEnv(reinterpret_cast<void **>(&env_), JNI_VERSION_1_6);
        if (result == JNI_EDETACHED) {
#if defined(__ANDROID__)
            attached_ = vm_->AttachCurrentThreadAsDaemon(&env_, nullptr) == JNI_OK;
#else
            attached_ = vm_->AttachCurrentThreadAsDaemon(
                reinterpret_cast<void **>(&env_), nullptr) == JNI_OK;
#endif
            if (!attached_) env_ = nullptr;
        } else if (result != JNI_OK) {
            env_ = nullptr;
        }
    }
    ~JniThread() { if (attached_) vm_->DetachCurrentThread(); }
    JniThread(const JniThread &) = delete;
    JniThread &operator=(const JniThread &) = delete;
    JNIEnv *get() const noexcept { return env_; }
};

inline bool clear_failure(JNIEnv *env) noexcept {
    if (!env->ExceptionCheck()) return false;
    env->ExceptionClear(); // never log or return Java transport diagnostics/URI
    return true;
}

class Source {
    static constexpr jsize read_bound_ = 64 * 1024;
    JavaVM *vm_;
    jobject java_ = nullptr;
    jbyteArray scratch_ = nullptr;
    jmethodID open_ = nullptr, read_ = nullptr, size_ = nullptr, seek_ = nullptr;
    jmethodID close_ = nullptr, cancel_ = nullptr;
    jlong length_ = -1;
    bool seekable_ = false;
    // demux operations are serialized by libmpv. Cancel may run separately.
    bool opened_ = false;
    std::atomic<bool> cancelled_{false};

    explicit Source(JavaVM *vm) : vm_(vm) {}
    bool ensure_open(JNIEnv *env) noexcept {
        if (cancelled_.load()) return false;
        if (opened_) return true;
        env->CallVoidMethod(java_, open_);
        if (clear_failure(env)) return false;
        opened_ = true;
        return !cancelled_.load();
    }
public:
    Source(const Source &) = delete;
    Source &operator=(const Source &) = delete;

    static std::shared_ptr<Source> create(JNIEnv *env, jobject input) {
        JavaVM *vm = nullptr;
        if (!input || env->GetJavaVM(&vm) != JNI_OK) return {};
        auto source = std::shared_ptr<Source>(new Source(vm));
        jclass cls = env->GetObjectClass(input);
        if (clear_failure(env) || !cls) return {};
        auto method = [env, cls](const char *name, const char *signature) {
            jmethodID id = env->GetMethodID(cls, name, signature);
            return clear_failure(env) ? nullptr : id;
        };
        source->open_ = method("open", "()V");
        source->read_ = method("read", "([BII)I");
        source->size_ = method("size", "()J");
        source->seek_ = method("seek", "(J)J");
        source->close_ = method("close", "()V");
        source->cancel_ = method("cancel", "()V");
        auto claim_java_lease = method("claimForNative", "()Z");
        auto declared_size = method("declaredSize", "()J");
        auto declared_seekable = method("declaredSeekable", "()Z");
        env->DeleteLocalRef(cls);
        if (!source->open_ || !source->read_ || !source->size_ || !source->seek_ ||
            !source->close_ || !source->cancel_ || !claim_java_lease || !declared_size || !declared_seekable)
            return {};
        source->length_ = env->CallLongMethod(input, declared_size);
        if (clear_failure(env) || source->length_ < -1) return {};
        source->seekable_ = env->CallBooleanMethod(input, declared_seekable);
        if (clear_failure(env) || (source->seekable_ && source->length_ < 0)) return {};
        source->java_ = env->NewGlobalRef(input);
        if (clear_failure(env) || !source->java_) return {};
        jbyteArray local = env->NewByteArray(read_bound_);
        if (clear_failure(env) || !local) return {};
        source->scratch_ = static_cast<jbyteArray>(env->NewGlobalRef(local));
        bool failed = clear_failure(env);
        env->DeleteLocalRef(local);
        if (failed || !source->scratch_) return {};
        const auto claimed = env->CallBooleanMethod(input, claim_java_lease);
        if (clear_failure(env) || !claimed) return {};
        return source;
    }

    ~Source() {
        JniThread thread(vm_);
        if (JNIEnv *env = thread.get()) {
            if (scratch_) env->DeleteGlobalRef(scratch_);
            if (java_) env->DeleteGlobalRef(java_);
        }
    }

    int64_t read(char *bytes, uint64_t count) noexcept {
        if (!bytes || !count || cancelled_.load()) return -1;
        JniThread thread(vm_);
        auto *env = thread.get();
        if (!env || !ensure_open(env)) return -1;
        auto ask = static_cast<jsize>(std::min<uint64_t>(count, read_bound_));
        jint done = env->CallIntMethod(java_, read_, scratch_, 0, ask);
        if (clear_failure(env) || done < 0 || done > ask || cancelled_.load()) return -1;
        if (done) {
            env->GetByteArrayRegion(scratch_, 0, done, reinterpret_cast<jbyte *>(bytes));
            if (clear_failure(env) || cancelled_.load()) return -1;
        }
        return done;
    }

    int64_t seek(int64_t target) noexcept {
        if (cancelled_.load()) return MPV_ERROR_GENERIC;
        if (!seekable_) return MPV_ERROR_UNSUPPORTED;
        if (target < 0 || target > length_) return MPV_ERROR_GENERIC;
        // Don't call Java.open() during libmpv's initial probe, which precedes cancel registration.
        if (!opened_ && target == 0) return 0;
        JniThread thread(vm_);
        auto *env = thread.get();
        if (!env || !ensure_open(env)) return MPV_ERROR_GENERIC;
        jlong result = env->CallLongMethod(java_, seek_, static_cast<jlong>(target));
        if (clear_failure(env) || cancelled_.load()) return MPV_ERROR_GENERIC;
        return result == target ? result : static_cast<int64_t>(MPV_ERROR_GENERIC);
    }

    int64_t size() noexcept {
        if (cancelled_.load()) return MPV_ERROR_GENERIC;
        if (!opened_) return length_ >= 0 ? length_ : static_cast<int64_t>(MPV_ERROR_UNSUPPORTED);
        JniThread thread(vm_);
        auto *env = thread.get();
        if (!env) return MPV_ERROR_GENERIC;
        jlong result = env->CallLongMethod(java_, size_);
        if (clear_failure(env) || cancelled_.load()) return MPV_ERROR_GENERIC;
        return result >= 0 ? result : static_cast<int64_t>(MPV_ERROR_UNSUPPORTED);
    }

    void close() noexcept {
        JniThread thread(vm_);
        if (JNIEnv *env = thread.get()) {
            env->CallVoidMethod(java_, close_);
            clear_failure(env);
        }
    }

    void cancel() noexcept {
        if (cancelled_.exchange(true)) return;
        JniThread thread(vm_);
        if (JNIEnv *env = thread.get()) {
            env->CallVoidMethod(java_, cancel_);
            clear_failure(env);
        }
    }
};

class Registration final {
    struct Cookie {
        Registration *owner;
        std::shared_ptr<Source> source;
    };
    struct CookieTable {
        std::mutex mutex;
        std::unordered_map<uintptr_t, std::shared_ptr<Cookie>> entries;
        uintptr_t next;
        CookieTable() : next(1) {}
    };
    static inline CookieTable table_;

    // The mpv cookie ABI allows opaque values. Never dereference a callback value as a pointer:
    // retain a shared lease while a callback runs, and a late cancel after close becomes a miss.
    static void *add_cookie(const std::shared_ptr<Cookie> &cookie) {
        std::lock_guard lock(table_.mutex);
        if (table_.next == std::numeric_limits<uintptr_t>::max()) return nullptr;
        const uintptr_t id = table_.next++;
        table_.entries.emplace(id, cookie);
        return reinterpret_cast<void *>(id);
    }
    static std::shared_ptr<Cookie> retain_cookie(void *p, bool erase = false) noexcept {
        std::lock_guard lock(table_.mutex);
        auto it = table_.entries.find(reinterpret_cast<uintptr_t>(p));
        if (it == table_.entries.end()) return {};
        auto cookie = it->second;
        if (erase) table_.entries.erase(it);
        return cookie;
    }

public:
    struct Entry {
        std::string token;
        std::shared_ptr<Source> input;
        bool pending = true;
    };
    static constexpr size_t max_entries = 32;
private:
    std::mutex mu_;
    // Keep spent token names until the next transaction (or stop); open is one-shot.
    std::vector<Entry> active_;

    std::shared_ptr<Source> claim(std::string_view uri) {
        if (uri.substr(0, prefix.size()) != prefix) return {};
        auto token = uri.substr(prefix.size());
        if (!valid_token(token)) return {};
        std::lock_guard lock(mu_);
        for (auto &entry : active_) {
            if (entry.token == token && entry.pending) {
                entry.pending = false;
                return entry.input;
            }
        }
        return {};
    }
    void forget(const std::shared_ptr<Source> &source) noexcept {
        std::lock_guard lock(mu_);
        for (auto &entry : active_) {
            if (entry.input == source && !entry.pending) entry.input.reset();
        }
    }
    static void cancel_all(const std::vector<Entry> &entries) noexcept {
        for (auto &entry : entries) if (entry.input) entry.input->cancel();
    }
    static int open_cb(void *data, char *uri, mpv_stream_cb_info *info) noexcept {
        if (!data || !uri || !info) return MPV_ERROR_LOADING_FAILED;
        try {
            auto r = static_cast<Registration *>(data);
            const auto limit = prefix.size() + 32;
            if (strnlen(uri, limit + 1) != limit) return MPV_ERROR_LOADING_FAILED;
            auto cookie = std::make_shared<Cookie>();
            auto source = r->claim(std::string_view(uri, limit));
            if (!source) return MPV_ERROR_LOADING_FAILED;
            cookie->owner = r;
            cookie->source = std::move(source);
            const auto id = add_cookie(cookie);
            if (!id) {
                r->forget(cookie->source);
                return MPV_ERROR_LOADING_FAILED;
            }
            info->read_fn = [](void *p, char *b, uint64_t n) -> int64_t {
                auto c = retain_cookie(p);
                return c ? c->source->read(b, n) : -1;
            };
            info->seek_fn = [](void *p, int64_t n) -> int64_t {
                auto c = retain_cookie(p);
                return c ? c->source->seek(n) : static_cast<int64_t>(MPV_ERROR_GENERIC);
            };
            info->size_fn = [](void *p) -> int64_t {
                auto c = retain_cookie(p);
                return c ? c->source->size() : static_cast<int64_t>(MPV_ERROR_GENERIC);
            };
            info->cancel_fn = [](void *p) {
                if (auto c = retain_cookie(p)) c->source->cancel();
            };
            info->close_fn = [](void *p) {
                if (auto c = retain_cookie(p, true)) {
                    c->source->close();
                    c->owner->forget(c->source);
                }
            };
            info->cookie = id;
            return 0;
        } catch (...) {
            return MPV_ERROR_LOADING_FAILED;
        }
    }
public:
    // Keep this registration alive through mpv_terminate_destroy(). Per-handle only.
    Registration() = default;
    Registration(const Registration &) = delete;
    Registration &operator=(const Registration &) = delete;
    struct Callbacks {
        void *context;
        mpv_stream_cb_open_ro_fn open;
    };
    Callbacks callbacks() noexcept { return {this, open_cb}; }
    int bind(mpv_handle *handle) noexcept {
        if (!handle) return MPV_ERROR_INVALID_PARAMETER;
        auto abi = mpv_client_api_version();
        if ((abi >> 16) != (MPV_CLIENT_API_VERSION >> 16) || abi < MPV_MAKE_VERSION(1, 106)) {
            return MPV_ERROR_UNSUPPORTED;
        }
        auto cb = callbacks();
        return mpv_stream_cb_add_ro(handle, protocol, cb.context, cb.open);
    }
    // Validate the entire set before replacing the current request. Only that
    // owner's code can mint capabilities; libmpv may only consume one per slot.
    bool stage_all(std::vector<Entry> &prepared) {
        if (prepared.empty() || prepared.size() > max_entries) return false;
        for (size_t i = 0; i < prepared.size(); i++) {
            const auto &entry = prepared[i];
            if (!entry.input || !valid_token(entry.token) || !entry.pending) return false;
            for (size_t j = 0; j < i; j++)
                if (prepared[j].token == entry.token || prepared[j].input == entry.input) return false;
        }
        std::vector<Entry> retired;
        {
            std::lock_guard lock(mu_);
            for (auto &entry : prepared)
                for (auto &old : active_)
                    if (old.token == entry.token) return false;
            retired.swap(active_);
            active_.swap(prepared);
        }
        cancel_all(retired);
        return true;
    }
    bool stage(std::string token, std::shared_ptr<Source> input) {
        std::vector<Entry> prepared{{std::move(token), std::move(input)}};
        return stage_all(prepared);
    }
    void revoke() noexcept {
        std::array<std::shared_ptr<Source>, max_entries> retired{};
        {
            std::lock_guard lock(mu_);
            for (size_t i = 0; i < active_.size(); i++) {
                active_[i].pending = false;
                retired[i] = std::move(active_[i].input);
            }
        }
        // Keep last spent token names; no open, close or cancel under the map lock.
        for (auto &source : retired) if (source) source->cancel();
    }

};
}
