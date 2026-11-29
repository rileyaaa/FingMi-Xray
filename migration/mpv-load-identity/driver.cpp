// SPDX-License-Identifier: GPL-3.0-only
// Test-only JNI driver. It does not link or emulate libmpv or Android.
#include "mpv_file_event.h"

static MpvFileEntryIdentity identity;

extern "C" JNIEXPORT void JNICALL Java_IdentityContract_emit(
    JNIEnv *env, jclass, jint kind, jlong entry, jint reason, jint error, jstring detail) {
    jclass bridge = env->FindClass("is/xyz/mpv/MPVLib");
    if (!bridge) return;
    if (kind == 24 || kind == 1) {
        identity.clear();
        jmethodID generic = env->GetStaticMethodID(bridge, "event", "(I)V");
        if (generic) env->CallStaticVoidMethod(bridge, generic, kind);
    } else {
        int64_t captured = 0;
        if (kind == 6) captured = identity.start(entry);
        if (kind == 8) captured = identity.loaded();
        if (kind == 7) captured = identity.end(entry);
        jmethodID callback = env->GetStaticMethodID(bridge, "eventFileLifecycle",
                                                   MPV_FILE_EVENT_SIGNATURE);
        if (callback) dispatch_mpv_file_event(env, bridge, callback, kind, captured,
                                              reason, error, detail);
    }
    env->DeleteLocalRef(bridge);
}
