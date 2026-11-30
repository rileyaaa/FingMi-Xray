/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Public ABI declaration excerpt, no implementation or mock functions.
 * From libbluray 1.4.1 bluray.h @ 19c0f05d3f690618e6a52fa608f03af467ac22de.
 * Local-only: production must use the complete header in the verified prefix.
 * Copyright (C) 2009-2010 Obliter0n, John Stebbins; 2010-2017 Petri Hintukainen.
 */
#ifndef FINGMI_TEST_BLURAY_H
#define FINGMI_TEST_BLURAY_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
typedef struct bluray BLURAY;
typedef struct {
    const char *name;
    uint8_t interactive, accessible, hidden, bdj;
    uint32_t id_ref;
} BLURAY_TITLE;
typedef struct {
    uint8_t bluray_detected;
    const char *disc_name;
    const char *udf_volume_id;
    uint8_t disc_id[20];
    uint8_t no_menu_support, first_play_supported, top_menu_supported;
    uint32_t num_titles;
    const BLURAY_TITLE *const *titles;
    const BLURAY_TITLE *first_play;
    const BLURAY_TITLE *top_menu;
    uint32_t num_hdmv_titles, num_bdj_titles, num_unsupported_titles;
    uint8_t bdj_detected, bdj_supported, libjvm_detected, bdj_handled;
    char bdj_org_id[9], bdj_disc_id[33];
    uint8_t video_format, frame_rate, content_exist_3D, initial_output_mode_preference;
    uint8_t provider_data[32];
    uint8_t aacs_detected, libaacs_detected, aacs_handled;
    int aacs_error_code, aacs_mkbv;
    uint8_t bdplus_detected, libbdplus_detected, bdplus_handled, bdplus_gen;
    uint32_t bdplus_date;
    uint8_t initial_dynamic_range_type;
} BLURAY_DISC_INFO;
typedef struct { uint32_t event, param; } BD_EVENT;
enum { BD_EVENT_ERROR=1, BD_EVENT_READ_ERROR=2, BD_EVENT_ENCRYPTED=3 };
void bd_get_version(int *,int *,int *);
BLURAY *bd_open(const char *,const char *);
void bd_close(BLURAY *);
const BLURAY_DISC_INFO *bd_get_disc_info(BLURAY *);
int bd_play(BLURAY *);
int bd_read_ext(BLURAY *,unsigned char *,int,BD_EVENT *);
/* Target fixed libbluray-1.4.1-checked-seek.patch declaration. The local
 * system 1.3.4 does not export it; JNI's non-Android branch fails closed. */
int bd_seek_time_checked(BLURAY *,uint64_t);
struct bd_overlay_s;
typedef void (*bd_overlay_proc_f)(void *, const struct bd_overlay_s * const);
void bd_register_overlay_proc(BLURAY *, void *, bd_overlay_proc_f);
void bd_set_scr(BLURAY *,int64_t);
int bd_mouse_select(BLURAY *,int64_t,uint16_t,uint16_t);
int bd_menu_call(BLURAY *,int64_t);
int bd_user_input(BLURAY *,int64_t,uint32_t);
#ifdef __cplusplus
}
#endif
#endif
