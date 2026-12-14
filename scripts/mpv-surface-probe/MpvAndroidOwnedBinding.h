#pragma once

#include <jni.h>
#include <mpv/client.h>

#include <cstddef>
#include <cstdint>

struct fm593_mpv_owned;

#if defined(FM593_EXPERIMENTAL_OWNED_AUDIO)
// Optional private JNI bridge only; no additional exported C ABI or event reader.
enum class fm593_resume_fence_status : int { pending=0, ready=1, stale=-1, stopped=-2, timed_out=-3, failed=-4 };
int64_t fm593_mpv_begin_resume_fence(fm593_mpv_owned *owner, uint64_t request, int64_t entry) noexcept;
fm593_resume_fence_status fm593_mpv_read_resume_fence(fm593_mpv_owned *owner, uint64_t ticket) noexcept;
#endif


#define FM593_MPV_EXPORT __attribute__((visibility("default")))

// Version of our private command/event ownership contract, not a sidecar signature.
extern "C" FM593_MPV_EXPORT uint32_t fm593_mpv_owned_contract() noexcept;

// The playback owner serializes these functions. Stream callbacks run on libmpv's threads.
// On successful adoption the binding takes responsibility for terminating initialized.
// On failure the caller still owns it. No other playback controller may destroy the handle.
extern "C" FM593_MPV_EXPORT fm593_mpv_owned *fm593_mpv_adopt_owned(mpv_handle *initialized) noexcept;

// Source is the current, already authorized TV MpvProgressiveInput. The App owner supplies a
// fresh 32-character lowercase hex token and monotonically increasing command receipts. No URL is accepted.
extern "C" FM593_MPV_EXPORT int fm593_mpv_load_owned(
    fm593_mpv_owned *owned, JNIEnv *env, jobject source, const char *token, size_t token_size,
    uint64_t request_id) noexcept;
// Optional JNI extension only; this same-library entry is intentionally not an exported C ABI.
constexpr int fm593_start_unavailable = -4096; // not an MPV result; no source/request consumed
int fm593_mpv_load_owned_at(fm593_mpv_owned *owned, JNIEnv *env, jobject source, const char *token,
                           size_t token_size, uint64_t request_id, int64_t start_ms) noexcept;
// A bounded duration and separate opaque lease for each authorized progressive part.
// Only these fixed fields are compiled into the native EDL, not any App URL, header or raw EDL.
struct fm593_mpv_owned_segment {
    jobject source;
    const char *token; // exactly 32 lowercase hex bytes; need not be NUL-terminated
    int64_t duration_ms;
};
extern "C" FM593_MPV_EXPORT int fm593_mpv_load_edl_owned(
    fm593_mpv_owned *owned, JNIEnv *env, const fm593_mpv_owned_segment *parts, size_t count,
    uint64_t request_id) noexcept;
int fm593_mpv_load_edl_owned_at(fm593_mpv_owned *owned, JNIEnv *env,
    const fm593_mpv_owned_segment *parts, size_t count, uint64_t request_id, int64_t start_ms) noexcept;
extern "C" FM593_MPV_EXPORT int fm593_mpv_stop_owned(
    fm593_mpv_owned *owned, uint64_t request_id) noexcept;

// Sole player-worker event reader, in place of (not alongside) mpv_wait_event.
// The returned data remains libmpv-owned and lasts only until that worker's next read.
// The caller still dispatches it to the real clock, renderer and subtitle owners.
extern "C" FM593_MPV_EXPORT const mpv_event *fm593_mpv_wait_owned(
    fm593_mpv_owned *owned, double seconds) noexcept;

// Accepted load node receipt and its matching START_FILE/FILE_LOADED, or zero.
// This does not attest a decoded frame, loaded sidecar, or a still-authorized Java source.
extern "C" FM593_MPV_EXPORT int64_t fm593_mpv_ready_owned(
    fm593_mpv_owned *owned, uint64_t request_id) noexcept;

struct fm593_mpv_subtitle_presentation {
    int64_t primary_ms;
    int64_t secondary_ms;
    bool primary_visible;
    bool secondary_visible;
};
// Fixed file-local native options for this same loaded entry, on its sole worker.
extern "C" FM593_MPV_EXPORT bool fm593_mpv_get_subtitle_presentation(
    fm593_mpv_owned *owned, uint64_t request, int64_t entry, fm593_mpv_subtitle_presentation *out) noexcept;
extern "C" FM593_MPV_EXPORT bool fm593_mpv_set_subtitle_presentation(
    fm593_mpv_owned *owned, uint64_t request, int64_t entry, const fm593_mpv_subtitle_presentation *value) noexcept;

// Revoke the current lease, then wait for libmpv and all registered callbacks before disposal.
extern "C" FM593_MPV_EXPORT void fm593_mpv_terminate_owned(fm593_mpv_owned *owned) noexcept;

#ifdef FM593_OPEN_SESSION
// Only available in the open session. Never accepts property names or command text.
struct fm593_clock {
    int64_t position_ms, duration_ms;
    bool paused, seekable;
    double speed, pitch;
};
bool fm593_clock_read(fm593_mpv_owned *, uint64_t, int64_t, fm593_clock &) noexcept;
jbyteArray fm593_track_bytes(JNIEnv *, fm593_mpv_owned *, uint64_t, int64_t) noexcept;
bool fm593_choose_tracks(fm593_mpv_owned *, uint64_t, int64_t, int, int, int) noexcept;
bool fm593_rate(fm593_mpv_owned *, uint64_t, int64_t, float, float) noexcept;
bool fm593_pause(fm593_mpv_owned *, uint64_t, int64_t, bool) noexcept;
bool fm593_seek(fm593_mpv_owned *, uint64_t, int64_t, int64_t) noexcept;
#endif
