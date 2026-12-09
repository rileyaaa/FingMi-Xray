#include "MpvPlaybackClock.h"
#include "MpvProbeConfig.h"
#include <cassert>
#include <chrono>
#include <functional>
#include <iostream>
#include <memory>
#include <string>

using namespace std::chrono_literals;
using fingmi593::PlaybackClock;
using fingmi593::PlaybackPhase;

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    std::unique_ptr<mpv_handle, decltype(&mpv_terminate_destroy)> player(mpv_create(), mpv_terminate_destroy);
    assert(player);
    assert(!fingmi593::configureProbe(player.get(), "null", false));
    assert(fingmi593::configureProbe(player.get(), "null", fingmi593::verifiedScriptlessProducer));
    assert(mpv_set_option_string(player.get(), "keep-open", "no") >= 0);
    assert(mpv_initialize(player.get()) >= 0);
    PlaybackClock wire;
    assert(wire.observe(player.get()));
    int64_t entry = 0;
    int64_t previousEntry = 0;
    unsigned commandReplies = 0, sawSeek = 0, restarts = 0;
    uint64_t firstCompleted = 0;
    auto pump = [&](double delay) {
        auto *e = mpv_wait_event(player.get(), delay);
        if (e->event_id == MPV_EVENT_START_FILE) {
            const auto *f = static_cast<const mpv_event_start_file *>(e->data);
            assert(f && f->playlist_entry_id > 0);
            entry = f->playlist_entry_id;
        }
        if (e->event_id == MPV_EVENT_COMMAND_REPLY && e->reply_userdata >= PlaybackClock::kFirstSeek &&
            e->reply_userdata < PlaybackClock::kFirstSeek + 100)
            commandReplies++;
        if (e->event_id == MPV_EVENT_SEEK) sawSeek++;
        if (e->event_id == MPV_EVENT_PLAYBACK_RESTART) restarts++;
        wire.consume(player.get(), *e);
        if (!firstCompleted) firstCompleted = wire.state().completedSeek;
    };
    auto until = [&](const char *label, const std::function<bool()> &test, auto timeout) {
        const auto deadline = std::chrono::steady_clock::now() + timeout;
        while (!test() && std::chrono::steady_clock::now() < deadline) pump(0.02);
        if (!test()) {
            const auto &s = wire.state();
            std::cerr << "FAIL " << label << " phase=" << static_cast<int>(s.phase)
                      << " position=" << s.positionMs << " duration=" << s.durationMs
                      << " pause=" << s.paused << " error=" << s.error
                      << " seek=" << s.completedSeek << " rejected=" << s.rejectedSeek
                      << " pause receipt=" << s.completedPause << " reject=" << s.rejectedPause
                      << " command replies=" << commandReplies << ", seek events=" << sawSeek
                      << ", restart events=" << restarts << std::endl;
            std::exit(1);
        }
    };
    auto forTime = [&](auto time) {
        const auto deadline = std::chrono::steady_clock::now() + time;
        while (std::chrono::steady_clock::now() < deadline) pump(0.02);
    };
    auto pause = [&](bool yes, uint64_t id) {
        assert(wire.pause(player.get(), id, yes));
        until(yes ? "pause" : "resume", [&] { return wire.state().paused == yes && wire.state().completedPause == id; }, 2s);
    };
    auto phase = [&] { return wire.state().phase; };
    auto position = [&] { return wire.state().positionMs; };

    assert(wire.load(player.get(), 10, argv[1]));
    assert(phase() == PlaybackPhase::Buffering && position() == -1);
    until("load video and clock", [&] { return phase() == PlaybackPhase::Ready &&
         position() >= 240 && wire.state().durationMs > 4700 && !wire.state().paused; }, 5s);
    previousEntry = entry;
    pause(true, PlaybackClock::kFirstSeek + 100);
    forTime(160ms);
    const int64_t pausedPosition = position();
    forTime(280ms);
    assert(std::llabs(position() - pausedPosition) <= 60);
    pause(false, PlaybackClock::kFirstSeek + 101);
    until("real resumed clock", [&] { return position() >= pausedPosition + 160; }, 3s);
    const auto obsoletePause = PlaybackClock::kFirstSeek + 102;
    const auto latestPause = obsoletePause + 1;
    assert(wire.pause(player.get(), obsoletePause, false));
    assert(wire.pause(player.get(), latestPause, true));
    assert(wire.state().completedPause != latestPause);
    until("last real pause only", [&] { return wire.state().paused &&
            wire.state().completedPause == latestPause; }, 2s);
    assert(!wire.pause(player.get(), obsoletePause, false));

    const auto discarded = PlaybackClock::kFirstSeek + 10;
    const auto expected = discarded + 1;
    assert(wire.seek(player.get(), discarded, 700));
    assert(wire.seek(player.get(), expected, 2100));
    assert(wire.isSeeking() && wire.state().completedSeek == 0);
    assert(phase() == PlaybackPhase::Buffering); // Command submission alone cannot seek-complete.
    until("coalesced exact seek", [&] { return !wire.isSeeking() && wire.state().completedSeek == expected; }, 5s);
    assert(firstCompleted == expected && commandReplies >= 2 && sawSeek >= 2 && restarts >= 3);
    const int64_t landed = position();
    assert(std::llabs(landed - 2100) <= 120);
    forTime(120ms);
    assert(std::llabs(position() - landed) <= 60); // Seek did not accidentally resume.
    assert(!wire.seek(player.get(), discarded, 3500));

    pause(false, PlaybackClock::kFirstSeek + 104);
    assert(wire.seek(player.get(), expected + 1, 4400));
    until("final exact seek", [&] { return !wire.isSeeking() && wire.state().completedSeek == expected + 1; }, 4s);
    until("real natural EOF", [&] { return phase() == PlaybackPhase::Ended; }, 4s);
    assert(wire.state().error == 0);

    assert(wire.load(player.get(), 11, argv[2])); // Corrupt, locally generated file.
    until("actual native failure", [&] { return phase() == PlaybackPhase::Error; }, 4s);
    assert(wire.state().error < 0 && wire.state().media == 11);
    assert(wire.load(player.get(), 12, argv[1]));
    until("new media generation", [&] { return phase() == PlaybackPhase::Ready && position() >= 200; }, 5s);
    assert(!wire.state().paused && wire.state().error == 0 && wire.state().completedSeek == 0);
    assert(entry != previousEntry);
    assert(!wire.seek(player.get(), expected, 1900)); // Old command token cannot be reused.
    mpv_event_end_file old{};
    old.reason = MPV_END_FILE_REASON_EOF;
    old.playlist_entry_id = previousEntry;
    wire.consume(player.get(), {MPV_EVENT_END_FILE, 0, 0, &old});
    assert(phase() == PlaybackPhase::Ready && wire.state().media == 12);
    const char *stop[] = {"stop", nullptr};
    assert(mpv_command_async(player.get(), PlaybackClock::kFirstSeek + 104, stop) == 0);
    until("stop is not EOF", [&] { return phase() == PlaybackPhase::Idle; }, 4s);
    std::cout << "PASS: real MPV clock paused at " << pausedPosition << " ms then resumed; "
              << "last matching exact seek reached " << landed << " ms; EOF/error/stale/stop separated\n";
}
