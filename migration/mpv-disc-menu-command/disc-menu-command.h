// SPDX-License-Identifier: LGPL-2.1-or-later
#ifndef MPV_DISC_MENU_COMMAND_H
#define MPV_DISC_MENU_COMMAND_H
#include <stdbool.h>
#include <stdint.h>

static inline bool disc_menu_entry_matches(int64_t expected, int64_t playing)
{
    return expected > 0 && playing == expected;
}

static inline bool disc_menu_can_submit(bool have, bool failed, bool opening,
                                        bool supported, bool active)
{
    return have && !failed && (opening ? supported : active);
}

// Map an actual output viewport point through the displayed source rectangle.
static inline bool disc_menu_map_point(double wx, double wy,
    int dx0, int dy0, int dx1, int dy1, int sx0, int sy0, int sx1, int sy1,
    int fw, int fh, int rotate, bool flip, int src_w, int src_h, int *out_x, int *out_y)
{
    double dw = (double)dx1 - dx0, dh = (double)dy1 - dy0;
    if (dw <= 0 || dh <= 0 || src_w <= 0 || src_h <= 0)
        return false;
    double fx = (wx - dx0) / dw, fy = (wy - dy0) / dh;
    if (!(fx >= 0 && fx <= 1 && fy >= 0 && fy <= 1))
        return false;
    if (rotate % 180 == 90) {
        int t = fw; fw = fh; fh = t;
    }
    if (fw <= 0 || fh <= 0)
        return false;
    double vx = (sx0 + fx * ((double)sx1 - sx0)) / fw;
    double vy = (sy0 + fy * ((double)sy1 - sy0)) / fh;
    if (!(vx >= 0 && vx <= 1 && vy >= 0 && vy <= 1))
        return false;
    if (rotate % 180 == 90) {
        double t = vx; vx = vy; vy = t;
    }
    if (rotate == 90 || rotate == 180)
        vy = 1 - vy;
    if (rotate == 180 || rotate == 270)
        vx = 1 - vx;
    if (flip)
        vy = 1 - vy;
    int x = (int)(vx * src_w), y = (int)(vy * src_h);
    *out_x = x < src_w ? x : src_w - 1;
    *out_y = y < src_h ? y : src_h - 1;
    return true;
}
#endif
