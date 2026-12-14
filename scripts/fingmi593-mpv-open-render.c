/* Local synthetic MPV decoded-video and subtitle compositor test. No Android surface. */
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdalign.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <mpv/client.h>
#include <mpv/render.h>
#include "media-source/decoder-mode.h"
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>

enum { WIDTH = 160, HEIGHT = 96 };

static void check(int value, const char *name) {
    if (value >= 0) return;
    fprintf(stderr, "%s: %s\n", name, mpv_error_string(value));
    exit(1);
}

static void opt(mpv_handle *player, const char *name, const char *value) {
    check(mpv_set_option_string(player, name, value), name);
}

static int64_t now_ms(void) {
    struct timespec t;
    assert(clock_gettime(CLOCK_MONOTONIC, &t) == 0);
    return t.tv_sec * INT64_C(1000) + t.tv_nsec / INT64_C(1000000);
}

static int decoder_mode;

static void inspect(const char *video, const char *subtitle, const char *label,
                    double position, int visible) {
    char start[32];
    assert(snprintf(start, sizeof(start), "%.2f", position) > 0);
    mpv_handle *player = mpv_create();
    assert(player);
    opt(player, "config", "no");
    opt(player, "terminal", "no");
    opt(player, "vo", "libmpv");
    opt(player, "ao", "null");
    opt(player, "pause", "yes");
    opt(player, "keep-open", "yes");
    opt(player, "start", start);
    opt(player, "hr-seek", "yes");
    opt(player, "osd-level", "0");
    opt(player, "sub-auto", "no");
    const int requires_track = strcmp(label, "control without subtitles") != 0;
    opt(player, "sid", requires_track ? "1" : "no");
    opt(player, "sub-visibility", "yes");
    opt(player, "sub-font", "DejaVu Sans");
    opt(player, "sub-font-size", "90");
    opt(player, "sub-color", "#FFFFFFFF");
    opt(player, "sub-pos", "93");
    assert(fingmi593_decoder_setup(player, decoder_mode));
    check(mpv_initialize(player), "initialize playback");
    assert(fingmi593_decoder_ready(player, decoder_mode));
    mpv_render_context *ctx = NULL;
    mpv_render_param make[] = {
        { MPV_RENDER_PARAM_API_TYPE, (void *)MPV_RENDER_API_TYPE_SW },
        { MPV_RENDER_PARAM_INVALID, NULL }
    };
    check(mpv_render_context_create(&ctx, player, make), "create software render context");
    check(mpv_request_log_messages(player, "warn"), "enable diagnostics");
    const char *load[] = { "loadfile", video, "replace", NULL };
    check(mpv_command_async(player, 1, load), "load fixture video");

    alignas(64) uint8_t pixels[WIDTH * HEIGHT * 4];
    int size[] = {WIDTH, HEIGHT};
    size_t stride = WIDTH * 4;
    int block = 0;
    mpv_render_param draw[] = {
        { MPV_RENDER_PARAM_SW_SIZE, size },
        { MPV_RENDER_PARAM_SW_FORMAT, "bgr0" },
        { MPV_RENDER_PARAM_SW_STRIDE, &stride },
        { MPV_RENDER_PARAM_SW_POINTER, pixels },
        { MPV_RENDER_PARAM_BLOCK_FOR_TARGET_TIME, &block },
        { MPV_RENDER_PARAM_INVALID, NULL }
    };
    int loaded = 0, drew = 0, red = 0, white = 0, expected_cue = 0;
    const char *cue = strstr(label, "SRT") ? "SRT pixel probe" : "ASS pixel probe";
    int64_t track_ready_at = subtitle ? INT64_MAX : 0;
    double time = -1;
    const int64_t until = now_ms() + 6000;
    while (now_ms() < until) {
        mpv_event *event = mpv_wait_event(player, 0.03);
        if (event->event_id == MPV_EVENT_COMMAND_REPLY) {
            check(event->error, event->reply_userdata == 2 ? "add subtitle reply" : "load reply");
            if (event->reply_userdata == 2) track_ready_at = now_ms() + 140;
        }
        if (event->event_id == MPV_EVENT_FILE_LOADED) {
            loaded++;
            if (subtitle) {
                const char *add[] = { "sub-add", subtitle, "select", NULL };
                check(mpv_command_async(player, 2, add), "add exact subtitle path");
            }
        }
        if (event->event_id == MPV_EVENT_LOG_MESSAGE) {
            const mpv_event_log_message *log = event->data;
            fprintf(stderr, "[%s] %s", log->prefix, log->text);
        }
        uint64_t changed = mpv_render_context_update(ctx);
        if (!(changed & MPV_RENDER_UPDATE_FRAME) && !loaded) continue;
        check(mpv_render_context_render(ctx, draw), "render a decoded frame");
        time = -1;
        (void)mpv_get_property(player, "time-pos", MPV_FORMAT_DOUBLE, &time);
        if (!loaded || time < position - 0.08 || time > position + 0.10 || now_ms() < track_ready_at) continue;
        if (requires_track) {
            char *sid = mpv_get_property_string(player, "sid");
            int selected = sid && strcmp(sid, "1") == 0;
            if (sid) mpv_free(sid);
            if (!selected) continue;
        }
        red = white = 0;
        for (int y=0; y<HEIGHT; y++) {
            for (int x=0; x<WIDTH; x++) {
                const uint8_t *p = pixels + y * stride + x * 4;
                if (y >= 8 && y < 35 && x >= 8 && x < 55 &&
                    p[2] > 160 && p[1] < 90 && p[0] < 90) red++;
                if (y >= 52 && p[0] > 220 && p[1] > 220 && p[2] > 220) white++;
            }
        }
        drew = 1;
        char *text = mpv_get_property_string(player, "sub-text");
        expected_cue = text && strcmp(text, cue) == 0;
        if (text) mpv_free(text);
        if (red > 100 && (visible ? white >= 20 && expected_cue : white == 0 && !expected_cue)) break;
    }
    printf("case %s at %.2f s: video %d red pixels, subtitle %d white pixels\n", label, time, red, white);
    fflush(stdout);
    mpv_render_context_free(ctx);
    mpv_terminate_destroy(player);
    assert(loaded == 1 && drew && red > 100 && (visible ? white >= 20 && expected_cue : white == 0 && !expected_cue));
}

int main(int argc, char **argv) {
    if (argc != 5 && argc != 6) return 2;
    assert(avcodec_find_decoder(AV_CODEC_ID_MPEG4));
    assert(av_find_input_format("ass") && avcodec_find_decoder(AV_CODEC_ID_ASS));
    assert(av_find_input_format("srt") && avcodec_find_decoder(AV_CODEC_ID_SUBRIP));
    inspect(argv[1], NULL, "control without subtitles", 0.48, 0);
    inspect(argv[2], NULL, "embedded ASS before", 0.12, 0);
    inspect(argv[2], NULL, "embedded ASS present", 0.48, 1);
    inspect(argv[2], NULL, "embedded ASS after", 0.92, 0);
    inspect(argv[1], argv[3], "external ASS before", 0.12, 0);
    inspect(argv[1], argv[3], "external ASS present", 0.48, 1);
    inspect(argv[1], argv[3], "external ASS after", 0.92, 0);
    inspect(argv[1], argv[4], "external SRT before", 0.12, 0);
    inspect(argv[1], argv[4], "external SRT present", 0.48, 1);
    inspect(argv[1], argv[4], "external SRT after", 0.92, 0);
    if (argc == 6) {
        for (decoder_mode = 0; decoder_mode < 3; decoder_mode++) {
            printf("H264 request %s, Linux software fallback: ", fingmi593_decoder_name(decoder_mode));
            inspect(argv[5], NULL, "control without subtitles", 0.48, 0);
        }
    }
    puts("PASS: decoded MPEG-4 video and embedded/external subtitle pixels");
    return 0;
}
