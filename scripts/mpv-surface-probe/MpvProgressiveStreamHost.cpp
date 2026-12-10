#include "MpvProgressiveStream.h"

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
    ~Host() {
        // The host owns no JVM/user secret data. Release an in-flight read before joining.
        streams.revoke();
        if (mpv) mpv_terminate_destroy(mpv);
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

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_create(JNIEnv *, jclass) {
    try {
        auto p = std::make_unique<Host>();
        p->mpv = mpv_create();
        if (!p->mpv) return 0;
        const char *settings[][2] = {
            {"terminal", "no"}, {"config", "no"}, {"load-scripts", "no"},
            {"vo", "null"}, {"ao", "null"}, {"idle", "yes"}, {"pause", "yes"},
            {"ytdl", "no"}, {"sub-auto", "no"}, {"audio-file-auto", "no"},
            {"cache", "no"}, {"demuxer-max-bytes", "131072"},
            {"demuxer-max-back-bytes", "0"}, {"demuxer-readahead-secs", "1"}
        };
        for (const auto &setting : settings)
            if (mpv_set_option_string(p->mpv, setting[0], setting[1]) < 0) return 0;
        if (mpv_initialize(p->mpv) < 0 || p->streams.bind(p->mpv) < 0) return 0;
        return static_cast<jlong>(reinterpret_cast<uintptr_t>(p.release()));
    } catch (...) {
        return 0;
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

extern "C" JNIEXPORT jdouble JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_property(JNIEnv *, jclass, jlong handle, jint choice) {
    auto p = host(handle)->mpv;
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
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_version(JNIEnv *, jclass) {
    return mpv_client_api_version();
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_destroy(JNIEnv *, jclass, jlong handle) {
    delete host(handle);
}
