/* Local EDL smoke; software-only output to an isolated synthetic WAV. */
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <mpv/client.h>
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>

static void require_ok(int rc, const char *label) {
    if (rc >= 0) return;
    fprintf(stderr, "%s: %s\n", label, mpv_error_string(rc));
    exit(1);
}

static void option(mpv_handle *mpv, const char *name, const char *value) {
    require_ok(mpv_set_option_string(mpv, name, value), name);
}

static double mono_time(void) {
    struct timespec ts;
    assert(clock_gettime(CLOCK_MONOTONIC, &ts) == 0);
    return ts.tv_sec + ts.tv_nsec / 1e9;
}

static int embedded_subtitle(const char *file) {
    mpv_handle *mpv = mpv_create();
    assert(mpv);
    option(mpv, "config", "no");
    option(mpv, "vo", "null");
    option(mpv, "ao", "null");
    option(mpv, "video", "no");
    option(mpv, "audio-display", "no");
    option(mpv, "sid", "1");
    option(mpv, "terminal", "no");
    require_ok(mpv_initialize(mpv), "initialize subtitle probe");
    const char *args[] = {"loadfile", file, "replace", NULL};
    require_ok(mpv_command_async(mpv, 1, args), "enqueue subtitle fixture");
    require_ok(mpv_observe_property(mpv, 2, "sub-text", MPV_FORMAT_STRING), "watch subtitle text");
    double final = mono_time() + 10.0;
    int loaded = 0, caption = 0, end = 0;
    while (!end && mono_time() < final) {
        mpv_event *event = mpv_wait_event(mpv, 0.08);
        if (event->event_id == MPV_EVENT_COMMAND_REPLY) require_ok(event->error, "load reply");
        if (event->event_id == MPV_EVENT_FILE_LOADED) loaded++;
        if (event->event_id == MPV_EVENT_END_FILE) {
            mpv_event_end_file *data = event->data;
            assert(data->reason == MPV_END_FILE_REASON_EOF);
            end = 1;
        }
        double seconds = 0.0;
        int clock_ready = mpv_get_property(mpv, "playback-time", MPV_FORMAT_DOUBLE, &seconds) >= 0;
        char *subtitle = mpv_get_property_string(mpv, "sub-text");
        if (clock_ready && subtitle && strcmp(subtitle, "synthetic embedded ASS") == 0 &&
            seconds >= 0.26 && seconds <= 0.69)
            caption = 1;
        if (subtitle) mpv_free(subtitle);
    }
    mpv_terminate_destroy(mpv);
    assert(loaded == 1 && end && caption);
    puts("PASS: embedded Matroska ASS selected and cue text observed on its timeline (no pixels tested)");
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 2) return embedded_subtitle(argv[1]);
    if (argc != 4) return 2;
    char input[8192];
    int count = snprintf(input, sizeof(input), "edl://%%%zu%%%s,0.15,0.60;%%%zu%%%s,0.10,0.60",
                         strlen(argv[1]), argv[1], strlen(argv[2]), argv[2]);
    assert(count > 0 && (size_t)count < sizeof(input));
    mpv_handle *mpv = mpv_create();
    assert(mpv);
    option(mpv, "config", "no");
    option(mpv, "vo", "null");
    option(mpv, "ao", "pcm");
    option(mpv, "ao-pcm-file", argv[3]);
    option(mpv, "ao-pcm-waveheader", "yes");
    option(mpv, "audio-format", "s16");
    option(mpv, "audio-samplerate", "48000");
    option(mpv, "audio-channels", "mono");
    option(mpv, "audio-display", "no");
    option(mpv, "video", "no");
    option(mpv, "terminal", "no");
    option(mpv, "keep-open", "no");
    require_ok(mpv_initialize(mpv), "initialize mpv");
    require_ok(mpv_request_log_messages(mpv, "warn"), "receive log");
    const char *args[] = {"loadfile", input, "replace", NULL};
    require_ok(mpv_command_async(mpv, 1, args), "enqueue load");
    int loaded = 0, ended = 0, reconfigured = 0;
    double final = mono_time() + 12.0;
    while (!ended && mono_time() < final) {
        mpv_event *event = mpv_wait_event(mpv, 0.25);
        switch (event->event_id) {
        case MPV_EVENT_COMMAND_REPLY:
            require_ok(event->error, "load reply");
            break;
        case MPV_EVENT_FILE_LOADED:
            loaded++;
            break;
        case MPV_EVENT_AUDIO_RECONFIG:
            reconfigured++;
            break;
        case MPV_EVENT_LOG_MESSAGE: {
            mpv_event_log_message *log = event->data;
            fprintf(stderr, "[%s:%s] %s", log->prefix, log->level, log->text);
            break;
        }
        case MPV_EVENT_END_FILE: {
            mpv_event_end_file *end = event->data;
            if (end->reason != MPV_END_FILE_REASON_EOF) {
                fprintf(stderr, "end reason %d, code %d\n", end->reason, end->error);
                exit(1);
            }
            ended = 1;
            break;
        }
        default:
            break;
        }
    }
    assert(loaded == 1 && ended && reconfigured >= 1);
    mpv_terminate_destroy(mpv);
    printf("MPV EDL decoded two segments; client API 0x%lx\n", mpv_client_api_version());
    int ass_demux = av_find_input_format("ass") != NULL;
    int ass_decode = avcodec_find_decoder(AV_CODEC_ID_ASS) != NULL;
    int srt_demux = av_find_input_format("srt") != NULL;
    int srt_decode = avcodec_find_decoder(AV_CODEC_ID_SUBRIP) != NULL;
    printf("Exact FFmpeg profile: ASS demux=%d decode=%d; SRT demux=%d decode=%d\n",
           ass_demux, ass_decode, srt_demux, srt_decode);
    return 0;
}
