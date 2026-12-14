// JNI surface lease for the pinned, scriptless MPV source build. No URI or external command input.
#include "MpvAudioVmRegistration.h"
#include "MpvProbeConfig.h"
#include <cstdint>
#include <cstdlib>
#include <memory>
#include <new>
#include "fingmi593_pcm_tap.h"
#include "decoder-mode.h"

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

struct Capture {
    mpv_fingmi593_pcm_tap *tap;
    uint32_t epoch = 0;
    uint32_t dropped = 0;
    mpv_fingmi593_pcm_packet packet;

    explicit Capture(mpv_handle *p): tap(mpv_fingmi593_pcm_prepare(p)) {}
    ~Capture() {
        if (tap) {
            mpv_fingmi593_pcm_enable(tap, 0);
            mpv_fingmi593_pcm_release(tap);
        }
    }
};

Capture *capture(jlong value) {
    return reinterpret_cast<Capture *>(static_cast<uintptr_t>(value));
}

bool setup(mpv_handle *p, jobject output, bool paused, int mode) {
#ifdef __ANDROID__
    int64_t window = bits(output);
    // mpv/video/out/android_common.c converts WinID back to the Java Surface on its VO thread.
    if (!fingmi593::configureProbe(p, "gpu", fingmi593::verifiedScriptlessProducer, "audiotrack") ||
        mpv_set_option_string(p, "gpu-api", "opengl") < 0 ||
        mpv_set_option_string(p, "gpu-context", "android") < 0 ||
        mpv_set_option(p, "wid", MPV_FORMAT_INT64, &window) < 0) return false;
#else
    // Real Linux libmpv initialization, without an Android window or an output device.
    const bool paced = std::getenv("FINGMI593_TEST_REALTIME_AUDIO") != nullptr;
    if (!output || !fingmi593::configureProbe(p, "libmpv", fingmi593::verifiedScriptlessProducer, paced ? "null" : "pcm") ||
        (paced && mpv_set_option_string(p, "ao-null-buffer", "0.07") < 0) ||
        mpv_set_option_string(p, "ao-pcm-file", "edl-output.wav") < 0 ||
        mpv_set_option_string(p, "ao-pcm-waveheader", "yes") < 0 ||
        mpv_set_option_string(p, "audio-format", "s16") < 0 ||
        mpv_set_option_string(p, "audio-samplerate", "48000") < 0 ||
        mpv_set_option_string(p, "audio-channels", "mono") < 0 ||
        mpv_set_option_string(p, "audio-display", "no") < 0)
        return false;
#endif
    return fingmi593_decoder_setup(p, mode) &&
           mpv_set_option_string(p, "pause", paused ? "yes" : "no") >= 0 &&
           mpv_set_option_string(p, "autoload-files", "no") >= 0 &&
           mpv_set_option_string(p, "terminal", "no") >= 0 && mpv_initialize(p) >= 0 &&
           fingmi593_decoder_ready(p, mode);
}
} // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativePrepare(
        JNIEnv *env, jclass, jobject surface, jlongArray lease, jboolean paused, jint mode) {
    if (!surface || !lease || env->GetArrayLength(lease) != 3) return JNI_FALSE;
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
    std::unique_ptr<Capture> reader(p ? new(std::nothrow) Capture(p) : nullptr);
    if (reader && !reader->tap) reader.reset();
    if (p && setup(p, ref, paused == JNI_TRUE, mode)) {
        const jlong values[] = {bits(p), bits(ref), bits(reader.get())};
        env->SetLongArrayRegion(lease, 0, 3, values);
        if (!env->ExceptionCheck()) {
            reader.release();
            return JNI_TRUE;
        }
    }
    if (p) mpv_terminate_destroy(p);
    env->DeleteGlobalRef(ref);
    return JNI_FALSE;
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeRelease(JNIEnv *env, jclass, jlong unadopted, jlong output, jlong tap) {
    delete capture(tap);
    if (unadopted) mpv_terminate_destroy(reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(unadopted)));
    if (output) env->DeleteGlobalRef(reinterpret_cast<jobject>(static_cast<uintptr_t>(output)));
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativePcmEnable(
        JNIEnv *, jclass, jlong value, jboolean enabled) {
    auto *reader = capture(value);
    if (!reader) return 0;
    const uint32_t epoch = mpv_fingmi593_pcm_enable(reader->tap, enabled == JNI_TRUE);
    reader->epoch = enabled == JNI_TRUE ? epoch : 0;
    reader->dropped = mpv_fingmi593_pcm_dropped(reader->tap);
    return reader->epoch;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativePcmSealed(JNIEnv *, jclass, jlong value, jlong epoch) {
    auto *reader = capture(value);
    return reader && epoch > 0 && reader->epoch == epoch &&
           mpv_fingmi593_pcm_eof_state(reader->tap, reader->epoch) != 0 ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativePcmRead(
        JNIEnv *env, jclass, jlong value, jlong epoch, jlong entry, jint track, jboolean end,
        jbyteArray copy, jlongArray info) {
    auto *reader = capture(value);
    if (!reader || epoch <= 0 || entry <= 0 || track <= 0 || !copy || !info ||
        env->GetArrayLength(info) != 5 || env->GetArrayLength(copy) != FINGMI593_PCM_BYTES) return -2;
    const auto current = [&] { return reader->epoch == epoch && mpv_fingmi593_pcm_epoch(reader->tap) == epoch; };
    if (!current()) return -1;
    // Tail packets become eligible only after the caller accepted the matching
    // natural END_FILE and the producer independently confirmed that epoch.
    const int state = mpv_fingmi593_pcm_eof_state(reader->tap, reader->epoch);
    if (end == JNI_TRUE ? state != 2 : state != 0) return 0;
    auto &out = reader->packet;
    if (!mpv_fingmi593_pcm_read(reader->tap, reader->epoch, &out)) return current() ? 0 : -1;
    if (reader->dropped != mpv_fingmi593_pcm_dropped(reader->tap) ||
        out.playlist_entry != entry || out.audio_track != track || out.epoch != epoch) return -1;
    const uint32_t width = out.format == FINGMI593_PCM_S16 ? 2 : out.format == FINGMI593_PCM_F32 ? 4 : 0;
    if (!width || !out.bytes || out.bytes > FINGMI593_PCM_BYTES || !out.channels || out.channels > 2 ||
        out.rate < 8000 || out.rate > 192000 || out.start_us < 0 || out.end_us <= out.start_us ||
        uint64_t(out.frames) * width * out.channels != out.bytes) return -2;
    const jlong fields[] = {out.format, out.rate, out.channels, out.start_us, out.end_us};
    env->SetLongArrayRegion(info, 0, 5, fields);
    if (env->ExceptionCheck()) return -2;
    env->SetByteArrayRegion(copy, 0, out.bytes, reinterpret_cast<const jbyte *>(out.data));
    return !env->ExceptionCheck() && current() ? static_cast<jint>(out.bytes) : -1;
}
