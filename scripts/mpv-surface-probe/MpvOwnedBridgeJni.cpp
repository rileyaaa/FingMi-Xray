#include "MpvAndroidOwnedBinding.h"

#include <array>
#include <cstring>
#include <limits>

namespace {

template <typename T>
T *decode(jlong handle) noexcept {
    const auto bits = static_cast<uint64_t>(handle);
    if (bits > std::numeric_limits<uintptr_t>::max()) return nullptr;
    return reinterpret_cast<T *>(static_cast<uintptr_t>(bits));
}

static void encode_token(const jbyte *raw, char *token) noexcept {
    constexpr char hex[] = "0123456789abcdef";
    for (size_t i = 0; i < 16; i++) {
        const auto value = static_cast<unsigned char>(raw[i]);
        token[2 * i] = hex[value >> 4];
        token[2 * i + 1] = hex[value & 0xf];
    }
}
static bool jni_failed(JNIEnv *env) noexcept {
    if (!env->ExceptionCheck()) return false;
    env->ExceptionClear();
    return true;
}

} // namespace

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeContract(JNIEnv *, jclass) {
    return static_cast<jint>(fm593_mpv_owned_contract());
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeAdopt(JNIEnv *, jclass, jlong handle) {
    auto *owned = fm593_mpv_adopt_owned(decode<mpv_handle>(handle));
    return static_cast<jlong>(reinterpret_cast<uintptr_t>(owned));
}

static jint loadOwned(JNIEnv *env, jlong handle, jobject source, jbyteArray nonce,
                      jlong request, jlong start_ms) {
    auto *owned = decode<fm593_mpv_owned>(handle);
    if (!owned || !source || !nonce || request <= 0 || env->GetArrayLength(nonce) != 16)
        return MPV_ERROR_INVALID_PARAMETER;
    std::array<jbyte,16> raw{};
    env->GetByteArrayRegion(nonce, 0, static_cast<jsize>(raw.size()), raw.data());
    if (jni_failed(env)) return MPV_ERROR_INVALID_PARAMETER;
    std::array<char,32> token{};
    encode_token(raw.data(), token.data());
    if (start_ms < 0)
        return fm593_mpv_load_owned(owned, env, source, token.data(), token.size(), static_cast<uint64_t>(request));
    return fm593_mpv_load_owned_at(owned, env, source, token.data(), token.size(),
                                  static_cast<uint64_t>(request), start_ms);
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoad(
        JNIEnv *env, jclass, jlong handle, jobject source, jbyteArray nonce, jlong request) {
    return loadOwned(env, handle, source, nonce, request, -1);
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadAt(
        JNIEnv *env, jclass, jlong handle, jobject source, jbyteArray nonce, jlong request, jlong start_ms) {
    if (start_ms < 0) return MPV_ERROR_INVALID_PARAMETER;
    return loadOwned(env, handle, source, nonce, request, start_ms);
}

static jint loadEdl(JNIEnv *env, jlong handle, jobjectArray sources,
                    jbyteArray nonce, jlongArray duration, jlong request, jlong start_ms) {
    auto *owned = decode<fm593_mpv_owned>(handle);
    if (!owned || !sources || !nonce || !duration || request <= 0) return MPV_ERROR_INVALID_PARAMETER;
    constexpr jsize max_parts = 32;
    const jsize n = env->GetArrayLength(sources);
    if (n < 2 || n > max_parts || env->GetArrayLength(nonce) != 16 * n || env->GetArrayLength(duration) != n)
        return MPV_ERROR_INVALID_PARAMETER;
    std::array<jbyte, 16 * max_parts> raw{};
    std::array<jlong, max_parts> ms{};
    env->GetByteArrayRegion(nonce, 0, 16 * n, raw.data());
    if (jni_failed(env)) return MPV_ERROR_INVALID_PARAMETER;
    env->GetLongArrayRegion(duration, 0, n, ms.data());
    if (jni_failed(env)) return MPV_ERROR_INVALID_PARAMETER;
    if (env->PushLocalFrame(n + 2) < 0) {
        jni_failed(env);
        return MPV_ERROR_NOMEM;
    }
    std::array<std::array<char, 32>, max_parts> token{};
    std::array<fm593_mpv_owned_segment, max_parts> parts{};
    for (jsize i = 0; i < n; i++) {
        auto source = env->GetObjectArrayElement(sources, i);
        if (jni_failed(env) || !source) {
            env->PopLocalFrame(nullptr);
            return MPV_ERROR_INVALID_PARAMETER;
        }
        encode_token(raw.data() + 16 * i, token[i].data());
        parts[i] = {source, token[i].data(), ms[i]};
    }
    const auto result = start_ms < 0
        ? fm593_mpv_load_edl_owned(owned, env, parts.data(), n, static_cast<uint64_t>(request))
        : fm593_mpv_load_edl_owned_at(owned, env, parts.data(), n, static_cast<uint64_t>(request), start_ms);
    env->PopLocalFrame(nullptr);
    return result;
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadEdl(
        JNIEnv *env, jclass, jlong handle, jobjectArray sources, jbyteArray nonce, jlongArray duration, jlong request) {
    return loadEdl(env, handle, sources, nonce, duration, request, -1);
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadEdlAt(
        JNIEnv *env, jclass, jlong handle, jobjectArray sources, jbyteArray nonce, jlongArray duration,
        jlong request, jlong start_ms) {
    if (start_ms < 0) return MPV_ERROR_INVALID_PARAMETER;
    return loadEdl(env, handle, sources, nonce, duration, request, start_ms);
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeReadyEntry(JNIEnv *, jclass, jlong handle, jlong request) {
    if (request <= 0) return 0;
    return fm593_mpv_ready_owned(decode<fm593_mpv_owned>(handle), static_cast<uint64_t>(request));
}

extern "C" JNIEXPORT jlongArray JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeGetSubtitlePresentation(
        JNIEnv *env, jclass, jlong handle, jlong request, jlong entry) {
    fm593_mpv_subtitle_presentation value{};
    if (request <= 0 || !fm593_mpv_get_subtitle_presentation(
            decode<fm593_mpv_owned>(handle), static_cast<uint64_t>(request), entry, &value))
        return nullptr;
    const jlong fields[] = {value.primary_ms, value.secondary_ms, value.primary_visible, value.secondary_visible};
    auto result = env->NewLongArray(4);
    if (result) env->SetLongArrayRegion(result, 0, 4, fields);
    return result;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeSetSubtitlePresentation(
        JNIEnv *, jclass, jlong handle, jlong request, jlong entry, jlong primary_ms, jlong secondary_ms,
        jboolean primary, jboolean secondary) {
    const fm593_mpv_subtitle_presentation value{primary_ms, secondary_ms, primary == JNI_TRUE, secondary == JNI_TRUE};
    return request > 0 && fm593_mpv_set_subtitle_presentation(
            decode<fm593_mpv_owned>(handle), static_cast<uint64_t>(request), entry, &value) ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativePollEvent(JNIEnv *, jclass, jlong handle, jint milliseconds) {
    if (milliseconds < 0 || milliseconds > 100) return MPV_ERROR_INVALID_PARAMETER;
    const auto *event = fm593_mpv_wait_owned(decode<fm593_mpv_owned>(handle), milliseconds / 1000.0);
    return event ? static_cast<jint>(event->event_id) : MPV_ERROR_INVALID_PARAMETER;
}

#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeBeginResumeFence(
        JNIEnv *, jclass, jlong handle, jlong request, jlong entry) {
    if (request <= 0 || entry <= 0) return -1;
    return static_cast<jlong>(fm593_mpv_begin_resume_fence(
            decode<fm593_mpv_owned>(handle), static_cast<uint64_t>(request), entry));
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeReadResumeFence(JNIEnv *, jclass, jlong handle, jlong ticket) {
    if (ticket <= 0) return static_cast<jint>(fm593_resume_fence_status::stale);
    return static_cast<jint>(fm593_mpv_read_resume_fence(
            decode<fm593_mpv_owned>(handle), static_cast<uint64_t>(ticket)));
}

#endif

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeStop(JNIEnv *, jclass, jlong handle, jlong request) {
    auto *owned = decode<fm593_mpv_owned>(handle);
    if (!owned || request <= 0) return MPV_ERROR_INVALID_PARAMETER;
    return fm593_mpv_stop_owned(owned, static_cast<uint64_t>(request));
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeTerminate(JNIEnv *, jclass, jlong handle) {
    fm593_mpv_terminate_owned(decode<fm593_mpv_owned>(handle));
}

#ifdef FM593_OPEN_SESSION
extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativePlaybackEvent(JNIEnv *, jclass, jlong handle, jlong request, jint ms) {
    if (request <= 0 || ms < 0 || ms > 100) return MPV_ERROR_INVALID_PARAMETER;
    auto *owned = decode<fm593_mpv_owned>(handle);
    // END_FILE consumption retires this receipt. Capture its identity before waiting.
    const auto before = fm593_mpv_ready_owned(owned, static_cast<uint64_t>(request));
    const auto *event = fm593_mpv_wait_owned(owned, ms / 1000.0);
    if (!event || event->event_id == MPV_EVENT_SHUTDOWN || event->event_id == MPV_EVENT_QUEUE_OVERFLOW)
        return MPV_ERROR_UNINITIALIZED;
    if (event->event_id == MPV_EVENT_COMMAND_REPLY &&
            event->reply_userdata == static_cast<uint64_t>(request) && event->error < 0)
        return event->error;
    if (event->event_id == MPV_EVENT_END_FILE) {
        auto end = static_cast<const mpv_event_end_file *>(event->data);
        if (!end || before <= 0 || before != end->playlist_entry_id ||
                end->reason != MPV_END_FILE_REASON_EOF || end->error < 0)
            return MPV_ERROR_LOADING_FAILED;
    }
    return static_cast<jint>(event->event_id);
}

extern "C" JNIEXPORT jlongArray JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeClock(JNIEnv *env, jclass, jlong handle, jlong request, jlong entry) {
    fm593_clock state{};
    if (request <= 0 || !fm593_clock_read(decode<fm593_mpv_owned>(handle), request, entry, state))
        return nullptr;
    auto rate_bits = [](float value) -> jlong {
        uint32_t bits{};
        static_assert(sizeof(bits) == sizeof(value));
        std::memcpy(&bits, &value, sizeof(bits));
        return bits;
    };
    jlong values[] = {state.position_ms, state.duration_ms, state.paused, state.seekable,
                      rate_bits(state.speed), rate_bits(state.pitch)};
    auto result = env->NewLongArray(6);
    if (result) env->SetLongArrayRegion(result, 0, 6, values);
    return result;
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeTracks(JNIEnv *env, jclass, jlong handle, jlong request, jlong entry) {
    return request > 0 ? fm593_track_bytes(env, decode<fm593_mpv_owned>(handle), request, entry) : nullptr;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeSelect(
        JNIEnv *, jclass, jlong handle, jlong request, jlong entry, jint audio, jint primary, jint secondary) {
    return request > 0 && audio >= 0 && primary >= 0 && secondary >= 0 &&
           fm593_choose_tracks(decode<fm593_mpv_owned>(handle), request, entry, audio, primary, secondary)
            ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeRate(
        JNIEnv *, jclass, jlong handle, jlong request, jlong entry, jfloat speed, jfloat pitch) {
    return request > 0 && fm593_rate(decode<fm593_mpv_owned>(handle), request, entry, speed, pitch)
            ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativePause(
        JNIEnv *, jclass, jlong handle, jlong request, jlong entry, jboolean paused) {
    return request > 0 && fm593_pause(decode<fm593_mpv_owned>(handle), request, entry, paused == JNI_TRUE)
            ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeSeek(
        JNIEnv *, jclass, jlong handle, jlong request, jlong entry, jlong position_ms) {
    return request > 0 && fm593_seek(decode<fm593_mpv_owned>(handle), request, entry, position_ms)
            ? JNI_TRUE : JNI_FALSE;
}
#endif
