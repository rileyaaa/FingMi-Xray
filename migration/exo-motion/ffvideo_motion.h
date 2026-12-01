// SPDX-License-Identifier: LGPL-2.1-or-later
#ifndef MEDIA3_FFVIDEO_MOTION_H
#define MEDIA3_FFVIDEO_MOTION_H
#include "ffvideo_placebo.h"
#include "ffvideo_motion_clock.h"
#include <mpv-motion/motion.h>

namespace ffvideo {
// Owner is the presentation EGL/libplacebo context. The adapter must Reset
// before destroying a valid context or Abandon on actual context loss.
class MotionFramePair final {
 public:
  MotionFramePair() = default;
  MotionFramePair(const MotionFramePair &) = delete;
  MotionFramePair &operator=(const MotionFramePair &) = delete;
  void Reset() {
    for (auto &frame : frames_) {
      if (frame.texture) mp_motion_frame_destroy(&frame);
      frame = {};
    }
    if (motion_) mp_motion_destroy(&motion_);
    ClearIdentity();
  }
  void Abandon() {
    for (auto &frame : frames_) frame = {};
    motion_ = nullptr;
    ClearIdentity();
  }
  bool Process(pl_gpu gpu, pl_renderer renderer, const pl_frame &source,
               const pl_frame &target, int width, int height,
               const PlaceboMotionRequest &request, PlaceboMotionResult *result) {
    if (!result) return false;
    *result = {};
    if (!gpu || !renderer || (gpu_ && gpu_ != gpu)) {
      result->status = PlaceboMotionStatus::kInvalid;
      return false;
    }
    if (!request.epoch || width <= 0 || height <= 0 || width > 4096 || height > 4096 ||
        request.max_dimension < 8 || request.max_dimension > 4096 ||
        (request.target_fps != 60 && request.target_fps != 120) ||
        !MotionSamplePlan::ValidSource(request.source_time_ns) ||
        request.presentation_time_ns <= 0 || !request.monotonic_time_ns || !request.submit) {
      Reset();
      result->status = PlaceboMotionStatus::kInvalid;
      return true;
    }
    auto now = request.monotonic_time_ns(request.opaque);
    if (now < 0) {
      Reset();
      result->status = PlaceboMotionStatus::kInvalid;
      return true;
    }
    std::uint64_t unused = 0;
    if (gpu_ != gpu || epoch_ != request.epoch || width_ != width || height_ != height ||
        max_dimension_ != request.max_dimension || target_fps_ != request.target_fps ||
        (previous_ >= 0 &&
         (!MotionSamplePlan::PairInterval(previous_source_ns_, request.source_time_ns, &unused) ||
          !MotionSamplePlan::PairInterval(previous_release_ns_, request.presentation_time_ns, &unused)))) {
      Reset();
    }
    const int old = previous_;
    MotionSamplePlan plan;
    if (old >= 0 && !plan.Build(origin_ns_, previous_source_ns_, request.source_time_ns,
                                previous_release_ns_, request.presentation_time_ns,
                                now, request.target_fps)) {
      Reset();
      result->status = PlaceboMotionStatus::kInvalid;
      return true;
    }
    if (!motion_) {
      if (!mp_motion_supported(gpu)) {
        result->status = PlaceboMotionStatus::kUnsupported;
        return true;
      }
      motion_ = mp_motion_create(gpu, request.max_dimension);
      if (!motion_) {
        result->status = PlaceboMotionStatus::kSdkError;
        return true;
      }
      gpu_ = gpu;
      epoch_ = request.epoch;
      width_ = width;
      height_ = height;
      max_dimension_ = request.max_dimension;
      target_fps_ = request.target_fps;
      origin_ns_ = request.presentation_time_ns;
    }
    if (!mp_motion_capture_supported(motion_, &source)) {
      Reset();
      result->status = PlaceboMotionStatus::kUnsupported;
      return true;
    }
    const int next = old == 0 ? 1 : 0;
    const auto capture = mp_motion_capture_frame(motion_, &source, width, height, &frames_[next]);
    if (capture != MP_MOTION_OK || !frames_[next].id || frames_[next].gpu != gpu ||
        frames_[next].owner != motion_ || frames_[next].domain != MP_MOTION_SDR) {
      bool unsupported = capture == MP_MOTION_UNSUPPORTED ||
          (capture == MP_MOTION_OK && frames_[next].domain != MP_MOTION_SDR);
      Reset();
      result->status = unsupported ? PlaceboMotionStatus::kUnsupported : PlaceboMotionStatus::kSdkError;
      return true;
    }
    previous_ = next;
    previous_source_ns_ = request.source_time_ns;
    previous_release_ns_ = request.presentation_time_ns;
    if (old < 0) {
      result->status = PlaceboMotionStatus::kPrimed;
      return true;
    }
    for (std::size_t i = 0; i < plan.count; ++i) {
      auto next_now = request.monotonic_time_ns(request.opaque);
      if (next_now < now) {
        Reset();
        result->status = PlaceboMotionStatus::kInvalid;
        return true;
      }
      now = next_now;
      auto deadline = plan.presentation_ns[i];
      if (deadline <= now) continue;
      pl_frame interpolated = {};
      auto rc = mp_motion_render_frames(motion_, &frames_[old], &frames_[next],
                                        plan.alpha[i], &interpolated);
      if (rc != MP_MOTION_OK ||
          !pl_render_image(renderer, &interpolated, &target, &pl_render_fast_params)) {
        Reset();
        result->status = rc == MP_MOTION_UNSUPPORTED ? PlaceboMotionStatus::kUnsupported
                                                    : PlaceboMotionStatus::kSdkError;
        return true;
      }
      // Submission callback rechecks context/deadline immediately before EGL.
      // A real swap failure may lose the context; do not destroy GPU state here.
      int submitted = request.submit(request.opaque, deadline);
      if (submitted < 0) {
        result->status = PlaceboMotionStatus::kSubmitFailed;
        return false;
      }
      if (submitted > 0) ++result->submitted;
    }
    result->status = result->submitted ? PlaceboMotionStatus::kSubmitted
                                       : PlaceboMotionStatus::kNoSamples;
    return true;
  }
 private:
  void ClearIdentity() {
    gpu_ = nullptr;
    epoch_ = 0;
    width_ = height_ = max_dimension_ = target_fps_ = 0;
    previous_ = -1;
    previous_source_ns_ = previous_release_ns_ = origin_ns_ = 0;
  }
  mp_motion *motion_ = nullptr;
  mp_motion_frame frames_[2] = {};
  pl_gpu gpu_ = nullptr;
  std::uint64_t epoch_ = 0;
  int width_ = 0, height_ = 0, max_dimension_ = 0, target_fps_ = 0, previous_ = -1;
  std::int64_t previous_source_ns_ = 0, previous_release_ns_ = 0, origin_ns_ = 0;
};
}  // namespace ffvideo
#endif
