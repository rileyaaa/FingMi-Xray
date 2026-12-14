// SPDX-License-Identifier: GPL-3.0-only
// Reuse the bounded UDF reader and its original worker-only byte callback.
// This target owns its JNI names; there is no filesystem or network opener.
#define Java_com_fingmi593_tv_TvUdfImage_nativeContract Java_androidx_media3_datasource_DiscVolume_nativeContract
#define Java_com_fingmi593_tv_TvUdfImage_nativeOpen Java_androidx_media3_datasource_DiscVolume_nativeOpen
#define Java_com_fingmi593_tv_TvUdfImage_nativeReadFile Java_androidx_media3_datasource_DiscVolume_nativeReadFile
#define Java_com_fingmi593_tv_TvUdfImage_nativeFileSize Java_androidx_media3_datasource_DiscVolume_nativeFileSize
#define Java_com_fingmi593_tv_TvUdfImage_nativeClose Java_androidx_media3_datasource_DiscVolume_nativeClose
#include "../udf-optical-check/TvUdfImageJni.cpp"
#include <cstring>
#include <strings.h>

extern "C" JNIEXPORT jobjectArray JNICALL Java_androidx_media3_datasource_DiscVolume_nativeEntries(
        JNIEnv *env, jclass, jlong raw, jint format) {
    Context *c = decode(raw);
    if (!c || format < 0 || format > 1) return nullptr;
    CurrentCall in(*c, env);
    using Dir = std::unique_ptr<UDFDIR, decltype(&udfread_closedir)>;
    Dir root(udfread_opendir(c->volume, "/"), udfread_closedir);
    if (!root || c->failed) return nullptr;
    struct udfread_dirent entry{};
    int left = 4096;
    while (udfread_readdir(root.get(), &entry)) {
        if (--left < 0 || !entry.d_name || !strcasecmp(entry.d_name, "AACS") ||
            !strcasecmp(entry.d_name, "AACS2") || !strcasecmp(entry.d_name, "BDSVM")) return nullptr;
    }
    if (c->failed) return nullptr;
    Dir dir(udfread_opendir(c->volume, format == 0 ? "/BDMV/STREAM" : "/VIDEO_TS"), udfread_closedir);
    if (c->failed) return nullptr;
    auto type = env->FindClass("java/lang/String");
    if (!type) return nullptr;
    auto result = env->NewObjectArray(dir ? 4096 : 0, type, nullptr);
    if (!result || !dir) return result;
    int index = 0;
    left = 8192;
    while (udfread_readdir(dir.get(), &entry)) {
        if (--left < 0 || !entry.d_name) return nullptr;
        if (entry.d_type != UDF_DT_REG) continue;
        const char *name = entry.d_name;
        if (format == 0 ? (std::strlen(name) != 10 || strcasecmp(name+5, ".m2ts")) :
                          (std::strlen(name) != 12 || strcasecmp(name+8, ".vob"))) continue;
        if (index >= 4096) return nullptr;
        // Only pass candidate plain leaf names to Java. Reject delimiters in Java too.
        if (std::strspn(name, "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ._") != std::strlen(name))
            continue;
        auto value = env->NewStringUTF(name);
        if (!value) return nullptr;
        env->SetObjectArrayElement(result, index++, value);
        env->DeleteLocalRef(value);
        if (env->ExceptionCheck()) return nullptr;
    }
    return c->failed ? nullptr : result;
}
