/* SPDX-License-Identifier: GPL-3.0-only */
/* Standalone Android executable, never an Exo renderer or packaged library. */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <mpv-motion/motion.h>

static unsigned checks;
#define CHECK(condition) do { if (!(condition)) { \
    fprintf(stderr, "motion SDK contract line %d: %s\n", __LINE__, #condition); \
    return 1; } ++checks; } while (0)

int main(void)
{
    /* Use actual SDK entry points, including its deliberate unsupported path.
     * No EGL/Vulkan context, no fake GPU, no media, no shader execution. */
    CHECK(!mp_motion_supported(NULL));
    CHECK(!mp_motion_hdr_supported(NULL));
    CHECK(mp_motion_create(NULL, 480) == NULL);
    CHECK(mp_motion_create(NULL, 0) == NULL);
    CHECK(!mp_motion_capture_supported(NULL, NULL));
    struct mp_motion *owner = NULL;
    mp_motion_reset(owner);
    mp_motion_destroy(&owner);
    CHECK(owner == NULL);
    struct mp_motion_stats stats = mp_motion_get_stats(owner);
    CHECK(stats.analyzed_pairs == 0 && stats.generated_frames == 0 && stats.repeated_frames == 0);
    CHECK(!mp_motion_shader_supported(owner));
    CHECK(mp_motion_prepare_view(owner, NULL) == MP_MOTION_UNSUPPORTED);
    struct mp_motion_frame frame = {.id = 123};
    CHECK(mp_motion_capture_frame(owner, NULL, 16, 16, &frame) == MP_MOTION_ERROR);
    CHECK(frame.id == 0 && frame.owner == NULL);
    /* The non-null sentinel is never dereferenced: the SDK clears output
     * before validating missing owners/views or invalid interpolation phase. */
    pl_tex result = (pl_tex)(uintptr_t)1;
    CHECK(mp_motion_render_views(owner, NULL, NULL, 0.5f, &result) == MP_MOTION_UNSUPPORTED);
    CHECK(result == NULL);
    result = (pl_tex)(uintptr_t)1;
    CHECK(mp_motion_render_views(owner, NULL, NULL, NAN, &result) == MP_MOTION_ERROR);
    CHECK(result == NULL);
    struct pl_frame output = {.num_planes = 1};
    CHECK(mp_motion_render_frames_owned(owner, NULL, NULL, 0.5f, &output) == MP_MOTION_UNSUPPORTED);
    CHECK(output.num_planes == 0);
    CHECK(mp_motion_append_view_shader(owner, NULL, NULL, 0.5f, NULL) == MP_MOTION_UNSUPPORTED);
    CHECK(mp_motion_append_single_view_shader(owner, NULL, NULL) == MP_MOTION_UNSUPPORTED);
    printf("PASS_MOTION_SDK_NO_GPU_CONTRACT %u NOT_INTERPOLATION_OR_PLAYBACK\n", checks);
    return 0;
}
