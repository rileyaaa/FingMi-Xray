/* Isolated subtitle/display-time probe: not the 593 player or a JNI replacement. */
#include <errno.h>
#include <limits.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <ass/ass.h>
#include <libavutil/frame.h>
#include <libavutil/mathematics.h>
#include <libavutil/pixfmt.h>

typedef struct AssProbe AssProbe;
AssProbe *fingmi593_ass_open(const char *font, char *script, size_t script_size);
void fingmi593_ass_close(AssProbe *probe);
int fingmi593_ass_version(void);
int fingmi593_render_ass(AssProbe *probe, AVFrame *frame, AVRational time_base);

#ifndef FINGMI593_ASS_PROBE_MAIN
struct AssProbe {
    ASS_Library *library;
    ASS_Renderer *renderer;
    ASS_Track *track;
};

void fingmi593_ass_close(AssProbe *probe) {
    if (!probe) return;
    if (probe->track) ass_free_track(probe->track);
    if (probe->renderer) ass_renderer_done(probe->renderer);
    if (probe->library) ass_library_done(probe->library);
    free(probe);
}

AssProbe *fingmi593_ass_open(const char *font, char *script, size_t script_size) {
    if (!font || !script || !script_size) return NULL;
    AssProbe *probe = calloc(1, sizeof(*probe));
    if (!probe) return NULL;
    probe->library = ass_library_init();
    if (!probe->library) goto failed;
    probe->renderer = ass_renderer_init(probe->library);
    if (!probe->renderer) goto failed;
    ass_set_fonts(probe->renderer, font, "DejaVu Sans", ASS_FONTPROVIDER_NONE, NULL, 0);
    probe->track = ass_read_memory(probe->library, script, script_size, NULL);
    if (!probe->track) goto failed;
    return probe;
failed:
    fingmi593_ass_close(probe);
    return NULL;
}

int fingmi593_ass_version(void) {
    return ass_library_version();
}

int fingmi593_render_ass(AssProbe *probe, AVFrame *frame, AVRational time_base) {
    if (!probe || !frame || frame->format != AV_PIX_FMT_RGBA ||
        frame->width <= 0 || frame->width > INT_MAX / 4 || frame->height <= 0 ||
        !frame->data[0] || frame->linesize[0] < frame->width * 4 ||
        frame->pts == AV_NOPTS_VALUE || time_base.num <= 0 || time_base.den <= 0)
        return AVERROR(EINVAL);
    const int64_t timestamp = av_rescale_q(frame->pts, time_base, (AVRational){1, 1000});
    if (timestamp < 0) return AVERROR(EINVAL);
    ass_set_frame_size(probe->renderer, frame->width, frame->height);
    ASS_Image *image = ass_render_frame(probe->renderer, probe->track, timestamp, NULL);
    if (!image) return 0;
    int ready = av_frame_make_writable(frame);
    if (ready < 0) return ready;
    int blended = 0;
    for (; image; image = image->next) {
        if (!image->bitmap || image->w <= 0 || image->h <= 0 || image->stride < image->w)
            continue;
        int64_t left = image->dst_x, right = left + image->w;
        int64_t top = image->dst_y, bottom = top + image->h;
        if (right > frame->width) right = frame->width;
        if (bottom > frame->height) bottom = frame->height;
        if (left < 0) left = 0;
        if (top < 0) top = 0;
        const unsigned opacity = 255 - (image->color & 255);
        const unsigned rgb[] = { image->color >> 24, (image->color >> 16) & 255,
                                 (image->color >> 8) & 255 };
        for (int64_t y = top; y < bottom; y++) {
            const uint8_t *mask = image->bitmap + (size_t)(y - image->dst_y) * image->stride;
            uint8_t *row = frame->data[0] + (size_t)y * frame->linesize[0];
            for (int64_t x = left; x < right; x++) {
                unsigned alpha = (mask[x - image->dst_x] * opacity + 127) / 255;
                if (!alpha) continue;
                /* The fixture's video target is opaque RGBA, not a compositor surface. */
                uint8_t *dst = row + x * 4;
                for (int channel = 0; channel < 3; channel++)
                    dst[channel] = (dst[channel] * (255 - alpha) + rgb[channel] * alpha + 127) / 255;
                blended = 1;
            }
        }
    }
    return blended;
}

#else
#include <assert.h>
#include <stdio.h>

static AVFrame *new_frame(int64_t pts) {
    AVFrame *frame = av_frame_alloc();
    assert(frame);
    frame->width = 160;
    frame->height = 96;
    frame->format = AV_PIX_FMT_RGBA;
    frame->pts = pts;
    assert(av_frame_get_buffer(frame, 32) == 0);
    for (int y = 0; y < frame->height; y++) {
        uint8_t *row = frame->data[0] + (size_t)y * frame->linesize[0];
        for (int x = 0; x < frame->width * 4; x += 4) {
            row[x] = row[x + 1] = row[x + 2] = 0;
            row[x + 3] = 255;
        }
    }
    return frame;
}

static int painted_pixels(AVFrame *frame, int y0, int y1) {
    int count = 0;
    for (int y = y0; y < y1; y++) {
        const uint8_t *row = frame->data[0] + (size_t)y * frame->linesize[0];
        for (int x = 0; x < frame->width * 4; x += 4) {
            assert(row[x + 3] == 255);
            count += (row[x] || row[x + 1] || row[x + 2]);
        }
    }
    return count;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    char script[] =
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 160\nPlayResY: 96\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, "
        "Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Default,DejaVu Sans,18,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,"
        "0,0,0,0,100,100,0,0,1,0,0,2,0,0,0,1\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Dialogue: 0,0:00:00.40,0:00:00.80,Default,,0,0,0,,{\\an8\\pos(80,8)}FingMi\n"
        "Dialogue: 1,0:00:00.56,0:00:01.00,Default,,0,0,0,,{\\an2\\pos(80,90)}Subtitle\n";
    assert(fingmi593_ass_version() == 0x1705000);
    assert(!fingmi593_ass_open(NULL, script, sizeof(script) - 1));
    AssProbe *probe = fingmi593_ass_open(argv[1], script, sizeof(script) - 1);
    assert(probe);
    AVRational fps = { 1, 25 };
    int visible = 0;
    for (int i = 9; i <= 25; i++) {
        AVFrame *frame = new_frame(i);
        AVFrame *reference = av_frame_clone(frame);
        assert(reference);
        int first = i >= 10 && i < 20;
        int second = i >= 14 && i < 25;
        int a = fingmi593_render_ass(probe, frame, fps);
        assert(a == (first || second));
        assert((painted_pixels(frame, 0, 48) > 60) == first);
        assert((painted_pixels(frame, 48, 96) > 60) == second);
        assert(!painted_pixels(reference, 0, 96)); /* Copy-on-write must not alter other users. */
        visible += a;
        av_frame_free(&reference);
        av_frame_free(&frame);
    }
    AVFrame *frame = new_frame(AV_NOPTS_VALUE);
    assert(fingmi593_render_ass(probe, frame, fps) == AVERROR(EINVAL));
    frame->pts = 14;
    frame->format = AV_PIX_FMT_YUV420P;
    assert(fingmi593_render_ass(probe, frame, fps) == AVERROR(EINVAL));
    av_frame_free(&frame);
    fingmi593_ass_close(probe);
    printf("PASS: Libass %08x; %d active video frames; exact boundaries, overlap, no leaked writes\n",
           fingmi593_ass_version(), visible);
    return 0;
}
#endif
