// Same renderer as the Android JNI adapter, using real Mesa pbuffer surfaces.
#include "SurfaceMailbox.h"
#include "MpvEglRenderer.h"
#include <GLES2/gl2.h>
#include <algorithm>
#include <cassert>
#include <chrono>
#include <iostream>
#include <memory>
#include <vector>
#include <thread>

using namespace std::chrono_literals;
using fingmi593::SurfaceState;
struct Size { int width, height; };
using Mailbox = fingmi593::SurfaceMailbox<std::unique_ptr<Size>>;
using Renderer = fingmi593::EglRenderer<Mailbox>;

static EGLDisplay acquireDisplay() {
    const EGLDisplay display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    assert(display != EGL_NO_DISPLAY && eglInitialize(display, nullptr, nullptr));
    return display;
}

static void surfaceSize(int width, int height) {
    EGLDisplay display = eglGetCurrentDisplay();
    EGLSurface s = eglGetCurrentSurface(EGL_DRAW);
    EGLint w = 0, h = 0;
    assert(s != EGL_NO_SURFACE && eglQuerySurface(display, s, EGL_WIDTH, &w)
           && eglQuerySurface(display, s, EGL_HEIGHT, &h));
    assert(w == width && h == height);
}

static int colorPixels(int w, int h, unsigned channel) {
    std::vector<unsigned char> pixels(static_cast<size_t>(w) * h * 4);
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    glReadPixels(0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE, pixels.data());
    assert(glGetError() == GL_NO_ERROR);
    int count = 0;
    for (size_t i = 0; i < pixels.size(); i += 4) {
        if (pixels[i + channel] > 160 && pixels[i + (channel + 1) % 3] < 90 &&
            pixels[i + (channel + 2) % 3] < 90) count++;
    }
    return count;
}

// A GL-only readback control. This is not decoded video evidence.
static void clear(float red, float green, float blue) {
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    glDisable(GL_SCISSOR_TEST);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glClearColor(red, green, blue, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    assert(glGetError() == GL_NO_ERROR);
}

static void update(Renderer &r, Mailbox &m, uint64_t generation, int w, int h) {
    assert(m.replace(std::make_unique<Size>(Size{w,h}), generation));
    auto work = m.wait();
    assert(work.update && work.update->generation == generation);
    const Size shape = *work.update->window;
    assert(r.attach([&shape](EGLDisplay display, EGLConfig config) {
        const EGLint attrs[] = {EGL_WIDTH, shape.width, EGL_HEIGHT, shape.height, EGL_NONE};
        return eglCreatePbufferSurface(display, config, attrs);
    }));
    assert(m.publish(generation, SurfaceState::Bound));
    surfaceSize(w, h);
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    Mailbox mailbox;
    std::unique_ptr<mpv_handle, decltype(&mpv_terminate_destroy)> player(mpv_create(), mpv_terminate_destroy);
    assert(player);
    assert(mpv_set_option_string(player.get(), "config", "no") == 0);
    assert(mpv_set_option_string(player.get(), "vo", "libmpv") == 0);
    assert(mpv_set_option_string(player.get(), "ao", "null") == 0);
    assert(mpv_set_option_string(player.get(), "keep-open", "yes") == 0);
    assert(mpv_set_option_string(player.get(), "osd-level", "0") == 0);
    assert(mpv_initialize(player.get()) == 0);
    assert(mpv_request_log_messages(player.get(), "v") == 0);
    Renderer renderer(mailbox, acquireDisplay, EGL_PBUFFER_BIT, "libGLESv2.so.2");
    assert(renderer.init(player.get()));
    const auto context = eglGetCurrentContext();
    const auto display = eglGetCurrentDisplay();
    const auto *implementation = reinterpret_cast<const char *>(glGetString(GL_RENDERER));
    assert(implementation);
    std::cout << "EGL renderer: " << implementation << std::endl;
    surfaceSize(1, 1);
    update(renderer, mailbox, 1, 160, 96);
    const auto first = eglGetCurrentSurface(EGL_DRAW);
    assert(mpv_observe_property(player.get(), 2, "eof-reached", MPV_FORMAT_FLAG) == 0);
    const char *load[] = {"loadfile", argv[1], "replace", nullptr};
    assert(mpv_command_async(player.get(), 1, load) == 0);
    auto end = std::chrono::steady_clock::now() + 10s;
    int red1 = 0;
    bool loaded = false;
    bool replied = false;
    bool drained = false;
    bool videoReconfigured = false;
    size_t rendered = 0, pictured = 0;
    do {
        for (;;) {
            auto *e = mpv_wait_event(player.get(), 0);
            if (e->event_id == MPV_EVENT_NONE) break;
            if (e->event_id == MPV_EVENT_COMMAND_REPLY) {
                assert(e->reply_userdata == 1 && e->error >= 0);
                replied = true;
            }
            if (e->event_id == MPV_EVENT_FILE_LOADED) loaded = true;
            if (e->event_id == MPV_EVENT_VIDEO_RECONFIG) videoReconfigured = true;
            if (e->event_id == MPV_EVENT_PROPERTY_CHANGE && e->reply_userdata == 2) {
                auto *prop = static_cast<mpv_event_property *>(e->data);
                if (prop->format == MPV_FORMAT_FLAG && prop->data && *static_cast<int *>(prop->data))
                    drained = true;
            }
            if (e->event_id == MPV_EVENT_END_FILE) {
                auto *ended = static_cast<mpv_event_end_file *>(e->data);
                assert(ended->reason != MPV_END_FILE_REASON_ERROR);
            }
            if (e->event_id == MPV_EVENT_LOG_MESSAGE) {
                const auto *log = static_cast<mpv_event_log_message *>(e->data);
                std::cerr << log->prefix << ": " << log->text;
            }
        }
        assert(renderer.draw(1, false, [&] {
            rendered++;
            const int count = colorPixels(160, 96, 0);
            if (count >= 600 && count <= 760) pictured++;
            red1 = std::max(red1, count);
        }));
        if (!(loaded && replied && drained && videoReconfigured && rendered > 0))
            std::this_thread::sleep_for(10ms);
        else
            break;
    } while (std::chrono::steady_clock::now() < end);
    assert(loaded && replied && drained && videoReconfigured && rendered > 0);
    clear(0, 1, 0);
    assert(colorPixels(160, 96, 1) == 160 * 96);
    assert(renderer.detach());
    surfaceSize(1, 1);
    EGLint obsolete = 0;
    assert(!eglQuerySurface(display, first, EGL_WIDTH, &obsolete));
    assert(eglGetError() == EGL_BAD_SURFACE);
    update(renderer, mailbox, 2, 96, 64);
    assert(eglGetCurrentContext() == context);
    clear(0, 0, 0);
    bool staleDrew = false;
    assert(renderer.draw(1, true, [&] { staleDrew = true; }));
    assert(!staleDrew && colorPixels(96, 64, 0) == 0 && colorPixels(96, 64, 2) == 0);
    assert(!mailbox.publish(1, SurfaceState::Bound));
    surfaceSize(96, 64);
    int red2 = 0;
    bool reboundDrew = false;
    assert(renderer.draw(2, true, [&] {
        reboundDrew = true;
        red2 = colorPixels(96, 64, 0);
    }));
    assert(reboundDrew);
    clear(0, 0, 1);
    assert(colorPixels(96, 64, 2) == 96 * 64);
    mailbox.close();
    renderer.reset();
    assert(eglGetCurrentContext() == EGL_NO_CONTEXT);
    assert(eglGetCurrentSurface(EGL_DRAW) == EGL_NO_SURFACE);
    assert(eglTerminate(display));
    if (pictured < 5 || pictured * 4 < rendered * 3 || red2 < 200 || red2 > 280) {
        std::cerr << "FAIL: decoded video pixel gate before/after replacement: "
                  << red1 << "/" << red2 << " on " << pictured << "/" << rendered << " frames\n";
        return 1;
    }
    std::cout << "PASS: true EGL pbuffer retire/replace; same EGL+MPV context; "
              << pictured << "/" << rendered << " pictured MPV renders; stale generation excluded; GL controls passed; "
              << "decoded red pixels " << red1 << "/" << red2 << "\n";
}
