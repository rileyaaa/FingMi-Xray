/*
 * Copyright (c) 2026 FongMi
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in
 * all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
 * THE SOFTWARE.
 */

#ifdef __ANDROID__
#include <android/log.h>
#else
#include <stdio.h>
#endif
#include <ass/ass.h>
#include <jni.h>
#include <limits.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>

#define LOG_TAG "Media3Libass"
#define MAX_RENDERED_IMAGES 4096
#define MAX_RENDERED_BITMAP_BYTES (64 * 1024 * 1024)

typedef struct Media3AssContext {
    ASS_Library *library;
    ASS_Renderer *renderer;
    ASS_Track *track;
    bool republish_after_flush;
} Media3AssContext;

static jclass frame_class;
static jmethodID frame_constructor;
static jclass image_class;
static jmethodID image_constructor;

static void log_message(int level, const char *format, va_list arguments, void *data)
{
    (void)data;
    if (level > 5)
        return;
#ifdef __ANDROID__
    int priority = level <= 1 ? ANDROID_LOG_ERROR :
                   level <= 3 ? ANDROID_LOG_WARN : ANDROID_LOG_INFO;
    __android_log_vprint(priority, LOG_TAG, format, arguments);
#else
    vfprintf(stderr, format, arguments);
    fputc('\n', stderr);
#endif
}

static void throw_exception(JNIEnv *env, const char *class_name, const char *message)
{
    jclass exception_class = (*env)->FindClass(env, class_name);
    if (exception_class) {
        (*env)->ThrowNew(env, exception_class, message);
        (*env)->DeleteLocalRef(env, exception_class);
    }
}

static Media3AssContext *get_context(JNIEnv *env, jlong handle)
{
    Media3AssContext *context = (Media3AssContext *)(intptr_t)handle;
    if (!context)
        throw_exception(env, "java/lang/IllegalStateException", "libass context is released");
    return context;
}

static bool get_bytes(JNIEnv *env, jbyteArray data, jint offset, jint length,
                      jbyte **bytes)
{
    if (!data) {
        throw_exception(env, "java/lang/NullPointerException", "data must not be null");
        return false;
    }
    jsize data_length = (*env)->GetArrayLength(env, data);
    if (offset < 0 || length < 0 || offset > data_length - length) {
        throw_exception(env, "java/lang/IndexOutOfBoundsException", "invalid data range");
        return false;
    }
    *bytes = (*env)->GetByteArrayElements(env, data, NULL);
    return *bytes != NULL;
}

static jlong native_create(JNIEnv *env, jclass clazz, jstring font_config,
                           jstring fonts_directory, jstring default_family)
{
    (void)clazz;
    const char *font_config_chars = font_config ?
            (*env)->GetStringUTFChars(env, font_config, NULL) : NULL;
    if (font_config && !font_config_chars)
        return 0;
    const char *fonts_directory_chars = fonts_directory ?
            (*env)->GetStringUTFChars(env, fonts_directory, NULL) : NULL;
    if (fonts_directory && !fonts_directory_chars)
        goto release_font_config;
    const char *default_family_chars = default_family ?
            (*env)->GetStringUTFChars(env, default_family, NULL) : NULL;
    if (default_family && !default_family_chars)
        goto release_strings;

    Media3AssContext *context = calloc(1, sizeof(*context));
    if (!context) {
        throw_exception(env, "java/lang/OutOfMemoryError", "failed to allocate libass context");
        goto release_all_strings;
    }
    context->library = ass_library_init();
    if (!context->library)
        goto initialization_failed;
    ass_set_message_cb(context->library, log_message, NULL);
    ass_set_extract_fonts(context->library, 1);
    if (fonts_directory_chars && fonts_directory_chars[0])
        ass_set_fonts_dir(context->library, fonts_directory_chars);

    context->renderer = ass_renderer_init(context->library);
    context->track = ass_new_track(context->library);
    if (!context->renderer || !context->track)
        goto initialization_failed;
    ass_set_fonts(context->renderer, NULL,
                  default_family_chars && default_family_chars[0] ?
                          default_family_chars : "sans-serif",
                  ASS_FONTPROVIDER_AUTODETECT, font_config_chars, 1);

    if (default_family_chars)
        (*env)->ReleaseStringUTFChars(env, default_family, default_family_chars);
    if (fonts_directory_chars)
        (*env)->ReleaseStringUTFChars(env, fonts_directory, fonts_directory_chars);
    if (font_config_chars)
        (*env)->ReleaseStringUTFChars(env, font_config, font_config_chars);
    return (jlong)(intptr_t)context;

initialization_failed:
    if (context->track)
        ass_free_track(context->track);
    if (context->renderer)
        ass_renderer_done(context->renderer);
    if (context->library)
        ass_library_done(context->library);
    free(context);
    throw_exception(env, "java/lang/IllegalStateException", "failed to initialize libass");
release_all_strings:
    if (default_family_chars)
        (*env)->ReleaseStringUTFChars(env, default_family, default_family_chars);
release_strings:
    if (fonts_directory_chars)
        (*env)->ReleaseStringUTFChars(env, fonts_directory, fonts_directory_chars);
release_font_config:
    if (font_config_chars)
        (*env)->ReleaseStringUTFChars(env, font_config, font_config_chars);
    return 0;
}

static void native_release(JNIEnv *env, jclass clazz, jlong handle)
{
    (void)env;
    (void)clazz;
    Media3AssContext *context = (Media3AssContext *)(intptr_t)handle;
    if (!context)
        return;
    ass_free_track(context->track);
    ass_renderer_done(context->renderer);
    ass_library_done(context->library);
    free(context);
}

static void native_add_font(JNIEnv *env, jclass clazz, jlong handle, jstring name,
                            jbyteArray data)
{
    (void)clazz;
    Media3AssContext *context = get_context(env, handle);
    if (!context || !name || !data)
        return;
    jsize length = (*env)->GetArrayLength(env, data);
    if (length == 0)
        return;
    const char *name_chars = (*env)->GetStringUTFChars(env, name, NULL);
    if (!name_chars)
        return;
    jbyte *bytes = (*env)->GetByteArrayElements(env, data, NULL);
    if (bytes) {
        ass_add_font(context->library, name_chars, (const char *)bytes, length);
        (*env)->ReleaseByteArrayElements(env, data, bytes, JNI_ABORT);
    }
    (*env)->ReleaseStringUTFChars(env, name, name_chars);
}

typedef void (*ProcessDataFunction)(ASS_Track *, const char *, int);

static void process_data(JNIEnv *env, jlong handle, jbyteArray data, jint offset,
                         jint length, ProcessDataFunction function)
{
    Media3AssContext *context = get_context(env, handle);
    if (!context)
        return;
    jbyte *bytes;
    if (!get_bytes(env, data, offset, length, &bytes))
        return;
    function(context->track, (const char *)bytes + offset, length);
    (*env)->ReleaseByteArrayElements(env, data, bytes, JNI_ABORT);
}

static void native_process_codec_private(JNIEnv *env, jclass clazz, jlong handle,
                                         jbyteArray data, jint offset, jint length)
{
    (void)clazz;
    process_data(env, handle, data, offset, length, ass_process_codec_private);
}

static void native_process_data(JNIEnv *env, jclass clazz, jlong handle,
                                jbyteArray data, jint offset, jint length)
{
    (void)clazz;
    process_data(env, handle, data, offset, length, ass_process_data);
}

static void native_process_chunk(JNIEnv *env, jclass clazz, jlong handle,
                                 jbyteArray data, jint offset, jint length,
                                 jlong start_time_ms, jlong duration_ms)
{
    (void)clazz;
    Media3AssContext *context = get_context(env, handle);
    if (!context)
        return;
    jbyte *bytes;
    if (!get_bytes(env, data, offset, length, &bytes))
        return;
    ass_process_chunk(context->track, (const char *)bytes + offset, length,
                      start_time_ms, duration_ms);
    (*env)->ReleaseByteArrayElements(env, data, bytes, JNI_ABORT);
}

static void native_flush_events(JNIEnv *env, jclass clazz, jlong handle)
{
    (void)clazz;
    Media3AssContext *context = get_context(env, handle);
    if (context) {
        ass_flush_events(context->track);
        context->republish_after_flush = true;
    }
}

static void native_set_frame_size(JNIEnv *env, jclass clazz, jlong handle,
                                  jint width, jint height)
{
    (void)clazz;
    Media3AssContext *context = get_context(env, handle);
    if (context)
        ass_set_frame_size(context->renderer, width, height);
}

static void native_set_storage_size(JNIEnv *env, jclass clazz, jlong handle,
                                    jint width, jint height)
{
    (void)clazz;
    Media3AssContext *context = get_context(env, handle);
    if (context)
        ass_set_storage_size(context->renderer, width, height);
}

static void native_set_font_scale(JNIEnv *env, jclass clazz, jlong handle, jfloat scale)
{
    (void)clazz;
    Media3AssContext *context = get_context(env, handle);
    if (context)
        ass_set_font_scale(context->renderer, scale);
}

static void native_set_cache_limits(JNIEnv *env, jclass clazz, jlong handle,
                                    jint glyph_count, jint bitmap_megabytes)
{
    (void)clazz;
    Media3AssContext *context = get_context(env, handle);
    if (context)
        ass_set_cache_limits(context->renderer, glyph_count, bitmap_megabytes);
}

static jobject create_image(JNIEnv *env, const ASS_Image *image)
{
    if (image->w <= 0 || image->h <= 0 || !image->bitmap ||
        image->stride < image->w || image->w > INT_MAX / image->h)
        return NULL;
    jint pixel_count = image->w * image->h;
    jbyteArray bitmap = (*env)->NewByteArray(env, pixel_count);
    if (!bitmap)
        return NULL;
    for (int row = 0; row < image->h; row++) {
        (*env)->SetByteArrayRegion(env, bitmap, row * image->w, image->w,
                                  (const jbyte *)image->bitmap + row * image->stride);
        if ((*env)->ExceptionCheck(env)) {
            (*env)->DeleteLocalRef(env, bitmap);
            return NULL;
        }
    }
    jobject result = (*env)->NewObject(env, image_class, image_constructor,
                                       image->dst_x, image->dst_y, image->w, image->h,
                                       (jint)image->color, (jint)image->type, bitmap);
    (*env)->DeleteLocalRef(env, bitmap);
    return result;
}

static jobject native_render_frame(JNIEnv *env, jclass clazz, jlong handle, jlong time_ms)
{
    (void)clazz;
    Media3AssContext *context = get_context(env, handle);
    if (!context)
        return NULL;
    int changed = 0;
    ASS_Image *images = ass_render_frame(context->renderer, context->track, time_ms, &changed);
    // The Java snapshot was discarded on flush. Libass can reuse the same
    // raster with changed == 0, even after rendering an empty frame. Keep
    // the obligation across empty frames; do not force every render.
    if (!changed && context->republish_after_flush && images)
        changed = 1;
    if (!changed)
        return (*env)->NewObject(env, frame_class, frame_constructor, changed, NULL);

    jint image_count = 0;
    size_t bitmap_bytes = 0;
    for (ASS_Image *image = images; image; image = image->next) {
        if (image->w <= 0 || image->h <= 0)
            continue;
        if (!image->bitmap || image->stride < image->w) {
            throw_exception(env, "java/lang/IllegalStateException",
                            "libass returned an invalid image bitmap");
            return NULL;
        }
        if (image->w > INT_MAX / image->h || image_count >= MAX_RENDERED_IMAGES) {
            throw_exception(env, "java/lang/IllegalStateException",
                            "libass frame exceeds the image limit");
            return NULL;
        }
        size_t image_bytes = (size_t)image->w * (size_t)image->h;
        if (image_bytes > MAX_RENDERED_BITMAP_BYTES - bitmap_bytes) {
            throw_exception(env, "java/lang/IllegalStateException",
                            "libass frame exceeds the bitmap limit");
            return NULL;
        }
        bitmap_bytes += image_bytes;
        image_count++;
    }
    jobjectArray image_array = (*env)->NewObjectArray(env, image_count, image_class, NULL);
    if (!image_array)
        return NULL;
    jint index = 0;
    for (ASS_Image *image = images; image; image = image->next) {
        if (image->w <= 0 || image->h <= 0)
            continue;
        jobject java_image = create_image(env, image);
        if (!java_image) {
            (*env)->DeleteLocalRef(env, image_array);
            return NULL;
        }
        (*env)->SetObjectArrayElement(env, image_array, index++, java_image);
        (*env)->DeleteLocalRef(env, java_image);
    }
    jobject frame = (*env)->NewObject(env, frame_class, frame_constructor, changed, image_array);
    (*env)->DeleteLocalRef(env, image_array);
    if (frame && !(*env)->ExceptionCheck(env) && image_count > 0)
        context->republish_after_flush = false;
    return frame;
}

static JNINativeMethod methods[] = {
    {"nativeCreate", "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)J",
     (void *)native_create},
    {"nativeRelease", "(J)V", (void *)native_release},
    {"nativeAddFont", "(JLjava/lang/String;[B)V", (void *)native_add_font},
    {"nativeProcessCodecPrivate", "(J[BII)V", (void *)native_process_codec_private},
    {"nativeProcessData", "(J[BII)V", (void *)native_process_data},
    {"nativeProcessChunk", "(J[BIIJJ)V", (void *)native_process_chunk},
    {"nativeFlushEvents", "(J)V", (void *)native_flush_events},
    {"nativeSetFrameSize", "(JII)V", (void *)native_set_frame_size},
    {"nativeSetStorageSize", "(JII)V", (void *)native_set_storage_size},
    {"nativeSetFontScale", "(JF)V", (void *)native_set_font_scale},
    {"nativeSetCacheLimits", "(JII)V", (void *)native_set_cache_limits},
    {"nativeRenderFrame", "(JJ)Landroidx/media3/exoplayer/libass/LibassFrame;",
     (void *)native_render_frame},
};

JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM *vm, void *reserved)
{
    (void)reserved;
    JNIEnv *env;
    if ((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6) != JNI_OK)
        return JNI_ERR;

    jclass native_class = (*env)->FindClass(
            env, "androidx/media3/exoplayer/libass/LibassNative");
    if (!native_class)
        return JNI_ERR;
    if ((*env)->RegisterNatives(env, native_class, methods,
                               sizeof(methods) / sizeof(methods[0])) != JNI_OK)
        return JNI_ERR;
    (*env)->DeleteLocalRef(env, native_class);

    jclass local_frame_class = (*env)->FindClass(
            env, "androidx/media3/exoplayer/libass/LibassFrame");
    jclass local_image_class = (*env)->FindClass(
            env, "androidx/media3/exoplayer/libass/LibassImage");
    if (!local_frame_class || !local_image_class)
        return JNI_ERR;
    frame_class = (*env)->NewGlobalRef(env, local_frame_class);
    image_class = (*env)->NewGlobalRef(env, local_image_class);
    (*env)->DeleteLocalRef(env, local_frame_class);
    (*env)->DeleteLocalRef(env, local_image_class);
    if (!frame_class || !image_class)
        return JNI_ERR;

    frame_constructor = (*env)->GetMethodID(
            env, frame_class, "<init>", "(I[Landroidx/media3/exoplayer/libass/LibassImage;)V");
    image_constructor = (*env)->GetMethodID(env, image_class, "<init>", "(IIIIII[B)V");
    if (!frame_constructor || !image_constructor)
        return JNI_ERR;
    return JNI_VERSION_1_6;
}

JNIEXPORT void JNICALL JNI_OnUnload(JavaVM *vm, void *reserved)
{
    (void)reserved;
    JNIEnv *env;
    if ((*vm)->GetEnv(vm, (void **)&env, JNI_VERSION_1_6) != JNI_OK)
        return;
    if (frame_class)
        (*env)->DeleteGlobalRef(env, frame_class);
    if (image_class)
        (*env)->DeleteGlobalRef(env, image_class);
    frame_class = NULL;
    image_class = NULL;
    frame_constructor = NULL;
    image_constructor = NULL;
}
