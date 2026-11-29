// SPDX-License-Identifier: GPL-3.0-only
#include <jni.h>
#include <string>
static std::string driver, context;
static bool supported, configured;
static std::string str(JNIEnv* env,jstring v) {
  const char* s=env->GetStringUTFChars(v,nullptr); std::string r(s); env->ReleaseStringUTFChars(v,s); return r;
}
extern "C" JNIEXPORT void JNICALL Java_androidx_media3_mpvplayer_nativebridge_GpuOutputContract_configure(JNIEnv* e,jclass,jstring d,jstring c,jboolean s,jboolean k) {
  driver=str(e,d);context=str(e,c);supported=s;configured=k;
}
extern "C" JNIEXPORT jobject JNICALL Java_is_xyz_mpv_MPVLib_getPropertyBoolean(JNIEnv* e,jclass,jstring p) {
  auto key=str(e,p); if(key!="android-gpu-output-switch-supported"&&key!="vo-configured")return nullptr;
  jclass b=e->FindClass("java/lang/Boolean");jmethodID m=e->GetStaticMethodID(b,"valueOf","(Z)Ljava/lang/Boolean;");
  return e->CallStaticObjectMethod(b,m,static_cast<jboolean>(key=="vo-configured"?configured:supported));
}
extern "C" JNIEXPORT jstring JNICALL Java_is_xyz_mpv_MPVLib_getPropertyString(JNIEnv* e,jclass,jstring p) {
  auto key=str(e,p); if(key=="current-vo")return e->NewStringUTF(driver.c_str());
  if(key=="current-gpu-context")return e->NewStringUTF(context.c_str());
  return nullptr;
}
