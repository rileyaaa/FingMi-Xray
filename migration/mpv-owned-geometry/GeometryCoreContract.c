// SPDX-License-Identifier: GPL-3.0-only
// Exact functions extracted from the fixed native sources; isolated core/VO fixture.
#define _GNU_SOURCE
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <inttypes.h>
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdarg.h>
#include <string.h>
#define MPV_FORMAT_NONE 0
#define MPV_FORMAT_DOUBLE 5
#define MPV_FORMAT_INT64 4
#define MP_ARRAY_SIZE(a) ((int)(sizeof(a)/sizeof((a)[0])))
#define MPMIN(a,b) ((a)<(b)?(a):(b))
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
struct mpv_node { union {int64_t int64; double double_; struct mpv_node_list *list;} u; int format; };
struct mpv_node_list {int num; struct mpv_node *values;};
struct vo_android_surface_frame {int64_t token,wid; int width,height;};
struct mp_vo_opts {int64_t WinID; struct {int w,h;} android_surface_size; struct mpv_node android_surface_frame,android_video_geometry; bool android_video_surface_transform,keepaspect,recenter; float scale_x,scale_y,panscan,zoom,pan_x,pan_y,align_x,align_y,margin_x[2],margin_y[2],force_monitor_aspect,monitor_pixel_aspect; int unscaled;};
struct vo_android_state {void *native_window; int64_t wid; struct vo_android_surface_frame drawn,presented;};
struct vo_internal {int lock; bool hasframe_rendered; struct vo_android_surface_frame android_surface_frame;};
struct priv {bool submitted_video; int64_t video_wid;};
struct vo_driver {const char *name; int caps;};
struct vo {struct vo_internal *in; struct mp_vo_opts *opts; struct vo_android_state *android; struct priv *priv; const struct vo_driver *driver; const char *context_name; bool config_ok,active; void *params,*log; double monitor_par;};
struct mp_osd_res {int w,h,ml,mt,mr,mb; double display_par,video_aspect;};
struct android_osd_overlay {struct vo *vo; int width,height; struct mp_osd_res osd_res; bool geometry_dirty;};
struct mp_rect {int x0,y0,x1,y1;};
static void mp_get_src_dst_rects(void *log,struct mp_vo_opts *opts,int caps,void *params,int w,int h,double par,struct mp_rect *src,struct mp_rect *dst,struct mp_osd_res *osd){(void)log;(void)opts;(void)caps;(void)params;(void)src;(void)dst;*osd=(struct mp_osd_res){.w=w,.h=h,.display_par=par};}
struct command_ctx {int64_t owned_surface_frame_token,last_owned_surface_frame_token;};
struct playlist_entry {int64_t id;};
struct MPOpts {struct mp_vo_opts *vo;};
typedef struct MPContext {struct MPOpts *opts; struct command_ctx *command_ctx; struct playlist_entry *playing; struct vo *video_out; bool playback_initialized,stop_play,restart_complete; void *vo_chain,*mconfig;} MPContext;
struct mp_cmd_ctx {MPContext *mpctx; struct {union {int64_t i64; int i; double d;} v;} args[12]; bool success; int num_args;};
struct m_option {int type;}; struct m_property {int unused;};
static struct mpv_node vals[6],geom[7]; static struct mpv_node_list list,geom_list; static int checks,notifications,events; static bool fail_set;
#define CHECK(x) do { if (!(x)) {fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); abort();} checks++; } while(0)
static int m_config_set_option_node(void *cfg,const char *name,struct mpv_node *n,int flags) {
    (void)name;(void)flags;if(fail_set)return -1;struct mp_vo_opts *o=cfg;
    if(n->format==MPV_FORMAT_NONE){o->android_surface_frame=*n;return 0;}
    list.num=n->u.list->num;list.values=vals;memcpy(vals,n->u.list->values,list.num*sizeof(*vals));
    if(list.num==6){geom_list.num=vals[5].u.list->num;geom_list.values=geom;memcpy(geom,vals[5].u.list->values,geom_list.num*sizeof(*geom));vals[5].u.list=&geom_list;}
    o->android_surface_frame=(struct mpv_node){.format=n->format,.u.list=&list};return 0;
}
static bool vo_get_android_video_surface_transform(struct vo *v){return v->active;}
bool android_osd_geometry_from_node(const struct mpv_node *,struct mp_osd_res *);
bool android_osd_owned_geometry_compatible(const struct mp_vo_opts *);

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
#include <overlay-functions.h>
static bool request(MPContext *c,int64_t t,int w,int h,int64_t wid,int64_t entry){struct mp_cmd_ctx cmd={.mpctx=c,.num_args=5};cmd.args[0].v.i64=t;cmd.args[1].v.i=w;cmd.args[2].v.i=h;cmd.args[3].v.i64=wid;cmd.args[4].v.i64=entry;cmd_android_surface_frame_for_owner(&cmd);return cmd.success;}
static void cancel(MPContext *c,int64_t t){struct mp_cmd_ctx cmd={.mpctx=c};cmd.args[0].v.i64=t;cmd_android_surface_frame_cancel_owned(&cmd);CHECK(cmd.success);}
static bool receipt(MPContext *c,const char *expected){char *s=NULL;assert(mp_property_owned_android_surface_frame(c,NULL,M_PROPERTY_GET,&s)==M_PROPERTY_OK);bool ok=!strcmp(s,expected);free(s);return ok;}

static bool geometry(MPContext *c,int64_t t,int64_t wid,int64_t entry,int left,int top,int right,int bottom,double aspect){
    struct mp_cmd_ctx cmd={.mpctx=c,.num_args=12};
    cmd.args[0].v.i64=t;cmd.args[1].v.i=640;cmd.args[2].v.i=360;
    cmd.args[3].v.i64=wid;cmd.args[4].v.i64=entry;
    int g[]={1920,1080,left,top,right,bottom};for(int n=0;n<6;n++)cmd.args[n+5].v.i=g[n];
    cmd.args[11].v.d=aspect;cmd_android_surface_frame_for_owner(&cmd);return cmd.success;
}
int main(void){
 struct mp_vo_opts o={.WinID=71,.android_surface_size={640,360},.keepaspect=true,.scale_x=1,.scale_y=1,.monitor_pixel_aspect=1};struct MPOpts opts={&o};struct playlist_entry e={19};struct command_ctx cmd={0};struct vo_android_state a={.native_window=&o,.wid=71};struct vo_internal in={.hasframe_rendered=true};struct priv p={.submitted_video=true,.video_wid=71};struct vo_driver gpu={.name="gpu"},next={.name="gpu-next"},direct={.name="mediacodec_embed"};
 struct vo v={.in=&in,.opts=&o,.android=&a,.priv=&p,.driver=&gpu,.context_name="android",.config_ok=true};struct android_osd_overlay overlay={.vo=&v,.width=640,.height=360};struct mp_osd_res res={0};MPContext c={.opts=&opts,.command_ctx=&cmd,.playing=&e,.video_out=&v,.playback_initialized=true,.restart_complete=true,.vo_chain=&v,.mconfig=&o};
 CHECK(!android_osd_overlay_transforms_video(&overlay));
 CHECK(!geometry(&c,1,71,20,0,0,1920,1080,1.8));
 CHECK(!geometry(&c,1,72,19,0,0,1920,1080,1.8));
 CHECK(!geometry(&c,1,71,19,0,0,0,1080,1.8));
 CHECK(!geometry(&c,1,71,19,INT_MIN,0,1920,1080,1.8));
 CHECK(!geometry(&c,1,71,19,0,0,1920,1080,NAN));
 v.driver=&direct;CHECK(!geometry(&c,1,71,19,0,0,1920,1080,1.8));v.driver=&gpu;
 v.context_name="x11";CHECK(!geometry(&c,1,71,19,0,0,1920,1080,1.8));v.context_name="android";
 v.config_ok=false;CHECK(!geometry(&c,1,71,19,0,0,1920,1080,1.8));v.config_ok=true;
 fail_set=true;CHECK(!geometry(&c,1,71,19,0,0,1920,1080,1.8));fail_set=false;
 o.scale_x=2;CHECK(!geometry(&c,1,71,19,0,0,1920,1080,1.8));o.scale_x=1;
 o.panscan=1;CHECK(!geometry(&c,1,71,19,0,0,1920,1080,1.8));o.panscan=0;
 CHECK(geometry(&c,1,71,19,-200,100,2000,980,1.5));
 CHECK(o.android_surface_frame.u.list->num==6 && !o.android_video_surface_transform);
 CHECK(host_geometry(&overlay,&res)&&res.w==1920&&res.h==1080&&res.ml==-200&&res.mt==100&&res.mr==-80&&res.mb==100&&res.video_aspect==1.5);
 v.params=&o;update_geometry(&overlay);CHECK(overlay.osd_res.w==640&&overlay.osd_res.h==360&&overlay.osd_res.ml==0);
 overlay.width=1920;overlay.height=1080;update_geometry(&overlay);CHECK(overlay.osd_res.w==1920&&overlay.osd_res.ml==-200&&overlay.osd_res.mr==-80);
 overlay.width=0;overlay.height=0;CHECK(android_osd_overlay_transforms_video(&overlay));
 overlay.width=640;overlay.height=360;
 int w,h;CHECK(vo_android_surface_size(&v,&w,&h)&&w==640&&h==360);
 o.pan_x=0.2;CHECK(!host_geometry(&overlay,&res));o.pan_x=0;
 CHECK(receipt(&c,"0:0:0"));
 vo_android_surface_frame_drawn(&v,640,360);vo_android_surface_frame_presented(&v,640,360);CHECK(a.presented.token==0);
 v.active=true;vo_android_surface_frame_drawn(&v,640,360);CHECK(receipt(&c,"0:0:0"));
 v.active=false;vo_android_surface_frame_presented(&v,640,360);CHECK(a.presented.token==0);
 v.active=true;vo_android_surface_frame_drawn(&v,640,360);vo_android_surface_frame_presented(&v,640,360);CHECK(receipt(&c,"1:640:360"));
 o.scale_x=2;CHECK(receipt(&c,"0:0:0"));o.scale_x=1;
 CHECK(!geometry(&c,2,71,19,0,0,0,1080,1.5));CHECK(receipt(&c,"1:640:360"));
 CHECK(geometry(&c,2,71,19,20,0,1900,1080,1.75));CHECK(receipt(&c,"0:0:0"));
 cancel(&c,1);CHECK(host_geometry(&overlay,&res)&&res.ml==20);CHECK(receipt(&c,"0:0:0"));
 v.driver=&direct;CHECK(!host_geometry(&overlay,&res));v.active=false;update_surface_frame(&v);CHECK(a.presented.token==1);
 v.driver=&next;v.context_name="androidvk";CHECK(host_geometry(&overlay,&res));v.active=true;
 vo_android_surface_frame_drawn(&v,640,360);vo_android_surface_frame_presented(&v,640,360);CHECK(receipt(&c,"2:640:360"));
 o.android_surface_size.w=800;CHECK(!host_geometry(&overlay,&res)&&receipt(&c,"0:0:0"));invalidate_owned_android_surface_frame(&c);o.android_surface_size.w=640;
 CHECK(!host_geometry(&overlay,&res)&&receipt(&c,"0:0:0"));
 CHECK(geometry(&c,3,71,19,0,0,1920,1080,0));cancel(&c,3);CHECK(o.android_surface_frame.format==MPV_FORMAT_NONE&&!host_geometry(&overlay,&res));
 CHECK(geometry(&c,4,71,19,0,0,1920,1080,0));e.id=20;CHECK(receipt(&c,"0:0:0"));invalidate_owned_android_surface_frame(&c);CHECK(!host_geometry(&overlay,&res));e.id=19;
 CHECK(request(&c,5,640,360,71,19));CHECK(!host_geometry(&overlay,&res)&&o.android_surface_frame.u.list->num==5);
 // Legacy geometry and frame-only behavior remain independent.
 struct mpv_node old_values[6];for(int n=0;n<6;n++)old_values[n]=(struct mpv_node){.format=MPV_FORMAT_INT64,.u.int64=(int[]){640,360,0,0,640,360}[n]};
 struct mpv_node_list old_list={.num=6,.values=old_values};o.android_video_geometry=(struct mpv_node){.format=MPV_FORMAT_NODE_ARRAY,.u.list=&old_list};o.android_video_surface_transform=true;
 CHECK(host_geometry(&overlay,&res)&&res.w==640&&res.h==360);cancel(&c,5);CHECK(host_geometry(&overlay,&res));o.android_video_surface_transform=false;
 CHECK(!host_geometry(&overlay,&res));
 struct mp_cmd_ctx legacy={.mpctx=&c};legacy.args[0].v.i64=6;legacy.args[1].v.i=800;legacy.args[2].v.i=450;
 cmd_android_surface_frame(&legacy);CHECK(legacy.success&&vo_android_surface_size(&v,&w,&h)&&w==800&&h==450);
 CHECK(!host_geometry(&overlay,&res)&&receipt(&c,"0:0:0"));printf("PASS_OWNED_GEOMETRY_CORE checks=%d\n",checks);
}
