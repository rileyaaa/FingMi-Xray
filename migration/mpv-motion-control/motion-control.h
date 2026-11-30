// SPDX-License-Identifier: GPL-3.0-only
#ifndef FINGMI_MOTION_CONTROL_H
#define FINGMI_MOTION_CONTROL_H
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

static inline bool motion_owner_matches(int64_t entry, int64_t playing,
                                        int64_t wid, int64_t current_wid)
{
    return entry > 0 && entry == playing && wid != 0 && wid != -1 && wid == current_wid;
}

static inline bool motion_config_healthy(int fps, bool supported, const char *state)
{
    if (!state)
        return false;
    if (fps == 0)
        return strcmp(state, "disabled") == 0;
    return fps > 0 && fps <= 240 && supported &&
        (strcmp(state, "ready") == 0 || strcmp(state, "source") == 0 ||
         strcmp(state, "idle") == 0 || strcmp(state, "active") == 0 ||
         strcmp(state, "paused") == 0);
}

static inline int64_t motion_retained_receipt(int64_t token, int64_t old_epoch,
                                             int old_fps, int64_t epoch, int fps,
                                             bool supported, const char *state)
{
    return token > 0 && old_epoch == epoch && old_fps == fps &&
        motion_config_healthy(fps, supported, state) ? token : 0;
}
#endif
