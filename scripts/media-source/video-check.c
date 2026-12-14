/* Exercise the source-built video decoders, including B-frame flush, on synthetic samples. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <libavcodec/avcodec.h>
#include <libavformat/avformat.h>

static void drain(AVCodecContext *codec, AVFrame *frame, FILE *ref, int *count, int64_t *pts,
                  int flushed) {
    int status;
    while ((status = avcodec_receive_frame(codec, frame)) >= 0) {
        assert(frame->format == AV_PIX_FMT_YUV420P && frame->width == 96 && frame->height == 64);
        assert(frame->pts != AV_NOPTS_VALUE && frame->pts > *pts);
        *pts = frame->pts;
        for (int plane = 0; plane < 3; ++plane) {
            unsigned char row[96];
            const size_t n = plane ? 48 : 96;
            for (int y = 0; y < (plane ? 32 : 64); ++y) {
                assert(fread(row, 1, n, ref) == n);
                assert(!memcmp(row, frame->data[plane] + y * frame->linesize[plane], n));
            }
        }
        ++*count;
        av_frame_unref(frame);
    }
    assert(status == (flushed ? AVERROR_EOF : AVERROR(EAGAIN)));
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    const AVCodec *decoder = avcodec_find_decoder_by_name(argv[1]);
    AVFormatContext *fmt = NULL;
    AVDictionary *opts = NULL;
    FILE *ref = fopen(argv[3], "rb");
    assert(ref && decoder && !av_dict_set(&opts, "protocol_whitelist", "file", 0));
    assert(!avformat_open_input(&fmt, argv[2], NULL, &opts));
    av_dict_free(&opts);
    assert(avformat_find_stream_info(fmt, NULL) >= 0 && fmt->nb_streams == 1);
    assert(fmt->streams[0]->codecpar->codec_id == decoder->id);
    AVCodecContext *ctx = avcodec_alloc_context3(decoder);
    AVFrame *frame = av_frame_alloc();
    AVPacket *pkt = av_packet_alloc();
    assert(ctx && frame && pkt);
    assert(!avcodec_parameters_to_context(ctx, fmt->streams[0]->codecpar));
    assert(!avcodec_open2(ctx, decoder, NULL));
    int frames = 0, status;
    int64_t last = AV_NOPTS_VALUE;
    while ((status = av_read_frame(fmt, pkt)) >= 0) {
        assert(!avcodec_send_packet(ctx, pkt));
        av_packet_unref(pkt);
        drain(ctx, frame, ref, &frames, &last, 0);
    }
    assert(status == AVERROR_EOF && !avcodec_send_packet(ctx, NULL));
    drain(ctx, frame, ref, &frames, &last, 1);
    assert(frames == 16 && fgetc(ref) == EOF && feof(ref) && !ferror(ref));
    printf("TV_VIDEO_PIXELS %s %d/16 decoded frames; all YUV planes match reference\n", argv[1], frames);
    fclose(ref);
    av_packet_free(&pkt);
    av_frame_free(&frame);
    avcodec_free_context(&ctx);
    avformat_close_input(&fmt);
    return 0;
}
