/*
 * SPDX-License-Identifier: GPL-3.0-only
 * Real host libass consumer of the Java-generated Fontconfig file.
 * This is not Android JNI, a PlayerView or a dual-track controller.
 */
#define _GNU_SOURCE
#include "ass.h"
#include <dlfcn.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { WIDTH = 640, HEIGHT = 360 };

typedef struct {
    const char *first;
    const char *second;
    unsigned font_hits;
} Probe;

typedef struct {
    unsigned long pixels;
    int top;
    int bottom;
    unsigned font_hits;
} Result;

static void require(int ok, const char *message) {
    if (!ok) {
        fprintf(stderr, "LIBASS_HOST_RENDER_FAILED %s\n", message);
        exit(1);
    }
}

static void message(int level, const char *format, va_list args, void *data) {
    (void)level;
    Probe *probe = data;
    char text[4096];
    int size = vsnprintf(text, sizeof(text), format, args);
    if (size >= 0 && (size_t)size < sizeof(text) &&
        strstr(text, "fontselect:") &&
        (strstr(text, probe->first) || strstr(text, probe->second)))
        probe->font_hits++;
}

static Result measure(ASS_Image *image) {
    Result result = {0, HEIGHT, -1, 0};
    unsigned count = 0;
    for (; image; image = image->next) {
        require(++count <= 4096, "image list bound");
        if (image->w == 0 || image->h == 0)
            continue;
        require(image->w > 0 && image->h > 0 &&
                image->w <= WIDTH && image->h <= HEIGHT &&
                image->stride >= image->w && image->stride <= WIDTH * 4 &&
                image->dst_x >= 0 && image->dst_y >= 0 &&
                image->dst_x <= WIDTH - image->w &&
                image->dst_y <= HEIGHT - image->h && image->bitmap,
                "invalid image geometry");
        if ((image->color & 0xffu) == 0xffu)
            continue;
        for (int y = 0; y < image->h; y++) {
            const unsigned char *row = image->bitmap + (size_t)y * image->stride;
            for (int x = 0; x < image->w; x++) {
                if (!row[x])
                    continue;
                int py = image->dst_y + y;
                result.pixels++;
                if (py < result.top) result.top = py;
                if (py > result.bottom) result.bottom = py;
            }
        }
    }
    return result;
}

static Result render(const char *config, const char *family,
                     const char *first, const char *second, int position) {
    Probe probe = {first, second, 0};
    ASS_Library *library = ass_library_init();
    require(library != NULL, "library init");
    ass_set_message_cb(library, message, &probe);
    ass_set_extract_fonts(library, 1);
    ASS_Renderer *renderer = ass_renderer_init(library);
    require(renderer != NULL, "renderer init");
    ass_set_frame_size(renderer, WIDTH, HEIGHT);
    ass_set_storage_size(renderer, WIDTH, HEIGHT);
    // Same provider/config argument path as the author's fixed media3ass.c.
    ass_set_fonts(renderer, NULL, family, ASS_FONTPROVIDER_AUTODETECT, config, 1);
    char script[4096];
    int size = snprintf(script, sizeof(script),
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,%s,36,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,"
        "0,0,0,0,100,100,0,0,1,0,0,2,0,0,0,1\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,{\\an5\\pos(320,%d)}Font probe 123\n",
        family, position);
    require(size > 0 && (size_t)size < sizeof(script), "script bound");
    ASS_Track *track = ass_read_memory(library, script, (size_t)size, "UTF-8");
    require(track != NULL, "track init");
    Result result = measure(ass_render_frame(renderer, track, 1000, NULL));
    result.font_hits = probe.font_hits;
    require(measure(ass_render_frame(renderer, track, 2500, NULL)).pixels == 0,
            "expired event still visible");
    ass_free_track(track);
    ass_renderer_done(renderer);
    ass_library_done(library);
    return result;
}

int main(int argc, char **argv) {
    require(argc == 7, "usage: config empty family fixture1 fixture2 libass");
    Dl_info info;
    char loaded[PATH_MAX], expected[PATH_MAX];
    require(dladdr((void *)ass_library_init, &info) && info.dli_fname &&
            realpath(info.dli_fname, loaded) && realpath(argv[6], expected) &&
            !strcmp(loaded, expected), "loaded library identity");
    unsigned version = (unsigned)ass_library_version();
    require(version >= 0x01700000u && version < 0x01800000u, "host ABI version");
    Result top = render(argv[1], argv[3], argv[4], argv[5], 70);
    Result bottom = render(argv[1], argv[3], argv[4], argv[5], 290);
    Result empty = render(argv[2], argv[3], argv[4], argv[5], 290);
    printf("LIBASS_HOST_ACTUAL_RASTER version=%08x top=%lu/%d/%d/%u bottom=%lu/%d/%d/%u empty=%lu/%u\n",
           version, top.pixels, top.top, top.bottom, top.font_hits,
           bottom.pixels, bottom.top, bottom.bottom, bottom.font_hits,
           empty.pixels, empty.font_hits);
    require(top.pixels > 0 && bottom.pixels > 0 &&
            top.font_hits > 0 && bottom.font_hits > 0 &&
            top.bottom < HEIGHT / 2 && bottom.top > HEIGHT / 2 &&
            top.bottom < bottom.top && empty.pixels == 0 && empty.font_hits == 0,
            "font selection, position separation or missing-font negative");
    puts("PASS_LIBASS_HOST_REAL_FONTCONFIG_RASTER_TWO_CONTEXTS_EMPTY_NEGATIVE");
    return 0;
}
