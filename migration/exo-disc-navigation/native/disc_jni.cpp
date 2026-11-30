// SPDX-License-Identifier: GPL-3.0-only
// Public libbluray navigation API only. No keys, decryption or UO overrides.
#include <jni.h>
#include "ig_plane.h"
#include <libbluray/bluray.h>
#include <libbluray/keys.h>
#include <atomic>
#include <cstdint>
#include <limits>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <unordered_map>
#include <vector>

// The target libbluray 1.4.1 has the pinned checked-seek patch. On older
// Linux system libraries the optional symbol is absent: report that exact
// limitation; never replace it with the ambiguous legacy seek result.
#ifndef __ANDROID__
extern "C" int bd_seek_time_checked(BLURAY*, uint64_t) __attribute__((weak));
#endif

namespace {
struct Session {
    explicit Session(BLURAY* value) : bd(value) {}
    ~Session() {
        if (bd) { bd_register_overlay_proc(bd, nullptr, nullptr); bd_close(bd); }
    }
    static void overlay(void* owner, const BD_OVERLAY* const event) {
        static_cast<Session*>(owner)->ig.event(event);
    }
    fingmi::IgPlane ig;
    BLURAY* bd;
    std::mutex serial;
    std::atomic<bool> closed{false};
};
std::mutex registry_mutex;
std::unordered_map<jlong, std::shared_ptr<Session>> sessions;
jlong next_id = 1;
constexpr std::size_t kMaxSessions = 16;
constexpr jint kReadMax = 6144;

void fail(JNIEnv* env, const char* message) {
    if (!env->ExceptionCheck()) {
        jclass type = env->FindClass("java/io/IOException");
        if (type) env->ThrowNew(type, message);
    }
}
std::shared_ptr<Session> acquire(JNIEnv* env, jlong id) {
    std::lock_guard<std::mutex> guard(registry_mutex);
    auto it = sessions.find(id);
    if (id <= 0 || it == sessions.end() || it->second->closed.load()) {
        fail(env, "DISC_SESSION_CLOSED");
        return {};
    }
    return it->second;
}

}

extern "C" JNIEXPORT jstring JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_version0(JNIEnv* env, jclass) {
    int major, minor, micro;
    bd_get_version(&major, &minor, &micro);
    std::string version = std::to_string(major) + "." + std::to_string(minor) + "." + std::to_string(micro);
    return env->NewStringUTF(version.c_str());
}

extern "C" JNIEXPORT jlong JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_open0(JNIEnv* env, jclass, jbyteArray path) {
    try {
        if (!path || env->GetArrayLength(path) <= 0 || env->GetArrayLength(path) > 8192) {
            fail(env, "DISC_LOCAL_PATH_REQUIRED"); return 0;
        }
        std::vector<char> input(static_cast<std::size_t>(env->GetArrayLength(path)) + 1, 0);
        env->GetByteArrayRegion(path, 0, static_cast<jsize>(input.size() - 1), reinterpret_cast<jbyte*>(input.data()));
        if (env->ExceptionCheck()) return 0;
        for (std::size_t i = 0; i + 1 < input.size(); ++i) {
            if (!input[i]) { fail(env, "DISC_LOCAL_PATH_REQUIRED"); return 0; }
        }
        std::unique_ptr<BLURAY, decltype(&bd_close)> bd(bd_open(input.data(), nullptr), bd_close);
        if (!bd) { fail(env, "DISC_OPEN_FAILED"); return 0; }
        const BLURAY_DISC_INFO* info = bd_get_disc_info(bd.get());
        if (!info || !info->bluray_detected) { fail(env, "DISC_NOT_BLURAY"); return 0; }
        // Explicitly reject protected discs. Never replace or weaken libbluray's checks.
        if (info->aacs_detected || info->bdplus_detected) { fail(env, "DISC_PROTECTED_INPUT_NOT_SUPPORTED"); return 0; }
        // This transport does not activate an unverified JVM/runtime.
        if (info->num_bdj_titles || (info->first_play && info->first_play->bdj) ||
            (info->top_menu && info->top_menu->bdj)) {
            fail(env, "DISC_BDJ_RUNTIME_NOT_BOUND"); return 0;
        }
        if (info->no_menu_support || !info->first_play_supported) {
            fail(env, "DISC_HDMV_FIRST_PLAY_UNAVAILABLE"); return 0;
        }
        auto session = std::make_shared<Session>(bd.get());
        bd.release();
        bd_register_overlay_proc(session->bd, session.get(), Session::overlay);
        if (!bd_play(session->bd) || session->ig.failed()) {
            fail(env, "DISC_HDMV_FIRST_PLAY_UNAVAILABLE"); return 0;
        }
        std::lock_guard<std::mutex> guard(registry_mutex);
        if (sessions.size() >= kMaxSessions || next_id == std::numeric_limits<jlong>::max()) {
            fail(env, "DISC_SESSION_CAPACITY"); return 0;
        }
        jlong id = next_id++;
        sessions.emplace(id, std::move(session));
        return id;
    } catch (const std::exception&) {
        fail(env, "DISC_NATIVE_ALLOCATION_FAILED"); return 0;
    }
}

extern "C" JNIEXPORT jint JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_read0(
    JNIEnv* env, jclass, jlong id, jbyteArray output, jint length, jintArray event) {
    try {
        if (!output || !event || length <= 0 || length > kReadMax ||
            env->GetArrayLength(output) < length || env->GetArrayLength(event) != 2) {
            fail(env, "DISC_INVALID_READ_BUFFER"); return -1;
        }
        auto session = acquire(env, id);
        if (!session) return -1;
        std::lock_guard<std::mutex> serial(session->serial);
        if (session->closed.load()) { fail(env, "DISC_SESSION_CLOSED"); return -1; }
        unsigned char data[kReadMax];
        BD_EVENT actual{};
        const int count = bd_read_ext(session->bd, data, length, &actual);
        if (session->closed.load()) { fail(env, "DISC_SESSION_CLOSED"); return -1; }
        // Fatal/read/protection errors are never converted to EOF or a successful read.
        if (count < 0 || actual.event == BD_EVENT_ERROR || actual.event == BD_EVENT_READ_ERROR ||
            actual.event == BD_EVENT_ENCRYPTED || count > length) {
            fail(env, actual.event == BD_EVENT_ENCRYPTED ? "DISC_PROTECTED_INPUT_NOT_SUPPORTED" : "DISC_NAVIGATION_READ_FAILED");
            return -1;
        }
        if (session->ig.failed()) { fail(env, "DISC_IG_OVERLAY_FAILED"); return -1; }
        const jint values[2] = {static_cast<jint>(actual.event), static_cast<jint>(actual.param)};
        env->SetIntArrayRegion(event, 0, 2, values);
        if (count > 0) env->SetByteArrayRegion(output, 0, count, reinterpret_cast<const jbyte*>(data));
        return count;
    } catch (const std::exception&) { fail(env, "DISC_NATIVE_READ_FAILED"); return -1; }
}

extern "C" JNIEXPORT jboolean JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_action0(
    JNIEnv* env, jclass, jlong id, jint action, jlong pts90k) {
    auto session = acquire(env, id);
    if (!session) return JNI_FALSE;
    std::lock_guard<std::mutex> serial(session->serial);
    if (session->closed.load() || pts90k < -1) { fail(env, "DISC_INVALID_COMMAND_OWNER"); return JNI_FALSE; }
    int result;
    switch (action) {
        case 0: result = bd_menu_call(session->bd, pts90k) == 1 ? 0 : -1; break;
        case 1: result = bd_user_input(session->bd, pts90k, BD_VK_POPUP); break;
        case 2: result = bd_user_input(session->bd, pts90k, BD_VK_UP); break;
        case 3: result = bd_user_input(session->bd, pts90k, BD_VK_DOWN); break;
        case 4: result = bd_user_input(session->bd, pts90k, BD_VK_LEFT); break;
        case 5: result = bd_user_input(session->bd, pts90k, BD_VK_RIGHT); break;
        case 6: result = bd_user_input(session->bd, pts90k, BD_VK_ENTER); break;
        default: fail(env, "DISC_INVALID_ACTION"); return JNI_FALSE;
    }
    if (session->ig.failed()) { fail(env, "DISC_IG_OVERLAY_FAILED"); return JNI_FALSE; }
    // Command acceptance is not proof of menu display or an opened-menu result.
    if (session->closed.load()) { fail(env, "DISC_SESSION_CLOSED"); return JNI_FALSE; }
    return result >= 0 ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT void JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_discardPresentation0(
    JNIEnv* env, jclass, jlong id) {
    auto session = acquire(env, id);
    if (!session) return;
    std::lock_guard<std::mutex> serial(session->serial);
    if (session->closed.load()) { fail(env, "DISC_SESSION_CLOSED"); return; }
    session->ig.discardPending();
    if (session->ig.failed()) fail(env, "DISC_IG_OVERLAY_FAILED");
}

extern "C" JNIEXPORT jboolean JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_seek0(
    JNIEnv* env, jclass, jlong id, jlong ticks) {
    auto session = acquire(env, id);
    if (!session) return JNI_FALSE;
    std::lock_guard<std::mutex> serial(session->serial);
    if (session->closed.load() || ticks < 0) {
        fail(env, "DISC_INVALID_SEEK_OWNER"); return JNI_FALSE;
    }
#ifndef __ANDROID__
    if (!bd_seek_time_checked) {
        fail(env, "DISC_CHECKED_SEEK_API_UNAVAILABLE"); return JNI_FALSE;
    }
#endif
    session->ig.discardPending();
    bool accepted = bd_seek_time_checked(session->bd, static_cast<uint64_t>(ticks)) == 1;
    if (session->closed.load() || session->ig.failed()) {
        fail(env, "DISC_SEEK_SESSION_FAILED"); return JNI_FALSE;
    }
    return accepted ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT void JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_close0(JNIEnv*, jclass, jlong id) {
    std::shared_ptr<Session> retired;
    {
        std::lock_guard<std::mutex> guard(registry_mutex);
        auto it = sessions.find(id);
        if (it == sessions.end()) return;
        retired = it->second;
        retired->closed.store(true);
        sessions.erase(it);
    }
    // In-flight readers own a shared reference. bd_close runs after their return,
    // never concurrently with bd_read_ext and never under the registry mutex.
}

// Poll only a complete, due IG frame. It is not a display acknowledgement.
extern "C" JNIEXPORT jintArray JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_menuFrame0(
    JNIEnv* env, jclass, jlong id, jlong pts) {
    auto s = acquire(env, id);
    if (!s) return nullptr;
    std::lock_guard<std::mutex> serial(s->serial);
    if (s->closed.load() || pts < -1 || pts > fingmi::IgPlane::kPtsMask || s->ig.failed()) {
        fail(env, "DISC_IG_FRAME_UNAVAILABLE"); return nullptr;
    }
    const auto* frame = s->ig.ready(pts);
    if (!frame) return nullptr;
    auto output = env->NewIntArray(static_cast<jsize>(frame->data.size()));
    if (!output) return nullptr;
    static_assert(sizeof(jint) == sizeof(int32_t), "JNI pixel representation");
    env->SetIntArrayRegion(output, 0, static_cast<jsize>(frame->data.size()), frame->data.data());
    if (!env->ExceptionCheck()) s->ig.consume();
    return output;
}

extern "C" JNIEXPORT void JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_clock0(
    JNIEnv* env, jclass, jlong id, jlong pts) {
    auto s = acquire(env, id);
    if (!s) return;
    std::lock_guard<std::mutex> serial(s->serial);
    if (s->closed.load() || pts < 0 || pts > fingmi::IgPlane::kPtsMask) {
        fail(env, "DISC_INVALID_SOURCE_CLOCK"); return;
    }
    bd_set_scr(s->bd, pts);
    if (s->ig.failed()) fail(env, "DISC_IG_OVERLAY_FAILED");
}

extern "C" JNIEXPORT jboolean JNICALL
Java_androidx_media3_exoplayer_source_iso_HdmvNavigationSession_pointer0(
    JNIEnv* env, jclass, jlong id, jlong pts, jint x, jint y, jboolean click) {
    auto s = acquire(env, id);
    if (!s) return JNI_FALSE;
    std::lock_guard<std::mutex> serial(s->serial);
    if (s->closed.load() || pts < 0 || pts > fingmi::IgPlane::kPtsMask ||
        x < 0 || x > UINT16_MAX || y < 0 || y > UINT16_MAX) {
        fail(env, "DISC_INVALID_POINTER"); return JNI_FALSE;
    }
    const int selected = bd_mouse_select(s->bd, pts, static_cast<uint16_t>(x), static_cast<uint16_t>(y));
    // An outside-button click is never turned into an Enter key.
    const bool accepted = selected >= 0 && (!click || (selected == 1 &&
        bd_user_input(s->bd, pts, BD_VK_MOUSE_ACTIVATE) >= 0));
    if (s->ig.failed()) { fail(env, "DISC_IG_OVERLAY_FAILED"); return JNI_FALSE; }
    return accepted ? JNI_TRUE : JNI_FALSE;
}
