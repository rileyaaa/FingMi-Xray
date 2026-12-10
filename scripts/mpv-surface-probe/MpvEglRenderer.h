#pragma once
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <dlfcn.h>
#include <mpv/client.h>
#include <mpv/render_gl.h>

#include "fingmi593_owned_frame.h"
#include <cstdint>
#include <utility>

namespace fingmi593 {
template<class Mailbox>
class EglRenderer {
public:
    EglRenderer(Mailbox &mailbox, EGLDisplay (*acquire)(), EGLint types, const char *gles)
        : mailbox_(mailbox), acquire_(acquire), types_(types), glesName_(gles) {}
    EglRenderer(const EglRenderer &) = delete;
    EglRenderer &operator=(const EglRenderer &) = delete;
    ~EglRenderer() { reset(); }

    bool init(mpv_handle *player) {
        reset();
        display_ = acquire_();
        if (display_ == EGL_NO_DISPLAY || !eglBindAPI(EGL_OPENGL_ES_API)) return false;
        const EGLint attrs[] = {
            EGL_SURFACE_TYPE, types_,
            EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT_KHR,
            EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8,
            EGL_NONE
        };
        EGLint found = 0;
        if (!eglChooseConfig(display_, attrs, &config_, 1, &found) || found != 1) return false;
        const EGLint ctxAttrs[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
        context_ = eglCreateContext(display_, config_, EGL_NO_CONTEXT, ctxAttrs);
        if (context_ == EGL_NO_CONTEXT) return false;
        const EGLint pbufferAttrs[] = {EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE};
        idle_ = eglCreatePbufferSurface(display_, config_, pbufferAttrs);
        if (idle_ == EGL_NO_SURFACE || !eglMakeCurrent(display_, idle_, idle_, context_)) return false;
        gles_ = dlopen(glesName_, RTLD_NOW | RTLD_LOCAL);
        if (!gles_) return false;
        mpv_opengl_init_params init{lookup, this};
        mpv_render_param args[] = {
            {MPV_RENDER_PARAM_API_TYPE, const_cast<char *>(MPV_RENDER_API_TYPE_OPENGL)},
            {MPV_RENDER_PARAM_OPENGL_INIT_PARAMS, &init},
            {MPV_RENDER_PARAM_INVALID, nullptr}
        };
        if (mpv_render_context_create(&render_, player, args) < 0) return false;
        mpv_render_context_set_update_callback(render_, signal, &mailbox_);
        return true;
    }

    bool initialized() const { return render_ != nullptr; }

    bool detach() {
        if (visible_ == EGL_NO_SURFACE) return true;
        if (!eglMakeCurrent(display_, idle_, idle_, context_)) return false;
        if (!eglDestroySurface(display_, visible_)) return false;
        visible_ = EGL_NO_SURFACE;
        return true;
    }

    template<class Create>
    bool attach(Create create) {
        if (!render_ || visible_ != EGL_NO_SURFACE) return false;
        EGLSurface candidate = create(display_, config_);
        if (candidate == EGL_NO_SURFACE) return false;
        if (!eglMakeCurrent(display_, candidate, candidate, context_)) {
            eglDestroySurface(display_, candidate);
            return false;
        }
        visible_ = candidate;
        return true;
    }

    bool draw(uint64_t generation, bool force) {
        return draw(generation, force, [] {});
    }

    template<class AfterDraw>
    bool draw(uint64_t generation, bool force, AfterDraw observe) {
        return present(generation, force, observe, [](bool) {});
    }

    template<class AfterDraw, class AfterSwap>
    bool present(uint64_t generation, bool force, AfterDraw observe, AfterSwap confirm) {
        if (!render_ || visible_ == EGL_NO_SURFACE || !mailbox_.isCurrent(generation)) return true;
        uint64_t changes = mpv_render_context_update(render_);
        if (!(changes & MPV_RENDER_UPDATE_FRAME) && !force) return true;
        EGLint w = 0, h = 0;
        if (!eglQuerySurface(display_, visible_, EGL_WIDTH, &w) ||
            !eglQuerySurface(display_, visible_, EGL_HEIGHT, &h)) return false;
        if (w <= 0 || h <= 0) return true;
        mpv_render_frame_info info{};
        const bool decoded = (changes & MPV_RENDER_UPDATE_FRAME) &&
            mpv_render_context_get_info(render_, {MPV_RENDER_PARAM_NEXT_FRAME_INFO, &info}) >= 0 &&
            (info.flags & MPV_RENDER_FRAME_INFO_PRESENT) &&
            !(info.flags & (MPV_RENDER_FRAME_INFO_REDRAW | MPV_RENDER_FRAME_INFO_REPEAT));
        mpv_opengl_fbo frame{0, w, h, 0};
        int flip = 1;
        int block = 0;
        mpv_render_param args[] = {
            {MPV_RENDER_PARAM_OPENGL_FBO, &frame},
            {MPV_RENDER_PARAM_FLIP_Y, &flip},
            {MPV_RENDER_PARAM_BLOCK_FOR_TARGET_TIME, &block},
            {MPV_RENDER_PARAM_INVALID, nullptr}
        };
        if (mpv_render_context_render(render_, args) < 0) return false;
        // Never let an old wakeup target a new surface. A presentation already in
        // flight can only finish on its worker-owned surface; detach/close waits
        // for that worker before retiring the surface reference.
        if (!mailbox_.isCurrent(generation)) return true;
        observe(); // Host smoke reads the freshly rendered backbuffer here.
        if (!eglSwapBuffers(display_, visible_)) return false;
        mpv_render_context_report_swap(render_);
        if (mailbox_.isCurrent(generation)) confirm(decoded);
        return true;
    }

    // Only used by the exact tagged producer. Untagged binaries can continue
    // their legacy path, but cannot establish an owned first-frame receipt.
    template<class Current, class AfterDraw, class AfterSwap>
    bool presentOwned(uint64_t generation, int64_t entry, bool force,
                      Current current, AfterDraw observe, AfterSwap confirm) {
        if (entry <= 0 || !render_ || visible_ == EGL_NO_SURFACE ||
                !mailbox_.isCurrent(generation) || !current()) return true;
        if (!(mpv_render_context_update(render_) & MPV_RENDER_UPDATE_FRAME) && !force) return true;
        EGLint w = 0, h = 0;
        if (!eglQuerySurface(display_, visible_, EGL_WIDTH, &w) ||
            !eglQuerySurface(display_, visible_, EGL_HEIGHT, &h)) return false;
        if (w <= 0 || h <= 0) return true;
        mpv_opengl_fbo frame{0, w, h, 0};
        int flip = 1, block = 0;
        mpv_render_param args[] = {
            {MPV_RENDER_PARAM_OPENGL_FBO, &frame},
            {MPV_RENDER_PARAM_FLIP_Y, &flip},
            {MPV_RENDER_PARAM_BLOCK_FOR_TARGET_TIME, &block},
            {MPV_RENDER_PARAM_INVALID, nullptr}
        };
        mpv_fingmi593_owned_frame receipt{};
        if (mpv_fingmi593_render_owned_frame(render_, args, entry, &receipt) < 0) return false;
        // Receipt belongs to the exact frame actually selected under libmpv's
        // render lock. A prior get_info sample or FILE_LOADED is not enough.
        if (receipt.entry != entry || !receipt.frame || !(receipt.flags & FM593_FRAME_RENDERED) ||
                !mailbox_.isCurrent(generation) || !current()) return true;
        observe(receipt);
        if (!mailbox_.isCurrent(generation) || !current()) return true;
        if (!eglSwapBuffers(display_, visible_)) return false;
        mpv_render_context_report_swap(render_);
        if (mailbox_.isCurrent(generation) && current()) confirm(receipt);
        return true;
    }

    void reset() {
        if (render_) {
            mpv_render_context_set_update_callback(render_, nullptr, nullptr);
            // Keep the renderer's GLES context current through libmpv teardown.
            // A driver-reported context loss is an error, not a reclaimed surface.
            mpv_render_context_free(std::exchange(render_, nullptr));
        }
        if (display_ != EGL_NO_DISPLAY) {
            eglMakeCurrent(display_, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
            if (visible_ != EGL_NO_SURFACE) eglDestroySurface(display_, visible_);
            if (idle_ != EGL_NO_SURFACE) eglDestroySurface(display_, idle_);
            if (context_ != EGL_NO_CONTEXT) eglDestroyContext(display_, context_);
        }
        visible_ = idle_ = EGL_NO_SURFACE;
        context_ = EGL_NO_CONTEXT;
        display_ = EGL_NO_DISPLAY;
        if (gles_) dlclose(std::exchange(gles_, nullptr));
    }

    static void signal(void *opaque) {
        // Callback can run on a libmpv thread and cannot use the mpv APIs.
        static_cast<Mailbox *>(opaque)->wake();
    }

private:
    static void *lookup(void *opaque, const char *name) {
        auto *self = static_cast<EglRenderer *>(opaque);
        if (auto proc = eglGetProcAddress(name)) return reinterpret_cast<void *>(proc);
        return self->gles_ ? dlsym(self->gles_, name) : nullptr;
    }
    Mailbox &mailbox_;
    EGLDisplay (*acquire_)();
    EGLint types_;
    const char *glesName_;
    EGLDisplay display_ = EGL_NO_DISPLAY;
    EGLConfig config_ = nullptr;
    EGLContext context_ = EGL_NO_CONTEXT;
    EGLSurface idle_ = EGL_NO_SURFACE, visible_ = EGL_NO_SURFACE;
    void *gles_ = nullptr;
    mpv_render_context *render_ = nullptr;
};

} // namespace fingmi593
