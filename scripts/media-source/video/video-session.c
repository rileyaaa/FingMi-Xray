/* Clear, demuxed TV samples only. The App retains the source and output ownership. */
#include <jni.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <libavcodec/avcodec.h>
#include <libavutil/imgutils.h>
#include <libswscale/swscale.h>
#include "androidx_media3_decoder_ffmpeg_TvVideoFrames.h"
#ifdef __ANDROID__
#include <android/native_window_jni.h>
#endif

#define EXPORT_(name) Java_androidx_media3_decoder_ffmpeg_TvVideoFrames_##name
#define SURFACE_MAX 8192
#include "video-motion.h"

typedef struct {
    AVCodecContext *codec;
    AVFrame *frame;
    AVPacket *pkt;
    struct SwsContext *copy;
    TvMotion motion;
    int pending;
} TvDecoder;

static void release_session(TvDecoder *ctx) {
    if (!ctx) return;
    motion_clear(&ctx->motion);
    avcodec_free_context(&ctx->codec);
    av_frame_free(&ctx->frame);
    av_packet_free(&ctx->pkt);
    sws_freeContext(ctx->copy);
    free(ctx);
}

JNIEXPORT jlong JNICALL EXPORT_(open)(JNIEnv *env, jclass cls, jint code, jbyteArray extra) {
    static const enum AVCodecID supported[] = {AV_CODEC_ID_NONE, AV_CODEC_ID_H264, AV_CODEC_ID_HEVC,
        AV_CODEC_ID_VP8, AV_CODEC_ID_VP9, AV_CODEC_ID_MPEG2VIDEO, AV_CODEC_ID_MPEG4};
    if (code < 1 || (size_t)code >= sizeof(supported) / sizeof(supported[0]) || !extra) return 0;
    jsize size = (*env)->GetArrayLength(env, extra);
    if (size > 4194304) return 0;
    const AVCodec *codec = avcodec_find_decoder(supported[code]);
    TvDecoder *ctx = calloc(1, sizeof(*ctx));
    if (!codec || !ctx) goto error;
    ctx->codec = avcodec_alloc_context3(codec);
    ctx->frame = av_frame_alloc();
    ctx->pkt = av_packet_alloc();
    if (!ctx->codec || !ctx->frame || !ctx->pkt) goto error;
    ctx->codec->thread_count = 2;
    ctx->codec->pkt_timebase = (AVRational) {1, 1000000};
    ctx->codec->max_pixels = 4096 * 2304;
    if (size > 0) {
        ctx->codec->extradata = av_mallocz((size_t)size + AV_INPUT_BUFFER_PADDING_SIZE);
        if (!ctx->codec->extradata) goto error;
        (*env)->GetByteArrayRegion(env, extra, 0, size, (jbyte *)ctx->codec->extradata);
        if ((*env)->ExceptionCheck(env)) goto error;
        ctx->codec->extradata_size = size;
    }
    if (avcodec_open2(ctx->codec, codec, NULL) < 0) goto error;
    return (jlong)(intptr_t)ctx;
error:
    release_session(ctx);
    return 0;
}

JNIEXPORT jint JNICALL EXPORT_(send)(JNIEnv *env, jclass cls, jlong ptr, jobject data, jint offset, jint size, jlong time) {
    TvDecoder *ctx = (TvDecoder *)(intptr_t)ptr;
    AVPacket *pkt = NULL;
    if (!ctx) return AVERROR(EINVAL);
    if (data) {
        jlong capacity = (*env)->GetDirectBufferCapacity(env, data);
        if (offset < 0 || size < 1 || size > 67108864 || capacity < (jlong)offset + size) return AVERROR(EINVAL);
        const uint8_t *bytes = (*env)->GetDirectBufferAddress(env, data);
        if (!bytes) return AVERROR(EINVAL);
        pkt = ctx->pkt;
        int result = av_new_packet(pkt, size);
        if (result < 0) return result;
        memcpy(pkt->data, bytes + offset, size);
        pkt->pts = time;
    }
    int result = avcodec_send_packet(ctx->codec, pkt);
    if (pkt) av_packet_unref(pkt);
    return result == AVERROR(EAGAIN) ? 0 : result < 0 ? result : 1;
}

JNIEXPORT jint JNICALL EXPORT_(receive)(JNIEnv *env, jclass cls, jlong ptr, jlongArray metadata, jint fps, jint cap) {
    TvDecoder *ctx = (TvDecoder *)(intptr_t)ptr;
    if (!ctx || ctx->pending || !metadata || (*env)->GetArrayLength(env, metadata) != 4) return AVERROR(EINVAL);
    AVFrame *frame = ctx->frame;
    int result = motion_receive(&ctx->motion, ctx->codec, frame, fps, cap);
    if (result == AVERROR(EAGAIN)) return 0;
    if (result == AVERROR_EOF) return -1;
    if (result < 0 || frame->width < 1 || frame->height < 1 || frame->width > SURFACE_MAX ||
        frame->height > SURFACE_MAX || frame->best_effort_timestamp == AV_NOPTS_VALUE)
        return result < -1 ? result : AVERROR_INVALIDDATA;
    int color = frame->colorspace == AVCOL_SPC_BT709 ? 2 :
        frame->colorspace == AVCOL_SPC_BT2020_NCL ? 3 :
        (frame->colorspace == AVCOL_SPC_SMPTE170M || frame->colorspace == AVCOL_SPC_BT470BG) ? 1 : 0;
    jlong info[] = {frame->width, frame->height, frame->best_effort_timestamp, color};
    (*env)->SetLongArrayRegion(env, metadata, 0, 4, info);
    ctx->pending = 1;
    return 1;
}

static uint8_t *pixels(JNIEnv *env, jobject data, int w, int h) {
    if (!data || w < 1 || h < 1 || w > SURFACE_MAX || h > SURFACE_MAX) return NULL;
    int required = av_image_get_buffer_size(AV_PIX_FMT_YUV420P, w, h, 1);
    if (required < 1 || (*env)->GetDirectBufferCapacity(env, data) < required) return NULL;
    return (*env)->GetDirectBufferAddress(env, data);
}

JNIEXPORT jboolean JNICALL EXPORT_(copyPixels)(JNIEnv *env, jclass cls, jlong ptr, jobject data) {
    TvDecoder *ctx = (TvDecoder *)(intptr_t)ptr;
    if (!ctx || !ctx->pending) return JNI_FALSE;
    AVFrame *f = ctx->frame;
    int w = f->width, h = f->height;
    uint8_t *buf = pixels(env, data, w, h);
    if (!buf) return JNI_FALSE;
    int size = av_image_get_buffer_size(AV_PIX_FMT_YUV420P, w, h, 1);
    if (f->format == AV_PIX_FMT_YUV420P && f->color_range != AVCOL_RANGE_JPEG) {
        if (av_image_copy_to_buffer(buf, size, (const uint8_t *const *)f->data,
            f->linesize, AV_PIX_FMT_YUV420P, w, h, 1) != size) return JNI_FALSE;
    } else {
        // swscale may vector-store into row padding. Keep that away from Java's tightly packed buffer.
        AVFrame *yuv = av_frame_alloc();
        if (!yuv) return JNI_FALSE;
        yuv->format = AV_PIX_FMT_YUV420P;
        yuv->width = w;
        yuv->height = h;
        ctx->copy = sws_getCachedContext(ctx->copy, w, h, f->format, w, h, AV_PIX_FMT_YUV420P,
                                          SWS_BILINEAR, NULL, NULL, NULL);
        int ok = ctx->copy && av_frame_get_buffer(yuv, 32) >= 0 &&
            sws_scale(ctx->copy, (const uint8_t *const *)f->data, f->linesize, 0, h,
                      yuv->data, yuv->linesize) == h &&
            av_image_copy_to_buffer(buf, size, (const uint8_t *const *)yuv->data,
                                    yuv->linesize, AV_PIX_FMT_YUV420P, w, h, 1) == size;
        av_frame_free(&yuv);
        if (!ok) return JNI_FALSE;
    }
    av_frame_unref(f);
    ctx->pending = 0;
    return JNI_TRUE;
}

// Limited-range SD/HD YUV to RGBA. No padding assumptions, including the last
// chroma row on odd-sized video and a Surface with a wider producer stride.
static uint8_t clip(int x) { return x < 0 ? 0 : x > 255 ? 255 : (uint8_t)x; }
static void rgba(uint8_t *dest, int stride, const uint8_t *input, int w, int h, int color) {
    const int cw = (w + 1) / 2;
    const uint8_t *cb = input + w * h, *cr = cb + cw * ((h + 1) / 2);
    const int hd = color == 2 || (!color && h >= 720);
    const int r = hd ? 459 : color == 3 ? 430 : 409;
    const int b = hd ? 541 : color == 3 ? 548 : 516;
    const int gu = hd ? 55 : color == 3 ? 48 : 100;
    const int gv = hd ? 136 : color == 3 ? 167 : 208;
    for (int y = 0; y < h; ++y) {
        uint8_t *row = dest + (size_t)y * stride * 4;
        for (int x = 0; x < w; ++x) {
            int uv = (y / 2) * cw + x / 2;
            int u = cb[uv] - 128, v = cr[uv] - 128;
            int l = 298 * (input[y * w + x] - 16) + 128;
            row[4*x] = clip((l + r*v) >> 8);
            row[4*x+1] = clip((l - gu*u - gv*v) >> 8);
            row[4*x+2] = clip((l + b*u) >> 8);
            row[4*x+3] = 255;
        }
    }
}

JNIEXPORT jboolean JNICALL EXPORT_(present)(JNIEnv *env, jclass cls, jobject target,
                                              jobject data, jint w, jint h, jint color) {
    uint8_t *source = pixels(env, data, w, h);
    if (!source || !target) return JNI_FALSE;
#ifdef __ANDROID__
    ANativeWindow *window = ANativeWindow_fromSurface(env, target);
    if (!window) return JNI_FALSE;
    int ok = 1;
    if (ANativeWindow_getWidth(window) != w || ANativeWindow_getHeight(window) != h ||
        ANativeWindow_getFormat(window) != WINDOW_FORMAT_RGBA_8888)
        ok = ANativeWindow_setBuffersGeometry(window, w, h, WINDOW_FORMAT_RGBA_8888) == 0;
    ANativeWindow_Buffer buffer;
    if (ok && ANativeWindow_lock(window, &buffer, NULL) == 0) {
        ok = buffer.format == WINDOW_FORMAT_RGBA_8888 && buffer.bits && buffer.width == w &&
            buffer.height == h && buffer.stride >= w;
        if (ok) rgba(buffer.bits, buffer.stride, source, w, h, color);
        if (ANativeWindow_unlockAndPost(window) != 0) ok = 0;
    } else ok = 0;
    ANativeWindow_release(window);
    return ok ? JNI_TRUE : JNI_FALSE;
#else
    if ((*env)->GetDirectBufferCapacity(env, target) < (jlong)(w + 3) * h * 4) return JNI_FALSE;
    uint8_t *out = (*env)->GetDirectBufferAddress(env, target);
    if (!out) return JNI_FALSE;
    rgba(out, w + 3, source, w, h, color);
    return JNI_TRUE;
#endif
}

JNIEXPORT void JNICALL EXPORT_(flush)(JNIEnv *env, jclass cls, jlong ptr) {
    TvDecoder *ctx = (TvDecoder *)(intptr_t)ptr;
    if (ctx) {
        motion_clear(&ctx->motion);
        avcodec_flush_buffers(ctx->codec);
        av_frame_unref(ctx->frame);
        ctx->pending = 0;
    }
}

JNIEXPORT void JNICALL EXPORT_(destroy)(JNIEnv *env, jclass cls, jlong ptr) {
    release_session((TvDecoder *)(intptr_t)ptr);
}
