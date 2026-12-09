#include "MpvProbeConfig.h"
#include "MpvTrackCatalog.h"
#include <cassert>
#include <chrono>
#include <fstream>
#include <iostream>
#include <memory>

using namespace std::chrono_literals;
using namespace fingmi593;

int main(int argc, char **argv) {
    if (argc != 5) return 2;
    std::unique_ptr<mpv_handle, decltype(&mpv_terminate_destroy)> player(mpv_create(), mpv_terminate_destroy);
    auto *mpv = player.get();
    assert(configureProbe(mpv, "null", verifiedScriptlessProducer));
    assert(mpv_set_option_string(mpv, "pause", "yes") >= 0);
    assert(mpv_initialize(mpv) >= 0);
    PlaybackClock clock;
    MpvTrackCatalog catalog;
    assert(clock.observe(mpv) && catalog.observe(mpv));
    int propertyReplies = 0;
    bool audioAcknowledged = false, captionAcknowledged = false;

    auto until = [&](const auto &test, const char *name) {
        const auto limit = std::chrono::steady_clock::now() + 4s;
        while (!test() && std::chrono::steady_clock::now() < limit) {
            const auto *e = mpv_wait_event(mpv, 0.04);
            clock.consume(mpv, *e);
            catalog.consume(mpv, clock, *e);
            if (e->event_id == MPV_EVENT_SET_PROPERTY_REPLY) {
                if (e->reply_userdata == 900) audioAcknowledged = e->error >= 0;
                if (e->reply_userdata == 901) captionAcknowledged = e->error >= 0;
                propertyReplies++;
            }
            catalog.refresh(mpv, clock);
        }
        if (!test()) {
            std::cerr << name << ": phase " << static_cast<int>(clock.state().phase)
                      << ", entry " << clock.trackPlaylistEntry()
                      << ", count " << catalog.state().entries.size()
                      << ", property replies " << propertyReplies << '\n';
            for (const auto &track : catalog.state().entries)
                std::cerr << static_cast<int>(track.type) << ':' << track.id << ' ' << track.language
                          << ' ' << track.codec << ' ' << track.flags << ' ' << track.title << '\n';
            std::exit(1);
        }
    };

    constexpr auto audio = FixtureTrackType::Audio, sub = FixtureTrackType::Subtitle;
    auto track = [&](FixtureTrackType type, int id) -> const FixtureTrack & {
        auto *found = catalog.state().find(type, id);
        assert(found);
        return *found;
    };

    assert(clock.load(mpv, 15, argv[1]));
    until([&] { return clock.state().phase == PlaybackPhase::Ready && catalog.state().entries.size() == 5; },
          "initial five embedded tracks");
    assert(catalog.state().media == 15);
    assert(track(audio, 1).codec == "pcm_s16le" && track(audio, 1).language == "eng" &&
           track(audio, 1).title == "Audio English" && track(audio, 1).sampleRate == 48000 &&
           track(audio, 1).channels == 1 && track(audio, 1).selected());
    assert(track(audio, 2).codec == "pcm_s16le" && track(audio, 2).language == "jpn" &&
           track(audio, 2).title == "音軌 日本語" && track(audio, 2).sampleRate == 44100 &&
           !track(audio, 2).selected());
    assert(track(sub, 1).codec == "ass" && track(sub, 1).language == "zho" && track(sub, 1).selected());
    assert(track(sub, 2).codec == "subrip" && track(sub, 2).language == "eng" && !track(sub, 2).selected());

    auto writeCatalog = [&](const char *destination) {
        const auto bytes = catalog.state().bytes();
        std::ofstream wire(destination, std::ios::binary);
        wire.write(reinterpret_cast<const char *>(bytes.data()), static_cast<std::streamsize>(bytes.size()));
        assert(wire.good());
    };
    writeCatalog(argv[3]);
    const auto initial = catalog.state().revision;
    assert(!catalog.select(mpv, clock, 14, 899, audio, 2));
    assert(!catalog.select(mpv, clock, 15, 899, sub, 99));
    assert(!catalog.select(mpv, clock, 15, 899, FixtureTrackType::Video, 1));
    assert(catalog.select(mpv, clock, 15, 900, audio, 2));
    assert(!track(audio, 2).selected());
    until([&] { return audioAcknowledged && track(audio, 2).selected(); }, "native aid=2 property and selection");
    assert(!track(audio, 1).selected() && track(sub, 1).selected() &&
           catalog.state().revision > initial);
    const auto second = catalog.state().revision;
    assert(catalog.select(mpv, clock, 15, 901, sub, 2));
    assert(!track(sub, 2).selected());
    until([&] { return captionAcknowledged && track(sub, 2).selected(); }, "native sid=2 property and selection");
    assert(!track(sub, 1).selected() && track(audio, 2).selected() &&
           catalog.state().revision > second);

    writeCatalog(argv[4]);

    assert(clock.load(mpv, 16, argv[2]));
    catalog.refresh(mpv, clock);
    assert(catalog.state().media == 16 && catalog.state().entries.empty());
    assert(!catalog.select(mpv, clock, 15, 902, audio, 2));
    until([&] { return clock.state().phase == PlaybackPhase::Ready && catalog.state().entries.size() == 4; },
          "replacement catalog and audio");
    assert(catalog.state().media == 16 && track(audio, 1).language == "fra" && track(audio, 1).selected() &&
           !catalog.state().find(audio, 2));
    mpv_event old{MPV_EVENT_PROPERTY_CHANGE, 0, MpvTrackCatalog::kObserveTracks, nullptr};
    const auto replacement = catalog.state().revision;
    catalog.consume(mpv, clock, old);
    catalog.refresh(mpv, clock); // Even a late unkeyed event only reads the current playlist.
    const auto finish = std::chrono::steady_clock::now() + 160ms;
    while (std::chrono::steady_clock::now() < finish) {
        const auto *e = mpv_wait_event(mpv, 0.01);
        clock.consume(mpv, *e);
        catalog.consume(mpv, clock, *e);
        catalog.refresh(mpv, clock);
    }
    assert(catalog.state().revision == replacement && track(audio, 1).language == "fra");
    assert(!catalog.select(mpv, clock, 15, 903, audio, 1)); // Same ID, wrong file.
    std::cout << "PASS: real libmpv tracks (2 audio / 2 subtitles), exact aid/sid selection, raw UTF-8 and fresh media under stale notices\n";
}
