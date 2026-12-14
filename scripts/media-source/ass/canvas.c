/* Application-owned libass startup, embedded packets and premultiplied bitmap output. */
#include <ass/ass.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "androidx_media3_exoplayer_libass_AssCanvas.h"

typedef struct {
    ASS_Library *library;
    ASS_Renderer *renderer;
    ASS_Track *track;
    int embedded;
} Canvas;

static void quiet(int level, const char *format, va_list args, void *opaque) {
    /* Font paths and raw subtitle text are not diagnostics. */
}

static void dispose(Canvas *c) {
    if (!c) return;
    if (c->track) ass_free_track(c->track);
    if (c->renderer) ass_renderer_done(c->renderer);
    if (c->library) ass_library_done(c->library);
    free(c);
}

static char *bytes(JNIEnv *env, jbyteArray src, int n) {
    if ((*env)->ExceptionCheck(env) || n < 1 || n > 16 * 1024 * 1024) return NULL;
    char *text = malloc((size_t)n + 1);
    if (!text) return NULL;
    (*env)->GetByteArrayRegion(env, src, 0, n, (jbyte *)text);
    if ((*env)->ExceptionCheck(env)) {
        free(text);
        return NULL;
    }
    text[n] = '\0';
    return text;
}

static int add_font(ASS_Library *library, const char *path) {
    FILE *fp = fopen(path, "rb");
    if (!fp) return 0;
    long length = fseek(fp, 0, SEEK_END) ? -1 : ftell(fp);
    int ok = 0;
    if (length > 0 && length <= 32 * 1024 * 1024 && !fseek(fp, 0, SEEK_SET)) {
        char *data = malloc((size_t)length);
        if (data && fread(data, 1, (size_t)length, fp) == (size_t)length) {
            // Register only this font, not every file in an import or cache directory.
            ass_add_font(library, path, data, (int)length);
            ok = 1;
        }
        free(data);
    }
    fclose(fp);
    return ok;
}

#define FN(NAME) Java_androidx_media3_exoplayer_libass_AssCanvas_##NAME

JNIEXPORT jlong JNICALL FN(nOpen)(JNIEnv *env, jclass owner, jbyteArray path, jbyteArray name,
                                  jint glyphs, jint megabytes) {
    Canvas *c = calloc(1, sizeof(*c));
    if (!c) return 0;
    char *font = bytes(env, path, (*env)->GetArrayLength(env, path));
    char *family = font ? bytes(env, name, (*env)->GetArrayLength(env, name)) : NULL;
    if (!font || !family || !(c->library = ass_library_init())) goto fail;
    ass_set_message_cb(c->library, quiet, NULL);
    ass_set_extract_fonts(c->library, 0);
    if (!add_font(c->library, font) || !(c->renderer = ass_renderer_init(c->library))) goto fail;
    ass_set_cache_limits(c->renderer, glyphs, megabytes);
    ass_set_fonts(c->renderer, font, family, ASS_FONTPROVIDER_NONE, NULL, 0);
    free(font);
    free(family);
    return (jlong)(intptr_t)c;
fail:
    free(font);
    free(family);
    dispose(c);
    return 0;
}

JNIEXPORT jboolean JNICALL FN(nReplace)(JNIEnv *env, jclass owner, jlong id, jbyteArray script,
                                        jboolean embedded) {
    Canvas *c = (Canvas *)(intptr_t)id;
    int n = (*env)->GetArrayLength(env, script);
    char *data = bytes(env, script, n);
    if (!data) return JNI_FALSE;
    ASS_Track *track;
    if (embedded) {
        track = ass_new_track(c->library);
        if (track) ass_process_codec_private(track, data, n);
    } else {
        track = ass_read_memory(c->library, data, (size_t)n, NULL);
    }
    free(data);
    if (!track || !track->n_styles || (embedded && !track->event_format)) {
        if (track) ass_free_track(track);
        return JNI_FALSE;
    }
    if (c->track) ass_free_track(c->track);
    c->track = track;
    c->embedded = embedded;
    return JNI_TRUE;
}

JNIEXPORT jboolean JNICALL FN(nPacket)(JNIEnv *env, jclass owner, jlong id, jbyteArray chunk,
                                       jlong start, jlong duration) {
    Canvas *c = (Canvas *)(intptr_t)id;
    if (!c->track || !c->embedded || duration < 1) return JNI_FALSE;
    int n = (*env)->GetArrayLength(env, chunk);
    char *data = bytes(env, chunk, n);
    if (!data) return JNI_FALSE;
    int before = c->track->n_events;
    ass_process_chunk(c->track, data, n, start, duration);
    free(data);
    return before < c->track->n_events ? JNI_TRUE : JNI_FALSE;
}

static unsigned product(unsigned a, unsigned b) { return (a * b + 127) / 255; }

static int paint(const ASS_Image *img, uint8_t *rgba, int width, int height) {
    if (img->w <= 0 || img->h <= 0 || !img->bitmap || img->stride < img->w) return 0;
    const uint32_t color = img->color;
    unsigned opacity = 255 - (color & 255);
    if (!opacity) return 0;
    int64_t left = img->dst_x, top = img->dst_y;
    int64_t right = left + img->w, bottom = top + img->h;
    if (left >= width || top >= height || right <= 0 || bottom <= 0) return 0;
    int touched = 0;
    for (int y = (int)(top < 0 ? 0 : top); y < height && y < bottom; ++y) {
        const uint8_t *row = img->bitmap + (size_t)(y - top) * img->stride;
        for (int x = (int)(left < 0 ? 0 : left); x < width && x < right; ++x) {
            unsigned a = product(opacity, row[x - left]);
            if (!a) continue;
            uint8_t *pixel = rgba + ((size_t)y * width + x) * 4;
            for (int k = 0; k < 3; ++k) {
                unsigned channel = (color >> (24 - k * 8)) & 255;
                pixel[k] = (uint8_t)((a * channel + (255 - a) * pixel[k] + 127) / 255);
            }
            pixel[3] = (uint8_t)(a + product(255 - a, pixel[3]));
            touched = 1;
        }
    }
    return touched;
}

JNIEXPORT jboolean JNICALL FN(nDraw)(JNIEnv *env, jclass owner, jlong id, jobject out, jint w, jint h,
                                     jlong at, jfloat scale, jfloat bottom) {
    Canvas *c = (Canvas *)(intptr_t)id;
    int64_t pixels = (int64_t)w * h;
    if (w <= 0 || h <= 0 || pixels > 4096 * 4096 ||
            (*env)->GetDirectBufferCapacity(env, out) < pixels * 4) return JNI_FALSE;
    uint8_t *dst = (*env)->GetDirectBufferAddress(env, out);
    if (!dst) return JNI_FALSE;
    memset(dst, 0, (size_t)pixels * 4);
    if (!c->track || at < 0) return JNI_FALSE;
    ass_set_frame_size(c->renderer, w, h);
    ass_set_storage_size(c->renderer, w, h);
    ass_set_font_scale(c->renderer, scale);
    ass_set_line_position(c->renderer, bottom * 100.0);
    int visible = 0;
    for (const ASS_Image *p = ass_render_frame(c->renderer, c->track, at, NULL); p; p = p->next)
        visible |= paint(p, dst, w, h);
    return visible ? JNI_TRUE : JNI_FALSE;
}

JNIEXPORT void JNICALL FN(nClose)(JNIEnv *env, jclass owner, jlong id) {
    dispose((Canvas *)(intptr_t)id);
}
