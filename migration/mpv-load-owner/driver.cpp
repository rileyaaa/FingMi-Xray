// SPDX-License-Identifier: GPL-3.0-only
// Synthetic JDK JNI driver: not a libmpv event producer or Android runtime.
#include "mpv_file_event.h"
static MpvFileEntryIdentity identity;
extern "C" JNIEXPORT void JNICALL
Java_androidx_media3_mpvplayer_nativebridge_OwnerContract_emit(
    JNIEnv *env, jclass, jint kind, jlong entry, jint reason, jint error,
    jstring detail, jlong insert_id, jint insert_count) {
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
        jmethodID callback = env->GetStaticMethodID(bridge,
            "eventFileLifecycleWithRedirect", MPV_FILE_REDIRECT_SIGNATURE);
        if (callback) dispatch_mpv_file_event_with_redirect(env, bridge, callback,
            kind, captured, reason, error, detail, insert_id, insert_count);
    }
    env->DeleteLocalRef(bridge);
}
