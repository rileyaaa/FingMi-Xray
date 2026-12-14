/*
 * Optional per-decoder FFmpeg motion compensation. The source owns the demux
 * timeline; filter timestamps start at zero at each seek, discontinuity or
 * shape change. No synthetic tail after the final real presentation time.
 */
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersrc.h>
#include <libavfilter/buffersink.h>
#include <libavutil/mathematics.h>
#include <stdio.h>

typedef struct {
    AVFilterGraph *graph;
    AVFilterContext *source, *sink;
    AVFrame *last;
    int rate, cap, padded;
    int64_t origin;
} TvMotion;

static void motion_clear(TvMotion *m) {
    avfilter_graph_free(&m->graph);
    av_frame_free(&m->last);
    *m = (TvMotion){0};
}

static int motion_open(TvMotion *m, AVFrame *f, int rate, int cap) {
    m->graph = avfilter_graph_alloc();
    m->last = av_frame_alloc();
    if (!m->graph || !m->last) return AVERROR(ENOMEM);
    m->graph->nb_threads = 2;
    m->rate = rate;
    m->cap = cap;
    m->origin = f->best_effort_timestamp;
    char args[192];
    AVFilterContext *prev, *effect;
    snprintf(args, sizeof(args), "video_size=%dx%d:pix_fmt=%d:time_base=1/1000000:pixel_aspect=1/1",
             f->width, f->height, f->format);
    int status = avfilter_graph_create_filter(&m->source, avfilter_get_by_name("buffer"), "src", args, NULL, m->graph);
    if (status < 0) return status;
    prev = m->source;
    if (f->height > cap || f->width > cap * 2) {
        int height = f->height > cap ? cap : f->height;
        int width = (int)av_rescale(f->width, height, f->height);
        if (width > cap * 2) {
            width = cap * 2;
            height = (int)av_rescale(f->height, width, f->width);
        }
        if (width < 32 || height < 32) return AVERROR(EINVAL);
        snprintf(args, sizeof(args), "w=%d:h=%d:flags=bilinear", width & ~1, height & ~1);
        status = avfilter_graph_create_filter(&prev, avfilter_get_by_name("scale"), "resize", args, NULL, m->graph);
        if (status < 0 || (status = avfilter_link(m->source, 0, prev, 0)) < 0) return status;
    }
    snprintf(args, sizeof(args), "fps=%d:mi_mode=mci", rate);
    status = avfilter_graph_create_filter(&effect, avfilter_get_by_name("minterpolate"), "motion", args, NULL, m->graph);
    if (status < 0 || (status = avfilter_link(prev, 0, effect, 0)) < 0) return status;
    status = avfilter_graph_create_filter(&m->sink, avfilter_get_by_name("buffersink"), "sink", NULL, NULL, m->graph);
    if (status < 0 || (status = avfilter_link(effect, 0, m->sink, 0)) < 0) return status;
    return avfilter_graph_config(m->graph, NULL);
}

static int motion_receive(TvMotion *m, AVCodecContext *codec, AVFrame *f, int rate, int cap) {
    if ((rate != 0 && rate != 60 && rate != 120) || cap < 32 || cap > 1080) return AVERROR(EINVAL);
    if (m->graph && (rate != m->rate || cap != m->cap)) motion_clear(m);
    if (!rate) return avcodec_receive_frame(codec, f);
    for (;;) {
        if (m->graph) {
            int status = av_buffersink_get_frame(m->sink, f);
            if (status == 0) {
                int64_t relative = av_rescale_q(f->pts, av_buffersink_get_time_base(m->sink), AV_TIME_BASE_Q);
                if (relative < 0 || relative > m->last->pts) {
                    av_frame_unref(f);
                    continue;
                }
                f->pts = f->best_effort_timestamp = m->origin + relative;
                return 0;
            }
            if (status != AVERROR(EAGAIN)) return status;
        }
        int status = avcodec_receive_frame(codec, f);
        if (status == AVERROR_EOF && m->graph && !m->padded) {
            // minterpolate needs look-ahead. A duplicate is only context for
            // the last interval; never emit it or extend stream duration.
            AVFrame *pad = av_frame_clone(m->last);
            if (!pad) return AVERROR(ENOMEM);
            pad->pts += 40000;
            status = av_buffersrc_add_frame_flags(m->source, pad, 0);
            av_frame_free(&pad);
            if (status < 0) return status;
            m->padded = 1;
            status = av_buffersrc_add_frame_flags(m->source, NULL, 0);
            if (status < 0) return status;
            continue;
        }
        if (status < 0) return status;
        int64_t pts = f->best_effort_timestamp;
        if (pts == AV_NOPTS_VALUE) return AVERROR_INVALIDDATA;
        if (f->width < 32 || f->height < 32) {
            motion_clear(m);
            return 0; // Unsupported thumbnail: preserve original, never lose playback.
        }
        if (m->graph) {
            AVFrame *last = m->last;
            int64_t previous = m->origin + last->pts;
            if (f->width != last->width || f->height != last->height || f->format != last->format ||
                pts <= previous || (uint64_t)pts - (uint64_t)previous > 250000) motion_clear(m);
        }
        if (!m->graph && (status = motion_open(m, f, rate, cap)) < 0) {
            motion_clear(m);
            return status;
        }
        f->pts = pts - m->origin;
        av_frame_unref(m->last);
        av_frame_move_ref(m->last, f);
        status = av_buffersrc_add_frame_flags(m->source, m->last, AV_BUFFERSRC_FLAG_KEEP_REF);
        if (status < 0) return status;
    }
}
