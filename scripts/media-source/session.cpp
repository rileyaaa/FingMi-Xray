// JNI surface lease for the pinned, scriptless MPV source build. No URI or external command input.
#include "MpvAudioVmRegistration.h"
#include "MpvProbeConfig.h"
#include <cstdint>

#if defined(__ANDROID__)
#include <android/native_window_jni.h>
#elif !defined(FM593_HOST_OWNERSHIP_TEST)
#error "Only the Android output owner and explicit Linux lifetime proof are supported."
#endif

extern "C" JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *vm, void *) {
    return fingmi593::registerAudioJavaVm(vm);
}

namespace {
template<class T> jlong bits(T *p) {
    return static_cast<jlong>(reinterpret_cast<uintptr_t>(p));
}

bool setup(mpv_handle *p, jobject output, bool paused) {
#ifdef __ANDROID__
    int64_t window = bits(output);
    // mpv/video/out/android_common.c converts WinID back to the Java Surface on its VO thread.
    if (!fingmi593::configureProbe(p, "gpu", fingmi593::verifiedScriptlessProducer, "audiotrack") ||
        mpv_set_option_string(p, "gpu-api", "opengl") < 0 ||
        mpv_set_option_string(p, "gpu-context", "android") < 0 ||
        mpv_set_option(p, "wid", MPV_FORMAT_INT64, &window) < 0) return false;
#else
    // Real Linux libmpv initialization, without an Android window or an output device.
    if (!output || !fingmi593::configureProbe(p, "libmpv", fingmi593::verifiedScriptlessProducer, "pcm") ||
        mpv_set_option_string(p, "ao-pcm-file", "edl-output.wav") < 0 ||
        mpv_set_option_string(p, "ao-pcm-waveheader", "yes") < 0 ||
        mpv_set_option_string(p, "audio-format", "s16") < 0 ||
        mpv_set_option_string(p, "audio-samplerate", "48000") < 0 ||
        mpv_set_option_string(p, "audio-channels", "mono") < 0 ||
        mpv_set_option_string(p, "audio-display", "no") < 0)
        return false;
#endif
    return mpv_set_option_string(p, "pause", paused ? "yes" : "no") >= 0 &&
           mpv_set_option_string(p, "autoload-files", "no") >= 0 &&
           mpv_set_option_string(p, "terminal", "no") >= 0 && mpv_initialize(p) >= 0;
}
} // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativePrepare(
        JNIEnv *env, jclass, jobject surface, jlongArray lease, jboolean paused) {
    if (!surface || !lease || env->GetArrayLength(lease) != 2) return JNI_FALSE;
#ifdef __ANDROID__
    jclass type = env->FindClass("android/view/Surface");
    if (!type || !env->IsInstanceOf(surface, type)) return JNI_FALSE;
    auto *window = ANativeWindow_fromSurface(env, surface);
    if (!window) return JNI_FALSE;
    ANativeWindow_release(window); // probe only; the actual mpv VO acquires its own ANativeWindow
#endif
    jobject ref = env->NewGlobalRef(surface);
    if (!ref) return JNI_FALSE;
    mpv_handle *p = mpv_create();
    if (p && setup(p, ref, paused == JNI_TRUE)) {
        const jlong values[] = {bits(p), bits(ref)};
        env->SetLongArrayRegion(lease, 0, 2, values);
        if (!env->ExceptionCheck()) return JNI_TRUE;
    }
    if (p) mpv_terminate_destroy(p);
    env->DeleteGlobalRef(ref);
    return JNI_FALSE;
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeRelease(JNIEnv *env, jclass, jlong unadopted, jlong output) {
    if (unadopted) mpv_terminate_destroy(reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(unadopted)));
    if (output) env->DeleteGlobalRef(reinterpret_cast<jobject>(static_cast<uintptr_t>(output)));
}
