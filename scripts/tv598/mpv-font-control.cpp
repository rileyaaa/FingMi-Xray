// Uses the exact APK's libmpv and OS fonts with authored local media only.
#include <jni.h>
#include <mpv/client.h>
#include <mpv/stream_cb.h>
#include <atomic>
#include <algorithm>
#include <cstdio>
#include <sys/stat.h>
#include <string>
#include <cstring>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <thread>
extern "C" int av_jni_set_java_vm(void*,void*);
extern "C" void* av_jni_get_java_vm(void*);
extern "C" JNIEXPORT jint JNICALL JNI_OnLoad(JavaVM*vm,void*) { return vm && av_jni_set_java_vm(vm,nullptr)>=0 && av_jni_get_java_vm(nullptr)==vm ? JNI_VERSION_1_6 : JNI_ERR; }
static bool same(int i,const char *a,const char *b) {
 if(!a||!b)return false;
 if(i>3&&i!=9&&i!=10&&i!=14&&i!=15)return std::strcmp(a,b)==0;
 char *x=nullptr,*y=nullptr;double u=std::strtod(a,&x),v=std::strtod(b,&y);
 return x!=a&&y!=b&&!*x&&!*y&&std::isfinite(u)&&std::isfinite(v)&&std::abs(u-v)<.001;
}
// Local authored bytes under the same callback-protocol origin policy as TV.
// No network/URL authority, no files selected by an external caller.
static constexpr char ownedUri[]="fm593owned://0123456789abcdef0123456789abcdef";
struct Source {std::string path;std::atomic<long long> reads{0},seeks{0};};
struct Cookie {Source *source;FILE *file;int64_t length;std::atomic<bool> cancelled{false};};
static int openOwned(void *context,char *uri,mpv_stream_cb_info *out) {
 if(!context||!uri||std::strcmp(uri,ownedUri))return MPV_ERROR_LOADING_FAILED;
 auto *source=static_cast<Source*>(context);FILE *file=std::fopen(source->path.c_str(),"rb");
 struct stat st{};if(!file)return MPV_ERROR_LOADING_FAILED;
 if(fstat(fileno(file),&st)||!S_ISREG(st.st_mode)||st.st_size<=0){std::fclose(file);return MPV_ERROR_LOADING_FAILED;}
 auto*c=new Cookie{source,file,st.st_size};out->cookie=c;
 out->read_fn=[](void*value,char*data,uint64_t bytes)->int64_t {auto*c=static_cast<Cookie*>(value);if(c->cancelled)return -1;++c->source->reads;auto n=std::fread(data,1,std::min<uint64_t>(bytes,65536),c->file);return n?int64_t(n):(std::ferror(c->file)?-1:0);};
 out->seek_fn=[](void*value,int64_t at)->int64_t {auto*c=static_cast<Cookie*>(value);if(c->cancelled||at<0||at>c->length)return MPV_ERROR_GENERIC;++c->source->seeks;if(fseeko(c->file,at,SEEK_SET))return MPV_ERROR_GENERIC;return at;};
 out->size_fn=[](void*value)->int64_t {return static_cast<Cookie*>(value)->length;};
 out->cancel_fn=[](void*value){static_cast<Cookie*>(value)->cancelled=true;};
 out->close_fn=[](void*value){auto*c=static_cast<Cookie*>(value);std::fclose(c->file);delete c;};
 return 0;
}
extern "C" JNIEXPORT jstring JNICALL Java_org_fingmi_tv598fontcontrol_MpvFontControl_probe(
 JNIEnv *env,jclass,jobject surface,jstring path,jobjectArray values) {
 std::string report;auto line=[&](const char*k,long long v){report+=std::string(k)+"="+std::to_string(v)+"\n";};
 mpv_handle*p=mpv_create();if(!p)return env->NewStringUTF("CREATE_FAILURE\n");
 jobject ref=env->NewGlobalRef(surface);int64_t window=(int64_t)(uintptr_t)ref;
 int init=0;for(auto kv:{std::pair{"config","no"},{"terminal","no"},{"vo","gpu"},{"ao","null"},{"gpu-api","opengl"},{"gpu-context","android"},{"pause","no"},{"autoload-files","no"},{"osd-level","0"},{"keep-open","yes"},{"start","30"}})if(mpv_set_option_string(p,kv.first,kv.second)<0)++init;
 if(mpv_set_option(p,"wid",MPV_FORMAT_INT64,&window)<0)++init;
 line("INIT_OPTION_FAILURES",init);int initialized=mpv_initialize(p);line("INITIALIZED",initialized>=0);
 if(initialized>=0){
 mpv_request_log_messages(p,"v");
 const char*filename=env->GetStringUTFChars(path,nullptr);auto*source=new Source;source->path=filename;env->ReleaseStringUTFChars(path,filename);line("OWNED_CALLBACK_REGISTERED",mpv_stream_cb_add_ro(p,"fm593owned",source,openOwned)>=0);const char*args[]={"loadfile",ownedUri,nullptr};line("LOAD_SUBMITTED",mpv_command(p,args)>=0);
 const char*names[]={"options/sub-pos","options/secondary-sub-pos","options/sub-scale","options/sub-bitmap-brightness","options/sub-ass-override","options/secondary-sub-ass-override","options/sub-color","options/sub-back-color","options/sub-outline-color","options/sub-outline-size","options/sub-shadow-offset","options/sub-border-style","options/sub-font","options/sub-fonts-dir","options/sub-font-size","options/sub-margin-y"};
 int64_t absent=0,failed=0,mismatch=0,unchanged=0;bool loaded=false,applied=false,cue=false,cueAfterStyle=false,switchedSecond=false,switchedFirst=false,cueAfterSwitch=false;int fonts=0,fontselect=0,missing=0,noProvider=0;
 auto start=std::chrono::steady_clock::now();auto loadedAt=start;
 while(std::chrono::steady_clock::now()-start<std::chrono::seconds(24)){
  mpv_event*event=mpv_wait_event(p,.1);
  if(event->event_id==MPV_EVENT_FILE_LOADED&&!loaded){loaded=true;loadedAt=std::chrono::steady_clock::now();line("SID_SET",mpv_set_property_string(p,"sid","1")>=0);}
  if(event->event_id==MPV_EVENT_LOG_MESSAGE){auto*log=(mpv_event_log_message*)event->data;
   if(log&&log->text){if(std::strstr(log->text,"Loading font file"))++fonts;if(std::strstr(log->text,"fontselect:"))++fontselect;if(std::strstr(log->text,"Glyph")&&std::strstr(log->text,"not found"))++missing;if(std::strstr(log->text,"Using font provider none"))++noProvider;}}
  if(loaded&&!applied&&std::chrono::steady_clock::now()-loadedAt>=std::chrono::seconds(10)){
   applied=true;
   for(int i=0;i<16;++i){char*before=mpv_get_property_string(p,names[i]);if(!before)absent|=1LL<<i;mpv_free(before);
    auto bytes=(jbyteArray)env->GetObjectArrayElement(values,i);jsize n=env->GetArrayLength(bytes);std::string wanted(n,'\0');env->GetByteArrayRegion(bytes,0,n,(jbyte*)wanted.data());env->DeleteLocalRef(bytes);
    char*prior=mpv_get_property_string(p,names[i]);bool skip=same(i,wanted.c_str(),prior);mpv_free(prior);
    if(skip){++unchanged;continue;} // exact product nativeCaptionStyle behavior
    if(mpv_set_property_string(p,names[i],wanted.c_str())<0)failed|=1LL<<i;
    char*actual=mpv_get_property_string(p,names[i]);if(!same(i,wanted.c_str(),actual))mismatch|=1LL<<i;mpv_free(actual);
   }
  }
  if(applied&&!switchedSecond&&std::chrono::steady_clock::now()-loadedAt>=std::chrono::seconds(14)){
   switchedSecond=true;int paused=1;line("SWITCH_PAUSE_SET",mpv_set_property(p,"pause",MPV_FORMAT_FLAG,&paused)>=0);line("SECOND_SID_SET",mpv_set_property_string(p,"sid","2")>=0);
  }
  if(switchedSecond&&!switchedFirst&&std::chrono::steady_clock::now()-loadedAt>=std::chrono::seconds(17)){
   switchedFirst=true;line("FIRST_SID_RESTORED",mpv_set_property_string(p,"sid","1")>=0);
  }
  if(loaded){char*text=mpv_get_property_string(p,"sub-text");if(text&&std::strstr(text,"TV598 synthetic subtitle")){cue=true;if(applied)cueAfterStyle=true;if(switchedFirst)cueAfterSwitch=true;}mpv_free(text);}
 }
 char*finalText=mpv_get_property_string(p,"sub-text");line("FINAL_CUE_AUTHORED",finalText&&std::strstr(finalText,"TV598 synthetic subtitle"));mpv_free(finalText);
 for(auto name:{"time-pos","sub-start","sub-end"}){double seconds=-1;int result=mpv_get_property(p,name,MPV_FORMAT_DOUBLE,&seconds);const char*key=std::strcmp(name,"time-pos")==0?"FINAL_TIME_MS":std::strcmp(name,"sub-start")==0?"FINAL_SUB_START_MS":"FINAL_SUB_END_MS";line(key,result>=0&&seconds>=0&&seconds<10000?std::llround(seconds*1000)+1:0);}
 int visible=0;line("FINAL_VISIBLE_READ",mpv_get_property(p,"sub-visibility",MPV_FORMAT_FLAG,&visible)>=0);line("FINAL_PRIMARY_VISIBLE",visible!=0);
 int64_t sid=0;line("FINAL_SID_READ",mpv_get_property(p,"sid",MPV_FORMAT_INT64,&sid)>=0);line("FINAL_SID",sid>=0&&sid<=48?sid:0);
 line("OWNED_READ_CALLS",source->reads.load());line("OWNED_SEEK_CALLS",source->seeks.load());line("STYLE_UNCHANGED_SKIPS",unchanged);line("CUE_TEXT_AFTER_PAUSED_SWITCH",cueAfterSwitch);line("STYLE_DELAY_SECONDS",10);line("CUE_TEXT_AFTER_STYLE",cueAfterStyle);line("FILE_LOADED",loaded);line("STYLE_ATTEMPTED",applied);line("MISSING_OPTION_MASK",absent);line("SET_FAILURE_MASK",failed);line("READBACK_MISMATCH_MASK",mismatch);line("CUE_TEXT_SEEN",cue);line("FONT_FILE_LOGS",fonts);line("FONT_SELECT_LOGS",fontselect);line("MISSING_GLYPH_LOGS",missing);line("NONE_PROVIDER_LOGS",noProvider);
 int paused=1;line("PAUSE_SET",mpv_set_property(p,"pause",MPV_FORMAT_FLAG,&paused)>=0);
 }
 // Give host an actual window capture before closing this disposable surface.
 report+="PROBE_DONE\n";
 // Player lifetime remains owned until this Activity is killed by the isolated driver.
 // This one-shot fixture intentionally keeps one player for the final PNG only.
 return env->NewStringUTF(report.c_str());
}
