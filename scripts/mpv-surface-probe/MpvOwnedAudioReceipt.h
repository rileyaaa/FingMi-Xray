#pragma once
// Source-owned local media experiment; not a product or JNI implementation.
#include <mpv/client.h>
extern "C" {
#include <libavformat/avformat.h>
}
#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstring>
#include <iostream>
#include <map>
#include <optional>
#include <string>
#include <stdexcept>
#include <thread>
namespace fm593_audio {
using Clock=std::chrono::steady_clock;
using namespace std::chrono_literals;
enum class Mode { Unknown, PCM, AC3 };
enum class State { Pending, Applied, WrongOwner, Stale, Unsupported,
                   Superseded, LoadingChanged, Replacing, RolledBackTimeout, RolledBackLoss, RestoreFailed };
struct Lease { uint64_t owner; int64_t entry; };
struct Result { State state; bool requested; Mode actual; };
static constexpr uint64_t privateBit=UINT64_C(1)<<63;
struct ReplyIds {
    uint64_t next=privateBit;
    uint64_t take() { if(next==UINT64_MAX)throw std::overflow_error("audio cookie exhausted"); return ++next; }
};
static std::string prop(mpv_handle*h,const char*k) {
    char*s=mpv_get_property_string(h,k);
    if(!s)return {};
    std::string value(s);
    mpv_free(s);
    return value;
}
static std::optional<double> pts(mpv_handle*h) {
    double value;
    if(mpv_get_property(h,"audio-pts",MPV_FORMAT_DOUBLE,&value)<0)return {};
    return value;
}
static int64_t playingEntry(mpv_handle*h) {
    int64_t pos, id;
    if(mpv_get_property(h,"playlist-playing-pos",MPV_FORMAT_INT64,&pos)<0||pos<0)return -1;
    auto name="playlist/"+std::to_string(pos)+"/id";
    if(mpv_get_property(h,name.c_str(),MPV_FORMAT_INT64,&id)<0)return -1;
    return id;
}
static Mode actual(mpv_handle*h) {
    auto s=prop(h,"audio-out-params/format");
    if(s=="spdif-ac3")return Mode::AC3;
    if(s=="floatp"||s=="float"||s=="s16"||s=="s16p"||s=="s32"||s=="s32p")return Mode::PCM;
    return Mode::Unknown;
}
static Mode expected(bool preference,const std::string& codec) {
    if(codec=="ac3")return preference?Mode::AC3:Mode::PCM;
    if(codec=="aac")return Mode::PCM;
    return Mode::Unknown;
}
struct Request {
    uint64_t serial,reply;
    bool enable,ack=false,restoring=false,reconfig=false,formatEvent=false;
    Mode target,startMode;
    std::string codec,audioId;
    Clock::time_point expires;
    std::optional<double> firstPts;
    State reason=State::RolledBackTimeout;
};
class Owner {
    mpv_handle*const h;
    const uint64_t identity;
    const std::thread::id thread=std::this_thread::get_id();
    const bool admitsAC3=av_guess_format("spdif",nullptr,nullptr)!=nullptr;
    int64_t entry=-1;
    bool loaded=false,committed=false;
    uint64_t serial=0, replaceReply=0;
    ReplyIds &ids;
    bool touched=false, dead=false;
    enum class Replace { Idle, Waiting, Ready, TimedOut, Failed } replacing=Replace::Idle;
    Clock::time_point replaceExpires{};
    std::optional<Request> pending;
    std::map<uint64_t,Result> outcomes;
    uint64_t overflow=0,events=0,formatCallbacks=0,acks=0,loads=0;
    const uint64_t observeFormat;
    bool owner() const {return thread==std::this_thread::get_id();}
    int send(Request&r,bool on) {
        const char*setting=on?"ac3":"";
        r.ack=r.reconfig=r.formatEvent=false;r.firstPts={};
        r.reply=ids.take();
        return mpv_set_property_async(h,r.reply,"audio-spdif",MPV_FORMAT_STRING,&setting);
    }
    void finish(State st) {
        assert(pending);
        auto&r=*pending;
        outcomes.emplace(r.serial,Result{st,r.enable,actual(h)});
        if(outcomes.size()>32)outcomes.erase(outcomes.begin());
        pending.reset();
    }
    void rollback(State why,Clock::time_point now) {
        if(!pending)return;
        auto&r=*pending;
        if(r.restoring){finish(State::RestoreFailed);return;}
        r.restoring=true;r.reason=why;r.target=Mode::PCM;r.startMode=actual(h);
        r.expires=now+1500ms;
        if(send(r,false)<0)finish(State::RestoreFailed);
    }
public:
    Owner(mpv_handle*p,uint64_t key,ReplyIds& ids)
      :h(p),identity(key),ids(ids),observeFormat(ids.take()) {
        if(mpv_observe_property(h,observeFormat,"audio-out-params/format",MPV_FORMAT_STRING)<0)
            throw std::runtime_error("owner audio observation unavailable");
    }
    ~Owner(){assert(owner());mpv_unobserve_property(h,observeFormat);}
    bool blocksReplacement() const {return dead || (replacing!=Replace::Idle ? !canReplace() : touched);}
    void invalidate(bool poisoned) {
        assert(owner());loaded=false;
        if(pending)finish(poisoned?State::RestoreFailed:State::LoadingChanged);
        if(poisoned)dead=true;
    }
    int prepareReplace() {
        if(!owner()||dead)return MPV_ERROR_INVALID_PARAMETER;
        if(replacing!=Replace::Idle)return MPV_ERROR_INVALID_PARAMETER;
        if(pending)finish(State::LoadingChanged);
        // Unlike synchronous mpv_set_property, this restore queues with prior async sets.
        const char*setting=committed?"ac3":"";
        replaceReply=ids.take();
        replaceExpires=Clock::now()+1500ms;
        int rc=mpv_set_property_async(h,replaceReply,"audio-spdif",MPV_FORMAT_STRING,&setting);
        replacing=rc<0?Replace::Failed:Replace::Waiting;
        return rc;
    }
    bool canReplace() const {assert(owner());return replacing==Replace::Ready;}
    // Internal only: a driver uses this exact cookie on the existing event worker.
    enum class FenceStatus { Stale, Waiting, Ready, TimedOut, Failed };
    uint64_t currentFence() const {assert(owner());return replaceReply;}
    void expireFence(Clock::time_point now) noexcept {
        assert(owner());
        if (replacing==Replace::Waiting&&now>=replaceExpires) replacing=Replace::TimedOut;
    }
    FenceStatus checkFence(uint64_t cookie) noexcept {
        assert(owner());
        if (!cookie || cookie != replaceReply) return FenceStatus::Stale;
        if (dead || replacing==Replace::Failed) return FenceStatus::Failed;
        expireFence(Clock::now());
        if (replacing==Replace::TimedOut) return FenceStatus::TimedOut;
        return replacing==Replace::Ready ? FenceStatus::Ready : FenceStatus::Waiting;
    }
    Lease lease() const {assert(owner());return {identity,entry};}
    bool isLoaded() const {return loaded;}
    uint64_t loadCount() const{return loads;}
    uint64_t overflows() const{return overflow;}
    uint64_t callbacks() const{return formatCallbacks;}
    uint64_t acknowledged() const{return acks;}
    bool savedPreference() const{return committed;}
    bool inFallback() const{return pending&&pending->restoring;}
    std::optional<Result> result(uint64_t n) const {
        auto i=outcomes.find(n);return i==outcomes.end()?std::nullopt:std::optional<Result>(i->second);
    }
    std::pair<State,uint64_t> begin(Lease k,bool preference,std::chrono::milliseconds budget=1500ms) {
        if(!owner())return {State::WrongOwner,0};
        if(replacing!=Replace::Idle)return {State::Replacing,0};
        if(dead||!loaded||k.owner!=identity||k.entry!=entry||k.entry<=0||playingEntry(h)!=entry)return {State::Stale,0};
        if(preference&&!admitsAC3)return {State::Unsupported,0};
        auto codec=prop(h,"audio-codec-name"), aid=prop(h,"aid");
        auto target=expected(preference,codec);
        if(aid.empty()||target==Mode::Unknown)return {State::Unsupported,0};
        if(pending)finish(State::Superseded);
        Request req{++serial,0,preference,false,false,false,false,target,actual(h),codec,aid,Clock::now()+budget,{},State::RolledBackTimeout};
        pending=std::move(req);
        if(send(*pending,preference)<0){auto n=pending->serial;finish(State::RestoreFailed);return {State::RestoreFailed,n};}
        touched=true;
        return {State::Pending,pending->serial};
    }
    void consume(const mpv_event&e) {
        assert(owner());if(dead)return;++events;
        // An event storm and a late matching receipt must not extend the bound.
        expireFence(Clock::now());
        if(e.event_id==MPV_EVENT_START_FILE) {
            if(pending)finish(State::LoadingChanged);
            replacing=Replace::Idle;replaceReply=0;touched=false;
            entry=static_cast<mpv_event_start_file*>(e.data)->playlist_entry_id;loaded=false;
        } else if(e.event_id==MPV_EVENT_FILE_LOADED) {
            loaded=true;++loads;
        } else if(e.event_id==MPV_EVENT_END_FILE) {
            if(static_cast<mpv_event_end_file*>(e.data)->playlist_entry_id==entry) {
                loaded=false;
                if(pending)finish(State::LoadingChanged);
            }
        }
        if(e.event_id==MPV_EVENT_PROPERTY_CHANGE&&e.reply_userdata==observeFormat) {
            ++formatCallbacks;if(pending)pending->formatEvent=true;
        }
        if(e.event_id==MPV_EVENT_QUEUE_OVERFLOW||e.event_id==MPV_EVENT_SHUTDOWN) {
            ++overflow;invalidate(true);return;
        }
        if(replacing==Replace::Waiting&&e.event_id==MPV_EVENT_SET_PROPERTY_REPLY&&e.reply_userdata==replaceReply) {
            const auto setting=prop(h,"audio-spdif");
            replacing=e.error>=0&&setting==(committed?"ac3":"")?Replace::Ready:Replace::Failed;
            return;
        }
        if(!pending)return;
        auto&r=*pending;
        if(e.event_id==MPV_EVENT_AUDIO_RECONFIG)r.reconfig=true;
        if(e.event_id==MPV_EVENT_SET_PROPERTY_REPLY&&e.reply_userdata==r.reply) {
            if(e.error<0) {
                if(r.restoring)finish(State::RestoreFailed);else rollback(State::RolledBackTimeout,Clock::now());
            } else {r.ack=true;++acks;}
        }
    }
    // The existing owning event loop calls this only after consuming its queued events.
    void tick() {
        assert(owner());
        if(dead)return;
        auto now=Clock::now();
        expireFence(now);
        if(!pending)return;
        auto&r=*pending;
        if(now>=r.expires) {
            if(r.restoring)finish(State::RestoreFailed);else rollback(State::RolledBackTimeout,now);
            return;
        }
        if(!loaded||playingEntry(h)!=entry) {
            finish(State::LoadingChanged);return;
        }
        if(prop(h,"aid")!=r.audioId||prop(h,"audio-codec-name")!=r.codec){
            if(r.restoring)finish(State::RestoreFailed);else rollback(State::RolledBackTimeout,now);
            return;
        }
        Mode mode=actual(h);
        if(!r.ack||mode!=r.target||prop(h,"audio-spdif")!=(!r.restoring&&r.enable?"ac3":"")||(r.startMode!=r.target&&(!r.reconfig||!r.formatEvent))){
            r.firstPts.reset();return;
        }
        auto p=pts(h);
        if(!p){r.firstPts.reset();return;}
        if(!r.firstPts||*p<*r.firstPts){r.firstPts=p;return;}
        if(*p-*r.firstPts<0.08)return;
        if(r.restoring){finish(r.reason);}else{committed=r.enable;finish(State::Applied);}
    }
};

} // namespace fm593_audio
