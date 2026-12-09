#include "MpvAudioVmRegistration.h"

extern "C" JNIEXPORT jint JNICALL
JNI_OnLoad(JavaVM *vm, void *) {
    return fingmi593::registerAudioJavaVm(vm);
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvAudioVmHostTest_nHasExactJavaVm(JNIEnv *env, jclass) {
    JavaVM *current = nullptr;
    if (env->GetJavaVM(&current) != JNI_OK || !current ||
            av_jni_get_java_vm(nullptr) != current ||
            fingmi593::registerAudioJavaVm(current) != JNI_VERSION_1_6) return JNI_FALSE;
    char otherIdentity; // The registry compares address identity; no VM pointer is dereferenced.
    return av_jni_set_java_vm(&otherIdentity, nullptr) < 0 &&
            av_jni_get_java_vm(nullptr) == current ? JNI_TRUE : JNI_FALSE;
}
