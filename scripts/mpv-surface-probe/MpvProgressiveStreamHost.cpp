#include "MpvProgressiveStream.h"
#include "MpvAndroidOwnedBinding.h"

#include <algorithm>
#include <cstdint>
#include <limits>
#include <string>

using fm593_stream::Registration;
using fm593_stream::Source;
using fm593_stream::clear_failure;

struct Host {
    Registration streams;
    mpv_handle *mpv = nullptr;
    fm593_mpv_owned *owned = nullptr;
    ~Host() {
        // The host owns no JVM/user secret data. Release an in-flight read before joining.
        if (owned) {
            fm593_mpv_terminate_owned(owned);
        } else {
            streams.revoke();
            if (mpv) mpv_terminate_destroy(mpv);
        }
    }
};

static Host *host(jlong raw) noexcept {
    return reinterpret_cast<Host *>(static_cast<uintptr_t>(raw));
}

static bool read_token(JNIEnv *env, jstring value, std::string &target) {
    if (!value || env->GetStringLength(value) != 32) return false;
    const char *raw = env->GetStringUTFChars(value, nullptr);
    if (clear_failure(env) || !raw) return false;
    try {
        target.assign(raw);
    } catch (...) {
        env->ReleaseStringUTFChars(value, raw);
        return false;
    }
    env->ReleaseStringUTFChars(value, raw);
    return fm593_stream::valid_token(target);
}

static mpv_handle *initialize_fixture(const char *pcm = nullptr) {
    std::unique_ptr<mpv_handle, decltype(&mpv_terminate_destroy)> player(mpv_create(), mpv_terminate_destroy);
    if (!player) return nullptr;
    const char *settings[][2] = {
        {"terminal", "no"}, {"config", "no"}, {"load-scripts", "no"},
        {"vo", "null"}, {"ao", "null"}, {"idle", "yes"}, {"pause", "yes"},
        {"ytdl", "no"}, {"sub-auto", "no"}, {"audio-file-auto", "no"},
        {"cache", "no"}, {"demuxer-max-bytes", "131072"},
        {"demuxer-max-back-bytes", "0"}, {"demuxer-readahead-secs", "1"}
    };
    for (const auto &setting : settings) {
        const int result = mpv_set_option_string(player.get(), setting[0], setting[1]);
        // An equivalent host built without script features does not register these two options.
        // Accept absence only for controls we explicitly requested disabled.
        const auto key = std::string_view(setting[0]);
        if (result == MPV_ERROR_OPTION_NOT_FOUND && (key == "load-scripts" || key == "ytdl")) continue;
        if (result < 0) return nullptr;
    }
    if (pcm) {
        const char *audio[][2] = {{"ao", "pcm"}, {"ao-pcm-file", pcm}, {"ao-pcm-waveheader", "yes"},
                {"audio-channels", "mono"}, {"audio-samplerate", "8000"}, {"audio-format", "s16"}};
        for (auto &setting : audio)
            if (mpv_set_option_string(player.get(), setting[0], setting[1]) < 0) return nullptr;
    }
    if (mpv_initialize(player.get()) < 0) return nullptr;
    return player.release();
}

static jlong create_host(bool adopt) {
    try {
        auto p = std::make_unique<Host>();
        p->mpv = initialize_fixture();
        if (!p->mpv) return 0;
        if (adopt) {
            p->owned = fm593_mpv_adopt_owned(p->mpv);
            if (!p->owned) return 0;
        } else if (p->streams.bind(p->mpv) < 0) {
            return 0;
        }
        return static_cast<jlong>(reinterpret_cast<uintptr_t>(p.release()));
    } catch (...) {
        return 0;
    }
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_initializedPlayer(JNIEnv *, jclass) {
    return static_cast<jlong>(reinterpret_cast<uintptr_t>(initialize_fixture()));
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_destroyUnadopted(JNIEnv *, jclass, jlong handle) {
    if (handle) mpv_terminate_destroy(reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(handle)));
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_awaitReceipt(JNIEnv *, jclass, jlong handle, jlong request) {
    // Read on the same fixture worker; the observer drops this borrowed pointer before close.
    auto *p = reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(handle));
    for (int i = 0; i < 40; ++i) {
        const mpv_event *e = mpv_wait_event(p, 0.05);
        if (e->event_id == MPV_EVENT_COMMAND_REPLY && e->reply_userdata == static_cast<uint64_t>(request))
            return e->error;
    }
    return 1; // no matching native reply, not an MPV status or a synthetic success
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_create(JNIEnv *, jclass) {
    return create_host(false);
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_createOwned(JNIEnv *, jclass) {
    return create_host(true);
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_loadOwned(
        JNIEnv *env, jclass, jlong handle, jstring token, jobject object, jlong request_id) {
    if (request_id <= 0) return JNI_FALSE;
    try {
        std::string value;
        if (!read_token(env, token, value)) return JNI_FALSE;
        return fm593_mpv_load_owned(host(handle)->owned, env, object, value.data(), value.size(),
                                   static_cast<uint64_t>(request_id)) >= 0;
    } catch (...) {
        return JNI_FALSE;
    }
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_stage(JNIEnv *env, jclass, jlong handle, jstring token, jobject input) {
    try {
        std::string value;
        if (!read_token(env, token, value)) return JNI_FALSE;
        return host(handle)->streams.stage(std::move(value), Source::create(env, input));
    } catch (...) {
        return JNI_FALSE;
    }
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_load(JNIEnv *env, jclass, jlong handle, jstring token) {
    try {
        std::string value;
        if (!read_token(env, token, value)) return JNI_FALSE;
        std::string uri = std::string(fm593_stream::prefix) + value;
        const char *cmd[] = {"loadfile", uri.c_str(), "replace", nullptr};
        return mpv_command_async(host(handle)->mpv, 1, cmd) >= 0;
    } catch (...) {
        return JNI_FALSE;
    }
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_seek(JNIEnv *, jclass, jlong handle, jint seconds) {
    try {
        if (seconds < 0 || seconds > 600) return JNI_FALSE;
        auto value = std::to_string(seconds);
        const char *cmd[] = {"seek", value.c_str(), "absolute+exact", nullptr};
        return mpv_command_async(host(handle)->mpv, 2, cmd) >= 0;
    } catch (...) {
        return JNI_FALSE;
    }
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_stop(JNIEnv *, jclass, jlong handle) {
    if (host(handle)->owned) return fm593_mpv_stop_owned(host(handle)->owned, 3) >= 0;
    const char *cmd[] = {"stop", nullptr};
    return mpv_command_async(host(handle)->mpv, 3, cmd) >= 0;
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_next(JNIEnv *, jclass, jlong handle, jint waitMs) {
    const mpv_event *event = mpv_wait_event(host(handle)->mpv, std::clamp(waitMs, 1, 300) / 1000.0);
    if (!event) return 0;
    if (event->event_id == MPV_EVENT_END_FILE && event->data)
        return -100 - static_cast<const mpv_event_end_file *>(event->data)->reason;
    return event->event_id;
}

static jdouble read_player_property(mpv_handle *p, jint choice) {
    if (choice == 1) {
        int64_t number;
        if (mpv_get_property(p, "file-size", MPV_FORMAT_INT64, &number) >= 0)
            return static_cast<double>(number);
    } else if (choice == 2) {
        int flag;
        if (mpv_get_property(p, "seekable", MPV_FORMAT_FLAG, &flag) >= 0) return flag;
    } else if (choice == 3 || choice == 4) {
        double number;
        if (mpv_get_property(p, choice == 3 ? "duration" : "time-pos", MPV_FORMAT_DOUBLE, &number) >= 0)
            return number;
    }
    return std::numeric_limits<double>::quiet_NaN();
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOwnerHttpInputTest_initializedEdl(JNIEnv *env, jclass, jstring absolute_fixture) {
    if (!absolute_fixture) return 0;
    const char *path = env->GetStringUTFChars(absolute_fixture, nullptr);
    if (!path) return 0;
    auto *player = initialize_fixture(*path ? path : nullptr);
    env->ReleaseStringUTFChars(absolute_fixture, path);
    return static_cast<jlong>(reinterpret_cast<uintptr_t>(player));
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnerHttpInputTest_edlSeek(JNIEnv *, jclass, jlong raw, jlong request, jint millis) {
    auto *p = reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(raw));
    if (!p || request <= 0 || millis < 0 || millis > 120000) return JNI_FALSE;
    const auto target = std::to_string(millis / 1000) + "." + std::to_string(1000 + millis % 1000).substr(1);
    const char *command[] = {"seek", target.c_str(), "absolute+exact", nullptr};
    return mpv_command_async(p, request, command) >= 0;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnerHttpInputTest_edlResume(JNIEnv *, jclass, jlong raw) {
    auto *p = reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(raw));
    int pause = 0;
    return p && mpv_set_property(p, "pause", MPV_FORMAT_FLAG, &pause) >= 0;
}

extern "C" JNIEXPORT jdouble JNICALL
Java_com_fingmi593_tv_MpvOwnerHttpInputTest_edlProperty(JNIEnv *, jclass, jlong raw, jint choice) {
    return read_player_property(reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(raw)), choice);
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvOwnerHttpInputTest_discardEdl(JNIEnv *, jclass, jlong raw) {
    if (raw) mpv_terminate_destroy(reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(raw)));
}

extern "C" JNIEXPORT jdouble JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_property(JNIEnv *, jclass, jlong handle, jint choice) {
    return read_player_property(host(handle)->mpv, choice);
}

extern "C" JNIEXPORT jdouble JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_boundProperty(JNIEnv *, jclass, jlong handle, jint choice) {
    return read_player_property(reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(handle)), choice);
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_boundSeek(JNIEnv *, jclass, jlong handle, jlong request) {
    const char *command[] = {"seek", "44", "absolute+exact", nullptr};
    return mpv_command_async(reinterpret_cast<mpv_handle *>(static_cast<uintptr_t>(handle)), request, command) >= 0;
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_version(JNIEnv *, jclass) {
    return mpv_client_api_version();
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_destroy(JNIEnv *, jclass, jlong handle) {
    delete host(handle);
}
