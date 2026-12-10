/*
 * Optional private MPV 0.41 frame ownership extension for FingMi 593.
 * SPDX-License-Identifier: LGPL-2.1-or-later
 */
#ifndef FM593_OWNED_FRAME_H
#define FM593_OWNED_FRAME_H

#include <stdint.h>
#include <mpv/render.h>

#ifdef __cplusplus
extern "C" {
#endif

enum {
    FM593_FRAME_RENDERED = 1,
    FM593_FRAME_NEW = 2,
};

struct mpv_fingmi593_owned_frame {
    int64_t entry;
    uint64_t frame;
    uint32_t flags;
};

// Same lifetime and worker rules as mpv_render_context_render(). Consumes
// the real selected frame, but renders only media bearing expected_entry.
// The receipt comes from that exact frame, not a preceding get_info sample.
MPV_EXPORT int mpv_fingmi593_render_owned_frame(mpv_render_context *ctx,
    mpv_render_param *params, int64_t expected_entry, struct mpv_fingmi593_owned_frame *receipt);

#ifdef __cplusplus
}
#endif
#endif
