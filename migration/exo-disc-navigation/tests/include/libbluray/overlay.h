/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Public declarations from libbluray 1.4.1 overlay.h
 * blob 394bf80ee09e5f4a25ed9652e50bc3cd2f141d48.
 * Copyright (C) 2010-2017 Petri Hintukainen.
 * Test ABI excerpt, not the production header or an implementation.
 */
#pragma once
#include <stdint.h>
enum { BD_OVERLAY_PG=0, BD_OVERLAY_IG=1 };
enum { BD_OVERLAY_INIT=0, BD_OVERLAY_CLOSE=1, BD_OVERLAY_CLEAR=2,
       BD_OVERLAY_DRAW=3, BD_OVERLAY_WIPE=4, BD_OVERLAY_HIDE=5, BD_OVERLAY_FLUSH=6 };
typedef struct bd_pg_palette_entry_s { uint8_t Y, Cr, Cb, T; } BD_PG_PALETTE_ENTRY;
typedef struct bd_pg_rle_elem_s { uint16_t len, color; } BD_PG_RLE_ELEM;
typedef struct bd_overlay_s {
    int64_t pts;
    uint8_t plane, cmd, palette_update_flag;
    uint16_t x, y, w, h;
    const BD_PG_PALETTE_ENTRY* palette;
    const BD_PG_RLE_ELEM* img;
} BD_OVERLAY;
