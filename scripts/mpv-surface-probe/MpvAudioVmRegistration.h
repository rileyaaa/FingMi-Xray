#pragma once
#include <jni.h>

extern "C" {
#include <libavcodec/jni.h>
}

namespace fingmi593 {

// mpv/misc/jni.c looks this up on its AudioTrack worker. A successful
// exported symbol test alone is not proof: FFmpeg can build ENOSYS stubs.
inline jint registerAudioJavaVm(JavaVM *vm) {
    if (!vm || av_jni_set_java_vm(vm, nullptr) < 0 || av_jni_get_java_vm(nullptr) != vm) return JNI_ERR;
    return JNI_VERSION_1_6;
}

} // namespace fingmi593
