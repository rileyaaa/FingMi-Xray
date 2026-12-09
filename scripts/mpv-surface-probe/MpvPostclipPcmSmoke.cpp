#include "MpvProbeConfig.h"
#include "MpvPlaybackClock.h"
#include "fingmi593_pcm_tap.h"
#include <cassert>
#include <chrono>
#include <cstring>
#include <iostream>
#include <memory>
#include <string>
#include <vector>

using namespace std::chrono_literals;
using namespace fingmi593;

struct Core {
    std::unique_ptr<mpv_handle, decltype(&mpv_terminate_destroy)> handle{mpv_create(), mpv_terminate_destroy};
    mpv_handle *p = handle.get();
    mpv_fingmi593_pcm_tap *tap = mpv_fingmi593_pcm_prepare(p);
    PlaybackClock clock;

    Core(const char *fixture, const char *format, bool untimed = false, bool stereo = false) {
        assert(tap && !mpv_fingmi593_pcm_prepare(p));
        assert(configureProbe(p, "null", verifiedScriptlessProducer));
        auto option = [&](const char *key, const char *value) {
            assert(mpv_set_option_string(p, key, value) >= 0);
        };
        option("video", "no");
        option("audio-display", "no");
        option("audio-channels", stereo ? "stereo" : "mono");
        option("audio-samplerate", "48000");
        option("audio-format", format);
        option("ao-null-buffer", "0.07");
        option("ao-null-untimed", untimed ? "yes" : "no");
        option("start", "0.20");
        option("keep-open", "no");
        assert(mpv_initialize(p) >= 0 && clock.observe(p));
        assert(!mpv_fingmi593_pcm_prepare(p));
        assert(clock.load(p, 14, fixture));
    }

    ~Core() { mpv_fingmi593_pcm_release(tap); }

    uint32_t epoch() const { return mpv_fingmi593_pcm_epoch(tap); }
    void pump(double wait) { clock.consume(p, *mpv_wait_event(p, wait)); }

    template <class Predicate>
    void waitFor(const char *name, const Predicate &condition) {
        const auto until = std::chrono::steady_clock::now() + 5s;
        while (!condition() && std::chrono::steady_clock::now() < until)
            pump(.012);
        if (!condition()) {
            std::cerr << name << " media state " << static_cast<int>(clock.state().phase)
                      << " position " << clock.state().positionMs << " err " << clock.state().error
                      << " epoch " << epoch() << " dropped " << mpv_fingmi593_pcm_dropped(tap) << '\n';
            std::exit(1);
        }
    }
};

static double frequency(const std::vector<float> &samples) {
    unsigned rises = 0;
    for (size_t i = 1; i < samples.size(); ++i)
        if (samples[i-1] <= 0 && samples[i] > 0) rises++;
    return static_cast<double>(rises) * 48000 / samples.size();
}

static std::vector<float> gather(Core &c, int wantedTrack, int wantedFormat, int minPacketMs,
                                 int startMs, int endMs, unsigned channels = 1) {
    std::vector<float> samples;
    int64_t previous = -1;
    const auto deadline = std::chrono::steady_clock::now() + 4s;
    mpv_fingmi593_pcm_packet packet{};
    while (previous < endMs * 1000 && std::chrono::steady_clock::now() < deadline) {
        c.pump(.005);
        const auto token = c.epoch();
        while (mpv_fingmi593_pcm_read(c.tap, token, &packet)) {
            assert(token == packet.epoch);
            assert(packet.playlist_entry == c.clock.trackPlaylistEntry());
            assert(packet.audio_track == wantedTrack && packet.format == static_cast<uint32_t>(wantedFormat));
            assert(packet.channels == channels && packet.rate == 48000 && packet.frames > 0);
            unsigned width = wantedFormat == FINGMI593_PCM_S16 ? 2 : 4;
            unsigned stride = width * channels;
            assert(packet.bytes == packet.frames * stride);
            int64_t duration = static_cast<int64_t>(packet.frames) * 1000000 / packet.rate;
            assert(packet.start_us >= minPacketMs * 1000 && packet.end_us > packet.start_us &&
                   packet.start_us >= previous - 2000 && std::llabs(packet.end_us - packet.start_us - duration) <= 2);
            previous = packet.end_us;
            for (unsigned i = 0; i < packet.frames; ++i) {
                const int64_t pts = packet.start_us + (packet.end_us - packet.start_us) * i / packet.frames;
                if (pts < startMs * 1000 || pts >= endMs * 1000) continue;
                float value;
                if (wantedFormat == FINGMI593_PCM_S16) {
                    int16_t raw = 0;
                    std::memcpy(&raw, packet.data + i*stride, width);
                    value = raw / 32768.0f;
                } else {
                    std::memcpy(&value, packet.data + i*stride, width);
                    if (channels == 2) {
                        float right;
                        std::memcpy(&right, packet.data + i*stride + width, width);
                        assert(std::abs(right - value) <= 0.0001f);
                    }
                }
                assert(std::isfinite(value));
                samples.push_back(value);
            }
        }
    }
    if (samples.size() < static_cast<size_t>((endMs - startMs) * 45)) {
        std::cerr << "missing samples in [" << startMs << "," << endMs << "] wanted track " << wantedTrack
                  << " lastPts=" << previous << " count=" << samples.size()
                  << " phase=" << static_cast<int>(c.clock.state().phase) << " coreMs=" << c.clock.state().positionMs
                  << " drops=" << mpv_fingmi593_pcm_dropped(c.tap) << '\n';
        std::exit(1);
    }
    return samples;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    Core a(argv[1], "s16");
    assert(mpv_fingmi593_pcm_enable(a.tap, 1));
    a.waitFor("initial media", [&] { return a.clock.state().phase == PlaybackPhase::Ready; });
    auto first = gather(a, 1, FINGMI593_PCM_S16, 190, 560, 710);
    assert(std::abs(frequency(first) - 503) <= 14);

    // Deliberately leave old samples queued; an exact seek must retire them.
    const auto beforeSeek = a.epoch();
    const auto extra = std::chrono::steady_clock::now() + 250ms;
    while (std::chrono::steady_clock::now() < extra) a.pump(.01);
    const auto seek = PlaybackClock::kFirstSeek + 1;
    assert(a.clock.seek(a.p, seek, 1630));
    a.waitFor("owned seek", [&] { return a.epoch() != beforeSeek &&
            a.clock.state().completedSeek == seek; });
    mpv_fingmi593_pcm_packet stale{};
    assert(!mpv_fingmi593_pcm_read(a.tap, beforeSeek, &stale) && stale.bytes == 0);
    auto later = gather(a, 1, FINGMI593_PCM_S16, 1600, 1680, 1825);
    assert(std::abs(frequency(later) - 733) <= 14);

    const auto beforeTrack = a.epoch();
    int64_t choice = 2;
    assert(mpv_set_property_async(a.p, 1100, "aid", MPV_FORMAT_INT64, &choice) >= 0);
    a.waitFor("track reset", [&] { return a.epoch() != beforeTrack &&
            a.clock.state().phase == PlaybackPhase::Ready; });
    assert(!mpv_fingmi593_pcm_read(a.tap, beforeTrack, &stale));
    auto track = gather(a, 2, FINGMI593_PCM_S16, 1600, 2040, 2220);
    assert(std::abs(frequency(track) - 997) <= 14);

    const auto secondSeek = seek + 1;
    assert(a.clock.seek(a.p, secondSeek, 2550));
    a.waitFor("audible track clip seek", [&] { return a.clock.state().completedSeek == secondSeek; });
    auto silent = gather(a, 2, FINGMI593_PCM_S16, 2520, 2620, 2750);
    for (float sample : silent) assert(std::abs(sample) < 0.001);

    const auto beforePause = a.epoch();
    assert(a.clock.pause(a.p, uint64_t{1} << 62, true));
    a.waitFor("pause cut", [&] { return a.clock.state().paused && a.epoch() != beforePause; });
    assert(!mpv_fingmi593_pcm_read(a.tap, beforePause, &stale));
    assert(!mpv_fingmi593_pcm_read(a.tap, a.epoch(), &stale));
    mpv_fingmi593_pcm_enable(a.tap, 0);
    for (int n = 0; n < 10; ++n) a.pump(.01);
    assert(!mpv_fingmi593_pcm_read(a.tap, a.epoch(), &stale));

    // A second mpv session has its own mailbox. Force real decoding well past
    // its capacity WITHOUT reading; EOF must still be reached.
    Core b(argv[1], "float", true);
    assert(a.tap != b.tap);
    assert(mpv_fingmi593_pcm_enable(b.tap, 1));
    const auto fixedA = a.epoch();
    b.waitFor("full queue still reaches EOF", [&] { return b.clock.state().phase == PlaybackPhase::Ended; });
    assert(mpv_fingmi593_pcm_dropped(b.tap) > 0);
    assert(a.epoch() == fixedA && !mpv_fingmi593_pcm_read(a.tap, a.epoch(), &stale));

    // Real float-format output from a separately timed owner.
    Core f(argv[1], "float", false, true);
    const auto disabled = f.epoch();
    f.waitFor("disabled at first", [&] { return f.clock.state().phase == PlaybackPhase::Ready; });
    assert(!mpv_fingmi593_pcm_read(f.tap, disabled, &stale));
    assert(mpv_fingmi593_pcm_enable(f.tap, 1));
    auto floatOutput = gather(f, 1, FINGMI593_PCM_F32, 190, 560, 710, 2);
    assert(std::abs(frequency(floatOutput) - 503) <= 15);
    const auto oldFile = f.clock.trackPlaylistEntry();
    const auto oldFileEpoch = f.epoch();
    assert(f.clock.load(f.p, 15, argv[1]));
    f.waitFor("replacement has different entry", [&] {
        return f.clock.state().phase == PlaybackPhase::Ready && f.clock.trackPlaylistEntry() != oldFile &&
            f.epoch() != oldFileEpoch;
    });
    assert(!mpv_fingmi593_pcm_read(f.tap, oldFileEpoch, &stale));
    auto replacement = gather(f, 1, FINGMI593_PCM_F32, 190, 570, 720, 2);
    assert(std::abs(frequency(replacement) - 503) <= 15);
    const auto beforeDestroy = f.epoch();
    f.handle.reset(); // The retained capture reference does not belong to MPContext.
    assert(f.epoch() == 0 && !mpv_fingmi593_pcm_enable(f.tap, 1));
    assert(!mpv_fingmi593_pcm_read(f.tap, beforeDestroy, &stale) && stale.bytes == 0);
    std::cout << "PASS: actual post-clip PTS, mono S16 and interleaved stereo F32; exact seek, different track, "
              << "real silence, no stale data; full ring drops " << mpv_fingmi593_pcm_dropped(b.tap)
              << " without blocking a separate session's EOF\n";
}
