// Real FFmpeg frames, no synthetic filters or external audio devices.
#include <cstdint>
#include "session-filter.h"
extern "C" {
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersink.h>
#include <libavfilter/buffersrc.h>
#include <libavutil/opt.h>
}
#include <cassert>
#include <cstdio>
#include <cstdlib>

static void check(int ret) {
    if (ret < 0) {
        char reason[256]{};
        av_strerror(ret, reason, sizeof reason);
        std::fprintf(stderr, "filter check: %s\n", reason);
        std::abort();
    }
}

static void audio(int channels, int mode, int balance, bool effects) {
    int fields[] = {channels, 48000, mode, effects ? -210 : 0, effects ? 150 : 0, balance,
                    effects ? 25 : 0, effects ? 1 : 0, 31, 50, 440, -60, 24000, 90};
    std::string chain;
    assert(fingmi593::tvAudioGraph(fields, effects ? 14 : 8, chain));
    if (!effects && !mode && !balance) { assert(chain.empty()); return; }
    if (effects) assert(chain.find("f=440:") != std::string::npos && chain.find("f=24000:") == std::string::npos);
    auto *graph = avfilter_graph_alloc();
    graph->nb_threads = 1;
    std::string expression = "abuffer=sample_rate=48000:sample_fmt=flt:time_base=1/48000:channel_layout="
            + std::to_string(channels) + "c," + chain + ",aformat=sample_fmts=flt,abuffersink";
    AVFilterInOut *in = nullptr, *out = nullptr;
    check(avfilter_graph_parse2(graph, expression.c_str(), &in, &out));
    assert(!in && !out);
    check(avfilter_graph_config(graph, nullptr));
    auto *start = graph->filters[0];
    AVFilterContext *end = nullptr;
    for (unsigned i = 0; i < graph->nb_filters; i++)
        if (std::strcmp(graph->filters[i]->filter->name, "abuffersink") == 0) end = graph->filters[i];
    assert(end);
    auto *frame = av_frame_alloc();
    frame->format = AV_SAMPLE_FMT_FLT;
    frame->nb_samples = 2048;
    frame->sample_rate = 48000;
    frame->pts = 0;
    av_channel_layout_default(&frame->ch_layout, channels);
    check(av_frame_get_buffer(frame, 0));
    float *data = reinterpret_cast<float*>(frame->data[0]);
    for (int i = 0; i < frame->nb_samples; ++i) {
        for (int ch = 0; ch < channels; ++ch)
            data[i*channels+ch] = ch == 0 ? 0.25f : 0;
    }
    check(av_buffersrc_add_frame(start, frame));
    check(av_buffersrc_add_frame(start, nullptr));
    int count = 0;
    while (true) {
        int ret = av_buffersink_get_frame(end, frame);
        if (ret == AVERROR_EOF) break;
        check(ret);
        int num = frame->ch_layout.nb_channels;
        assert((mode == 1 || mode == 2 ? 2 : channels) == num);
        auto *samples = reinterpret_cast<const float*>(frame->data[0]);
        for (int i = 0; i < frame->nb_samples; ++i) {
            float l = samples[i*num], r = samples[i*num+1];
            assert(std::isfinite(l) && std::isfinite(r));
            if (effects) continue;
            if (mode == 2) assert(std::abs(l-r) < 1e-5f && l > 0.01f);
            else if (mode == 3) assert(std::abs(l) < 1e-5f && std::abs(r - 0.25f) < 1e-5f);
            else if (balance == 100) assert(std::abs(l) < 1e-5f && std::abs(r) < 1e-5f);
            else assert(l > 0.01f && std::abs(r) < 1e-5f);
        }
        count += frame->nb_samples;
        av_frame_unref(frame);
    }
    assert(count == 2048);
    av_frame_free(&frame);
    avfilter_graph_free(&graph);
}

int main() {
    av_log_set_level(AV_LOG_ERROR);
    for (int channels : {2, 6, 8}) {
        for (int mode = 0; mode <= 3; ++mode) {
            audio(channels, mode, 0, true);
            audio(channels, mode, 0, false);
        }
        audio(channels, 0, 100, false);
    }
    int fps = 120;
    std::string command, expected;
    assert(!fingmi593::tvGraph(&fps, 1, true, 1, command, expected));
    assert(fingmi593::tvGraph(&fps, 1, true, 2, command, expected));
    assert(expected.find("format=dolbyvision=no,") == 0);
    std::puts("TV_MPV_FILTER 24 x 2048 FFmpeg PCM frames, 3 clear and 2 DV policy cases");
}
