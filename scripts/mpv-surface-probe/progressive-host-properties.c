/* Test-only host initialization for authentic Android framework classes; no Media3 emulation. */
#include <jni.h>
#include <string.h>

static jstring property_string(JNIEnv *env, jclass type, jstring name, jstring fallback) {
    (void)type;
    if (name == NULL) return fallback;
    const char *key = (*env)->GetStringUTFChars(env, name, NULL);
    if (key == NULL) return fallback;
    const char *result = NULL;
    if (strcmp(key, "ro.product.cpu.abilist") == 0) result = "x86_64,x86";
    if (strcmp(key, "ro.product.cpu.abilist64") == 0) result = "x86_64";
    if (strcmp(key, "ro.product.cpu.abilist32") == 0) result = "x86";
    if (strcmp(key, "ro.build.version.all_codenames") == 0) result = "REL";
    if (strcmp(key, "ro.build.version.codename") == 0) result = "REL";
    (*env)->ReleaseStringUTFChars(env, name, key);
    if (result != NULL) return (*env)->NewStringUTF(env, result);
    return fallback == NULL ? (*env)->NewStringUTF(env, "") : fallback;
}

static jint property_int(JNIEnv *env, jclass type, jstring name, jint fallback) {
    (void)type;
    if (name == NULL) return fallback;
    const char *key = (*env)->GetStringUTFChars(env, name, NULL);
    if (key == NULL) return fallback;
    jint result = strcmp(key, "ro.build.version.sdk") == 0 ? 34 : fallback;
    (*env)->ReleaseStringUTFChars(env, name, key);
    return result;
}

static jlong property_long(JNIEnv *env, jclass type, jstring name, jlong fallback) {
    (void)env;
    (void)type;
    (void)name;
    return fallback;
}

static jboolean property_boolean(JNIEnv *env, jclass type, jstring name, jboolean fallback) {
    (void)env;
    (void)type;
    (void)name;
    return fallback;
}

static jboolean vm_is64bit(JNIEnv *env, jobject source) {
    (void)env;
    (void)source;
    return sizeof(void*) == 8 ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *vm, void *reserved) {
    (void)reserved;
    JNIEnv *env = NULL;
    if ((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_8) != JNI_OK) return JNI_ERR;
    const JNINativeMethod prop[] = {
        {"native_get", "(Ljava/lang/String;Ljava/lang/String;)Ljava/lang/String;", (void *)property_string},
        {"native_get_int", "(Ljava/lang/String;I)I", (void *)property_int},
        {"native_get_long", "(Ljava/lang/String;J)J", (void *)property_long},
        {"native_get_boolean", "(Ljava/lang/String;Z)Z", (void *)property_boolean},
    };
    const JNINativeMethod runtime[] = {
        {"is64Bit", "()Z", (void *)vm_is64bit},
    };
    jclass p = (*env)->FindClass(env, "android/os/SystemProperties");
    if (p == NULL || (*env)->RegisterNatives(env, p, prop, 4) != JNI_OK) return JNI_ERR;
    jclass r = (*env)->FindClass(env, "dalvik/system/VMRuntime");
    if (r == NULL || (*env)->RegisterNatives(env, r, runtime, 1) != JNI_OK) return JNI_ERR;
    return JNI_VERSION_1_8;
}
