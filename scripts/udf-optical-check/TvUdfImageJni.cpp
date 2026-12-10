// SPDX-License-Identifier: GPL-3.0-only
#include <jni.h>

extern "C" {
#include "blockinput.h"
#include "udfread.h"
#include "udfread-version.h"
}

#include <algorithm>
#include <array>
#include <cstddef>
#include <new>
#include <type_traits>
#include <cstdint>
#include <cstdio>
#include <limits>
#include <memory>

namespace {
constexpr int sector = UDF_BLOCK_SIZE;
constexpr int chunk = 64 * 1024;
// Bound an individual library request even if disc metadata asks for more.
constexpr uint32_t max_sectors = 8192;

struct Context {
    // The public libudfread open_input uses this exact client-owned subobject.
    udfread_block_input io{};
    udfread *volume = nullptr;
    JNIEnv *active = nullptr;
    jobject owner = nullptr;
    jmethodID blocks_method = nullptr;
    jbyteArray staging = nullptr;
    uint32_t total = 0;
    bool failed = false;
    std::array<char, chunk> file_scratch{};

    void dispose(JNIEnv *env) noexcept {
        if (volume) udfread_close(volume);
        if (staging) env->DeleteGlobalRef(staging);
        if (owner) env->DeleteGlobalRef(owner);
        delete this;
    }
};
static_assert(std::is_standard_layout<Context>::value);
static_assert(offsetof(Context, io) == 0);

bool clear_failure(JNIEnv *env) {
    if (!env->ExceptionCheck()) return false;
    env->ExceptionClear();
    return true;
}
Context *context(udfread_block_input *io) {
    return reinterpret_cast<Context *>(io);
}
Context *decode(jlong raw) {
    const auto bits = static_cast<uint64_t>(raw);
    return bits > std::numeric_limits<uintptr_t>::max() ? nullptr :
            reinterpret_cast<Context *>(static_cast<uintptr_t>(bits));
}
int read_blocks(udfread_block_input *io, uint32_t block, void *to, uint32_t blocks, int) {
    auto &c = *context(io);
    if (!c.active || c.failed || !to || !blocks) return -1;
    if (blocks > max_sectors || block >= c.total || blocks > c.total - block) return -1;
    auto *dst = static_cast<char *>(to);
    auto env = c.active;
    uint32_t done = 0;
    while (done < blocks) {
        auto reads = std::min<uint32_t>(blocks - done, chunk / sector);
        auto n = static_cast<jint>(reads * sector);
        auto position = (static_cast<jlong>(block) + done) * sector;
        jint got = env->CallIntMethod(c.owner, c.blocks_method, position, c.staging, n);
        if (clear_failure(env) || got != n) { c.failed = true; return -1; }
        env->GetByteArrayRegion(c.staging, 0, n, reinterpret_cast<jbyte *>(dst + done * sector));
        if (clear_failure(env)) { c.failed = true; return -1; }
        done += reads;
    }
    return static_cast<int>(done);
}
uint32_t total_blocks(udfread_block_input *io) {
    return context(io)->total;
}

struct CurrentCall {
    Context &context;
    CurrentCall(Context &p, JNIEnv *env) : context(p) { p.failed = false; p.active = env; }
    ~CurrentCall() { context.active = nullptr; }
};
} // namespace

extern "C" JNIEXPORT jint JNICALL Java_com_fingmi593_tv_TvUdfImage_nativeContract(JNIEnv *, jclass) {
    int major = 0, minor = 0, micro = 0;
    udfread_get_version(&major, &minor, &micro);
    return major == 1 && minor == 2 && micro == 0 ? 0x05930102 : 0;
}

extern "C" JNIEXPORT jlong JNICALL Java_com_fingmi593_tv_TvUdfImage_nativeOpen(
        JNIEnv *env, jobject java, jlong blocks) {
    if (!java || blocks < 257 || static_cast<uint64_t>(blocks) > std::numeric_limits<uint32_t>::max()) return 0;
    auto destroy = [env](Context *p) { p->dispose(env); };
    std::unique_ptr<Context, decltype(destroy)> c(new (std::nothrow) Context, destroy);
    if (!c) return 0;
    jclass type = env->GetObjectClass(java);
    if (clear_failure(env) || !type) return 0;
    c->blocks_method = env->GetMethodID(type, "readBlocks", "(J[BI)I");
    env->DeleteLocalRef(type);
    if (clear_failure(env) || !c->blocks_method) return 0;
    c->owner = env->NewGlobalRef(java);
    if (clear_failure(env) || !c->owner) return 0;
    jbyteArray bytes = env->NewByteArray(chunk);
    if (clear_failure(env) || !bytes) return 0;
    c->staging = static_cast<jbyteArray>(env->NewGlobalRef(bytes));
    env->DeleteLocalRef(bytes);
    if (clear_failure(env) || !c->staging) return 0;
    c->io.read = read_blocks;
    c->io.size = total_blocks;
    c->total = static_cast<uint32_t>(blocks);
    c->volume = udfread_init();
    if (!c->volume) return 0;
    {
        CurrentCall in(*c, env);
        if (udfread_open_input(c->volume, &c->io) < 0 || c->failed) return 0;
    }
    return static_cast<jlong>(reinterpret_cast<uintptr_t>(c.release()));
}

extern "C" JNIEXPORT jlong JNICALL Java_com_fingmi593_tv_TvUdfImage_nativeFileSize(
        JNIEnv *env, jclass, jlong raw, jstring path) {
    auto *c = decode(raw);
    if (!c || !path) return -1;
    const char *name = env->GetStringUTFChars(path, nullptr);
    if (clear_failure(env) || !name) return -1;
    CurrentCall in(*c, env);
    std::unique_ptr<UDFFILE, decltype(&udfread_file_close)> file(udfread_file_open(c->volume, name), udfread_file_close);
    env->ReleaseStringUTFChars(path, name);
    return file && !c->failed ? udfread_file_size(file.get()) : -1;
}

extern "C" JNIEXPORT jint JNICALL Java_com_fingmi593_tv_TvUdfImage_nativeReadFile(
        JNIEnv *env, jclass, jlong raw, jstring path, jlong position, jbyteArray out, jint count) {
    auto *c = decode(raw);
    if (!c || !path || position < 0 || !out || count < 1 || count > chunk || env->GetArrayLength(out) < count) return -1;
    const char *name = env->GetStringUTFChars(path, nullptr);
    if (clear_failure(env) || !name) return -1;
    CurrentCall in(*c, env);
    std::unique_ptr<UDFFILE, decltype(&udfread_file_close)> file(udfread_file_open(c->volume, name), udfread_file_close);
    env->ReleaseStringUTFChars(path, name);
    if (!file || c->failed) return -1;
    auto bytes = udfread_file_size(file.get());
    if (bytes < 0 || position > bytes || udfread_file_seek(file.get(), position, SEEK_SET) != position) return -1;
    auto ask = static_cast<size_t>(std::min<jlong>(bytes - position, count));
    auto got = udfread_file_read(file.get(), c->file_scratch.data(), ask);
    if (got < 0 || static_cast<size_t>(got) != ask || c->failed) return -1;
    if (got) {
        env->SetByteArrayRegion(out, 0, static_cast<jsize>(got), reinterpret_cast<const jbyte *>(c->file_scratch.data()));
        if (clear_failure(env)) return -1;
    }
    return static_cast<jint>(got);
}

extern "C" JNIEXPORT void JNICALL Java_com_fingmi593_tv_TvUdfImage_nativeClose(
        JNIEnv *env, jclass, jlong raw) {
    if (auto *c = decode(raw)) c->dispose(env);
}
