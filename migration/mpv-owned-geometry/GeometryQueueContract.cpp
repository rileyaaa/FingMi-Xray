// SPDX-License-Identifier: GPL-3.0-only
#undef NDEBUG
#include <cassert>
#include <cstdio>
#include <cstring>
#include "app/src/main/jni/request.cpp"
#include "app/src/main/jni/render.cpp"
JavaVM *g_vm;
std::atomic<mpv_handle *> g_mpv(nullptr);
std::atomic<bool> g_event_thread_started(false), g_shutdown_requested(false), g_force_shutdown(false);
std::mutex g_mpv_mutex;
static int context_storage, surfaces[2], refs[2], checks;
static int64_t sent_wid;
static uint64_t sent_id;
static std::vector<std::string> sent_command;
static std::vector<RequestFailure> replies;
static std::vector<int64_t> results;
#define CHECK(x) do { assert(x); checks++; } while (0)
extern "C" const char *mpv_error_string(int) { return "fixture error"; }
extern "C" void mpv_wakeup(mpv_handle *) {}
void send_command_reply_to_java(JNIEnv *, uint64_t id, int error, int64_t result) {
    replies.push_back({id,error}); results.push_back(result);
}
bool require_mpv_initialized(JNIEnv *) { return g_mpv && !g_shutdown_requested; }
void throw_java_exception(JNIEnv *, const char *) { assert(false); }
static jboolean JNICALL exception_check(JNIEnv *) { return false; }
static int index(jobject o) { for (int i=0;i<2;i++) if (o==reinterpret_cast<jobject>(&surfaces[i])) return i; assert(false); return -1; }
static jobject JNICALL retain(JNIEnv *, jobject o) { refs[index(o)]++; return o; }
static void JNICALL release(JNIEnv *, jobject o) { assert(refs[index(o)]>0); refs[index(o)]--; }
extern "C" int mpv_set_property_async(mpv_handle *,uint64_t id,const char *,mpv_format f,void *v) {
    assert(f==MPV_FORMAT_INT64); sent_id=id; sent_wid=*static_cast<int64_t *>(v); sent_command.clear(); return 0;
}
extern "C" int mpv_command_async(mpv_handle *,uint64_t id,const char **args) {
    sent_id=id; sent_command.clear(); for (auto p=args; *p; ++p) sent_command.emplace_back(*p); return 0;
}
extern "C" int mpv_command_node_async(mpv_handle *,uint64_t,mpv_node *) { assert(false); return 0; }
static void reply(JNIEnv *env,uint64_t id,mpv_event_id type,int error=0) {
    mpv_event e={}; e.event_id=type; e.reply_userdata=id; e.error=error; handle_request_reply(env,&e);
}
static void expect_error(uint64_t id) { CHECK(replies.back().request_id==id && replies.back().error==MPV_ERROR_COMMAND && results.back()==0); }
int main() {
    JNINativeInterface_ f={}; f.ExceptionCheck=exception_check; f.NewGlobalRef=retain; f.DeleteGlobalRef=release; JNIEnv env={&f};
    auto a=reinterpret_cast<jobject>(&surfaces[0]), b=reinterpret_cast<jobject>(&surfaces[1]);
    const int64_t awid=reinterpret_cast<intptr_t>(a), bwid=reinterpret_cast<intptr_t>(b);
    g_mpv=reinterpret_cast<mpv_handle *>(&context_storage); g_event_thread_started=true;
    auto frame=[&](long id,long attach,int64_t wid,long token){return jni_func_name(enqueueVideoFrame)(&env,nullptr,id,attach,wid,19,token,640,360);};
    auto geometry=[&](long id,long attach,int64_t wid,long token,double aspect){return jni_func_name(enqueueVideoGeometryFrame)(&env,nullptr,id,attach,wid,19,token,640,360,1920,1080,-200,100,2000,980,aspect);};
    CHECK(geometry(1,10,awid,1,1.5)==MPV_ERROR_COMMAND);
    CHECK(geometry(1,10,awid,1,NAN)==MPV_ERROR_INVALID_PARAMETER);
    CHECK(jni_func_name(enqueueVideoSurface)(&env,nullptr,10,a,JNI_FALSE)==0);
    CHECK(geometry(11,10,awid,1,1.5)==0 && sent_id==10);
    reply(&env,10,MPV_EVENT_SET_PROPERTY_REPLY);
    CHECK(sent_id==11 && sent_command==std::vector<std::string>({"android-surface-frame-for-geometry","1","640","360",std::to_string(awid),"19","1920","1080","-200","100","2000","980","1.5"}));
    reply(&env,11,MPV_EVENT_COMMAND_REPLY);CHECK(results.back()==0);
    CHECK(jni_func_name(enqueueVideoSurface)(&env,nullptr,20,b,JNI_FALSE)==0);
    CHECK(geometry(21,10,awid,2,1.5)==0);reply(&env,20,MPV_EVENT_SET_PROPERTY_REPLY);expect_error(21);
    CHECK(geometry(22,20,bwid,3,1.5)==0);reply(&env,22,MPV_EVENT_COMMAND_REPLY);
    CHECK(frame(23,20,bwid,4)==0 && sent_command[0]=="android-surface-frame-for-owner" && sent_command.size()==6);
    reply(&env,23,MPV_EVENT_COMMAND_REPLY);
    {std::lock_guard<std::mutex> lock(g_mpv_mutex); g_mpv=nullptr; g_event_thread_started=false; release_requests(&env);}
    CHECK(!refs[0]&&!refs[1]);
    printf("PASS_OWNED_GEOMETRY_QUEUE checks=%d\n",checks);
}
