#pragma once

#include <jni.h>
#include <mpv/client.h>

#include <cstddef>
#include <cstdint>

struct fm593_mpv_owned;

#define FM593_MPV_EXPORT __attribute__((visibility("default")))

// The playback owner serializes these functions. Stream callbacks run on libmpv's threads.
// On successful adoption the binding takes responsibility for terminating initialized.
// On failure the caller still owns it. No other playback controller may destroy the handle.
extern "C" FM593_MPV_EXPORT fm593_mpv_owned *fm593_mpv_adopt_owned(mpv_handle *initialized) noexcept;

// Source is the current, already authorized TV MpvProgressiveInput. The App owner supplies a
// fresh 32-character lowercase hex token and monotonically increasing command receipts. No URL is accepted.
extern "C" FM593_MPV_EXPORT int fm593_mpv_load_owned(
    fm593_mpv_owned *owned, JNIEnv *env, jobject source, const char *token, size_t token_size,
    uint64_t request_id) noexcept;
extern "C" FM593_MPV_EXPORT int fm593_mpv_stop_owned(
    fm593_mpv_owned *owned, uint64_t request_id) noexcept;

// Revoke the current lease, then wait for libmpv and all registered callbacks before disposal.
extern "C" FM593_MPV_EXPORT void fm593_mpv_terminate_owned(fm593_mpv_owned *owned) noexcept;
