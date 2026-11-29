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
    CHECK(frame(1,10,awid,1)==MPV_ERROR_COMMAND);
    CHECK(frame(1,0,awid,1)==MPV_ERROR_INVALID_PARAMETER);
    CHECK(jni_func_name(enqueueVideoSurface)(&env,nullptr,10,a,JNI_FALSE)==0);
    CHECK(frame(11,10,awid,1)==0 && sent_id==10 && sent_command.empty());
    reply(&env,10,MPV_EVENT_SET_PROPERTY_REPLY);
    CHECK(sent_id==11 && sent_command==std::vector<std::string>({"android-surface-frame-for-owner","1","640","360",std::to_string(awid),"19"}));
    CHECK(replies.size()==1 && results.back()==awid);
    reply(&env,11,MPV_EVENT_COMMAND_REPLY);
    CHECK(results.back()==0); // Command acknowledgement has no frame receipt.
    CHECK(frame(12,10,bwid,2)==MPV_ERROR_COMMAND);
    CHECK(jni_func_name(enqueueVideoSurface)(&env,nullptr,20,b,JNI_FALSE)==0);
    CHECK(frame(21,10,awid,3)==0 && sent_id==20);
    reply(&env,20,MPV_EVENT_SET_PROPERTY_REPLY);
    expect_error(21); CHECK(sent_command.empty() && video_surface==b && refs[0]==0);
    CHECK(frame(22,20,bwid,4)==0); reply(&env,22,MPV_EVENT_COMMAND_REPLY);
    // A queued frame using a failed replacement's id (or retired old id) fails.
    CHECK(jni_func_name(enqueueVideoSurface)(&env,nullptr,30,a,JNI_FALSE)==0);
    CHECK(frame(31,30,awid,5)==0); CHECK(frame(32,20,bwid,6)==0);
    reply(&env,30,MPV_EVENT_SET_PROPERTY_REPLY,MPV_ERROR_PROPERTY_ERROR);
    CHECK(replies[replies.size()-2].request_id==31 && replies[replies.size()-2].error==MPV_ERROR_COMMAND);
    expect_error(32); CHECK(video_surface==b && refs[1]==1);
    // Equal JNI handle despite a fresh request does not prove a new window.
    CHECK(jni_func_name(enqueueVideoSurface)(&env,nullptr,40,b,JNI_FALSE)==0);
    CHECK(frame(41,40,bwid,7)==0); reply(&env,40,MPV_EVENT_SET_PROPERTY_REPLY);
    expect_error(41); CHECK(video_surface_request_id==0 && video_surface==b);
    CHECK(jni_func_name(enqueueVideoSurface)(&env,nullptr,50,a,JNI_FALSE)==0);
    reply(&env,50,MPV_EVENT_SET_PROPERTY_REPLY);
    CHECK(frame(51,50,awid,8)==0); reply(&env,51,MPV_EVENT_COMMAND_REPLY);
    jni_func_name(attachOsdSurface)(&env,nullptr,b); reply(&env,INTERNAL_REQUEST_ID,MPV_EVENT_SET_PROPERTY_REPLY);
    CHECK(frame(52,50,awid,9)==0); reply(&env,52,MPV_EVENT_COMMAND_REPLY);
    {std::lock_guard<std::mutex> lock(g_mpv_mutex); g_mpv=nullptr; g_event_thread_started=false; release_requests(&env);}
    CHECK(!refs[0] && !refs[1] && !video_surface_request_id);
    g_mpv=reinterpret_cast<mpv_handle *>(&context_storage); g_event_thread_started=true;
    CHECK(frame(60,50,awid,10)==MPV_ERROR_COMMAND);
    printf("PASS_OWNED_FRAME_QUEUE checks=%d\n",checks);
}
