/* SPDX-License-Identifier: LGPL-2.1-or-later */
#include <limits.h>
#include <math.h>
#include <stddef.h>
#include <stdatomic.h>
#include <string.h>
#include <stdlib.h>

#include "audio/aframe.h"
#include "audio/format.h"
#include "common/playlist.h"
#include "player/core.h"
#include "player/fingmi593_pcm_tap.h"

#define SLOT_COUNT 8u
#define INDEX_MASK (UINT_MAX >> 1)
#define READER_HOLDS 1u
_Static_assert(ATOMIC_INT_LOCK_FREE == 2 && sizeof(unsigned) == 4, "PCM tap requires lock-free 32-bit atomics");

struct mpv_fingmi593_pcm_tap {
    // One MPV writer, one application reader. The tail's low bit means the
    // reader owns that slot; only then may it copy. The writer may retire a
    // not-owned old-epoch tail via compare/exchange, never a live reader slot.
    atomic_uint head, tail_claim;
    atomic_uint epoch, enabled, dropped, attached, references;
    atomic_uint sealed_epoch, eof_epoch;
    unsigned published_epoch; // Core-thread only, after committing a real packet.
    int64_t sealed_entry; // Core-thread only, tied to the actual playlist event.
    int rate, channels, format, track;
    int64_t entry;
    struct mpv_fingmi593_pcm_packet slots[SLOT_COUNT];
};

struct mpv_fingmi593_pcm_tap *fingmi593_pcm_create(void)
{
    struct mpv_fingmi593_pcm_tap *tap = calloc(1, sizeof(*tap));
    if (!tap)
        return NULL;
    atomic_init(&tap->head, 0);
    atomic_init(&tap->tail_claim, 0);
    atomic_init(&tap->epoch, 1);
    atomic_init(&tap->enabled, 0);
    atomic_init(&tap->dropped, 0);
    atomic_init(&tap->attached, 1);
    atomic_init(&tap->sealed_epoch, 0);
    atomic_init(&tap->eof_epoch, 0);
    // Core + the one application reader owner. No back pointer to MPContext.
    atomic_init(&tap->references, 2);
    return tap;
}

static unsigned advance_epoch(struct mpv_fingmi593_pcm_tap *tap)
{
    // A paused/dormant tap never needs to recycle the queue indices. Stale
    // slots are discarded by the next reader. Invalidate without waiting
    // for that reader; a late copy is recognizable by its original epoch.
    unsigned previous = atomic_load_explicit(&tap->epoch, memory_order_acquire);
    if (previous == UINT_MAX)
        return 0;
    unsigned next = previous + 1;
    if (!atomic_compare_exchange_strong_explicit(&tap->epoch, &previous, next,
                                               memory_order_acq_rel, memory_order_acquire))
        next = previous; // The other owner concurrently invalidated the same data.
    return next == UINT_MAX ? 0 : next;
}

void fingmi593_pcm_discontinue(struct mpv_fingmi593_pcm_tap *tap)
{
    if (!tap)
        return;
    unsigned epoch = mpv_fingmi593_pcm_epoch(tap);
    if (!epoch || atomic_load_explicit(&tap->sealed_epoch, memory_order_acquire) != epoch)
        advance_epoch(tap);
    tap->entry = 0; // The format/entry fields are core-thread only.
}

void fingmi593_pcm_start_file(struct mpv_fingmi593_pcm_tap *tap)
{
    if (!tap)
        return;
    unsigned sealed = atomic_load_explicit(&tap->sealed_epoch, memory_order_acquire);
    // Revoke before removing the seal; no reader can see this old epoch
    // temporarily become ordinary playback when a new file starts.
    if (sealed && sealed == mpv_fingmi593_pcm_epoch(tap))
        advance_epoch(tap);
    atomic_store_explicit(&tap->sealed_epoch, 0, memory_order_release);
    atomic_store_explicit(&tap->eof_epoch, 0, memory_order_release);
    tap->sealed_entry = 0;
    tap->entry = 0;
}

void fingmi593_pcm_seal_tail(struct mpv_fingmi593_pcm_tap *tap, int64_t entry)
{
    unsigned epoch = mpv_fingmi593_pcm_epoch(tap);
    if (!epoch || entry <= 0 || tap->entry != entry || tap->published_epoch != epoch ||
            !atomic_load_explicit(&tap->enabled, memory_order_acquire))
        return;
    tap->sealed_entry = entry;
    atomic_store_explicit(&tap->sealed_epoch, epoch, memory_order_release);
}

void fingmi593_pcm_finish_file(struct mpv_fingmi593_pcm_tap *tap, int64_t entry, int natural)
{
    if (!tap)
        return;
    unsigned sealed = atomic_load_explicit(&tap->sealed_epoch, memory_order_acquire);
    if (natural && sealed && sealed == mpv_fingmi593_pcm_epoch(tap) && tap->sealed_entry == entry) {
        atomic_store_explicit(&tap->eof_epoch, sealed, memory_order_release);
    } else {
        fingmi593_pcm_start_file(tap);
        if (!natural)
            advance_epoch(tap);
    }
}

int mpv_fingmi593_pcm_eof_state(const struct mpv_fingmi593_pcm_tap *tap, uint32_t expected_epoch)
{
    if (!expected_epoch || mpv_fingmi593_pcm_epoch(tap) != expected_epoch ||
            atomic_load_explicit(&tap->sealed_epoch, memory_order_acquire) != expected_epoch)
        return 0;
    if (atomic_load_explicit(&tap->eof_epoch, memory_order_acquire) != expected_epoch)
        return 1;
    unsigned head = atomic_load_explicit(&tap->head, memory_order_acquire);
    unsigned tail = atomic_load_explicit(&tap->tail_claim, memory_order_acquire);
    return head == (tail >> 1) && !(tail & READER_HOLDS) ? 3 : 2;
}

void mpv_fingmi593_pcm_release(struct mpv_fingmi593_pcm_tap *tap)
{
    if (tap && atomic_fetch_sub_explicit(&tap->references, 1, memory_order_acq_rel) == 1)
        free(tap);
}

void fingmi593_pcm_detach(struct mpv_fingmi593_pcm_tap *tap)
{
    if (!tap)
        return;
    atomic_store_explicit(&tap->attached, 0, memory_order_release);
    atomic_store_explicit(&tap->enabled, 0, memory_order_release);
    advance_epoch(tap);
    mpv_fingmi593_pcm_release(tap);
}

uint32_t mpv_fingmi593_pcm_enable(struct mpv_fingmi593_pcm_tap *tap, int enabled)
{
    if (!tap || !atomic_load_explicit(&tap->attached, memory_order_acquire))
        return 0;
    atomic_store_explicit(&tap->enabled, 0, memory_order_release);
    unsigned epoch = advance_epoch(tap);
    if (enabled && epoch)
        atomic_store_explicit(&tap->enabled, 1, memory_order_release);
    return atomic_load_explicit(&tap->attached, memory_order_acquire) ? epoch : 0;
}

uint32_t mpv_fingmi593_pcm_epoch(const struct mpv_fingmi593_pcm_tap *tap)
{
    if (!tap || !atomic_load_explicit(&tap->attached, memory_order_acquire))
        return 0;
    unsigned epoch = atomic_load_explicit(&tap->epoch, memory_order_acquire);
    return epoch == UINT_MAX ? 0 : epoch;
}

uint32_t mpv_fingmi593_pcm_dropped(const struct mpv_fingmi593_pcm_tap *tap)
{
    return tap ? atomic_load_explicit(&tap->dropped, memory_order_relaxed) : 0;
}

void fingmi593_pcm_publish(struct MPContext *ctx, struct mp_aframe *frame, int track)
{
    struct mpv_fingmi593_pcm_tap *tap = ctx->fingmi593_pcm;
    if (!tap || !ctx->playing || ctx->paused || ctx->play_dir != 1 || track <= 0)
        return;
    unsigned epoch = mpv_fingmi593_pcm_epoch(tap);
    if (!epoch || !atomic_load_explicit(&tap->enabled, memory_order_acquire) ||
            atomic_load_explicit(&tap->sealed_epoch, memory_order_acquire) == epoch)
        return;

    int channels = mp_aframe_get_channels(frame);
    int rate = mp_aframe_get_rate(frame);
    int frames = mp_aframe_get_size(frame);
    int raw_format = mp_aframe_get_format(frame);
    int format = raw_format == AF_FORMAT_S16 ? FINGMI593_PCM_S16 :
                 raw_format == AF_FORMAT_FLOAT ? FINGMI593_PCM_F32 : 0;
    size_t stride = mp_aframe_get_sstride(frame);
    uint64_t native_entry = ctx->playing->id;
    if (!native_entry || native_entry > INT64_MAX)
        return;
    int64_t entry = native_entry;
    if (tap->entry && (tap->entry != entry || tap->track != track || tap->format != format ||
            tap->rate != rate || tap->channels != channels)) {
        // Do not stamp a frame with a concurrent reader's new subscription epoch.
        unsigned next = epoch + 1;
        if (next == UINT_MAX || !atomic_compare_exchange_strong_explicit(&tap->epoch, &epoch, next,
                                                  memory_order_acq_rel, memory_order_acquire))
            return;
        epoch = next;
    }
    tap->entry = entry;
    tap->track = track;
    tap->format = format;
    tap->rate = rate;
    tap->channels = channels;

    if (!format || channels < 1 || channels > 2 || rate < 8000 || rate > 192000 ||
        mp_aframe_get_planes(frame) != 1 || stride != channels * (format == FINGMI593_PCM_S16 ? 2u : 4u) ||
        frames <= 0 || (size_t)frames > FINGMI593_PCM_BYTES / stride)
        return;
    double start = mp_aframe_get_pts(frame), end = mp_aframe_end_pts(frame);
    if (!isfinite(start) || !isfinite(end) || start < 0 || end <= start || end > 1000000000)
        return;
    uint8_t **data = mp_aframe_get_data_ro(frame);
    if (!data || !*data)
        return;

    unsigned head = atomic_load_explicit(&tap->head, memory_order_relaxed);
    unsigned claim = atomic_load_explicit(&tap->tail_claim, memory_order_acquire);
    unsigned tail = claim >> 1;
    if (((head - tail) & INDEX_MASK) >= SLOT_COUNT) {
        unsigned retire = ((tail + 1) & INDEX_MASK) << 1;
        if ((claim & READER_HOLDS) || tap->slots[tail % SLOT_COUNT].epoch == epoch ||
                !atomic_compare_exchange_strong_explicit(&tap->tail_claim, &claim, retire,
                                                        memory_order_acq_rel, memory_order_acquire)) {
            atomic_fetch_add_explicit(&tap->dropped, 1, memory_order_relaxed);
            return;
        }
    }
    struct mpv_fingmi593_pcm_packet *packet = &tap->slots[head % SLOT_COUNT];
    packet->epoch = epoch;
    packet->format = format;
    packet->channels = channels;
    packet->rate = rate;
    packet->frames = frames;
    packet->bytes = frames * stride;
    packet->playlist_entry = entry;
    packet->audio_track = track;
    packet->start_us = llround(start * 1000000);
    packet->end_us = llround(end * 1000000);
    memcpy(packet->data, *data, packet->bytes);
    if (epoch == mpv_fingmi593_pcm_epoch(tap) &&
            atomic_load_explicit(&tap->enabled, memory_order_acquire)) {
        tap->published_epoch = epoch;
        atomic_store_explicit(&tap->head, (head + 1) & INDEX_MASK, memory_order_release);
    }
}

int mpv_fingmi593_pcm_read(struct mpv_fingmi593_pcm_tap *tap, uint32_t expected_epoch,
                           struct mpv_fingmi593_pcm_packet *out)
{
    if (!out)
        return 0;
    out->bytes = 0;
    if (!tap || !expected_epoch || mpv_fingmi593_pcm_eof_state(tap, expected_epoch) == 1)
        return 0;
    for (unsigned n = 0; n < SLOT_COUNT; ++n) {
        unsigned claim = atomic_load_explicit(&tap->tail_claim, memory_order_acquire);
        unsigned head = atomic_load_explicit(&tap->head, memory_order_acquire);
        unsigned tail = claim >> 1;
        if (tail == head || (claim & READER_HOLDS))
            return 0;
        unsigned busy = claim | READER_HOLDS;
        if (!atomic_compare_exchange_strong_explicit(&tap->tail_claim, &claim, busy,
                                                     memory_order_acq_rel, memory_order_acquire))
            return 0;
        const struct mpv_fingmi593_pcm_packet *slot = &tap->slots[tail % SLOT_COUNT];
        unsigned current = mpv_fingmi593_pcm_epoch(tap);
        unsigned next = ((tail + 1) & INDEX_MASK) << 1;
        if (slot->epoch == current) {
            if (expected_epoch != current ||
                    !atomic_load_explicit(&tap->enabled, memory_order_acquire)) {
                atomic_store_explicit(&tap->tail_claim, claim, memory_order_release);
                return 0;
            }
            memcpy(out, slot, offsetof(struct mpv_fingmi593_pcm_packet, data) + slot->bytes);
            atomic_store_explicit(&tap->tail_claim, next, memory_order_release);
            if (expected_epoch == mpv_fingmi593_pcm_epoch(tap) &&
                    atomic_load_explicit(&tap->enabled, memory_order_acquire))
                return 1;
            out->bytes = 0;
            return 0;
        }
        atomic_store_explicit(&tap->tail_claim, next, memory_order_release);
    }
    return 0;
}
