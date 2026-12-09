#include "MpvPcmEligibility.h"
#include "MpvProbeConfig.h"
#include <jni.h>
#include <string>

namespace {
using namespace fingmi593;

// Controls run only on the test main thread; audible PCM pulls use the real
// heterogeneous JNI lease entrypoints, concurrently with this core.
struct Fixture {
    std::unique_ptr<mpv_handle, decltype(&mpv_terminate_destroy)> handle{mpv_create(), mpv_terminate_destroy};
    PlaybackClock clock;
    MpvTrackCatalog catalog;
    PcmEligibility pcm;
    std::string file;
    uint64_t media = 0;
    int tail = 0, observedEnd = -1, testEndDelivery = 0;

    bool init() {
        if (!handle) return false;
        auto *p = handle.get();
        OwnedPcmTap tap(mpv_fingmi593_pcm_prepare(p), mpv_fingmi593_pcm_release);
        if (!tap) return false;
        pcm.install(std::make_shared<PcmReaderGate>(std::move(tap)));
        return configureProbe(p, "null", verifiedScriptlessProducer) &&
               mpv_set_option_string(p, "video", "no") >= 0 &&
               mpv_set_option_string(p, "audio-format", "s16") >= 0 &&
               mpv_set_option_string(p, "audio-channels", "mono") >= 0 &&
               mpv_set_option_string(p, "audio-samplerate", "48000") >= 0 &&
               mpv_set_option_string(p, "ao-null-buffer", "0.07") >= 0 &&
               mpv_initialize(p) >= 0 && clock.observe(p) && catalog.observe(p) && load(17);
    }
    bool load(uint64_t next, bool missing = false) {
        pcm.mediaRequest(next);
        if (!clock.load(handle.get(), next, missing ? (file + ".missing").c_str() : file.c_str())) return false;
        media = next;
        tail = 0;
        observedEnd = -1;
        return true;
    }
    void tick() {
        auto *p = handle.get();
        for (double wait = .012;; wait = 0) {
            const auto *e = mpv_wait_event(p, wait);
            if (e->event_id == MPV_EVENT_NONE) break;
            if (e->event_id == MPV_EVENT_END_FILE && e->data) {
                const auto *end = static_cast<const mpv_event_end_file *>(e->data);
                observedEnd = end->reason;
                if (end->reason == MPV_END_FILE_REASON_EOF && testEndDelivery != 0) {
                    if (testEndDelivery == 2) {
                        auto wrong = *end;
                        ++wrong.playlist_entry_id;
                        auto notice = *e;
                        notice.data = &wrong;
                        clock.consume(p, notice);
                    }
                    continue; // Withheld or wrong-entry receipt, not a synthetic EOF producer.
                }
            }
            clock.consume(p, *e);
            catalog.consume(p, clock, *e);
            if (e->event_id == MPV_EVENT_SET_PROPERTY_REPLY) pcm.audioReply(e->reply_userdata, e->error >= 0);
        }
        catalog.refresh(p, clock);
        tail = pcm.publish(clock, catalog.state());
    }
};

std::unique_ptr<Fixture> test;
} // namespace

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nStart(JNIEnv *env, jclass, jstring fixture) {
    if (!fixture || test) return false;
    const char *path = env->GetStringUTFChars(fixture, nullptr);
    if (!path) return false;
    try {
        test = std::make_unique<Fixture>();
        test->file.assign(path);
    } catch (...) {
        env->ReleaseStringUTFChars(fixture, path);
        test.reset();
        return false;
    }
    env->ReleaseStringUTFChars(fixture, path);
    try { if (test->init()) return true; } catch (...) {}
    test.reset();
    return false;
}

extern "C" JNIEXPORT void JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nTick(JNIEnv *, jclass) {
    if (test) test->tick();
}

extern "C" JNIEXPORT jlong JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nOpen(JNIEnv *, jclass) {
    if (!test) return 0;
    auto candidate = test->pcm.candidate(test->media);
    return candidate ? static_cast<jlong>(pcmReaderTable().open(candidate->gate, candidate->scope)) : 0;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nAction(JNIEnv *, jclass, jint action) {
    if (!test) return false;
    auto *p = test->handle.get();
    switch (action) {
    case 1: // Exact retained pause
    case 2: { // Resume requires the second matching acknowledgement.
        const auto token = (uint64_t{1} << 62) + static_cast<uint64_t>(action);
        if (!test->clock.pause(p, token, action == 1)) return false;
        test->pcm.pauseRequest(token);
        return true;
    }
    case 3: {
        const auto token = PlaybackClock::kFirstSeek + 1;
        if (!test->clock.seek(p, token, 1575)) return false;
        test->pcm.seekRequest(token);
        return true;
    }
    case 4: {
        const auto token = uint64_t{1} << 60;
        if (!test->catalog.select(p, test->clock, test->media, token, FixtureTrackType::Audio, 2)) return false;
        test->pcm.audioRequest(token, 2);
        return true;
    }
    case 5: return test->load(18);
    case 6: {
        const auto token = PlaybackClock::kFirstSeek + 10;
        test->pcm.seekRequest(token);
        if (test->clock.seek(p, token, -1)) return false;
        test->pcm.seekRejected(token);
        return true;
    }
    case 7: {
        const auto token = PlaybackClock::kFirstSeek + 2;
        if (!test->clock.seek(p, token, 3700)) return false;
        test->pcm.seekRequest(token);
        return true;
    }
    case 8: test->testEndDelivery = 1; return true;
    case 9: test->testEndDelivery = 2; return true;
    case 10: {
        const char *command[] = {"stop", nullptr};
        return mpv_command_async(p, 0, command) >= 0;
    }
    case 11: return test->load(18, true);
    default: return false;
    }
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nTailState(JNIEnv *, jclass) {
    return test ? test->tail : 0;
}

extern "C" JNIEXPORT jint JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nEndReason(JNIEnv *, jclass) {
    return test ? test->observedEnd : -1;
}

extern "C" JNIEXPORT jlongArray JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nDebug(JNIEnv *env, jclass) {
    if (!test) return nullptr;
    const auto &c = test->clock.state();
    const jlong values[] = {c.positionMs, c.durationMs, static_cast<jlong>(c.phase),
        static_cast<jlong>(c.completedSeek), static_cast<jlong>(c.rejectedSeek), test->tail, test->observedEnd};
    auto result = env->NewLongArray(7);
    if (result) env->SetLongArrayRegion(result, 0, 7, values);
    return result;
}

extern "C" JNIEXPORT jboolean JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nPaused(JNIEnv *, jclass) {
    return test && test->clock.state().paused;
}

extern "C" JNIEXPORT void JNICALL
Java_com_fongmi_android_tv_probe_MpvPcmReaderHostTest_nDestroy(JNIEnv *, jclass, jboolean shutDown) {
    if (test && shutDown) test->pcm.shutdown();
    test.reset(); // The native PCM reader owns a separate reference even without explicit close.
}
