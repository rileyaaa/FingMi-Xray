// SPDX-License-Identifier: GPL-3.0-only
// Exact functions extracted from the fixed native sources; isolated core/VO fixture.
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#define MPV_FORMAT_INT64 4
#define MPV_FORMAT_NODE_ARRAY 7
#define M_PROPERTY_GET_TYPE 1
#define M_PROPERTY_GET 2
#define M_PROPERTY_OK 1
#define M_PROPERTY_NOT_IMPLEMENTED -1
#define CONF_TYPE_STRING 1
#define VO_EVENT_WIN_STATE 1
#define MP_ERR(...) ((void)0)
#define bstr0(s) (s)
struct mpv_node_list;
struct mpv_node { union {int64_t int64; struct mpv_node_list *list;} u; int format; };
struct mpv_node_list {int num; struct mpv_node *values;};
struct vo_android_surface_frame {int64_t token,wid; int width,height;};
struct mp_vo_opts {int64_t WinID; struct {int w,h;} android_surface_size; struct mpv_node android_surface_frame;};
struct vo_android_state {void *native_window; int64_t wid; struct vo_android_surface_frame drawn,presented;};
struct vo_internal {int lock; bool hasframe_rendered; struct vo_android_surface_frame android_surface_frame;};
struct priv {bool submitted_video; int64_t video_wid;};
struct vo {struct vo_internal *in; struct mp_vo_opts *opts; struct vo_android_state *android; struct priv *priv;};
struct command_ctx {int64_t owned_surface_frame_token,last_owned_surface_frame_token;};
struct playlist_entry {int64_t id;};
struct MPOpts {struct mp_vo_opts *vo;};
typedef struct MPContext {struct MPOpts *opts; struct command_ctx *command_ctx; struct playlist_entry *playing; struct vo *video_out; bool playback_initialized,stop_play,restart_complete; void *vo_chain,*mconfig;} MPContext;
struct mp_cmd_ctx {MPContext *mpctx; struct {union {int64_t i64; int i;} v;} args[5]; bool success;};
struct m_option {int type;}; struct m_property {int unused;};
static struct mpv_node vals[5]; static struct mpv_node_list list; static int checks,notifications,events; static bool fail_set;
#define CHECK(x) do { if (!(x)) {fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); abort();} checks++; } while(0)
static int m_config_set_option_node(void *cfg,const char *name,struct mpv_node *n,int flags) {(void)name;(void)flags; if(fail_set)return -1; struct mp_vo_opts *o=cfg; list.num=n->u.list->num; list.values=vals; memcpy(vals,n->u.list->values,list.num*sizeof(*vals)); o->android_surface_frame=(struct mpv_node){.format=n->format,.u.list=&list};return 0;}
static char *talloc_asprintf(void *unused,const char *fmt,...) {(void)unused; va_list ap; va_start(ap,fmt);char *s=NULL; if(vasprintf(&s,fmt,ap)<0)abort();va_end(ap);return s;}
static void handle_option_callbacks(MPContext *c){(void)c;}
static void mp_notify_property(MPContext *c,const char *s){(void)c;assert(!strcmp(s,"android-video-surface-frame-owned"));notifications++;}
static int ANativeWindow_getWidth(void *w){(void)w;return 640;}
static int ANativeWindow_getHeight(void *w){(void)w;return 360;}
static void vo_event(struct vo *v,int e){(void)v;assert(e==VO_EVENT_WIN_STATE);events++;}
static void mp_mutex_lock(int *m){assert(!*m);*m=1;}
static void mp_mutex_unlock(int *m){assert(*m);*m=0;}
void vo_get_android_surface_frame(struct vo *,const struct mp_vo_opts *,struct vo_android_surface_frame *);
void vo_android_publish_surface_frame(struct vo *,const struct vo_android_surface_frame *);
bool vo_has_rendered_frame(struct vo *);
#include <core-functions.h>
#include <vo-functions.h>
static bool request(MPContext *c,int64_t t,int w,int h,int64_t wid,int64_t entry){struct mp_cmd_ctx cmd={.mpctx=c};cmd.args[0].v.i64=t;cmd.args[1].v.i=w;cmd.args[2].v.i=h;cmd.args[3].v.i64=wid;cmd.args[4].v.i64=entry;cmd_android_surface_frame_for_owner(&cmd);return cmd.success;}
static void cancel(MPContext *c,int64_t t){struct mp_cmd_ctx cmd={.mpctx=c};cmd.args[0].v.i64=t;cmd_android_surface_frame_cancel_owned(&cmd);CHECK(cmd.success);}
static bool receipt(MPContext *c,const char *expected){char *s=NULL;assert(mp_property_owned_android_surface_frame(c,NULL,M_PROPERTY_GET,&s)==M_PROPERTY_OK);bool ok=!strcmp(s,expected);free(s);return ok;}
int main(void){
 struct mp_vo_opts o={.WinID=71,.android_surface_size={640,360}};struct MPOpts opts={&o};struct playlist_entry e={19};struct command_ctx cmd={0};struct vo_android_state a={.native_window=&o,.wid=71};struct vo_internal in={.hasframe_rendered=true};struct priv p={.submitted_video=true,.video_wid=71};struct vo v={&in,&o,&a,&p};MPContext c={.opts=&opts,.command_ctx=&cmd,.playing=&e,.video_out=&v,.playback_initialized=true,.restart_complete=true,.vo_chain=&v,.mconfig=&o};
 CHECK(!request(&c,1,640,360,71,20));CHECK(!request(&c,1,640,360,72,19));CHECK(!request(&c,1,800,360,71,19));c.stop_play=true;CHECK(!request(&c,1,640,360,71,19));c.stop_play=false;c.playback_initialized=false;CHECK(!request(&c,1,640,360,71,19));c.playback_initialized=true;c.restart_complete=false;CHECK(!request(&c,1,640,360,71,19));c.restart_complete=true;
 fail_set=true;CHECK(!request(&c,1,640,360,71,19));fail_set=false;CHECK(request(&c,1,640,360,71,19));CHECK(receipt(&c,"0:0:0"));
 vo_android_surface_frame_drawn(&v,640,360);CHECK(receipt(&c,"0:0:0"));vo_android_surface_frame_presented(&v,800,360);CHECK(receipt(&c,"0:0:0"));vo_android_surface_frame_drawn(&v,640,360);vo_android_surface_frame_presented(&v,640,360);CHECK(receipt(&c,"1:640:360"));CHECK(events==1);
 e.id=20;CHECK(receipt(&c,"0:0:0"));e.id=19;invalidate_owned_android_surface_frame(&c);CHECK(receipt(&c,"0:0:0"));CHECK(!request(&c,1,640,360,71,19));CHECK(request(&c,2,640,360,71,19));cancel(&c,1);CHECK(cmd.owned_surface_frame_token==2);update_surface_frame(&v);CHECK(receipt(&c,"0:0:0"));
 in.hasframe_rendered=false;vo_android_surface_frame_drawn(&v,640,360);vo_android_surface_frame_presented(&v,640,360);CHECK(receipt(&c,"0:0:0"));CHECK(!a.presented.token || a.presented.token==1);
 in.hasframe_rendered=true;vo_android_surface_frame_drawn(&v,640,360);in.hasframe_rendered=false;vo_android_surface_frame_presented(&v,640,360);CHECK(a.presented.token==1);in.hasframe_rendered=true;vo_android_surface_frame_drawn(&v,640,360);vo_android_surface_frame_presented(&v,640,360);CHECK(receipt(&c,"2:640:360"));
 o.android_surface_size.w=800;CHECK(receipt(&c,"0:0:0"));int w,h;CHECK(vo_android_surface_size(&v,&w,&h)&&w==800&&h==360);invalidate_owned_android_surface_frame(&c);o.android_surface_size.w=640;CHECK(receipt(&c,"0:0:0"));CHECK(request(&c,3,640,360,71,19));vo_android_surface_frame_drawn(&v,640,360);o.WinID=72;vo_android_surface_frame_presented(&v,640,360);CHECK(receipt(&c,"0:0:0"));CHECK(a.presented.token==2);invalidate_owned_android_surface_frame(&c);o.WinID=71;
 CHECK(request(&c,4,640,360,71,19));vo_android_surface_frame_drawn(&v,640,360);CHECK(request(&c,5,640,360,71,19));vo_android_surface_frame_presented(&v,640,360);CHECK(receipt(&c,"0:0:0"));vo_android_surface_frame_drawn(&v,640,360);vo_android_surface_frame_presented(&v,640,360);CHECK(receipt(&c,"5:640:360"));cancel(&c,5);CHECK(receipt(&c,"0:0:0"));
 CHECK(request(&c,6,640,360,71,19));struct mp_cmd_ctx legacy={.mpctx=&c};legacy.args[0].v.i64=6;legacy.args[1].v.i=800;legacy.args[2].v.i=450;cmd_android_surface_frame(&legacy);CHECK(legacy.success);CHECK(vo_android_surface_size(&v,&w,&h)&&w==800&&h==450);update_surface_frame(&v);CHECK(a.presented.token==6);CHECK(receipt(&c,"0:0:0"));CHECK(notifications>=8);printf("PASS_OWNED_FRAME_CORE checks=%d\n",checks);
}
