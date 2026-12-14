#pragma once
#include <mpv/client.h>
#include <string.h>

/* Explicit numeric ABI shared with MpvDecoderMode, never a preference string. */
static inline const char *fingmi593_decoder_name(int mode) {
    switch (mode) {
        case 0: return "auto-copy-safe";
        case 1: return "mediacodec-copy";
        case 2: return "no";
        default: return NULL;
    }
}

static inline int fingmi593_decoder_setup(mpv_handle *p, int mode) {
    const char *name = fingmi593_decoder_name(mode);
    return p && name && mpv_set_option_string(p, "hwdec", name) >= 0 &&
           mpv_set_option_string(p, "hwdec-codecs", "h264,hevc,vp8,vp9,av1,mpeg2video,mpeg4") >= 0 &&
           mpv_set_option_string(p, "hwdec-software-fallback", "yes") >= 0;
}

static inline int fingmi593_decoder_ready(mpv_handle *p, int mode) {
    const char *expected = fingmi593_decoder_name(mode);
    if (!p || !expected) return 0;
    char *value = mpv_get_property_string(p, "options/hwdec");
    int matches = value && !strcmp(value, expected);
    mpv_free(value);
    return matches;
}
