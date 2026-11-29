// SPDX-License-Identifier: GPL-3.0-only
// Compile the exact projected command body with a test-only MPContext/VO boundary.
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define MP_ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define STREAM_VIDEO 0
#define MPV_EVENT_VIDEO_RECONFIG 1
#define MPV_ERROR_VO_INIT_FAILED -16
#define MP_NOPTS_VALUE (-1e30)
#define MPSEEK_ABSOLUTE 1
#define MPSEEK_EXACT 2
#define MP_ERR(...) ((void)0)
#define bstr0(s) (s)
union m_option_value { const char *s; bool b; int64_t i64; };
struct m_config_option { void *opt; union m_option_value *data; };
struct m_config { union m_option_value value[3]; struct m_config_option option[3]; };
struct track { bool attached_picture; };
struct vo_driver { const char *name; };
struct vo { struct vo_driver *driver; const char *context_name; };
struct mp_image_params { int imgfmt; struct { void *dovi; } repr; };
struct vo_chain { struct track *track; };
struct vo_opts { int64_t WinID; };
struct opts { struct vo_opts *vo; };
struct playlist_entry { int64_t id; };
struct MPContext { struct m_config *mconfig; struct playlist_entry *playing;
  struct track *current_track[1][1]; struct vo *video_out; struct vo_chain *vo_chain;
  bool stop_play,playback_initialized; struct opts *opts; void *log;
  int error_playing; struct {int type;} seek; };
struct mp_cmd_ctx { struct MPContext *mpctx; int num_args; struct {union m_option_value v;} args[3]; bool success; };
static int checks, rebuilds, notifications, writes, frees, seeks, wakes, fatal, mode, format_ok, parse_fail;
static int64_t wid_seen;
static struct vo_driver driver;static struct vo output;static struct vo_chain chain;
#define CHECK(x,label) do { if(!(x)){fprintf(stderr,"FAIL_GPU_NATIVE %s\n",label);exit(1);} checks++; } while(0)
static void m_option_copy(void *opt,void *dst,const void *src){*(union m_option_value*)dst=*(const union m_option_value*)src;}
static void m_config_notify_change_opt_ptr(struct m_config *c,void *data){writes++;}
static void m_option_free(void *opt,void *v){frees++;}
static struct m_config_option *m_config_get_co(struct m_config *c,const char *name){return &c->option[!strcmp(name,"vo")?0:!strcmp(name,"gpu-api")?1:2];}
static int m_option_parse(void *log,void *opt,const char *name,const char *value,union m_option_value *v){if(parse_fail&&!strcmp(name,"gpu-context"))return -1;v->s=value;return 0;}
static void handle_option_callbacks(struct MPContext *c){}
static struct mp_image_params vo_get_current_params(struct vo *vo){return (struct mp_image_params){.imgfmt=format_ok,.repr={.dovi=(void*)1}};}
static int64_t vo_get_video_frame_wid(struct vo *vo){return 77;}
static double get_current_time(struct MPContext *c){return 123.25;}
static void uninit_video_out(struct MPContext *c){c->video_out=NULL;c->vo_chain=NULL;}
static bool try_reinit_video_chain(struct MPContext *c,struct track *track,int64_t wid){
  rebuilds++;wid_seen=wid;bool target=!strcmp(c->mconfig->value[0].s,"gpu-next");
  if(mode==3||(target&&mode==1))return false;
  driver.name=target&&mode==2?"mediacodec_embed":c->mconfig->value[0].s;
  output.driver=&driver;output.context_name=c->mconfig->value[2].s;chain.track=track;
  c->video_out=&output;c->vo_chain=&chain;return true;
}
static int vo_reconfig(struct vo *vo,struct mp_image_params *p){CHECK(!p->repr.dovi,"old dovi metadata discarded");return 0;}
static void mp_notify(struct MPContext *c,int event,void *p){notifications++;}
static void error_on_track(struct MPContext *c,struct track *t){fatal++;}
static void handle_force_window(struct MPContext *c,bool b){}
static void queue_seek(struct MPContext *c,int type,double pts,int exact,int flags){CHECK(pts==123.25&&type==MPSEEK_ABSOLUTE&&exact==MPSEEK_EXACT,"precise retained position");seeks++;}
static void execute_queued_seek(struct MPContext *c){}
static void mp_wakeup_core(struct MPContext *c){wakes++;}
#include <native-command.inc>
static struct m_config config;static struct track track;static struct vo_opts voopts;static struct opts opts;
static struct playlist_entry entry;static struct MPContext c;static struct mp_cmd_ctx cmd;
static void reset(void){
  memset(&config,0,sizeof(config));memset(&track,0,sizeof(track));memset(&c,0,sizeof(c));memset(&cmd,0,sizeof(cmd));
  config.value[0].s="gpu";config.value[1].s="opengl";config.value[2].s="android";
  for(int i=0;i<3;i++)config.option[i].data=&config.value[i];
  driver.name="gpu";output.driver=&driver;output.context_name="android";chain.track=&track;voopts.WinID=55;opts.vo=&voopts;
  entry.id=INT64_C(9007199254740993);c.playing=&entry;c.mconfig=&config;c.current_track[0][0]=&track;c.video_out=&output;c.vo_chain=&chain;c.opts=&opts;c.playback_initialized=true;
  cmd.mpctx=&c;cmd.num_args=3;cmd.args[0].v.b=true;cmd.args[1].v.b=true;cmd.args[2].v.i64=entry.id;
  rebuilds=notifications=writes=frees=seeks=wakes=fatal=mode=parse_fail=0;format_ok=1;wid_seen=0;
}
static bool old_pair(void){return !strcmp(config.value[0].s,"gpu")&&!strcmp(config.value[1].s,"opengl")&&!strcmp(config.value[2].s,"android");}
int main(void){
  reset();cmd_android_set_gpu_output(&cmd);
  CHECK(cmd.success&&rebuilds==1&&writes==3&&seeks==1&&wakes==1&&wid_seen==77,"successful atomic switch");
  CHECK(!strcmp(driver.name,"gpu-next")&&!strcmp(output.context_name,"androidvk")&&!strcmp(config.value[1].s,"vulkan")&&frees==6,"target trio and cleanup");
  reset();cmd.args[2].v.i64--;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&writes==0&&rebuilds==0,"wrong entry rejected");
  reset();c.playing=NULL;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&writes==0,"no playing entry");
  reset();cmd.args[2].v.i64=0;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&writes==0,"nonpositive entry rejected");
  reset();cmd.num_args=2;cmd.args[2].v.i64=0;cmd_android_set_gpu_output(&cmd);CHECK(cmd.success&&rebuilds==1,"old two argument contract");
  reset();driver.name="mediacodec_embed";cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&writes==0,"direct output rejected");
  reset();voopts.WinID=0;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&writes==0,"surface missing rejected");
  reset();c.stop_play=true;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&writes==0,"stopped rejected");
  reset();track.attached_picture=true;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&writes==0,"album art rejected");
  reset();cmd.args[0].v.b=cmd.args[1].v.b=false;cmd_android_set_gpu_output(&cmd);CHECK(cmd.success&&writes==0&&rebuilds==0,"native no-op receipt");
  reset();parse_fail=1;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&writes==0&&old_pair()&&frees==6,"parse all before mutation");
  reset();mode=1;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&rebuilds==2&&old_pair()&&seeks==1&&!fatal,"failed target rollback");
  reset();mode=2;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&rebuilds==2&&old_pair()&&!strcmp(driver.name,"gpu"),"mismatched target rollback");
  reset();mode=3;cmd_android_set_gpu_output(&cmd);CHECK(!cmd.success&&rebuilds==2&&old_pair()&&fatal==1&&c.error_playing==MPV_ERROR_VO_INIT_FAILED,"rollback failure retained");
  reset();c.seek.type=1;cmd_android_set_gpu_output(&cmd);CHECK(cmd.success&&seeks==0,"existing seek preserved");
  printf("PASS_GPU_NATIVE_SOURCE_CONTRACT checks=%d\n",checks);return 0;
}
