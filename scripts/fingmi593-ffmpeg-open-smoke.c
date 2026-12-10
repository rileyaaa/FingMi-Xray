/* Synthetic localhost-free FFmpeg integration probe. It is not the FingMi player. */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <libavcodec/avcodec.h>
#include <libavfilter/avfilter.h>
#include <libavfilter/buffersink.h>
#include <libavfilter/buffersrc.h>
#include <libavformat/avformat.h>
#include <libavutil/avutil.h>
#include <libavutil/channel_layout.h>
#include <libswresample/swresample.h>

static void check(int value, const char *operation) {
    if (value < 0) {
        char err[AV_ERROR_MAX_STRING_SIZE];
        av_strerror(value, err, sizeof(err));
        fprintf(stderr, "%s: %s\n", operation, err);
        exit(1);
    }
}

static void accumulate(AVCodecContext *decoder, AVFrame *frame, SwrContext **swr,
                       int *samples, uint64_t *energy) {
    for (;;) {
        int r = avcodec_receive_frame(decoder, frame);
        if (r == AVERROR(EAGAIN) || r == AVERROR_EOF) return;
        check(r, "receive_frame");
        assert(frame->sample_rate == 48000 && frame->nb_samples > 0);
        if (!*swr) {
            AVChannelLayout out = AV_CHANNEL_LAYOUT_MONO;
            check(swr_alloc_set_opts2(swr, &out, AV_SAMPLE_FMT_S16, 48000,
                                      &frame->ch_layout, frame->format, frame->sample_rate,
                                      0, NULL), "swr_alloc_set_opts2");
            check(swr_init(*swr), "swr_init");
        }
        int16_t pcm[8192];
        uint8_t *dst = (uint8_t *)pcm;
        int count = swr_convert(*swr, &dst, (int)(sizeof(pcm) / sizeof(pcm[0])),
                                (const uint8_t **)frame->extended_data, frame->nb_samples);
        check(count, "swr_convert");
        for (int i = 0; i < count; i++) *energy += (uint64_t)abs((int)pcm[i]);
        *samples += count;
        av_frame_unref(frame);
    }
}

static void audio(const char *file, const char *codec_name) {
    AVFormatContext *format = NULL;
    AVDictionary *opts = NULL;
    av_dict_set(&opts, "protocol_whitelist", "file", 0);
    check(avformat_open_input(&format, file, NULL, &opts), "open fixture");
    av_dict_free(&opts);
    check(avformat_find_stream_info(format, NULL), "find stream info");
    const AVCodec *codec = NULL;
    int stream = av_find_best_stream(format, AVMEDIA_TYPE_AUDIO, -1, -1, &codec, 0);
    check(stream, "find audio");
    assert(codec && strcmp(codec->name, codec_name) == 0);
    AVCodecContext *decoder = avcodec_alloc_context3(codec);
    AVPacket *packet = av_packet_alloc();
    AVFrame *frame = av_frame_alloc();
    assert(decoder && packet && frame);
    check(avcodec_parameters_to_context(decoder, format->streams[stream]->codecpar),
          "copy codec parameters");
    check(avcodec_open2(decoder, codec, NULL), "open decoder");
    SwrContext *swr = NULL;
    int samples = 0;
    uint64_t energy = 0;
    int r;
    while ((r = av_read_frame(format, packet)) >= 0) {
        if (packet->stream_index == stream) {
            check(avcodec_send_packet(decoder, packet), "send packet");
            accumulate(decoder, frame, &swr, &samples, &energy);
        }
        av_packet_unref(packet);
    }
    if (r != AVERROR_EOF) check(r, "read packet");
    check(avcodec_send_packet(decoder, NULL), "flush decoder");
    accumulate(decoder, frame, &swr, &samples, &energy);
    assert(samples >= 11520 && samples <= 15000 && energy >= 4000000);
    printf("audio: %s, %d frames @48 kHz, nonsilent decoded PCM\n", codec->name, samples);
    swr_free(&swr);
    av_frame_free(&frame);
    av_packet_free(&packet);
    avcodec_free_context(&decoder);
    avformat_close_input(&format);
}


/* Match the real MPV path: write compressed AC-3 to FFmpeg's SPDIF muxer.
 * The generated 0.25-second, 48 kHz AC-3 test file has eight 1,536-sample frames. */
static void spdif(const char *file) {
    enum { frame_bytes = 768, frame_count = 8, burst_bytes = 6144 };
    AVFormatContext *input = NULL, *output = NULL;
    AVPacket *packet = av_packet_alloc();
    uint8_t compressed[frame_count][frame_bytes];
    uint8_t *bursts = NULL;
    assert(packet);
    check(avformat_open_input(&input, file, av_find_input_format("ac3"), NULL), "open AC-3");
    check(avformat_find_stream_info(input, NULL), "AC-3 stream info");
    int stream = av_find_best_stream(input, AVMEDIA_TYPE_AUDIO, -1, -1, NULL, 0);
    check(stream, "find AC-3 stream");
    AVStream *source = input->streams[stream];
    assert(source->codecpar->codec_id == AV_CODEC_ID_AC3 && source->codecpar->sample_rate == 48000);
    check(avformat_alloc_output_context2(&output, NULL, "spdif", NULL), "create IEC 61937 muxer");
    AVStream *sink = avformat_new_stream(output, NULL);
    assert(sink);
    check(avcodec_parameters_copy(sink->codecpar, source->codecpar), "copy AC-3 parameters");
    sink->time_base = source->time_base;
    check(avio_open_dyn_buf(&output->pb), "allocate IEC 61937 output");
    check(avformat_write_header(output, NULL), "write IEC 61937 header");
    unsigned frames = 0;
    const AVRational samples = {1, 48000};
    int r;
    while ((r = av_read_frame(input, packet)) >= 0) {
        if (packet->stream_index == stream) {
            assert(frames < frame_count && packet->size == frame_bytes);
            assert(av_rescale_q(packet->pts, source->time_base, samples) == 1536 * frames);
            assert(av_rescale_q(packet->duration, source->time_base, samples) == 1536);
            memcpy(compressed[frames++], packet->data, frame_bytes);
            packet->stream_index = sink->index;
            av_packet_rescale_ts(packet, source->time_base, sink->time_base);
            check(av_write_frame(output, packet), "write IEC 61937 burst");
        }
        av_packet_unref(packet);
    }
    assert(r == AVERROR_EOF && frames == frame_count);
    check(av_write_trailer(output), "finish IEC 61937 stream");
    int size = avio_close_dyn_buf(output->pb, &bursts);
    output->pb = NULL;
    static const uint8_t sync[] = {0x72, 0xf8, 0x1f, 0x4e};
    assert(size == frame_count * burst_bytes && bursts);
    for (unsigned i = 0; i < frame_count; i++) {
        const uint8_t *b = bursts + i * burst_bytes;
        assert(memcmp(b, sync, sizeof(sync)) == 0 && (b[4] & 31) == 1);
        assert((b[7] * 256 + b[6]) == frame_bytes * 8);
        for (unsigned j = 0; j < frame_bytes; j++) assert(b[8 + (j ^ 1)] == compressed[i][j]);
    }
    printf("passthrough: %u bit-exact AC-3 bursts, 32 ms each\n", frames);
    av_free(bursts);
    av_packet_free(&packet);
    avformat_free_context(output);
    avformat_close_input(&input);
}

static void interpolate(void) {
    AVFilterGraph *graph = avfilter_graph_alloc();
    AVFilterContext *source = NULL, *interpolation = NULL, *sink = NULL;
    assert(graph);
    graph->nb_threads = 1;
    check(avfilter_graph_create_filter(&source, avfilter_get_by_name("buffer"), "input",
        "video_size=64x64:pix_fmt=yuv420p:time_base=1/25:pixel_aspect=1/1:frame_rate=25/1",
        NULL, graph), "video input");
    check(avfilter_graph_create_filter(&interpolation, avfilter_get_by_name("minterpolate"),
        "motion", "fps=50:mi_mode=mci", NULL, graph), "motion interpolation");
    check(avfilter_graph_create_filter(&sink, avfilter_get_by_name("buffersink"), "output",
        NULL, NULL, graph), "video output");
    check(avfilter_link(source, 0, interpolation, 0), "source→interpolation");
    check(avfilter_link(interpolation, 0, sink, 0), "interpolation→sink");
    check(avfilter_graph_config(graph, NULL), "configure graph");
    AVRational time_base = av_buffersink_get_time_base(sink);
    assert(time_base.num == 1 && time_base.den == 50);
    const int count = 20;
    for (int i = 0; i < count; i++) {
        AVFrame *in = av_frame_alloc();
        assert(in);
        in->format = AV_PIX_FMT_YUV420P;
        in->width = 64;
        in->height = 64;
        in->pts = i;
        check(av_frame_get_buffer(in, 32), "get frame buffer");
        for (int y = 0; y < 64; y++) {
            uint8_t *row = in->data[0] + y * in->linesize[0];
            for (int x = 0; x < 64; x++)
                row[x] = (y >= 24 && y < 40 && x >= i && x < i + 16) ? 220 : 20;
        }
        for (int plane = 1; plane <= 2; plane++)
            for (int y = 0; y < 32; y++)
                memset(in->data[plane] + y * in->linesize[plane], 128, 32);
        check(av_buffersrc_add_frame_flags(source, in, 0), "queue synthetic frame");
        av_frame_free(&in);
    }
    check(av_buffersrc_add_frame_flags(source, NULL, 0), "end synthetic frames");
    AVFrame *out = av_frame_alloc();
    assert(out);
    int frames = 0, odd = 0;
    int first_centroid = -1, last_centroid = -1;
    int64_t previous = -1;
    int r;
    while ((r = av_buffersink_get_frame(sink, out)) >= 0) {
        assert(out->width == 64 && out->height == 64 && out->pts > previous);
        previous = out->pts;
        int mass = 0, moment = 0;
        for (int y = 0; y < out->height; y++) {
            const uint8_t *row = out->data[0] + y * out->linesize[0];
            for (int x = 0; x < out->width; x++) {
                if (row[x] < 150) continue;
                mass++;
                moment += x;
            }
        }
        assert(mass >= 160 && mass <= 350);
        if (!frames) first_centroid = moment / mass;
        last_centroid = moment / mass;
        frames++;
        if (out->pts % 2 == 1) odd++;
        av_frame_unref(out);
    }
    assert(r == AVERROR_EOF && frames >= 30 && frames <= 40 && odd >= 14);
    assert(first_centroid >= 6 && first_centroid <= 10 && last_centroid >= 22 && last_centroid <= 30);
    printf("motion primitive: %d frames at a 50 Hz time base (%d odd-PTS output slots)\n", frames, odd);
    av_frame_free(&out);
    avfilter_graph_free(&graph);
}

int main(int argc, char **argv) {
    const int enable_spdif = argc > 1 && strcmp(argv[1], "--spdif") == 0;
    const int first = 1 + enable_spdif;
    if (argc < first + 2 || (argc - first) % 2 != 0) return 2;
    if (enable_spdif && strcmp(argv[first + 1], "ac3") != 0) return 2;
    assert(strncmp(av_version_info(), "8.1.4", 5) == 0);
    assert(strcmp(avutil_license(), "LGPL version 2.1 or later") == 0);
    for (int i = first; i < argc; i += 2) audio(argv[i], argv[i + 1]);
    if (enable_spdif) spdif(argv[first]);
    interpolate();
    return 0;
}
