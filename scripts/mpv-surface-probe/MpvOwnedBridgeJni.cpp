#include "MpvAndroidOwnedBinding.h"

#include <array>
#include <limits>

namespace {

template <typename T>
T *decode(jlong handle) noexcept {
    const auto bits = static_cast<uint64_t>(handle);
    if (bits > std::numeric_limits<uintptr_t>::max()) return nullptr;
    return reinterpret_cast<T *>(static_cast<uintptr_t>(bits));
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

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoad(
        JNIEnv *env, jclass, jlong handle, jobject source, jbyteArray nonce, jlong request) {
    auto *owned = decode<fm593_mpv_owned>(handle);
    if (!owned || !source || !nonce || request <= 0 || env->GetArrayLength(nonce) != 16)
        return MPV_ERROR_INVALID_PARAMETER;
    std::array<jbyte,16> raw{};
    env->GetByteArrayRegion(nonce, 0, static_cast<jsize>(raw.size()), raw.data());
    if (env->ExceptionCheck()) {
        env->ExceptionClear();
        return MPV_ERROR_INVALID_PARAMETER;
    }
    constexpr char hex[] = "0123456789abcdef";
    std::array<char,32> token{};
    for (size_t i = 0; i < raw.size(); ++i) {
        const auto value = static_cast<unsigned char>(raw[i]);
        token[2 * i] = hex[value >> 4];
        token[2 * i + 1] = hex[value & 0xf];
    }
    return fm593_mpv_load_owned(owned, env, source, token.data(), token.size(), static_cast<uint64_t>(request));
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativeReadyEntry(JNIEnv *, jclass, jlong handle, jlong request) {
    if (request <= 0) return 0;
    return fm593_mpv_ready_owned(decode<fm593_mpv_owned>(handle), static_cast<uint64_t>(request));
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOwnedBridge_nativePollEvent(JNIEnv *, jclass, jlong handle, jint milliseconds) {
    if (milliseconds < 0 || milliseconds > 100) return MPV_ERROR_INVALID_PARAMETER;
    const auto *event = fm593_mpv_wait_owned(decode<fm593_mpv_owned>(handle), milliseconds / 1000.0);
    return event ? static_cast<jint>(event->event_id) : MPV_ERROR_INVALID_PARAMETER;
}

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
