// SPDX-License-Identifier: GPL-3.0-only
// Compiles the exact production queue and JNI entry, with isolated JNI/libmpv replies.
#undef NDEBUG
#include <cassert>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <thread>
#include <mpv/client.h>
#include "app/src/main/jni/request.cpp"
#include "app/src/main/jni/render.cpp"

JavaVM *g_vm;
std::atomic<mpv_handle *> g_mpv(nullptr);
std::atomic<bool> g_event_thread_started(false), g_shutdown_requested(false), g_force_shutdown(false);
std::mutex g_mpv_mutex;
static int context_storage, objects[3], refs[3], next_error;
static uint64_t submitted_id;
static int64_t submitted_wid;
static const char *submitted_property;
static std::vector<RequestFailure> replies;
static std::vector<int64_t> results;
static std::atomic<bool> returned(false);
static std::atomic<int> replacement_error(-999);

extern "C" const char *mpv_error_string(int) { return "fixture error"; }
extern "C" void mpv_wakeup(mpv_handle *) {}
void send_command_reply_to_java(JNIEnv *, uint64_t id, int error, int64_t result) {
    replies.push_back({id,error}); results.push_back(result);
}
bool require_mpv_initialized(JNIEnv *) { return g_mpv && !g_shutdown_requested; }
static thread_local bool exception_pending;
void throw_java_exception(JNIEnv *, const char *) { exception_pending = true; }
static jboolean JNICALL exception_check(JNIEnv *) { return exception_pending; }
static int index(jobject o) {
    for (int i=0;i<3;i++) if(o==reinterpret_cast<jobject>(&objects[i])) return i;
    assert(false); return -1;
}
static jobject JNICALL retain(JNIEnv *, jobject o) { refs[index(o)]++; return o; }
static void JNICALL release(JNIEnv *, jobject o) { assert(refs[index(o)]>0); refs[index(o)]--; }
static int submit(uint64_t id) { submitted_id=id; int err=next_error; next_error=0; return err; }
extern "C" int mpv_set_property_async(mpv_handle *, uint64_t id,const char *p,mpv_format f,void *value) {
    assert(f==MPV_FORMAT_INT64); submitted_wid=*static_cast<int64_t *>(value);
    submitted_property=p; return submit(id);
}
extern "C" int mpv_command_async(mpv_handle *,uint64_t id,const char **) { return submit(id); }
extern "C" int mpv_command_node_async(mpv_handle *,uint64_t id,mpv_node *) { return submit(id); }
static void reply(JNIEnv *env,uint64_t id,mpv_event_id type,int error=0) {
    mpv_event event={}; event.event_id=type; event.reply_userdata=id; event.error=error;
    handle_request_reply(env,&event);
}
static void assert_receipt(size_t n,uint64_t id,int error,int64_t wid) {
    assert(replies.size()==n && results.size()==n);
    assert(replies.back().request_id==id && replies.back().error==error);
    assert(results.back()==wid && "wrong confirmed wid");
}
static void wait_for_request(uint64_t id) {
    const auto deadline=std::chrono::steady_clock::now()+std::chrono::seconds(2);
    for (;;) {
        { std::lock_guard<std::mutex> lock(request_mutex);
          if (request_in_flight && request_in_flight->request_id==id) return; }
        assert(!returned && std::chrono::steady_clock::now()<deadline);
        std::this_thread::yield();
    }
}
static void destroy(JNIEnv *env) {
    std::lock_guard<std::mutex> lock(g_mpv_mutex);
    g_mpv=nullptr; g_event_thread_started=false; release_requests(env);
}
int main() {
    JNINativeInterface_ functions={}; functions.ExceptionCheck=exception_check;
    functions.NewGlobalRef=retain; functions.DeleteGlobalRef=release; JNIEnv env={&functions};
    auto a=reinterpret_cast<jobject>(&objects[0]), b=reinterpret_cast<jobject>(&objects[1]);
    auto osd=reinterpret_cast<jobject>(&objects[2]);
    int64_t awid=reinterpret_cast<intptr_t>(a), bwid=reinterpret_cast<intptr_t>(b);
    g_mpv=reinterpret_cast<mpv_handle *>(&context_storage); g_event_thread_started=true;
    assert(jni_func_name(enqueueVideoSurface)(&env,nullptr,0,a,JNI_FALSE)==MPV_ERROR_INVALID_PARAMETER);
    assert(jni_func_name(enqueueVideoSurface)(&env,nullptr,1,nullptr,JNI_FALSE)==MPV_ERROR_INVALID_PARAMETER);
    assert(!request_in_flight && !refs[0] && replies.empty());
    puts("PASS_NATIVE invalid request rejected");
    assert(jni_func_name(enqueueVideoSurface)(&env,nullptr,41,a,JNI_FALSE)==0);
    assert(submitted_id==41 && "request identity lost");
    assert(submitted_wid==awid && !strcmp(submitted_property,"wid"));
    assert(!video_surface && refs[0]==1 && replies.empty());
    reply(&env,41,MPV_EVENT_COMMAND_REPLY); reply(&env,40,MPV_EVENT_SET_PROPERTY_REPLY);
    assert(replies.empty() && !video_surface && request_in_flight);
    reply(&env,41,MPV_EVENT_SET_PROPERTY_REPLY);
    assert(video_surface==a && refs[0]==1); assert_receipt(1,41,0,awid);
    puts("PASS_NATIVE admitted not confirmed; exact reply type/id and wid");
    // Same JNI object again, distinct request, failure retains actual prior ref.
    assert(jni_func_name(enqueueVideoSurface)(&env,nullptr,42,a,JNI_FALSE)==0);
    reply(&env,41,MPV_EVENT_SET_PROPERTY_REPLY);
    assert(replies.size()==1 && refs[0]==2);
    reply(&env,42,MPV_EVENT_SET_PROPERTY_REPLY,MPV_ERROR_PROPERTY_ERROR);
    assert_receipt(2,42,MPV_ERROR_PROPERTY_ERROR,0);
    assert(video_surface==a && refs[0]==1);
    puts("PASS_NATIVE same object old reply and failed replacement");
    next_error=MPV_ERROR_PROPERTY_ERROR;
    assert(jni_func_name(enqueueVideoSurface)(&env,nullptr,43,b,JNI_FALSE)==MPV_ERROR_PROPERTY_ERROR);
    assert(!refs[1] && video_surface==a && replies.size()==2);
    { std::lock_guard<std::mutex> lock(g_mpv_mutex); assert(enqueue_command(&env,90,{"stop"})==0); }
    assert(jni_func_name(enqueueVideoSurface)(&env,nullptr,44,b,JNI_FALSE)==0);
    assert(submitted_id==90 && refs[1]==1); next_error=MPV_ERROR_PROPERTY_ERROR;
    reply(&env,90,MPV_EVENT_COMMAND_REPLY);
    assert(replies[2].request_id==90 && results[2]==0);
    assert_receipt(4,44,MPV_ERROR_PROPERTY_ERROR,0);
    assert(!refs[1] && video_surface==a && !request_in_flight);
    puts("PASS_NATIVE immediate and queued submission failures");
    // Synchronous replacement must not return before matching actual reply.
    std::thread worker([&]{ replacement_error=jni_func_name(enqueueVideoSurface)(&env,nullptr,45,b,JNI_TRUE); returned=true; });
    wait_for_request(45); assert(!returned && refs[0]==1 && refs[1]==1);
    reply(&env,45,MPV_EVENT_SET_PROPERTY_REPLY); worker.join();
    assert(returned && replacement_error==0 && !refs[0] && refs[1]==1 && video_surface==b);
    assert_receipt(5,45,0,bwid);
    puts("PASS_NATIVE blocking replacement preserves ref lifetime");
    jni_func_name(attachOsdSurface)(&env,nullptr,osd);
    assert(!strcmp(submitted_property,"android-osd-wid"));
    reply(&env,INTERNAL_REQUEST_ID,MPV_EVENT_SET_PROPERTY_REPLY);
    assert(osd_surface==osd && video_surface==b && replies.size()==5);
    puts("PASS_NATIVE ordinary OSD remains independent");
    assert(jni_func_name(enqueueVideoSurface)(&env,nullptr,46,a,JNI_FALSE)==0);
    destroy(&env);
    reply(&env,46,MPV_EVENT_SET_PROPERTY_REPLY);
    assert(!refs[0] && !refs[1] && !refs[2] && replies.size()==5);
    assert(jni_func_name(enqueueVideoSurface)(&env,nullptr,47,a,JNI_FALSE)==MPV_ERROR_UNINITIALIZED);
    assert(!refs[0]);
    puts("PASS_NATIVE shutdown abandons pending reference without success");
    puts("PASS_MPV_VIDEO_ATTACHMENT_NATIVE_FIXTURE cases=7");
}
