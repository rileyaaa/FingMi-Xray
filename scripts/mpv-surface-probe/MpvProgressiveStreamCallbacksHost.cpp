// Exercises the public libmpv ABI callbacks directly. It never defines a substitute mpv library.
#include "MpvProgressiveStream.h"

struct FixtureCallbacks {
    fm593_stream::Registration registration;
    mpv_stream_cb_info callbacks = {};
};

static FixtureCallbacks *fixture(jlong raw) noexcept {
    return reinterpret_cast<FixtureCallbacks *>(static_cast<uintptr_t>(raw));
}

static std::string token(JNIEnv *env, jstring value) {
    if (!value || env->GetStringLength(value) != 32) return {};
    const char *chars = env->GetStringUTFChars(value, nullptr);
    if (fm593_stream::clear_failure(env) || !chars) return {};
    try {
        std::string result(chars);
        env->ReleaseStringUTFChars(value, chars);
        return result;
    } catch (...) {
        env->ReleaseStringUTFChars(value, chars);
        throw;
    }
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directCreate(JNIEnv *, jclass) {
    try {
        return static_cast<jlong>(reinterpret_cast<uintptr_t>(new FixtureCallbacks));
    } catch (...) {
        return 0;
    }
}
extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directStage(JNIEnv *env, jclass, jlong h, jstring value, jobject input) {
    try {
        return fixture(h)->registration.stage(token(env, value), fm593_stream::Source::create(env, input));
    } catch (...) {
        return JNI_FALSE;
    }
}
extern "C" JNIEXPORT jint JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directOpen(JNIEnv *env, jclass, jlong h, jstring value) {
    try {
        auto f = fixture(h);
        auto cb = f->registration.callbacks();
        auto uri = std::string(fm593_stream::prefix) + token(env, value);
        return cb.open(cb.context, uri.data(), &f->callbacks);
    } catch (...) {
        return MPV_ERROR_LOADING_FAILED;
    }
}
extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directRead(JNIEnv *env, jclass, jlong h, jint size) {
    auto cb = &fixture(h)->callbacks;
    if (!cb->read_fn || size < 1 || size > 256) return nullptr;
    char data[256];
    auto count = cb->read_fn(cb->cookie, data, size);
    if (count < 0 || count > size) return nullptr;
    auto result = env->NewByteArray(static_cast<jsize>(count));
    if (fm593_stream::clear_failure(env) || !result) return nullptr;
    env->SetByteArrayRegion(result, 0, static_cast<jsize>(count), reinterpret_cast<const jbyte *>(data));
    return fm593_stream::clear_failure(env) ? nullptr : result;
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directSeek(JNIEnv *, jclass, jlong h, jlong target) {
    auto cb = &fixture(h)->callbacks;
    return cb->seek_fn ? cb->seek_fn(cb->cookie, target) : static_cast<jlong>(MPV_ERROR_GENERIC);
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directSize(JNIEnv *, jclass, jlong h) {
    auto cb = &fixture(h)->callbacks;
    return cb->size_fn ? cb->size_fn(cb->cookie) : static_cast<jlong>(MPV_ERROR_GENERIC);
}
extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directCancel(JNIEnv *, jclass, jlong h) {
    auto cb = &fixture(h)->callbacks;
    if (cb->cancel_fn) cb->cancel_fn(cb->cookie);
}
extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directClose(JNIEnv *, jclass, jlong h) {
    auto cb = &fixture(h)->callbacks;
    if (cb->close_fn) cb->close_fn(cb->cookie);
}
extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_directDestroy(JNIEnv *, jclass, jlong h) {
    auto f = fixture(h);
    f->registration.revoke();
    if (f->callbacks.close_fn) f->callbacks.close_fn(f->callbacks.cookie);
    delete f;
}
