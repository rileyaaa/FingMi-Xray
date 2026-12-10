// Linux-only JNI support for the owned replacement witness, not an Android runtime library.
#include "MpvProbeConfig.h"
#include <jni.h>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <string_view>

namespace {
auto handle(jlong raw) { return reinterpret_cast<mpv_handle *>(static_cast<std::uintptr_t>(raw)); }
bool currentEntry(mpv_handle *p, jlong expected) {
    int64_t pos = -1, id = 0;
    if (!p || expected <= 0 || mpv_get_property(p, "playlist-playing-pos", MPV_FORMAT_INT64, &pos) < 0 || pos < 0)
        return false;
    char key[64]{};
    const int n = std::snprintf(key, sizeof key, "playlist/%lld/id", static_cast<long long>(pos));
    return n > 0 && n < static_cast<int>(sizeof key) &&
        mpv_get_property(p, key, MPV_FORMAT_INT64, &id) >= 0 && id == expected;
}
}

extern "C" JNIEXPORT jlong JNICALL Java_com_fingmi593_tv_ReplacePlayer_create(JNIEnv *, jclass) {
    auto *p = mpv_create();
    if (!p) return 0;
    const char *opts[][2] = {{"terminal","no"}, {"pause","yes"}, {"idle","yes"},
        {"ytdl","no"}, {"audio-file-auto","no"}, {"sub-auto","no"}, {"hr-seek","yes"}};
    bool sane = fingmi593::configureProbe(p,"libmpv",fingmi593::verifiedScriptlessProducer);
    for (auto &kv : opts) {
        const int r = mpv_set_option_string(p, kv[0], kv[1]);
        sane &= r >= 0 || (r == MPV_ERROR_OPTION_NOT_FOUND && std::string_view(kv[0]) == "ytdl" &&
                            fingmi593::verifiedScriptlessProducer);
    }
    if (sane && mpv_initialize(p) >= 0)
        return static_cast<jlong>(reinterpret_cast<std::uintptr_t>(p));
    mpv_terminate_destroy(p);
    return 0;
}

extern "C" JNIEXPORT void JNICALL Java_com_fingmi593_tv_ReplacePlayer_destroy(JNIEnv *, jclass, jlong raw) {
    if (auto *p = handle(raw)) mpv_terminate_destroy(p);
}

extern "C" JNIEXPORT jboolean JNICALL Java_com_fingmi593_tv_ReplacePlayer_holdPaused(JNIEnv *, jclass, jlong raw) {
    int yes = 1;
    return handle(raw) && mpv_set_property(handle(raw), "pause", MPV_FORMAT_FLAG, &yes) >= 0 ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jboolean JNICALL Java_com_fingmi593_tv_ReplacePlayer_setPause(
        JNIEnv *, jclass, jlong raw, jlong entry, jboolean paused) {
    auto *p = handle(raw);
    int value = paused == JNI_TRUE ? 1 : 0;
    return currentEntry(p,entry) && mpv_set_property(p,"pause",MPV_FORMAT_FLAG,&value) >= 0 &&
        currentEntry(p,entry) ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jlongArray JNICALL Java_com_fingmi593_tv_ReplacePlayer_readClock(
        JNIEnv *env, jclass, jlong raw, jlong entry, jboolean expectedPaused) {
    auto *p = handle(raw);
    int seek = 1, paused = 0;
    int64_t rate = 0;
    double sec = -1;
    if (!currentEntry(p,entry) ||
        mpv_get_property(p,"pause",MPV_FORMAT_FLAG,&paused) < 0 || (paused != 0) != (expectedPaused == JNI_TRUE) ||
        mpv_get_property(p,"seeking",MPV_FORMAT_FLAG,&seek) < 0 || seek ||
        mpv_get_property(p,"audio-params/samplerate",MPV_FORMAT_INT64,&rate) < 0 || rate <= 0 ||
        mpv_get_property(p,"time-pos",MPV_FORMAT_DOUBLE,&sec) < 0 || !std::isfinite(sec) || sec < 0 ||
        !currentEntry(p,entry)) return nullptr;
    const jlong out[] = {static_cast<jlong>(rate), static_cast<jlong>(std::llround(sec * 1000000.0))};
    auto result = env->NewLongArray(2);
    if (result) env->SetLongArrayRegion(result,0,2,out);
    return result;
}

// Android SparseBooleanArray in android-all needs VMRuntime; actual JVM array allocation, not a Media3 stub.
extern "C" JNIEXPORT jobject JNICALL Java_dalvik_system_VMRuntime_newUnpaddedArray(
        JNIEnv *env, jobject, jclass component, jint size) {
    const auto array = env->FindClass("java/lang/reflect/Array");
    if (!array) return nullptr;
    const auto allocate = env->GetStaticMethodID(array,"newInstance","(Ljava/lang/Class;I)Ljava/lang/Object;");
    return allocate ? env->CallStaticObjectMethod(array,allocate,component,size) : nullptr;
}
