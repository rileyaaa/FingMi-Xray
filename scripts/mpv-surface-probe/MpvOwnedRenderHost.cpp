// Fixture only: the Java-owned demux and real Mesa renderer share one initialized mpv core.
#include "MpvEglRenderer.h"
#include "MpvOwnedFirstFrame.h"
#include "MpvProbeConfig.h"
#include "SurfaceMailbox.h"
#include <GLES2/gl2.h>
#include <algorithm>
#include <array>
#include <jni.h>
#include <memory>
#include <vector>

namespace {
struct Size { EGLint width, height; };
using Mailbox = fingmi593::SurfaceMailbox<Size>;
struct SurfaceOwner {
    static EGLDisplay acquire() {
        auto d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
        return d != EGL_NO_DISPLAY && eglInitialize(d, nullptr, nullptr) ? d : EGL_NO_DISPLAY;
    }
    Mailbox mailbox;
    fingmi593::EglRenderer<Mailbox> renderer{mailbox, acquire, EGL_PBUFFER_BIT, "libGLESv2.so.2"};
    fingmi593::OwnedFirstFrame first;
    EGLDisplay display = EGL_NO_DISPLAY;
    Size size{};
    jlong playerIdentity = 0;
    ~SurfaceOwner() {
        mailbox.close();
        renderer.reset();
        if (display != EGL_NO_DISPLAY) eglTerminate(display);
    }
};

template<class T> T *ptr(jlong id) noexcept { return reinterpret_cast<T *>(static_cast<uintptr_t>(id)); }
template<class T> jlong id(T *p) noexcept { return static_cast<jlong>(reinterpret_cast<uintptr_t>(p)); }

std::array<jlong,4> color(Size size) {
    std::vector<unsigned char> bytes(static_cast<size_t>(size.width) * size.height * 4);
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    glReadPixels(0,0,size.width,size.height,GL_RGBA,GL_UNSIGNED_BYTE,bytes.data());
    if (glGetError() != GL_NO_ERROR) return {-1,-1,-1,-1};
    jlong red = 0, green = 0, cyan = 0, yellow = 0;
    for (size_t i = 0; i < bytes.size(); i += 4) {
        if (bytes[i] > 160 && bytes[i+1] < 90 && bytes[i+2] < 90) red++;
        if (bytes[i+1] > 160 && bytes[i] < 90 && bytes[i+2] < 90) green++;
        if (bytes[i] < 90 && bytes[i+1] > 170 && bytes[i+2] > 170) cyan++;
        if (bytes[i] > 170 && bytes[i+1] > 170 && bytes[i+2] < 90) yellow++;
    }
    return {red,green,cyan,yellow};
}
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_newPlayer(JNIEnv *, jclass, jboolean subtitles) {
    std::unique_ptr<mpv_handle,decltype(&mpv_terminate_destroy)> player(mpv_create(), mpv_terminate_destroy);
    if (!player || !fingmi593::configureProbe(player.get(), "libmpv", fingmi593::verifiedScriptlessProducer) ||
            mpv_set_option_string(player.get(), "keep-open", "yes") < 0 ||
            mpv_set_option_string(player.get(), "osd-level", "0") < 0 ||
            (subtitles == JNI_TRUE && (mpv_set_option_string(player.get(), "pause", "yes") < 0 ||
                    mpv_set_option_string(player.get(), "hr-seek", "yes") < 0 ||
                    mpv_set_option_string(player.get(), "sid", "1") < 0 ||
                    // Use each fixture ASS colour as a pixel identity. The default
                    // MPV secondary strip style intentionally overrides it.
                    mpv_set_option_string(player.get(), "secondary-sub-ass-override", "no") < 0 ||
                    mpv_set_option_string(player.get(), "secondary-sid", "2") < 0)) ||
            mpv_initialize(player.get()) < 0)
        return 0;
    return id(player.release());
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_destroyPlayer(JNIEnv *, jclass, jlong handle) {
    if (handle) mpv_terminate_destroy(ptr<mpv_handle>(handle));
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_newSurfaceOwner(JNIEnv *, jclass, jlong player) {
    auto owner = std::make_unique<SurfaceOwner>();
    if (!player || !owner->renderer.init(ptr<mpv_handle>(player))) return 0;
    owner->display = eglGetCurrentDisplay();
    owner->playerIdentity = player;
    return id(owner.release());
}

extern "C" JNIEXPORT void JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_closeSurfaceOwner(JNIEnv *, jclass, jlong handle) {
    delete ptr<SurfaceOwner>(handle);
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_surface(JNIEnv *, jclass, jlong handle,
        jlong drawable, jint width, jint height) {
    if (!handle || drawable <= 0 || width < 1 || height < 1 || width > 320 || height > 320) return JNI_FALSE;
    auto &owner = *ptr<SurfaceOwner>(handle);
    if (!owner.mailbox.replace({width,height}, drawable)) return JNI_FALSE;
    auto change = owner.mailbox.wait();
    if (!change.update || change.update->generation != static_cast<uint64_t>(drawable) ||
            !owner.renderer.detach()) return JNI_FALSE;
    owner.size = change.update->window;
    if (!owner.renderer.attach([&](EGLDisplay d, EGLConfig c) {
        const EGLint attrs[] = {EGL_WIDTH,width,EGL_HEIGHT,height,EGL_NONE};
        return eglCreatePbufferSurface(d,c,attrs);
    })) return JNI_FALSE;
    glBindFramebuffer(GL_FRAMEBUFFER,0);
    glClearColor(0,0,0,1);
    glClear(GL_COLOR_BUFFER_BIT);
    return glGetError() == GL_NO_ERROR && owner.mailbox.publish(drawable, fingmi593::SurfaceState::Bound);
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_beginMedia(JNIEnv *, jclass, jlong handle, jlong request) {
    if (!handle || request <= 0) return JNI_FALSE;
    auto &owner = *ptr<SurfaceOwner>(handle);
    return owner.mailbox.load({},request) && owner.mailbox.wait().file.has_value();
}

// These observers are fixture-only. There is no second event-reader or mutator in the App.
extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_seek(JNIEnv *, jclass, jlong handle, jint milliseconds) {
    if (!handle || milliseconds < 0 || milliseconds > 2400) return JNI_FALSE;
    char name[] = "seek", mode[] = "absolute+exact";
    mpv_node args[3]{};
    args[0].format = args[2].format = MPV_FORMAT_STRING;
    args[0].u.string = name;
    args[2].u.string = mode;
    args[1].format = MPV_FORMAT_DOUBLE;
    args[1].u.double_ = milliseconds / 1000.0;
    mpv_node_list list{3, args, nullptr};
    mpv_node command{};
    command.format = MPV_FORMAT_NODE_ARRAY;
    command.u.list = &list;
    return mpv_command_node(ptr<mpv_handle>(handle), &command, nullptr) >= 0 ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_settledSubtitlePosition(JNIEnv *, jclass, jlong handle, jint milliseconds) {
    if (!handle) return JNI_FALSE;
    auto *p = ptr<mpv_handle>(handle);
    int seeking = 1;
    double pos = -1;
    int64_t primary = 0, secondary = 0;
    return mpv_get_property(p,"seeking",MPV_FORMAT_FLAG,&seeking) >= 0 && !seeking &&
            mpv_get_property(p,"time-pos",MPV_FORMAT_DOUBLE,&pos) >= 0 &&
            mpv_get_property(p,"sid",MPV_FORMAT_INT64,&primary) >= 0 && primary == 1 &&
            mpv_get_property(p,"secondary-sid",MPV_FORMAT_INT64,&secondary) >= 0 && secondary == 2 &&
            pos >= milliseconds / 1000.0 - 0.045 && pos <= milliseconds / 1000.0 + 0.045
            ? JNI_TRUE : JNI_FALSE;
}

extern "C" JNIEXPORT jlongArray JNICALL
Java_com_fingmi593_tv_MpvOwnedRenderHostTest_present(JNIEnv *env, jclass, jlong handle,
        jlong drawable, jobject ticket, jlong request, jlong entry, jboolean force, jboolean wrong_frame) {
    if (!handle || !ticket || drawable <= 0 || request <= 0 || entry <= 0) return nullptr;
    jclass type = env->GetObjectClass(ticket);
    if (env->ExceptionCheck() || !type) return nullptr;
    jmethodID accepts = env->GetMethodID(type, "accepts", "(JJJ)Z");
    env->DeleteLocalRef(type);
    if (env->ExceptionCheck() || !accepts) return nullptr;
    auto &owner = *ptr<SurfaceOwner>(handle);
    fingmi593::OwnedDrawable bound{static_cast<uint64_t>(request), entry, static_cast<uint64_t>(drawable)};
    std::array<jlong,7> frame{};
    auto current = [&] {
        if (!owner.mailbox.currentPresentation(drawable,request) || env->ExceptionCheck()) return false;
        const jboolean checked = env->CallBooleanMethod(ticket,accepts,owner.playerIdentity,request,entry);
        return !env->ExceptionCheck() && checked == JNI_TRUE;
    };
    auto observe = [&](const mpv_fingmi593_owned_frame &actual) {
        auto found = color(owner.size);
        frame = {actual.entry, static_cast<jlong>(actual.frame), found[0], found[1], 0, found[2], found[3]};
    };
    auto confirm = [&](const mpv_fingmi593_owned_frame &actual) {
        frame[4] = owner.first.swapped(bound,actual) ? 1 : 0;
    };
    // Test-only negative: keep the correct route grant but deliberately ask
    // the renderer for a different native frame entry.
    const int64_t expected_frame = wrong_frame && entry < INT64_MAX - 1024 ? entry + 1024 : entry;
    if (!owner.renderer.presentOwned(drawable,expected_frame,force,current,observe,confirm) ||
            env->ExceptionCheck()) return nullptr;
    auto pixels = env->NewLongArray(frame.size());
    if (pixels) env->SetLongArrayRegion(pixels,0,frame.size(),frame.data());
    return pixels;
}
