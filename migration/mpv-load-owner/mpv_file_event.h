// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <stdint.h>
#include <jni.h>

// One instance per native event thread/handle, never per URI or command.
class MpvFileEntryIdentity {
    int64_t active_ = 0;
    bool loaded_ = false;

public:
    int64_t start(int64_t entry) {
        active_ = entry > 0 ? entry : 0;
        loaded_ = false;
        return active_;
    }

    int64_t loaded() {
        if (loaded_)
            return 0;
        loaded_ = true;
        return active_;
    }

    int64_t end(int64_t entry) {
        clear();
        // END carries its own ID; never substitute active_ for absent data.
        return entry > 0 ? entry : 0;
    }

    void clear() {
        active_ = 0;
        loaded_ = false;
    }
};

static constexpr char MPV_FILE_EVENT_SIGNATURE[] = "(IJIILjava/lang/String;)V";

inline void dispatch_mpv_file_event(JNIEnv *env, jclass bridge, jmethodID callback,
                                    jint event_id, int64_t entry, jint reason,
                                    jint error, jstring error_string) {
    env->CallStaticVoidMethod(bridge, callback, event_id,
                             static_cast<jlong>(entry), reason, error, error_string);
}

static constexpr char MPV_FILE_REDIRECT_SIGNATURE[] = "(IJIILjava/lang/String;JI)V";

inline void dispatch_mpv_file_event_with_redirect(JNIEnv *env, jclass bridge,
        jmethodID callback, jint event_id, int64_t entry, jint reason, jint error,
        jstring error_string, int64_t insert_id, jint insert_count) {
    env->CallStaticVoidMethod(bridge, callback, event_id, static_cast<jlong>(entry),
        reason, error, error_string, static_cast<jlong>(insert_id), insert_count);
}
