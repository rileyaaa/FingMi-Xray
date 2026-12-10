/* Offline synthetic MPEG-TS/Matroska packet parity; not an Android player or HLS test. */
#include <assert.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libavformat/avformat.h>
#include <libavutil/error.h>
#include <libavutil/mathematics.h>
#include <libavutil/mem.h>
#include <libavutil/sha.h>

enum { TRACKS = 2, MAX_PACKETS = 48, DIGEST_SIZE = 32 };
struct packet { size_t size; uint8_t digest[DIGEST_SIZE]; };
struct media { size_t count[TRACKS]; struct packet packets[TRACKS][MAX_PACKETS]; };

static void check(int r, const char *what) {
    if (r >= 0) return;
    char error[AV_ERROR_MAX_STRING_SIZE];
    av_strerror(r, error, sizeof(error));
    fprintf(stderr, "%s: %s\n", what, error);
    exit(1);
}

static struct media read_media(const char *path, const char *format_name) {
    AVFormatContext *format = NULL;
    AVDictionary *opts = NULL;
    check(av_dict_set(&opts, "protocol_whitelist", "file", 0), "file-only whitelist");
    check(avformat_open_input(&format, path, NULL, &opts), "open synthetic A/V");
    av_dict_free(&opts);
    assert(strncmp(format->iformat->name, format_name, strlen(format_name)) == 0);
    check(avformat_find_stream_info(format, NULL), "discover A/V");
    int indexes[TRACKS];
    indexes[0] = av_find_best_stream(format, AVMEDIA_TYPE_VIDEO, -1, -1, NULL, 0);
    indexes[1] = av_find_best_stream(format, AVMEDIA_TYPE_AUDIO, -1, -1, NULL, 0);
    for (int i = 0; i < TRACKS; ++i) check(indexes[i], "find stream");
    assert(format->streams[indexes[0]]->codecpar->codec_id == AV_CODEC_ID_MPEG4);
    assert(format->streams[indexes[0]]->codecpar->width == 96);
    assert(format->streams[indexes[0]]->codecpar->height == 64);
    assert(format->streams[indexes[1]]->codecpar->codec_id == AV_CODEC_ID_AC3);
    assert(format->streams[indexes[1]]->codecpar->sample_rate == 48000);
    AVPacket *pkt = av_packet_alloc();
    struct AVSHA *sha = av_sha_alloc();
    assert(pkt && sha);
    const struct AVRational clock = {1, 90000};
    const int ticks[TRACKS] = {3600, 2880};
    int64_t first[TRACKS] = {0, 0};
    struct media out = {0};
    int r;
    while ((r = av_read_frame(format, pkt)) >= 0) {
        for (int i = 0; i < TRACKS; ++i) {
            if (pkt->stream_index != indexes[i]) continue;
            assert(out.count[i] < MAX_PACKETS && pkt->size > 0 && pkt->pts != AV_NOPTS_VALUE);
            const int64_t pts = av_rescale_q(pkt->pts, format->streams[indexes[i]]->time_base, clock);
            if (out.count[i] == 0) first[i] = pts;
            assert(pts - first[i] == ticks[i] * (int64_t)out.count[i]);
            struct packet *p = &out.packets[i][out.count[i]++];
            p->size = (size_t)pkt->size;
            check(av_sha_init(sha, 256), "initialize digest");
            av_sha_update(sha, pkt->data, p->size);
            av_sha_final(sha, p->digest);
        }
        av_packet_unref(pkt);
    }
    assert(r == AVERROR_EOF);
    assert(out.count[0] == 26 && out.count[1] == 32);
    av_free(sha);
    av_packet_free(&pkt);
    avformat_close_input(&format);
    return out;
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    struct media mkv = read_media(argv[1], "matroska");
    struct media ts = read_media(argv[2], "mpegts");
    for (int t=0; t<TRACKS; ++t) {
        assert(mkv.count[t] == ts.count[t]);
        for (size_t i=0; i<mkv.count[t]; ++i) {
            const struct packet *a=&mkv.packets[t][i], *b=&ts.packets[t][i];
            assert(a->size == b->size && memcmp(a->digest,b->digest,DIGEST_SIZE) == 0);
        }
    }
    AVFormatContext *short_input = NULL;
    int r = avformat_open_input(&short_input, argv[3], NULL, NULL);
    if (r >= 0) avformat_close_input(&short_input);
    assert(r < 0);
    printf("MPEG-TS packet parity: %zu MPEG-4 frames, %zu AC-3 frames; incomplete header rejected\n",
           ts.count[0], ts.count[1]);
    return 0;
}
