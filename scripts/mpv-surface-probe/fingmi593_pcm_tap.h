/* SPDX-License-Identifier: LGPL-2.1-or-later */
#ifndef FINGMI593_PCM_TAP_H
#define FINGMI593_PCM_TAP_H

#include <mpv/client.h>
#include <stdint.h>

struct mp_aframe;
struct MPContext;
struct mpv_fingmi593_pcm_tap;

#define FINGMI593_PCM_BYTES 65536
enum { FINGMI593_PCM_S16 = 1, FINGMI593_PCM_F32 = 2 };

struct mpv_fingmi593_pcm_packet {
    uint32_t epoch;
    uint32_t format, channels, rate, frames, bytes;
    int64_t playlist_entry, audio_track, start_us, end_us;
    uint8_t data[FINGMI593_PCM_BYTES];
};

/*
 * Prepare on the only owning client, before mpv_initialize (disabled by
 * default). No capture object is shared between different libmpv cores.
 * One app reader/owner controls the returned reference and releases it
 * independently. Once the core detaches, the reference is still safe
 * to inspect/release but it cannot be enabled or yield PCM.
 * Read results are usable only if the epoch and app media/seek owner still
 * match at publication; the timestamp range is media PTS, not device time.
 */
#ifdef __cplusplus
extern "C" {
#endif
MPV_EXPORT struct mpv_fingmi593_pcm_tap *mpv_fingmi593_pcm_prepare(mpv_handle *client);
MPV_EXPORT uint32_t mpv_fingmi593_pcm_enable(struct mpv_fingmi593_pcm_tap *tap, int enabled);
MPV_EXPORT uint32_t mpv_fingmi593_pcm_epoch(const struct mpv_fingmi593_pcm_tap *tap);
MPV_EXPORT uint32_t mpv_fingmi593_pcm_dropped(const struct mpv_fingmi593_pcm_tap *tap);
/* 0 ordinary/invalid, 1 sealed during teardown, 2 confirmed with unread data, 3 confirmed empty. */
MPV_EXPORT int mpv_fingmi593_pcm_eof_state(const struct mpv_fingmi593_pcm_tap *tap, uint32_t expected_epoch);
MPV_EXPORT void mpv_fingmi593_pcm_release(struct mpv_fingmi593_pcm_tap *tap);
MPV_EXPORT int mpv_fingmi593_pcm_read(struct mpv_fingmi593_pcm_tap *tap, uint32_t expected_epoch,
                                    struct mpv_fingmi593_pcm_packet *packet);

struct mpv_fingmi593_pcm_tap *fingmi593_pcm_create(void);
void fingmi593_pcm_detach(struct mpv_fingmi593_pcm_tap *tap);
void fingmi593_pcm_discontinue(struct mpv_fingmi593_pcm_tap *tap);
void fingmi593_pcm_start_file(struct mpv_fingmi593_pcm_tap *tap);
void fingmi593_pcm_seal_tail(struct mpv_fingmi593_pcm_tap *tap, int64_t entry);
void fingmi593_pcm_finish_file(struct mpv_fingmi593_pcm_tap *tap, int64_t entry, int natural);
void fingmi593_pcm_publish(struct MPContext *ctx, struct mp_aframe *frame, int track);
#ifdef __cplusplus
}
#endif

#endif
