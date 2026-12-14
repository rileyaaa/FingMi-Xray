// JNI surface lease for the pinned, scriptless MPV source build. No URI or external command input.
#include "MpvAudioVmRegistration.h"
#include "MpvProbeConfig.h"
#include <cstdint>
#include <cstdlib>
#include <cmath>
#include <cstring>
#include "session-filter.h"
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
    if (mpv_client_api_version() != MPV_CLIENT_API_VERSION) return JNI_ERR;
    return fingmi593::registerAudioJavaVm(vm);
}

namespace {
template<class T> jlong bits(T *p) {
    return static_cast<jlong>(reinterpret_cast<uintptr_t>(p));
}

struct Capture {
    mpv_handle *owner; // Borrowed only until the worker releases the corresponding player.
    mpv_fingmi593_pcm_tap *tap;
    uint32_t epoch = 0;
    uint32_t dropped = 0;
    mpv_fingmi593_pcm_packet packet;

    explicit Capture(mpv_handle *p): owner(p), tap(mpv_fingmi593_pcm_prepare(p)) {}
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

bool matches(mpv_handle *p, const char *option, const char *expected) {
    char *value = mpv_get_property_string(p, option);
    bool same = value && !std::strcmp(value, expected);
    mpv_free(value);
    return same;
}

bool setup(mpv_handle *p, jobject output, bool paused, int mode, bool next, bool passthrough,
           int dolby, const char *directory) {
    if (dolby < 0 || dolby > 2 || (dolby == 1 && !next)) return false;
    // vf=format can remove DV metadata before composition; gpu-next can render it.
    // Neither is a guarantee the sink will accept direct Dolby Vision output.
    const char *metadata = dolby == 2 ? "format=dolbyvision=no" : "";
    const char *spdif = passthrough ? "ac3,eac3,dts,dts-hd,truehd" : "";
    const char *cache = *directory ? "yes" : "no";
#ifdef __ANDROID__
    int64_t window = bits(output);
    // mpv/video/out/android_common.c converts WinID back to the Java Surface on its VO thread.
    if (!fingmi593::configureProbe(p, next ? "gpu-next" : "gpu", fingmi593::verifiedScriptlessProducer, "audiotrack") ||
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
    return mpv_set_option_string(p, "audio-spdif", spdif) >= 0 &&
           (!*metadata || mpv_set_option_string(p, "vf", metadata) >= 0) &&
           mpv_set_option_string(p, "gpu-shader-cache", cache) >= 0 &&
           (!*directory || mpv_set_option_string(p, "gpu-shader-cache-dir", directory) >= 0) &&
           fingmi593_decoder_setup(p, mode) &&
           mpv_set_option_string(p, "pause", paused ? "yes" : "no") >= 0 &&
           mpv_set_option_string(p, "autoload-files", "no") >= 0 &&
           mpv_set_option_string(p, "terminal", "no") >= 0 && mpv_initialize(p) >= 0 &&
           fingmi593_decoder_ready(p, mode) &&
#ifdef __ANDROID__
           matches(p, "options/vo", next ? "gpu-next" : "gpu") &&
           matches(p, "options/gpu-api", "opengl") &&
           matches(p, "options/gpu-context", "android") &&
#endif
           matches(p, "options/audio-spdif", spdif) &&
           matches(p, "options/vf", metadata) &&
           matches(p, "options/gpu-shader-cache", cache) &&
           matches(p, "options/gpu-shader-cache-dir", directory);
}
} // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativePrepare(
        JNIEnv *env, jclass, jobject surface, jlongArray lease, jboolean paused, jint mode,
        jboolean next, jboolean passthrough, jint dolby, jbyteArray shaderDirectory) {
    if (!surface || !lease || !shaderDirectory || env->GetArrayLength(lease) != 3) return JNI_FALSE;
    jsize length = env->GetArrayLength(shaderDirectory);
    char path[4096] = {};
    if (length < 0 || length >= static_cast<jsize>(sizeof(path))) return JNI_FALSE;
    if (length) {
        env->GetByteArrayRegion(shaderDirectory, 0, length, reinterpret_cast<jbyte *>(path));
        if (env->ExceptionCheck() || path[0] != '/' || length < 2 || std::memchr(path, 0, length))
            return JNI_FALSE;
    }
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
    if (reader && setup(p, ref, paused == JNI_TRUE, mode, next == JNI_TRUE,
                        passthrough == JNI_TRUE, dolby, path)) {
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

extern "C" JNIEXPORT jobjectArray JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeChapterTitles(
        JNIEnv *env, jclass, jlong lease, jlongArray starts) {
    auto *source = capture(lease);
    if (!source || !source->owner || !starts) return nullptr;
    mpv_node value{};
    if (mpv_get_property(source->owner, "chapter-list", MPV_FORMAT_NODE, &value) < 0)
        return nullptr;
    std::unique_ptr<mpv_node, decltype(&mpv_free_node_contents)> release(&value, mpv_free_node_contents);
    if (value.format != MPV_FORMAT_NODE_ARRAY || !value.u.list || value.u.list->num <= 0 ||
        value.u.list->num > env->GetArrayLength(starts) || value.u.list->num > 4096) return nullptr;
    jclass binary = env->FindClass("[B");
    if (!binary) return nullptr;
    auto rows = env->NewObjectArray(value.u.list->num, binary, nullptr);
    env->DeleteLocalRef(binary);
    if (!rows) return nullptr;
    size_t total = 0;
    for (int i = 0; i < value.u.list->num; ++i) {
        const auto &entry = value.u.list->values[i];
        if (entry.format != MPV_FORMAT_NODE_MAP || !entry.u.list) return nullptr;
        const char *title = "";
        double seconds = -1;
        const auto &map = *entry.u.list;
        for (int j = 0; j < map.num; ++j) {
            auto &field = map.values[j];
            if (std::strcmp(map.keys[j], "title") == 0 && field.format == MPV_FORMAT_STRING && field.u.string)
                title = field.u.string;
            if (std::strcmp(map.keys[j], "time") == 0 && field.format == MPV_FORMAT_DOUBLE)
                seconds = field.u.double_;
        }
        if (!std::isfinite(seconds) || seconds < 0 || seconds >= (1LL << 42) / 1000.0) return nullptr;
        auto length = std::strlen(title);
        if (length > 16384 || (total += length) > 1024 * 1024) return nullptr;
        jlong at = static_cast<jlong>(std::llround(seconds * 1000000.0));
        env->SetLongArrayRegion(starts, i, 1, &at);
        if (env->ExceptionCheck()) return nullptr;
        auto bytes = env->NewByteArray(static_cast<jsize>(length));
        if (!bytes) return nullptr;
        if (length != 0) {
            env->SetByteArrayRegion(bytes, 0, static_cast<jsize>(length), reinterpret_cast<const jbyte *>(title));
            if (env->ExceptionCheck()) return nullptr;
        }
        env->SetObjectArrayElement(rows, i, bytes);
        env->DeleteLocalRef(bytes);
        if (env->ExceptionCheck()) return nullptr;
    }
    return rows;
}

// Matroska TrackNumber is a demuxer id. A player's one-based sid/aid is
// not a Matroska TrackNumber. Attach a source map only to the current file.
extern "C" JNIEXPORT jintArray JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeTrackOrigins(
        JNIEnv *env, jclass, jlong value) {
    auto *reader = capture(value);
    if (!reader || !reader->owner) return nullptr;
    auto *p = reader->owner;
    bool mkv = matches(p, "current-demuxer", "mkv");
    mpv_node list{};
    if (mpv_get_property(p, "track-list", MPV_FORMAT_NODE, &list) < 0) return nullptr;
    std::unique_ptr<mpv_node, decltype(&mpv_free_node_contents)> lease(&list, mpv_free_node_contents);
    if (list.format != MPV_FORMAT_NODE_ARRAY || !list.u.list ||
            list.u.list->num > 48 || list.u.list->num < 1) return nullptr;
    jint entries[48 * 2]{};
    int size = 0;
    for (int n = 0; n < list.u.list->num; n++) {
        const auto &row = list.u.list->values[n];
        if (row.format != MPV_FORMAT_NODE_MAP || !row.u.list) return nullptr;
        const char *type = nullptr;
        int64_t id = 0, source = 0;
        bool external = false;
        for (int k = 0; k < row.u.list->num; k++) {
            const char *key = row.u.list->keys[k];
            auto &v = row.u.list->values[k];
            if (!strcmp(key, "type") && v.format == MPV_FORMAT_STRING) type = v.u.string;
            if (!strcmp(key, "id") && v.format == MPV_FORMAT_INT64) id = v.u.int64;
            if (!strcmp(key, "src-id") && v.format == MPV_FORMAT_INT64) source = v.u.int64;
            if (!strcmp(key, "external") && v.format == MPV_FORMAT_FLAG) external = v.u.flag != 0;
        }
        if (!type || id <= 0 || id > INT32_MAX) continue;
        if (mkv && !external && !strcmp(type, "sub") && source > 0 && source <= INT32_MAX) {
            entries[size++] = static_cast<jint>(id);
            entries[size++] = static_cast<jint>(source);
        } else if (external && !strcmp(type, "audio")) {
            entries[size++] = static_cast<jint>(-id);
            entries[size++] = 1;
        }
    }
    auto result = env->NewIntArray(size);
    if (result && size) env->SetIntArrayRegion(result, 0, size, entries);
    return result;
}

// No user-provided filename or command. The App normalizes decoded text first and
// the only native input is an in-memory WebVTT document. The caller verifies the
// tag reappears in the owned track snapshot before offering a selection.
extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeSidecar(
        JNIEnv *env, jclass, jlong value, jint token, jbyteArray payload) {
    auto *reader = capture(value);
    if (!reader || !reader->owner || token <= 0 || !payload) return JNI_FALSE;
    auto size = env->GetArrayLength(payload);
    if (size < 9 || size > 2 * 1024 * 1024) return JNI_FALSE;
    try {
        std::string content("memory://");
        auto prefix = content.size();
        content.resize(prefix + size);
        env->GetByteArrayRegion(payload, 0, size, reinterpret_cast<jbyte *>(content.data() + prefix));
        if (env->ExceptionCheck() || content.find('\0') != std::string::npos ||
                content.compare(prefix, 8, "WEBVTT\n\n")) return JNI_FALSE;
        auto title = "fm593-vtt:" + std::to_string(token);
        const char *args[] = {"sub-add", content.c_str(), "auto", title.c_str(), nullptr};
        return mpv_command(reader->owner, args) >= 0 ? JNI_TRUE : JNI_FALSE;
    } catch (...) {
        return JNI_FALSE;
    }
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeSubtitleLine(
        JNIEnv *env, jclass, jlong value, jboolean second, jint track, jlongArray bounds) {
    auto *reader = capture(value);
    if (!reader || !reader->owner || track <= 0 || !bounds || env->GetArrayLength(bounds) != 2)
        return nullptr;
    auto *p = reader->owner;
    const char *key = second ? "secondary-sid" : "sid";
    int64_t current = 0;
    auto active = [&] {
        return mpv_get_property(p, key, MPV_FORMAT_INT64, &current) >= 0 && current == track;
    };
    double start, end, again;
    const char *first = second ? "secondary-sub-start" : "sub-start";
    if (!active() || mpv_get_property(p, first, MPV_FORMAT_DOUBLE, &start) < 0) return nullptr;
    std::unique_ptr<char, decltype(&mpv_free)> text(
        mpv_get_property_string(p, second ? "secondary-sub-text" : "sub-text"), mpv_free);
    if (!text || !*text ||
        mpv_get_property(p, second ? "secondary-sub-end" : "sub-end", MPV_FORMAT_DOUBLE, &end) < 0 ||
        mpv_get_property(p, first, MPV_FORMAT_DOUBLE, &again) < 0 || again != start ||
        !(start >= 0 && end > start && end < (1LL << 42) / 1000.0) || !active()) return nullptr;
    size_t size = strnlen(text.get(), 65537);
    if (size > 65536) return nullptr;
    const jlong fields[] = {std::llround(start * 1e6), std::llround(end * 1e6)};
    env->SetLongArrayRegion(bounds, 0, 2, fields);
    if (env->ExceptionCheck()) return nullptr;
    auto data = env->NewByteArray(static_cast<jsize>(size));
    if (data) env->SetByteArrayRegion(data, 0, static_cast<jsize>(size), reinterpret_cast<const jbyte *>(text.get()));
    return data;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativePlaybackFilter(
        JNIEnv *env, jclass, jlong value, jboolean video, jint dolby, jintArray controls) {
    auto *reader = capture(value);
    if (!reader || !reader->owner || !controls) return JNI_FALSE;
    int n = env->GetArrayLength(controls);
    if (n < 1 || n > 72) return JNI_FALSE;
    jint values[72]{};
    env->GetIntArrayRegion(controls, 0, n, values);
    if (env->ExceptionCheck()) return JNI_FALSE;
    std::string option, expected;
    if (!fingmi593::tvGraph(values, n, video == JNI_TRUE, dolby, option, expected)) return JNI_FALSE;
    auto *owner = reader->owner;
    const char *property = video == JNI_TRUE ? "vf" : "af";
    char *before = mpv_get_property_string(owner, property);
    if (!before) return JNI_FALSE;
    if (!std::strcmp(before, expected.c_str())) { mpv_free(before); return JNI_TRUE; }
    int result = mpv_set_property_string(owner, property, option.c_str());
    char *after = mpv_get_property_string(owner, property);
    bool verified = result >= 0 && after && !std::strcmp(after, expected.c_str());
    mpv_free(after);
    if (!verified) (void)mpv_set_property_string(owner, property, before);
    mpv_free(before);
    return verified ? JNI_TRUE : JNI_FALSE;
}

// A one-item player may repeat its current file only. No playlist or URI operation.
extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeLoop(
        JNIEnv *, jclass, jlong value, jboolean enable) {
    auto *reader = capture(value);
    if (!reader || !reader->owner) return JNI_FALSE;
    const char *mode = enable == JNI_TRUE ? "inf" : "no";
    return mpv_set_property_string(reader->owner, "loop-file", mode) >= 0 &&
            matches(reader->owner, "loop-file", mode) ? JNI_TRUE : JNI_FALSE;
}

// Media3's gain is [0,1]; MPV's software gain is a percentage. Never change the
// Android stream or system mixer. Do not resume from a handoff with unknown gain.
extern "C" JNIEXPORT jfloat JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeGain(
        JNIEnv *, jclass, jlong value, jfloat gain, jboolean write) {
    auto *reader = capture(value);
    if (!reader || !reader->owner || !(gain >= 0 && gain <= 1)) return -1;
    auto *handle = reader->owner;
    if (write == JNI_TRUE) {
        double percent = static_cast<double>(gain) * 100.0;
        if (mpv_set_property(handle, "volume", MPV_FORMAT_DOUBLE, &percent) < 0) return -1;
    }
    double actual;
    if (mpv_get_property(handle, "volume", MPV_FORMAT_DOUBLE, &actual) < 0 ||
        !(actual >= 0 && actual <= 100)) return -1;
    return static_cast<jfloat>(actual / 100.0);
}

// Only the owning worker can touch this handle. One open session has exactly one input.
// Read back the actual MPV clock adjustment before acknowledging a slider change.
extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeAudioDelay(
        JNIEnv *, jclass, jlong value, jlong ms, jboolean write) {
    auto *reader = capture(value);
    if (!reader || !reader->owner || ms < -10000 || ms > 10000) return INT64_MIN;
    auto *handle = reader->owner;
    auto read = [handle](double &seconds) {
        return mpv_get_property(handle, "audio-delay", MPV_FORMAT_DOUBLE, &seconds) >= 0 &&
            std::isfinite(seconds) && std::abs(seconds) <= 10.0;
    };
    double previous;
    if (!read(previous)) return INT64_MIN;
    if (write != JNI_TRUE) return std::llround(previous * 1000.0);
    double seconds = static_cast<double>(ms) / 1000.0;
    if (mpv_set_property(handle, "audio-delay", MPV_FORMAT_DOUBLE, &seconds) < 0) return INT64_MIN;
    double actual;
    if (read(actual) && std::llround(actual * 1000.0) == ms) return ms;
    (void)mpv_set_property(handle, "audio-delay", MPV_FORMAT_DOUBLE, &previous);
    return INT64_MIN;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeVideoEqualizer(
        JNIEnv *env, jclass, jlong value, jdoubleArray options, jboolean write) {
    auto *reader = capture(value);
    if (!reader || !reader->owner || !options || env->GetArrayLength(options) != 6) return JNI_FALSE;
    static constexpr const char *names[] = {"options/brightness", "options/contrast", "options/saturation",
                                           "options/gamma", "options/hue", "options/sharpen"};
    auto *handle = reader->owner;
    double previous[6]{};
    for (int i = 0; i < 6; ++i) {
        if (mpv_get_property(handle, names[i], MPV_FORMAT_DOUBLE, previous + i) < 0 ||
                !std::isfinite(previous[i])) return JNI_FALSE;
    }
    if (write != JNI_TRUE) {
        env->SetDoubleArrayRegion(options, 0, 6, previous);
        return env->ExceptionCheck() ? JNI_FALSE : JNI_TRUE;
    }
    double next[6]{};
    env->GetDoubleArrayRegion(options, 0, 6, next);
    if (env->ExceptionCheck()) return JNI_FALSE;
    for (int i = 0; i < 6; ++i)
        if (!std::isfinite(next[i]) || (i == 5 ? (next[i] < 0 || next[i] > 1) : std::abs(next[i]) > 100))
            return JNI_FALSE;
    // A failed adjustment must not leave half an image preset installed.
    for (int i = 0; i < 6; ++i) {
        double received = 0;
        if (mpv_set_property(handle, names[i], MPV_FORMAT_DOUBLE, next + i) < 0 ||
                mpv_get_property(handle, names[i], MPV_FORMAT_DOUBLE, &received) < 0 ||
                !std::isfinite(received) || std::abs(received - next[i]) > 0.00001) {
            for (int restore = i; restore >= 0; --restore)
                (void)mpv_set_property(handle, names[restore], MPV_FORMAT_DOUBLE, previous + restore);
            return JNI_FALSE;
        }
    }
    return JNI_TRUE;
}

namespace {
struct OwnedOption {
    char *value = nullptr;
    ~OwnedOption() { if (value) mpv_free(value); }
};

bool same_caption_field(int index, const char *expected, const char *actual) {
    if (!actual || !expected) return false;
    if (index > 3 && index != 9 && index != 10 && index != 14 && index != 15)
        return std::strcmp(expected, actual) == 0;
    char *end1 = nullptr, *end2 = nullptr;
    double a = std::strtod(expected, &end1), b = std::strtod(actual, &end2);
    return end1 != expected && end2 != actual && !*end1 && !*end2 &&
        std::isfinite(a) && std::isfinite(b) && std::abs(a - b) < 0.001;
}
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOpenSession_nativeCaptionStyle(
        JNIEnv *env, jclass, jlong value, jobjectArray options, jboolean write) {
    static constexpr const char *names[] = {
        "options/sub-pos", "options/secondary-sub-pos", "options/sub-scale",
        "options/sub-bitmap-brightness", "options/sub-ass-override", "options/secondary-sub-ass-override",
        "options/sub-color", "options/sub-back-color", "options/sub-outline-color",
        "options/sub-outline-size", "options/sub-shadow-offset", "options/sub-border-style",
        "options/sub-font", "options/sub-fonts-dir", "options/sub-font-size", "options/sub-margin-y"
    };
    constexpr int count = sizeof(names) / sizeof(names[0]);
    auto *reader = capture(value);
    if (!reader || !reader->owner || !options || env->GetArrayLength(options) != count) return JNI_FALSE;
    auto *handle = reader->owner;
    OwnedOption previous[count];
    std::unique_ptr<char[]> next[count];
    for (int i = 0; i < count; ++i) {
        previous[i].value = mpv_get_property_string(handle, names[i]);
        if (!previous[i].value) return JNI_FALSE;
        if (write == JNI_TRUE) {
            auto bytes = static_cast<jbyteArray>(env->GetObjectArrayElement(options, i));
            if (env->ExceptionCheck() || !bytes) return JNI_FALSE;
            jsize size = env->GetArrayLength(bytes);
            if (size > 4096) return JNI_FALSE;
            next[i].reset(new (std::nothrow) char[size + 1]);
            if (!next[i]) return JNI_FALSE;
            env->GetByteArrayRegion(bytes, 0, size, reinterpret_cast<jbyte *>(next[i].get()));
            env->DeleteLocalRef(bytes);
            if (env->ExceptionCheck() || std::memchr(next[i].get(), 0, size)) return JNI_FALSE;
            next[i][size] = 0;
        } else {
            auto length = std::strlen(previous[i].value);
            if (length > 4096) return JNI_FALSE;
            auto bytes = env->NewByteArray(static_cast<jsize>(length));
            if (!bytes) return JNI_FALSE;
            env->SetByteArrayRegion(bytes, 0, static_cast<jsize>(length),
                                    reinterpret_cast<const jbyte *>(previous[i].value));
            if (env->ExceptionCheck()) return JNI_FALSE;
            env->SetObjectArrayElement(options, i, bytes);
            env->DeleteLocalRef(bytes);
            if (env->ExceptionCheck()) return JNI_FALSE;
        }
    }
    if (write != JNI_TRUE) return JNI_TRUE;
    for (int i = 0; i < count; ++i) {
        if (same_caption_field(i, next[i].get(), previous[i].value)) continue;
        OwnedOption active;
        if (mpv_set_property_string(handle, names[i], next[i].get()) >= 0)
            active.value = mpv_get_property_string(handle, names[i]);
        if (!same_caption_field(i, next[i].get(), active.value)) {
            for (int j = i; j >= 0; --j)
                (void)mpv_set_property_string(handle, names[j], previous[j].value);
            return JNI_FALSE;
        }
    }
    return JNI_TRUE;
}
