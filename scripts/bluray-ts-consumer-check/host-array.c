/* SPDX-License-Identifier: GPL-3.0-only
 * Host-only VM allocation for Android's real SparseArray classes.
 * Actual Media3 extractor, payload, timestamps and format classes are not emulated.
 */
#include <jni.h>

JNIEXPORT jobject JNICALL Java_dalvik_system_VMRuntime_newUnpaddedArray(
    JNIEnv *env, jobject runtime, jclass element, jint count) {
    (void)runtime;
    jclass arrays = (*env)->FindClass(env, "java/lang/reflect/Array");
    if (arrays == NULL) return NULL;
    jmethodID allocate = (*env)->GetStaticMethodID(
        env, arrays, "newInstance", "(Ljava/lang/Class;I)Ljava/lang/Object;");
    if (allocate == NULL) return NULL;
    return (*env)->CallStaticObjectMethod(env, arrays, allocate, element, count);
}
