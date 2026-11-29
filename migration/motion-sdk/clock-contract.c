/* SPDX-License-Identifier: GPL-3.0-only */
/* Exercise the unchanged author's clock, at the Media3 microsecond boundary. */
#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "video/out/gpu_next/motion_clock.h"

static unsigned checks;
#define CHECK(condition) do { if (!(condition)) { \
    fprintf(stderr, "clock contract line %d: %s\n", __LINE__, #condition); \
    return 1; } ++checks; } while (0)

static double sample(struct mp_motion_clock *clock, int64_t us,
                     double speed, int fps)
{
    return mp_motion_clock_sample(clock, (double)us / 1000000.0, speed, fps);
}

int main(void)
{
    struct mp_motion_clock clock = {0};
    /* Repeated callbacks and output tick identity at a non-zero media offset. */
    const int64_t base = INT64_C(3600000000);
    CHECK(sample(&clock, base, 1, 60) == 3600.0);
    CHECK(sample(&clock, base + 8333, 1, 60) == 3600.0);
    CHECK(sample(&clock, base + 8333, 1, 60) == 3600.0);
    double second = sample(&clock, base + 16667, 1, 60);
    CHECK(fabs(second - (3600.0 + 1.0 / 60.0)) < 1e-8);
    CHECK(sample(&clock, base + 16667, 1, 60) == second);
    /* Switching target, backwards seek, disable and resume establish new epochs. */
    CHECK(sample(&clock, base + 25000, 1, 120) == 3600.025);
    CHECK(clock.fps == 120 && clock.tick == 0 && clock.elapsed == 0);
    CHECK(sample(&clock, base + 33334, 1, 120) > 3600.025);
    CHECK(sample(&clock, 1000000, 1, 120) == 1.0);
    CHECK(sample(&clock, 1001000, 1, 0) == 1.001);
    CHECK(!clock.initialized);
    CHECK(sample(&clock, 2000000, 1, 60) == 2.0);
    CHECK(sample(&clock, 2001000, 0, 60) == 2.001);
    CHECK(!clock.initialized);
    CHECK(isnan(mp_motion_clock_sample(&clock, NAN, 1, 60)));
    CHECK(!clock.initialized);
    /* At 2x, one 60 Hz wall-clock tick spans twice the media time. */
    CHECK(sample(&clock, 10000000, 2, 60) == 10.0);
    CHECK(sample(&clock, 10016666, 2, 60) == 10.0);
    CHECK(fabs(sample(&clock, 10033334, 2, 60) - (10.0 + 2.0 / 60.0)) < 1e-8);
    /* Explicit owner reset is required for a forward seek / new source. */
    memset(&clock, 0, sizeof(clock));
    CHECK(sample(&clock, 123456789, 1, 60) == 123.456789);
    CHECK(clock.initialized && clock.tick == 0);
    printf("PASS_MOTION_CLOCK_FIXED_SOURCE %u MICROSECONDS_ONLY_NO_GPU\n", checks);
    return 0;
}
