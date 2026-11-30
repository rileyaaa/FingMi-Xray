// SPDX-License-Identifier: LGPL-2.1-or-later
#ifndef MEDIA3_FFVIDEO_MOTION_H
#define MEDIA3_FFVIDEO_MOTION_H

#include "ffvideo_placebo.h"
#include <mpv-motion/motion.h>

namespace ffvideo {

// Owns two actual SDK working frames on the presentation GPU. No pixel
// readback, no Java-only capability claim. The owning EGL adapter MUST reset
// before destroying its GPU, or abandon on an irrecoverably lost context.
class MotionFramePair final {
 public:
  MotionFramePair() = default;
  MotionFramePair(const MotionFramePair &) = delete;
  MotionFramePair &operator=(const MotionFramePair &) = delete;

  void Reset() {
    for (auto &frame : frames_) {
      if (frame.texture)
        mp_motion_frame_destroy(&frame);
      frame = {};
    }
    if (motion_)
      mp_motion_destroy(&motion_);
    ClearIdentity();
  }

  // Lost EGL context: the old owner cannot safely issue GPU operations.
  // This matches the existing PlaceboVideoRenderer::Abandon contract.
  void Abandon() {
    for (auto &frame : frames_)
      frame = {};
    motion_ = nullptr;
    ClearIdentity();
  }

  // Caller supplies real, ordered, future presentation timestamps from its
  // own clock/lookahead. We never manufacture a cadence or claim that an
  // accepted eglSwapBuffers means a frame was actually displayed.
  // false means invalid GPU ownership or submission failed; other failures
  // allow original-frame rendering to continue and are reported separately.
  bool Process(pl_gpu gpu, pl_renderer renderer, const pl_frame &source,
               const pl_frame &target, int width, int height,
               const PlaceboMotionRequest &request, PlaceboMotionResult *result) {
    *result = {};
    // Reset may only release resources on their owning current context.
    // A different GPU must be retired by Shutdown/Abandon, not here.
    if (gpu_ && gpu_ != gpu) {
      result->status = PlaceboMotionStatus::kInvalid;
      return false;
    }
    if (!gpu || !renderer || !request.epoch || request.source_time_ns <= 0 ||
        request.sample_count > 32 ||
        (request.sample_count && (!request.sample_times_ns || !request.submit)) ||
        width <= 0 || height <= 0 || width > 4096 || height > 4096) {
      Reset();
      result->status = PlaceboMotionStatus::kInvalid;
      return true;
    }
    if (gpu_ != gpu || epoch_ != request.epoch || width_ != width || height_ != height ||
        (previous_ >= 0 && (request.source_time_ns <= previous_time_ns_ ||
                           request.source_time_ns - previous_time_ns_ > 250000000))) {
      Reset();
    }
    if (!motion_) {
      if (!mp_motion_supported(gpu)) {
        result->status = PlaceboMotionStatus::kUnsupported;
        return true;
      }
      motion_ = mp_motion_create(gpu, 480);
      if (!motion_) {
        result->status = PlaceboMotionStatus::kSdkError;
        return true;
      }
      gpu_ = gpu;
      epoch_ = request.epoch;
      width_ = width;
      height_ = height;
    }
    if (!mp_motion_capture_supported(motion_, &source)) {
      Reset();
      result->status = PlaceboMotionStatus::kUnsupported;
      return true;
    }
    const int old = previous_;
    const int next = old == 0 ? 1 : 0;
    const int64_t old_time_ns = previous_time_ns_;
    const auto capture = mp_motion_capture_frame(motion_, &source, width, height, &frames_[next]);
    if (capture != MP_MOTION_OK || !frames_[next].id ||
        frames_[next].domain != MP_MOTION_SDR) {
      const bool unsupported = capture == MP_MOTION_UNSUPPORTED ||
          (capture == MP_MOTION_OK && frames_[next].domain != MP_MOTION_SDR);
      Reset();
      result->status = unsupported ? PlaceboMotionStatus::kUnsupported
                                   : PlaceboMotionStatus::kSdkError;
      return true;
    }
    previous_ = next;
    previous_time_ns_ = request.source_time_ns;
    if (old < 0) {
      result->status = PlaceboMotionStatus::kPrimed;
      return true;
    }
    if (!request.sample_count) {
      result->status = PlaceboMotionStatus::kNoSamples;
      return true;
    }
    int64_t last = old_time_ns;
    for (size_t i = 0; i < request.sample_count; ++i) {
      const int64_t timestamp = request.sample_times_ns[i];
      if (timestamp <= last || timestamp >= request.source_time_ns) {
        result->status = PlaceboMotionStatus::kInvalid;
        return true;
      }
      last = timestamp;
    }
    for (size_t i = 0; i < request.sample_count; ++i) {
      const int64_t timestamp = request.sample_times_ns[i];
      const double fraction = static_cast<double>(timestamp - old_time_ns) /
                              static_cast<double>(request.source_time_ns - old_time_ns);
      const float alpha = static_cast<float>(fraction);
      if (!(alpha > 0.0f && alpha < 1.0f)) {
        result->status = PlaceboMotionStatus::kInvalid;
        return true;
      }
      pl_frame interpolated = {};
      const auto rc = mp_motion_render_frames(motion_, &frames_[old], &frames_[next],
                                               alpha, &interpolated);
      if (rc != MP_MOTION_OK ||
          !pl_render_image(renderer, &interpolated, &target, &pl_render_fast_params)) {
        Reset();
        result->status = rc == MP_MOTION_UNSUPPORTED ? PlaceboMotionStatus::kUnsupported
                                                    : PlaceboMotionStatus::kSdkError;
        return true;
      }
      // Borrowed SDK output is consumed before any next SDK operation.
      // Submission must execute on this same current EGL context.
      if (!request.submit(request.opaque, timestamp)) {
        Reset();
        result->status = PlaceboMotionStatus::kSubmitFailed;
        return false;
      }
      ++result->submitted;
    }
    result->status = PlaceboMotionStatus::kSubmitted;
    return true;
  }

 private:
  void ClearIdentity() {
    gpu_ = nullptr;
    epoch_ = 0;
    width_ = height_ = 0;
    previous_ = -1;
    previous_time_ns_ = 0;
  }

  mp_motion *motion_ = nullptr;
  mp_motion_frame frames_[2] = {};
  pl_gpu gpu_ = nullptr;
  uint64_t epoch_ = 0;
  int width_ = 0;
  int height_ = 0;
  int previous_ = -1;
  int64_t previous_time_ns_ = 0;
};

}  // namespace ffvideo
#endif  // MEDIA3_FFVIDEO_MOTION_H
