// Standalone native lifecycle probe, deliberately not wired into any Activity.
#include "SurfaceMailbox.h"
#include "MpvEglRenderer.h"
#include "MpvPresentationReceipt.h"
#include "MpvTrackCatalog.h"
#ifdef FINGMI593_ENABLE_PCM_READER
#include "MpvPcmEligibility.h"
#endif
#include "MpvProbeConfig.h"
#ifdef FINGMI593_ENABLE_AUDIOTRACK
#include "MpvAudioVmRegistration.h"
#endif
#include "MpvWindowRetirement.h"
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <android/native_window.h>
#include <android/native_window_jni.h>
#include <jni.h>
#include <mpv/client.h>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>
#include <thread>

namespace {
using fingmi593::SurfaceState;
struct RefRelease {
    void operator()(ANativeWindow *window) const { if (window) ANativeWindow_release(window); }
};
using WindowRef = std::unique_ptr<ANativeWindow, RefRelease>;
using Window = fingmi593::TrackedWindow<WindowRef>;
using Retirement = std::shared_ptr<fingmi593::WindowRetirement>;
using Mailbox = fingmi593::SurfaceMailbox<Window>;

EGLDisplay sharedDisplay() {
    // Android's default display also belongs to other renderers in the process.
    // Do not terminate it from this independent probe; destroy only owned resources.
    static EGLDisplay display = [] {
        EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
        if (d == EGL_NO_DISPLAY || !eglInitialize(d, nullptr, nullptr)) return EGL_NO_DISPLAY;
        return d;
    }();
    return display;
}

using Renderer = fingmi593::EglRenderer<Mailbox>;
using Presentation = fingmi593::PresentationReceipt;
using Clock = fingmi593::PlaybackClock;
using ClockState = fingmi593::PlaybackState;

class JavaPeer {
public:
    JavaPeer(JNIEnv *env, jobject target) {
        if (!target || env->GetJavaVM(&vm_) != JNI_OK) return;
        jclass type = env->GetObjectClass(target);
        if (!type) return;
        frameCallback_ = env->GetMethodID(type, "onNativeFirstFrame", "(JJ)V");
        if (frameCallback_) stateCallback_ = env->GetMethodID(type, "onNativeStateChanged", "(JJ)V");
        env->DeleteLocalRef(type);
        if (frameCallback_ && stateCallback_) target_ = env->NewWeakGlobalRef(target);
    }
    ~JavaPeer() {
        // Disposal is always initiated by a JNI call on an attached Java thread.
        JNIEnv *env = nullptr;
        if (target_ && vm_->GetEnv(reinterpret_cast<void **>(&env), JNI_VERSION_1_6) == JNI_OK)
            env->DeleteWeakGlobalRef(target_);
    }
    bool valid() const { return frameCallback_ && stateCallback_ && target_; }
    void dispatchFrame(uint64_t surface, uint64_t media) { dispatch(frameCallback_, surface, media); }
    void dispatchState(uint64_t media, uint64_t sequence) { dispatch(stateCallback_, media, sequence); }

private:
    void dispatch(jmethodID callback, uint64_t first, uint64_t second) {
        JNIEnv *env = nullptr;
        bool attachedHere = false;
        const jint status = vm_->GetEnv(reinterpret_cast<void **>(&env), JNI_VERSION_1_6);
        if (status == JNI_EDETACHED) {
            if (vm_->AttachCurrentThread(&env, nullptr) != JNI_OK) return;
            attachedHere = true;
        } else if (status != JNI_OK) {
            return;
        }
        if (jobject global = env->NewLocalRef(target_)) {
            env->CallVoidMethod(global, callback, static_cast<jlong>(first), static_cast<jlong>(second));
            env->DeleteLocalRef(global);
        }
        if (env->ExceptionCheck()) env->ExceptionClear(); // Probe event cannot break native teardown.
        if (attachedHere) vm_->DetachCurrentThread();
    }

    JavaVM *vm_ = nullptr;
    jweak target_ = nullptr;
    jmethodID frameCallback_ = nullptr, stateCallback_ = nullptr;
};

class Worker {
public:
    explicit Worker(std::unique_ptr<JavaPeer> peer) : peer_(std::move(peer)), thread_([this] { work(); }) {}
    ~Worker() { requestClose(); if (thread_.joinable()) thread_.join(); }
    Mailbox mailbox;

    void requestClose() {
#ifdef FINGMI593_ENABLE_PCM_READER
        {
            std::lock_guard<std::mutex> lock(clockLock_);
            pcm_.shutdown();
        }
#endif
        mailbox.close();
    }

    bool load(std::string file, uint64_t media) {
#ifdef FINGMI593_ENABLE_PCM_READER
        // Serialize the intent and its invalidation before servicing the load.
        std::lock_guard<std::mutex> lock(clockLock_);
        if (!mailbox.load(std::move(file), media)) return false;
        pcm_.mediaRequest(media);
        return true;
#else
        return mailbox.load(std::move(file), media);
#endif
    }

    uint64_t openPcm(uint64_t media) {
#ifdef FINGMI593_ENABLE_PCM_READER
        std::optional<fingmi593::PcmEligibility::Candidate> candidate;
        {
            std::unique_lock<std::mutex> lock(clockLock_, std::try_to_lock);
            if (lock.owns_lock() && mailbox.currentMedia(media)) candidate = pcm_.candidate(media);
        }
        if (!candidate) return 0;
        auto &table = fingmi593::pcmReaderTable();
        auto id = table.open(candidate->gate, candidate->scope);
        bool current;
        {
            std::unique_lock<std::mutex> lock(clockLock_, std::try_to_lock);
            current = lock.owns_lock() && pcm_.matches(*candidate) && mailbox.currentMedia(media);
        }
        if (current) return id;
        table.close(id);
#else
        (void)media;
#endif
        return 0;
    }

    bool pause(uint64_t media, uint64_t id, bool pause) {
        if (!mailbox.currentMedia(media)) return false;
        {
            std::lock_guard<std::mutex> lock(clockLock_);
            if (clockState_.media != media) return false;
            queuedPause_ = Pause{media, id, pause};
#ifdef FINGMI593_ENABLE_PCM_READER
            pcm_.pauseRequest(id);
#endif
        }
        mailbox.wake();
        return true;
    }

    bool seek(uint64_t media, uint64_t id, int64_t position) {
        if (!mailbox.currentMedia(media) || position < 0) return false;
        {
            std::lock_guard<std::mutex> lock(clockLock_);
            if (clockState_.media != media ||
                (clockState_.phase != fingmi593::PlaybackPhase::Ready &&
                 clockState_.phase != fingmi593::PlaybackPhase::Buffering &&
                 clockState_.phase != fingmi593::PlaybackPhase::Ended)) return false;
            queuedSeek_ = Seek{media, id, position};
#ifdef FINGMI593_ENABLE_PCM_READER
            pcm_.seekRequest(id);
#endif
        }
        mailbox.wake();
        return true;
    }

    bool selectTrack(uint64_t media, uint64_t receipt, fingmi593::FixtureTrackType type, int id) {
        if ((type != fingmi593::FixtureTrackType::Audio && type != fingmi593::FixtureTrackType::Subtitle) ||
                !mailbox.currentMedia(media)) return false;
        {
            std::lock_guard<std::mutex> lock(clockLock_);
            if (trackState_.media != media || !trackState_.find(type, id)) return false;
            auto &queued = type == fingmi593::FixtureTrackType::Audio ? queuedAudio_ : queuedSubtitle_;
            queued = TrackChoice{media, receipt, type, id};
#ifdef FINGMI593_ENABLE_PCM_READER
            if (type == fingmi593::FixtureTrackType::Audio) pcm_.audioRequest(receipt, id);
#endif
        }
        mailbox.wake();
        return true;
    }

    fingmi593::FixtureTracks trackState() const {
        std::lock_guard<std::mutex> lock(clockLock_);
        return trackState_;
    }

    ClockState clockState() const {
        std::lock_guard<std::mutex> lock(clockLock_);
        return clockState_;
    }

private:
    struct Pause { uint64_t media; uint64_t id; bool value; };
    struct Seek { uint64_t media; uint64_t id; int64_t position; };
    struct TrackChoice { uint64_t media, receipt; fingmi593::FixtureTrackType type; int id; };

    void processControls(Clock &clock, fingmi593::MpvTrackCatalog &trackCatalog, mpv_handle *player) {
        std::optional<Pause> pause;
        std::optional<Seek> seek;
        std::optional<TrackChoice> audio, subtitle;
        {
            std::lock_guard<std::mutex> lock(clockLock_);
            pause.swap(queuedPause_);
            seek.swap(queuedSeek_);
            audio.swap(queuedAudio_);
            subtitle.swap(queuedSubtitle_);
        }
        if (pause && mailbox.currentMedia(pause->media) && clock.state().media == pause->media) {
            const bool queued = clock.pause(player, pause->id, pause->value);
#ifdef FINGMI593_ENABLE_PCM_READER
            if (!queued) {
                std::lock_guard<std::mutex> lock(clockLock_);
                pcm_.pauseRejected(pause->id);
            }
#else
            (void)queued;
#endif
        }
        if (seek && mailbox.currentMedia(seek->media) && clock.state().media == seek->media) {
            const bool queued = clock.seek(player, seek->id, seek->position);
#ifdef FINGMI593_ENABLE_PCM_READER
            if (!queued) {
                std::lock_guard<std::mutex> lock(clockLock_);
                pcm_.seekRejected(seek->id);
            }
#else
            (void)queued;
#endif
        }
        for (const auto *choice : { &audio, &subtitle }) {
            if (*choice && mailbox.currentMedia((*choice)->media)) {
                const auto &c = **choice;
                const bool queued = trackCatalog.select(player, clock, c.media, c.receipt, c.type, c.id);
#ifdef FINGMI593_ENABLE_PCM_READER
                if (!queued && c.type == fingmi593::FixtureTrackType::Audio) {
                    std::lock_guard<std::mutex> lock(clockLock_);
                    pcm_.audioReply(c.receipt, false);
                }
#else
                (void)queued;
#endif
            }
        }
    }

    void publishClock(const Clock &clock, const fingmi593::FixtureTracks &tracks) {
        ClockState next = clock.state();
        bool changed;
        {
            std::lock_guard<std::mutex> lock(clockLock_);
#ifdef FINGMI593_ENABLE_PCM_READER
            next.pcmTail = pcm_.publish(clock, tracks);
#endif
            changed = next.media != clockState_.media || next.phase != clockState_.phase ||
                      next.pcmTail != clockState_.pcmTail ||
                      next.paused != clockState_.paused || next.pausedForCache != clockState_.pausedForCache ||
                      next.durationMs != clockState_.durationMs || next.error != clockState_.error ||
                      next.completedSeek != clockState_.completedSeek ||
                      next.rejectedSeek != clockState_.rejectedSeek ||
                      next.completedPause != clockState_.completedPause ||
                      next.rejectedPause != clockState_.rejectedPause ||
                      tracks.revision != trackState_.revision;
            clockState_ = next;
            if (tracks.revision != trackState_.revision) trackState_ = tracks;
        }
        // Position-only samples are read by the Media3 clock supplier; don't
        // queue a Java callback per decoded frame or hold the clock lock.
        if (changed && mailbox.currentMedia(next.media))
            peer_->dispatchState(next.media, next.sequence);
    }

    void work() {
        std::unique_ptr<mpv_handle, decltype(&mpv_terminate_destroy)> player(mpv_create(), mpv_terminate_destroy);
        Clock clock;
        fingmi593::MpvTrackCatalog tracks;
#ifdef FINGMI593_ENABLE_PCM_READER
        {
            fingmi593::OwnedPcmTap tap(player ? mpv_fingmi593_pcm_prepare(player.get()) : nullptr,
                                      mpv_fingmi593_pcm_release);
            if (tap) try {
                auto gate = std::make_shared<fingmi593::PcmReaderGate>(std::move(tap));
                std::lock_guard<std::mutex> lock(clockLock_);
                pcm_.install(std::move(gate));
            } catch (...) { /* Optional fixture reader allocation must not break playback. */ }
        }
#endif
#ifdef FINGMI593_ENABLE_AUDIOTRACK
        constexpr const char *audioOutput = "audiotrack";
#else
        constexpr const char *audioOutput = "null";
#endif
        const bool configured = fingmi593::configureProbe(player.get(), "libmpv",
                fingmi593::verifiedScriptlessProducer, audioOutput)
            && mpv_initialize(player.get()) >= 0 && clock.observe(player.get()) && tracks.observe(player.get());
        if (configured) mpv_set_wakeup_callback(player.get(), Renderer::signal, &mailbox);
        Window current;
        Renderer renderer(mailbox, sharedDisplay, EGL_WINDOW_BIT | EGL_PBUFFER_BIT, "libGLESv2.so");
        uint64_t generation = 0;
        std::optional<Mailbox::Load> pending;
        Presentation presentation;
        for (;;) {
            auto next = mailbox.wait();
            if (next.stopped) break;
            if (next.file) pending = std::move(next.file);
            bool fresh = false;
            if (next.update) {
                if (!renderer.detach()) {
                    renderer.reset();
                    presentation.invalidateDrawableFrame();
                }
                current.reset();
                generation = next.update->generation;
                if (!mailbox.isCurrent(generation)) {
                    if (configured) mailbox.wake();
                    continue;
                }
                if (!next.update->window) {
                    mailbox.publish(generation, SurfaceState::Detached);
                    if (configured) mailbox.wake();
                    continue;
                }
                if (!configured || (!renderer.initialized() && !renderer.init(player.get()))) {
                    renderer.reset();
                    presentation.invalidateDrawableFrame();
                    mailbox.publish(generation, SurfaceState::Error);
                    if (configured) mailbox.wake();
                    continue;
                }
                if (!mailbox.isCurrent(generation)) {
                    if (configured) mailbox.wake();
                    continue;
                }
                ANativeWindow *nextWindow = next.update->window.get();
                if (!renderer.attach([nextWindow](EGLDisplay display, EGLConfig config) {
                    EGLint format = 0;
                    if (!eglGetConfigAttrib(display, config, EGL_NATIVE_VISUAL_ID, &format) ||
                        ANativeWindow_setBuffersGeometry(nextWindow, 0, 0, format) < 0)
                        return EGL_NO_SURFACE;
                    return eglCreateWindowSurface(display, config, nextWindow, nullptr);
                })) {
                    renderer.reset();
                    presentation.invalidateDrawableFrame();
                    mailbox.publish(generation, SurfaceState::Error);
                    if (configured) mailbox.wake();
                    continue;
                }
                current = std::move(next.update->window);
                if (!mailbox.publish(generation, SurfaceState::Bound)) {
                    if (configured) mailbox.wake();
                    continue;
                }
                fresh = true;
            }
            if (configured) {
                unsigned remaining = 128;
                while (remaining) {
                    const auto *event = mpv_wait_event(player.get(), 0);
                    if (event->event_id == MPV_EVENT_NONE) break;
                    presentation.consume(*event);
                    clock.consume(player.get(), *event);
                    tracks.consume(player.get(), clock, *event);
#ifdef FINGMI593_ENABLE_PCM_READER
                    if (event->event_id == MPV_EVENT_SET_PROPERTY_REPLY &&
                            event->reply_userdata >= (uint64_t{1} << 60) &&
                            event->reply_userdata < (uint64_t{1} << 61)) {
                        std::lock_guard<std::mutex> lock(clockLock_);
                        pcm_.audioReply(event->reply_userdata, event->error >= 0);
                    }
#endif
                    --remaining;
                }
                // Do not starve replacement or close if the core keeps enqueueing events.
                // Do not attribute frames before the remaining native events are drained.
                if (!remaining) {
                    publishClock(clock, tracks.state());
                    mailbox.wake();
                    continue;
                }
                tracks.refresh(player.get(), clock);
                processControls(clock, tracks, player.get());
                publishClock(clock, tracks.state());
            }
            if (!current || !mailbox.isCurrent(generation)) continue;
            if (pending) {
                presentation.expect(pending->generation);
                const bool queued = clock.load(player.get(), pending->generation, pending->path.c_str());
                pending.reset();
                tracks.refresh(player.get(), clock);
                publishClock(clock, tracks.state());
                if (!queued) {
                    renderer.reset();
                    current.reset();
                    mailbox.publish(generation, SurfaceState::Error);
                    continue;
                }
            }
            if (!renderer.present(generation, fresh, [] {}, [&](bool decoded) {
                const uint64_t media = presentation.swapped(generation, decoded);
                if (media && mailbox.currentPresentation(generation, media))
                    peer_->dispatchFrame(generation, media);
            })) {
                renderer.reset();
                presentation.invalidateDrawableFrame();
                current.reset();
                mailbox.publish(generation, SurfaceState::Error);
            }
        }
        renderer.reset();
        current.reset();
        if (configured) mpv_set_wakeup_callback(player.get(), nullptr, nullptr);
        // The mailbox remains alive until the core and worker are fully stopped.
    }
    mutable std::mutex clockLock_;
    ClockState clockState_;
    std::optional<Pause> queuedPause_;
    std::optional<Seek> queuedSeek_;
    fingmi593::FixtureTracks trackState_;
    std::optional<TrackChoice> queuedAudio_, queuedSubtitle_;
#ifdef FINGMI593_ENABLE_PCM_READER
    fingmi593::PcmEligibility pcm_;
#endif
    std::unique_ptr<JavaPeer> peer_;
    std::thread thread_;
};

Worker *worker(jlong handle) { return reinterpret_cast<Worker *>(static_cast<uintptr_t>(handle)); }
} // namespace

#ifdef FINGMI593_ENABLE_AUDIOTRACK
extern "C" JNIEXPORT jint JNICALL
JNI_OnLoad(JavaVM *vm, void *) {
    return fingmi593::registerAudioJavaVm(vm);
}
#endif

extern "C" JNIEXPORT jlong JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nCreate(JNIEnv *env, jclass, jobject target) {
    try {
        auto peer = std::make_unique<JavaPeer>(env, target);
        if (!peer->valid()) return 0;
        return static_cast<jlong>(reinterpret_cast<uintptr_t>(new Worker(std::move(peer))));
    } catch (...) { return 0; }
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nReplace(JNIEnv *env, jclass,
        jlong handle, jobject surface, jlong generation) {
    if (!handle || generation <= 0) return JNI_FALSE;
    Window window(WindowRef(surface ? ANativeWindow_fromSurface(env, surface) : nullptr));
    if (surface && !window) return JNI_FALSE;
    return worker(handle)->mailbox.replace(std::move(window), static_cast<uint64_t>(generation));
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nReplaceTracked(JNIEnv *env, jclass,
        jlong handle, jobject surface, jlong generation) {
    if (!handle || !surface || generation <= 0) return 0;
    WindowRef ref(ANativeWindow_fromSurface(env, surface));
    if (!ref) return 0;
    try {
        auto ticket = std::make_unique<Retirement>(std::make_shared<fingmi593::WindowRetirement>());
        Window window(std::move(ref), *ticket);
        if (!worker(handle)->mailbox.replace(std::move(window), static_cast<uint64_t>(generation))) return 0;
        return static_cast<jlong>(reinterpret_cast<uintptr_t>(ticket.release()));
    } catch (...) {
        return 0;
    }
}

extern "C" JNIEXPORT void JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nWaitAndDropRetirement(JNIEnv *, jclass, jlong token) {
    // The fence has its own lifetime. It does not dereference a Worker
    // pointer, so Java can let close/disposal run while this waits.
    std::unique_ptr<Retirement> ticket(reinterpret_cast<Retirement *>(static_cast<uintptr_t>(token)));
    if (ticket) (*ticket)->wait();
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nLoad(JNIEnv *env, jclass, jlong handle, jstring path, jlong media) {
    if (!handle || !path || media <= 0) return JNI_FALSE;
    const char *chars = env->GetStringUTFChars(path, nullptr);
    if (!chars) return JNI_FALSE;
    std::string file;
    try { file = chars; }
    catch (...) { env->ReleaseStringUTFChars(path, chars); return JNI_FALSE; }
    env->ReleaseStringUTFChars(path, chars);
    if (file.size() < 5 || file.front() != '/' || file.compare(file.size()-4, 4, ".mkv"))
        return JNI_FALSE;
    return worker(handle)->load(std::move(file), static_cast<uint64_t>(media));
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nOpenPcmReader(JNIEnv *, jclass, jlong handle, jlong media) {
    return handle && media > 0 ? static_cast<jlong>(worker(handle)->openPcm(media)) : 0;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nPausePlayback(JNIEnv *, jclass, jlong handle,
        jlong media, jlong id, jboolean pause) {
    return handle && media > 0 && id > 0 && worker(handle)->pause(media, id, pause == JNI_TRUE);
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nSeekPlayback(JNIEnv *, jclass, jlong handle,
        jlong media, jlong id, jlong position) {
    return handle && media > 0 && id > 0 && worker(handle)->seek(media, id, position);
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nSelectTrack(JNIEnv *, jclass, jlong handle,
        jlong media, jlong receipt, jint type, jint id) {
    if (!handle || media <= 0 || receipt < (jlong{1} << 60) || receipt >= (jlong{1} << 61) ||
            type < 2 || type > 3 || id <= 0) return JNI_FALSE;
    return worker(handle)->selectTrack(media, receipt, static_cast<fingmi593::FixtureTrackType>(type), id);
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nTrackSnapshot(JNIEnv *env, jclass, jlong handle) {
    if (!handle) return nullptr;
    try {
        const auto data = worker(handle)->trackState().bytes();
        const auto length = static_cast<jsize>(data.size());
        jbyteArray result = env->NewByteArray(length);
        if (result) env->SetByteArrayRegion(result, 0, length, reinterpret_cast<const jbyte *>(data.data()));
        return result;
    } catch (...) { return nullptr; }
}

extern "C" JNIEXPORT jlongArray JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nPlaybackSnapshot(JNIEnv *env, jclass, jlong handle) {
    const ClockState s = worker(handle)->clockState();
    const jlong values[] = {
        static_cast<jlong>(s.media), static_cast<jlong>(s.sequence), static_cast<jlong>(s.phase),
        (s.paused ? 1 : 0) + (s.pausedForCache ? 2 : 0), s.positionMs, s.durationMs,
        static_cast<jlong>(s.completedSeek), static_cast<jlong>(s.rejectedSeek), s.error,
        static_cast<jlong>(s.completedPause), static_cast<jlong>(s.rejectedPause), s.pcmTail,
    };
    jlongArray result = env->NewLongArray(sizeof(values) / sizeof(values[0]));
    if (result) env->SetLongArrayRegion(result, 0, sizeof(values) / sizeof(values[0]), values);
    return result;
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nSnapshot(JNIEnv *, jclass, jlong handle) {
    const auto status = worker(handle)->mailbox.status();
    return static_cast<jlong>((status.generation << 4) | static_cast<uint8_t>(status.state));
}

extern "C" JNIEXPORT void JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nRequestClose(JNIEnv *, jclass, jlong handle) {
    if (handle) worker(handle)->requestClose();
}

extern "C" JNIEXPORT void JNICALL
Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_nDispose(JNIEnv *, jclass, jlong handle) {
    delete worker(handle);
}
