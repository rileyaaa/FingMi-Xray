#include "MpvProbeConfig.h"
#include <cassert>
#include <chrono>
#include <cstring>
#include <iostream>
#include <memory>

using namespace std::chrono_literals;

int main(int argc, char **argv) {
    if (argc != 4 || (std::strcmp(argv[3], "1") && std::strcmp(argv[3], "2"))) return 2;
    const int64_t expectedAid = argv[3][0] - '0';
    std::unique_ptr<mpv_handle, decltype(&mpv_terminate_destroy)> player(mpv_create(), mpv_terminate_destroy);
    auto *mpv = player.get();
    assert(fingmi593::configureProbe(mpv, "null", fingmi593::verifiedScriptlessProducer, "pcm"));
    auto option = [&](const char *name, const char *value) { assert(mpv_set_option_string(mpv, name, value) >= 0); };
    option("video", "no");
    option("audio-display", "no");
    option("audio-samplerate", "48000");
    option("audio-format", "s16");
    option("audio-channels", "mono");
    option("audio-spdif", "");
    option("ao-pcm-file", argv[2]);
    option("ao-pcm-waveheader", "yes");
    option("aid", argv[3]);
    option("start", "0.200");
    option("end", "1.800");
    option("keep-open", "no");
    assert(mpv_initialize(mpv) >= 0);
    const char *args[] = {"loadfile", argv[1], "replace", nullptr};
    assert(mpv_command_async(mpv, 700, args) >= 0);
    bool accepted = false, restart = false, usedPcm = false, ended = false;
    const auto limit = std::chrono::steady_clock::now() + 10s;
    while (!ended && std::chrono::steady_clock::now() < limit) {
        auto *e = mpv_wait_event(mpv, 0.05);
        if (e->event_id == MPV_EVENT_COMMAND_REPLY && e->reply_userdata == 700) {
            assert(e->error >= 0);
            accepted = true;
        }
        if (e->event_id == MPV_EVENT_PLAYBACK_RESTART) restart = true;
        if (e->event_id == MPV_EVENT_AUDIO_RECONFIG || e->event_id == MPV_EVENT_PLAYBACK_RESTART) {
            char *ao = mpv_get_property_string(mpv, "current-ao");
            if (ao && std::strcmp(ao, "pcm") == 0) {
                int64_t aid = 0;
                assert(mpv_get_property(mpv, "aid", MPV_FORMAT_INT64, &aid) >= 0 && aid == expectedAid);
                usedPcm = true;
            }
            mpv_free(ao);
        }
        if (e->event_id == MPV_EVENT_END_FILE) {
            const auto *end = static_cast<const mpv_event_end_file *>(e->data);
            assert(end && end->reason == MPV_END_FILE_REASON_EOF);
            ended = true;
        }
    }
    // The PCM file sink is deliberately untimed. The verification script
    // proves media-relative timing from sample counts and tone windows, not
    // presentation timestamps, which are not exposed by this AO.
    if (!(accepted && restart && usedPcm && ended)) {
        std::cerr << "PCM receipt: accept=" << accepted << " restart=" << restart
                  << " sink=" << usedPcm << " eof=" << ended << '\n';
        return 1;
    }
    player.reset();
    std::cout << "PASS: MPV selected audio " << expectedAid << " and wrote its clipped decoded PCM\n";
}
