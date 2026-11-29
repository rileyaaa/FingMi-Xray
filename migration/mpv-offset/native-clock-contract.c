/* SPDX-License-Identifier: LGPL-2.1-or-later
 * Three unmodified function bodies from FongMi/mpv f964d1495355d5c6626df3de1d3eeb90ddee2aba,
 * player/sub.c (get_order), sub/dec_sub.c (pts_to_subtitle, pts_from_subtitle).
 * Original source is LGPL-2.1-or-later; see upstream Copyright and LICENSE.LGPL.
 * Minimal fixture declarations supply only the fields those functions read.
 * No libmpv linkage, option dispatch, JNI or actual subtitle rendering is claimed.
 */
#include <assert.h>
#include <math.h>
#include <stdio.h>

#define MP_NOPTS_VALUE (-0x1p+63)
#define STREAM_SUB 0
static const int num_ptracks[] = {2};
struct track { int id; };
struct MPContext { struct track *current_track[2][1]; };
struct mp_subtitle_shared_opts { double sub_delay[2]; };
struct dec_sub {
    struct mp_subtitle_shared_opts *shared_opts;
    int order, play_dir;
    double sub_speed;
};

static int get_order(struct MPContext *mpctx, struct track *track)
{
    for (int n = 0; n < num_ptracks[STREAM_SUB]; n++) {
        if (mpctx->current_track[n][STREAM_SUB] == track)
            return n;
    }
    return -1;
}

// Return the subtitle PTS used for a given video PTS.
static double pts_to_subtitle(struct dec_sub *sub, double pts)
{
    struct mp_subtitle_shared_opts *opts = sub->shared_opts;
    double delay = sub->order < 0 ? 0.0 : opts->sub_delay[sub->order];

    if (pts != MP_NOPTS_VALUE)
        pts = (pts * sub->play_dir - delay) / sub->sub_speed;

    return pts;
}

static double pts_from_subtitle(struct dec_sub *sub, double pts)
{
    struct mp_subtitle_shared_opts *opts = sub->shared_opts;
    double delay = sub->order < 0 ? 0.0 : opts->sub_delay[sub->order];

    if (pts != MP_NOPTS_VALUE)
        pts = (pts * sub->sub_speed + delay) * sub->play_dir;

    return pts;
}

static unsigned checks;
static void close_to(double got, double expected)
{
    assert(fabs(got - expected) < 1e-10);
    checks++;
}
static void order_is(int got, int expected)
{
    assert(got == expected);
    checks++;
}
int main(void)
{
    struct track a = {1}, b = {2}, c = {1}; /* equal ID, distinct track */
    struct MPContext ctx = {{{&a}, {&b}}};
    struct mp_subtitle_shared_opts options = {{.125, -.640}};
    struct dec_sub p = {&options, get_order(&ctx, &a), 1, 1};
    struct dec_sub s = {&options, get_order(&ctx, &b), 1, 1};
    order_is(p.order, 0);
    order_is(s.order, 1);
    order_is(get_order(&ctx, &c), -1);
    close_to(pts_to_subtitle(&p, 5), 4.875);
    close_to(pts_to_subtitle(&s, 5), 5.640);
    close_to(pts_from_subtitle(&p, 4.875), 5);
    close_to(pts_from_subtitle(&s, 5.640), 5);
    options.sub_delay[0] = -.035;
    close_to(pts_to_subtitle(&p, 5), 5.035);
    close_to(pts_to_subtitle(&s, 5), 5.640);
    options.sub_delay[1] = .721;
    close_to(pts_to_subtitle(&p, 5), 5.035);
    close_to(pts_to_subtitle(&s, 5), 4.279);
    /* The same native function determines order for newly created decoders. */
    ctx.current_track[0][STREAM_SUB] = &b;
    ctx.current_track[1][STREAM_SUB] = &c;
    p.order = get_order(&ctx, &b);
    s.order = get_order(&ctx, &c);
    order_is(get_order(&ctx, &a), -1);
    order_is(p.order, 0);
    order_is(s.order, 1);
    close_to(pts_to_subtitle(&p, 5), 5.035);
    close_to(pts_to_subtitle(&s, 5), 4.279);
    struct dec_sub unselected = {&options, -1, 1, 1};
    close_to(pts_to_subtitle(&unselected, 5), 5);
    p.sub_speed = 2;
    close_to(pts_to_subtitle(&p, 5), 2.5175);
    close_to(pts_from_subtitle(&p, 2.5175), 5);
    s.play_dir = -1;
    close_to(pts_to_subtitle(&s, -5), 4.279);
    close_to(pts_from_subtitle(&s, 4.279), -5);
    close_to(pts_to_subtitle(&p, MP_NOPTS_VALUE), MP_NOPTS_VALUE);
    close_to(pts_from_subtitle(&s, MP_NOPTS_VALUE), MP_NOPTS_VALUE);
    struct mp_subtitle_shared_opts new_session = {{0, 0}};
    struct dec_sub new_p = {&new_session, 0, 1, 1};
    struct dec_sub new_s = {&new_session, 1, 1, 1};
    close_to(pts_to_subtitle(&new_p, 5), 5);
    close_to(pts_to_subtitle(&new_s, 5), 5);
    close_to(pts_to_subtitle(&p, 5), 2.5175);
    printf("PASS_FIXED_MPV_CLOCK_EXCERPTS %u NOT_LIBMPV\n", checks);
    return 0;
}
