// SPDX-License-Identifier: LGPL-2.1-or-later
#ifndef MEDIA3_FFVIDEO_MOTION_CLOCK_H
#define MEDIA3_FFVIDEO_MOTION_CLOCK_H
#include <cstddef>
#include <cstdint>
#include <limits>

namespace ffvideo {
// Source PTS and actual presentation deadlines are separate clock domains.
// The bounded planner is driven by the renderer's release anchors, not a guessed
// frame rate or wall clock. Never synthesize a past or unordered sample.
struct MotionSamplePlan final {
  static constexpr std::size_t kCapacity = 32;
  static constexpr std::uint64_t kMaximumPairIntervalNs = 250000000;
  static constexpr std::int64_t kSecondNs = 1000000000;
  std::int64_t presentation_ns[kCapacity] = {};
  float alpha[kCapacity] = {};
  std::size_t count = 0;
  static bool ValidSource(std::int64_t value) {
    return value > std::numeric_limits<std::int64_t>::min() + 1;
  }
  static bool PairInterval(std::int64_t first, std::int64_t second, std::uint64_t *delta) {
    if (!delta || second <= first) return false;
    auto span = static_cast<std::uint64_t>(second) - static_cast<std::uint64_t>(first);
    if (span > kMaximumPairIntervalNs) return false;
    *delta = span;
    return true;
  }
  bool Build(std::int64_t origin_ns, std::int64_t first_source_ns,
             std::int64_t second_source_ns, std::int64_t first_release_ns,
             std::int64_t second_release_ns, std::int64_t now_ns, int fps) {
    count = 0;
    std::uint64_t source_delta = 0, release_delta = 0;
    if ((fps != 60 && fps != 120) || origin_ns <= 0 || now_ns < 0 ||
        first_release_ns < origin_ns || !ValidSource(first_source_ns) ||
        !ValidSource(second_source_ns) ||
        !PairInterval(first_source_ns, second_source_ns, &source_delta) ||
        !PairInterval(first_release_ns, second_release_ns, &release_delta)) return false;
    auto lower = now_ns > first_release_ns ? now_ns : first_release_ns;
    if (lower >= second_release_ns) return true;
    std::uint64_t last_offset = 0;
    while (count < kCapacity) {
      std::int64_t deadline = 0;
      if (!NextDeadline(origin_ns, lower, fps, &deadline)) return false;
      if (deadline >= second_release_ns) return true;
      auto offset = static_cast<std::uint64_t>(deadline - first_release_ns);
      auto source_offset = source_delta * offset / release_delta;
      float phase = static_cast<float>(static_cast<double>(offset) / release_delta);
      if (source_offset > last_offset && source_offset < source_delta &&
          phase > 0.0f && phase < 1.0f) {
        presentation_ns[count] = deadline;
        alpha[count++] = phase;
        last_offset = source_offset;
      }
      lower = deadline;
    }
    std::int64_t next = 0;
    return NextDeadline(origin_ns, lower, fps, &next) && next >= second_release_ns;
  }
 private:
  static bool NextDeadline(std::int64_t origin, std::int64_t lower, int fps,
                           std::int64_t *deadline) {
    if (!deadline || origin <= 0 || lower < origin) return false;
    auto elapsed = static_cast<std::uint64_t>(lower - origin);
    auto whole = elapsed / kSecondNs, remainder = elapsed % kSecondNs;
    auto tick = remainder * static_cast<std::uint64_t>(fps) / kSecondNs + 1;
    auto fractional = (tick * kSecondNs + static_cast<std::uint64_t>(fps) - 1) / fps;
    auto offset = whole * kSecondNs + fractional;
    auto limit = static_cast<std::uint64_t>(std::numeric_limits<std::int64_t>::max() - origin);
    if (offset > limit) return false;
    *deadline = origin + static_cast<std::int64_t>(offset);
    return *deadline > lower;
  }
};
}  // namespace ffvideo
#endif
