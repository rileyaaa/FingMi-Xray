# SPDX-License-Identifier: GPL-3.0-only
"""Real Live resolution and TV commit methods. No sockets, Android or decoder."""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src"
main = src / "main/java/com/fongmi/android/tv"
live = main / "playback/live"
tv = src / "leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java"
base = main / "ui/activity/PlaybackActivity.java"
pipe = src / "leanback/java/com/fingmi593/tv/TvPlaybackPipe.java"
policy = src.parents[1] / "tv-extension/src/main/java/com/fingmi593/policy"


def extract(path, *names):
    source = path.read_text(encoding="utf-8")
    if not names:
        return "static " + source[source.index("public "):]
    chunks = []
    for name in names:
        hits = re.findall(r"(?ms)^    (?:public|private|protected) [^{}\n]*?\b" + name +
                          r"\([^\{]*?\) \{.*?^    \}", source)
        if len(hits) != 1:
            raise ValueError((path, name, len(hits)))
        chunks.append(hits[0])
    return "\n".join(chunks)


# The TV factory captures a per-screen admission while the ViewModel
# playback state outlives a recreated screen. Keep those real boundaries.
model = (main / "model/LiveViewModel.java").read_text(encoding="utf-8")
factory = model[model.index("    public LivePlaybackController createPlaybackController(LivePlaybackHost host,"):
                model.index("    public void parse(")]
resolver = model[model.index("    private void getUrl(LivePlayRequest request,"):
                 model.index("    @Override\n    public void cancelUrl()")]

screen = tv.read_text(encoding="utf-8")
toggle = screen.split("mBinding.control.action.fingmiXray.setOnClickListener(view -> {",1)[1].split("        });",1)[0]
identity = next(line for line in screen.splitlines() if "private Object fingmiLiveIdentity()" in line)
service = main / "service/PlaybackService.java"
callback_src = base.read_text(encoding="utf-8")
cb_start = callback_src.index("        public void onError(String msg)", callback_src.index("private final PlaybackService.PlayerCallback mPlayerCallback"))
cb_end = callback_src.index("        public void onPlayerRebuild",cb_start)
callbacks = callback_src[cb_start:cb_end].replace("@Override","").replace("PlaybackActivity.this","Activity.this")
install = ["onScopedPlaybackStarting","acceptsPlayerFailure"] if "void onScopedPlaybackStarting(" in tv.read_text() else []
ui_gates = ("deferPlaybackInstall", "canResumePosition") if "void deferPlaybackInstall(" in (live / "LivePlaybackController.java").read_text() else ()
code = """
import java.util.*;
import java.util.concurrent.Callable;
import java.util.concurrent.CancellationException;
import java.util.function.Consumer;
import java.util.function.Function;
class LiveCommit {
    @interface Nullable {} @interface NonNull {}
    record Group(String getName) {}
    static class Channel {
        final Group group;
        int index;
        final String name,number,show;
        List<String> urls=new ArrayList<>(List.of("https://fixture.invalid/one$A","https://fixture.invalid/alt"));
        List<Channel> favoriteOwners;
        private transient Object manualPlaybackScope;
        Object getDrm(){return null;}
        Channel(Group group,int index){this(group,index,"TVBS","001");}
        Channel(Group group,int index,String name,String number){
            this.group=group;this.index=index;this.name=name;this.number=number;show="line 2";
        }
""" + extract(main / "bean/Channel.java","getGroup","getIndex","getName","getNumber","getShow","equals","hashCode",
              "getUrls",r"getCurrent(?=\(\))",r"getCurrent(?=\(int )",
              *(("manualPlaybackScope",) if "manualPlaybackScope(" in (main / "bean/Channel.java").read_text() else ())) + """
    }
    record EpgData() {}
    record MediaMetadata() {}
    record Url(String v) {String uri(){return v;}}
    static class Result {
        String getRealUrl;
        LiveSourceAdmission.Ticket held;
        Result(String url){getRealUrl=url;}
        String getRealUrl(){return getRealUrl;}
        Map<String,String> getHeader(){return Map.of();}
        void replaceHeaders(Map<String,String> headers){}
        void setUrl(String address){getRealUrl=address;}
        void setAuth(Object option){}
        boolean hasPosition(){return false;} long getPosition(){return 0;}
        boolean hasMsg(){return false;} String getMsg(){return "";}
        Url getUrl(){return new Url(getRealUrl);}
        Object getFormat(){return null;} Object getDrm(){return null;}
        boolean needParse(){return false;}
        LiveSourceAdmission.Ticket getHeldRemoteStrm(){return held;}
    }
    static class Source {static boolean isPush(String v){return false;}}
    static class TextUtils {static boolean isEmpty(String v){return v==null || v.isEmpty();}}
""" + extract(live / "LivePlayRequest.java") + extract(live / "LiveSourceAdmission.java") + \
    extract(live / "LivePlaybackState.java") + extract(main / "playback/PlaybackResult.java") + """
    static class C { static final long TIME_UNSET=-1; }
    static class LiveConfig {
        static final LiveConfig config=new LiveConfig();
        static LiveConfig get(){return config;}
        void setKeep(Channel channel){}
    }
""" + extract(live / "LiveDataSource.java") + """
    static class LiveViewModel {
        final LivePlaybackState playbackState = new LivePlaybackState();
        enum TaskType { URL }
        int submitted;
        Runnable worker;
        List<PlaybackResult<LivePlayRequest>> pendingUi=new ArrayList<>();
        Result getUrlResult(LivePlayRequest r,LiveSourceAdmission.Ticket t){
            return new Result("https://fixture.invalid/new");
        }
        void postUrl(LivePlayRequest r, Result result){pendingUi.add(new PlaybackResult<>(r,result));}
        void handleUrlError(LivePlayRequest r,Throwable t){throw new AssertionError(t);}
        void cancelUrl(){worker=null;}
        void execute(TaskType type,Callable<Result> job,Consumer<Result> done,Consumer<Throwable> fail){
            submitted++;
            worker=()->{try {done.accept(job.call());}catch(Exception e){fail.accept(e);}};
        }
""" + factory.replace("LivePlaybackHost host", "Activity host") + resolver + """
    }
    static class LivePlaybackController {
        final LivePlaybackState state;
        final LiveDataSource dataSource;
        final Activity host;
        LivePlaybackController(Activity host,LiveDataSource dataSource,LivePlaybackState state){
            this.host=host;this.dataSource=dataSource;this.state=state;
        }
        int programmes,channels;
        void playNextProgram(){programmes++;}
        void nextChannel(){channels++;}
        int fallbacks;
        void fallbackAfterError(){fallbacks++;}
        void redirectPush(String s){throw new AssertionError();}
        void failPlayback(String s){throw new AssertionError();}
        EpgData getEpgData(LivePlayRequest r){return null;}
        MediaMetadata publishPlaybackMetadata(EpgData d){return new MediaMetadata();}
""" + extract(live / "LivePlaybackController.java", "onPlaybackResult", "cannotApply",
              "applyPlaybackResult", "startResolvedPlayback","onPlaybackServiceReady",
              "syncPlaybackMetadata","restorePlaybackIfNeeded","selectChannel","refresh",
              "requestLive","requestCatchup","requestPlayback","reset","playbackEnded","playbackError","isResolvedCatchup",*ui_gates) + """
    }
    interface Factory {}
    record PlaySpec(String getKey, Factory calls) {
        static PlaySpec from(Result r,String key,MediaMetadata data){return new PlaySpec(key,null);}
        PlaySpec setEnding(long x){return this;} PlaySpec setInitialSpeed(Float x){return this;}
        PlaySpec scopedCalls(Factory factory){return new PlaySpec(getKey,factory);}
    }
    static class App {static void removeCallbacks(Runnable r){}}
    static class PlaybackException {}
    static class Lifecycle {enum State { RESUMED }}
    static class Service {
        final List<Activity.PlayerCallback> playerCallbacks=new ArrayList<>();
""" + extract(service,"onError","onRefresh","onNetworkWakeRetryExpired","networkWakeOwner").replace("PlayerCallback callback","Activity.PlayerCallback callback") + """
    }
    static class Player {
        static final int EVENT_MEDIA_ITEM_TRANSITION=1, EVENT_TIMELINE_CHANGED=2,
            EVENT_POSITION_DISCONTINUITY=3, EVENT_PLAYBACK_STATE_CHANGED=4,
            EVENT_AVAILABLE_COMMANDS_CHANGED=5, EVENT_DISC_MENU_STATE_CHANGED=6,
            STATE_READY=3, STATE_ENDED=4;
        record Events(int event){
            boolean contains(int value){return event==value;}
            boolean containsAny(int... values){for(int val:values)if(contains(val))return true;return false;}
        }
        Service callback=new Service();
        Player engine=this;
        String getErrorMessage(PlaybackException e){return "offline";}
        Runnable atStart=()->{};
        int status=STATE_READY;
        boolean navigationPlaybackOngoing,isLive,refreshAttempted;
        Player player=this,networkWakeRetry=this,timeshift=this;
        Runnable runnable=()->{};
        void invalidate(){} void clear(){} void cancelSubtitleTranslation(){} void endSpeedPress(){} void stopParse(){}
        boolean isActive(){return false;}
        Object getCurrentMediaItem(){return spec;}
        boolean isCurrentMediaItemLive(){return isLive;}
        Player getPlayer(){return this;} int getPlaybackState(){return status;}
        Player getDiscMenuState(){return this;}
        PlaySpec spec; int starts;
        long getPosition(){return 14321;}
        void start(PlaySpec item,long timeout,long position){spec=item;starts++;atStart.run();}
        void clearPreload(){}
""" + extract(main / "player/PlayerManager.java","getKey","hasPlaySpec","prepareForReplacement","reset","isLive","handleRefreshError") + """
    }
    record Pending(Consumer<Factory> ready, Runnable failed, Runnable reset) {}
    interface PointerResult {void finish(String target, Map<String,String> headers, boolean crossed);}
    static class Pipe {
        PointerResult parsed;
        Runnable parseFailed;
        void resolveHeldPointer(Factory factory,String url,Map<String,String> headers,
            java.util.function.BooleanSupplier owns,PointerResult done,Runnable failed){
            if(!owns.getAsBoolean())throw new AssertionError("stale resolver");
            parsed=done;parseFailed=failed;
        }
        Pending next;
        int discarded,stopped;
        boolean selected=true;
        boolean prefers(Object id,boolean auto){return selected;}
        void stop(){stopped++;}
        void discardUncommittedPointer(){}
        void openLive(Object catalog,java.util.function.BooleanSupplier current, Consumer<Factory> ready, Runnable failed, Runnable reset){next=new Pending(ready,failed,reset);}
        void discardIfInstalledFactory(Factory f){discarded++;}
    }
    static class UriUtil {
        static String scheme(String s){return s.substring(0,s.indexOf(':'));}
        static String uri(String s){return s;}
    }
    static class UrlUtil {static boolean isWebView(String u){return false;}}
    static class Strm {static boolean isRemotePointer(String u){return false;}}
    static class Notify {static void show(Object v){}}
    static class OpticalPlaybackAdmission {
        static final String BLOCKED_MESSAGE="blocked";
        static boolean optical(MediaItem item,boolean iso){return iso;}
    }
    static class IsoDiscPreparation { static boolean isIso(MediaItem i){return i.uri.endsWith(".iso");} }
    record MediaItem(String uri) {
        static class Builder {
            String uri;
            Builder setUri(String value){uri=value;return this;}
            Builder setMimeType(Object value){return this;}
            MediaItem build(){return new MediaItem(uri);}
        }
    }
    static class Activity {
        void hideGuide(){} void openGuide(LiveSourceAdmission.Ticket t,Factory f){}
        final LiveViewModel vm;
        final LivePlaybackController model,mLive;
        String localSelection;
        boolean playbackReplaced;
        record Web(boolean isPlaybackActive) {long getVideoPosition(){return 21321;}}
        Web webView;
        Activity(){this(new LiveViewModel());}
        Activity(LiveViewModel vm) {
            this.vm=vm;
            player.callback.playerCallbacks.add(new PlayerCallback());
            model=vm.createPlaybackController(this,r->{
                retireLiveSource();
                return liveSources.replace(fingmiPipe.selected, localSelection);
            },this::retireLiveSource);
            mLive=model;
        }
        boolean isPlaybackServiceReady(){return bound;}
        void renderPlaybackMetadata(MediaMetadata data){}
        void renderChannelSelection(Channel c){}
        boolean playbackEndHandled;
        Activity pendingResume;
        boolean matches(Player p){return false;}
        void updateKeyIncrement(){}
        void state(int state){player.status=state;onEvents(player,new Player.Events(Player.EVENT_PLAYBACK_STATE_CHANGED));}
        void onCatchupRequested(){}
        void showProgress(){}
        final Pipe fingmiPipe = new Pipe();
        final LiveSourceAdmission.Owner liveSources=new LiveSourceAdmission.Owner();
        final Set<Integer> discMenuHeldKeys=new HashSet<>();
        final Activity mInput=this;
        final Player player=new Player();
        boolean bound=true;
        int rejected,direct,resets;
        void resetPlaybackForError(String msg){resets++;}
        String navigation,mPlaybackKey;
        Activity mService=this;
        boolean ownsBinding(Object listener){return bound;}
        Object getNavigationCallback(){return this;}
        Player player(){return player;}
        final Activity mRouteCatalog=this;
        Activity getHome(){return this;} long getTimeout(){return 20;}
        void cancelSeek(){} void stopWebPlayback(){}
        void scopedPlaybackBlocked(){rejected++;block();}
        boolean supportsTerminalNetworkRecovery(){return true;}
""" + extract(base,"scopedPlaybackBlocked").replace("scopedPlaybackBlocked()","block()") + """
        Object fingmiLiveIdentity(){return this;} boolean fingmiLiveAuto(){return true;}
        String getPlaybackError(Result r){return null;}
        long endingDurationMs(){return 0;} Float initialPlaybackSpeed(){return null;}
        void updateNavigationKey(String key){navigation=key;}
        class PlayerCallback {
""" + callbacks + """
        }
        void updatePlaybackPlayerState(){}
        boolean isFinishing(){return false;} boolean isDestroyed(){return false;}
        Activity getLifecycle(){return this;} Activity getCurrentState(){return this;}
        boolean isAtLeast(Lifecycle.State state){return true;}
        boolean canDeferTerminalNetworkError(){return true;}
        boolean startWebPlayback(Result r){return false;}
        void startPlayer(String key,Result r,boolean parse,long timeout,long position,MediaMetadata data){direct++;}
""" + extract(tv,"getPlaybackKey","startPlayback","startHeldLivePointer","retireLiveSource","getPlayerPosition",
              "hasPlaybackSession","restorePlaybackKey","preparePlaybackForRefresh","isPlayerLive","onPlaybackEnded","onError","onRefresh",*install).replace("com.fongmi.android.tv.player.extractor.Strm","Strm").replace(
              "com.github.catvod.utils.Auth.Context.NONE","null") + \
    extract(base,"onEvents","isNativePlaybackCurrent","isNativePlaybackOwner","isOwner","isBindingOwner","isPlaybackCurrent","isWebPlaybackActive","hasActivePlaybackSession",
            "getActivePlaybackPosition","canAttachScopedHttpPlayback","startScopedHttpPlayback",
            "commitScopedHttpPlayback","startScopedLivePointerPlayback").replace("okhttp3.Call.Factory","Factory").replace(
            "com.fongmi.android.tv.playback.live.LiveSourceAdmission","LiveSourceAdmission") + """
        LivePlayRequest begin(boolean catchup) {
            var ch=new Channel(new Group("local"),0);
            if (localSelection!=null) ch.urls.set(0,localSelection);
            var request=catchup?LivePlayRequest.catchup(ch,new EpgData(),0):LivePlayRequest.live(ch,0);
            model.state.setChannel(ch);
            model.requestPlayback(request,!catchup);
            return request;
        }
        void deliver(LivePlayRequest req, String key){
            model.onPlaybackResult(new PlaybackResult<>(req,new Result(key)));
        }
    }
    static boolean test(String prior,String action,boolean catchup) {
        var a=new Activity();
        String key="https://fixture.invalid/selected"+(action.equals("disc")?".iso":"");
        if(prior!=null)a.player.spec=new PlaySpec(prior,null);
        a.navigation=a.mPlaybackKey=prior;
        if(action.equals("ordinary") || action.equals("lateOn"))a.fingmiPipe.selected=false;
        var req=a.begin(catchup);
        if(action.equals("staleResult"))a.begin(catchup);
        if(action.equals("lateOn") || action.equals("lateOff"))a.fingmiPipe.selected=!a.fingmiPipe.selected;
        a.deliver(req,key);
        if(action.equals("lateOn") || action.equals("lateOff"))return a.rejected==1 && a.direct==0 &&
            a.fingmiPipe.next==null && a.player.starts==0 && Objects.equals(prior,a.mPlaybackKey);
        if(action.equals("ordinary"))return a.direct==1 && a.fingmiPipe.next==null;
        if(action.equals("staleResult"))return a.fingmiPipe.next==null && Objects.equals(a.mPlaybackKey,prior);
        Pending old=a.fingmiPipe.next;
        if(old==null || a.direct!=0)return false;
        switch(action) {
            case "swap", "swapError", "swapReset" -> a.begin(catchup);
            case "sameURL" -> a.deliver(a.begin(catchup),key);
            case "retire", "retireError", "retireReset" -> a.liveSources.retire();
            case "lost", "lostError", "lostReset" -> a.bound=false;
        }
        Factory media=new Factory(){};
        if(action.endsWith("Reset")){
            old.reset().run();
            return a.resets==(action.equals("currentReset")?1:0) && a.rejected==0 &&
                a.direct==0 && a.player.starts==0 && Objects.equals(a.navigation,prior);
        }
        boolean failure=action.endsWith("Error");
        if(failure)old.failed().run();
        else old.ready().accept(media);
        if(action.equals("ready"))return a.player.starts==1 && a.player.spec.calls()==media &&
            key.equals(a.navigation) && key.equals(a.mPlaybackKey) && key.equals(a.player.getKey()) &&
            a.fingmiPipe.discarded==0 && a.rejected==0;
        return a.player.starts==0 && a.direct==0 && Objects.equals(a.navigation,prior)
            && Objects.equals(a.mPlaybackKey,prior) && a.fingmiPipe.discarded==(failure?0:1)
            && a.rejected==(action.equals("currentError")?1:0);
    }
    static boolean sameLabel(boolean replay,boolean scoped,boolean installed,String mode) {
        var a=new Activity();
        a.fingmiPipe.selected=scoped;
        var original=a.begin(replay);
        String oldKey="https://fixture.invalid/oldPlayer";
        if(installed){
            a.deliver(original,oldKey);
            if(scoped)a.fingmiPipe.next.ready().accept(new Factory(){});
            else a.player.spec=new PlaySpec(oldKey,null);
            if(!a.hasPlaybackSession()) throw new AssertionError("no old player");
        }
        var prior=original.getChannel();
        var next=mode.equals("distinct") || mode.equals("other") || mode.equals("rebuilt")
            ? new Channel(prior.getGroup(),0) : prior;
        if(mode.equals("rebuilt")) next.manualPlaybackScope=prior.manualPlaybackScope();
        boolean changed=List.of("other","mutated","distinct","replaced-owner").contains(mode);
        if(mode.equals("other") || mode.equals("mutated")) next.urls.set(0,"https://fixture.invalid/other$A");
        if(mode.equals("replaced-owner")) {
            prior.favoriteOwners = List.of(new Channel(prior.getGroup(),0));
        }
        if(mode.equals("relabel")) next.urls.set(0,"https://fixture.invalid/one$B");
        var simulated=replay ? LivePlayRequest.catchup(next,original.getCatchupData(),0) : LivePlayRequest.live(next,0);
        boolean matches=original.matches(simulated);
        a.model.selectChannel(next);
        if(a.model.state.getChannel()!=next)return false;
        if(!changed) return matches && a.vm.submitted==1 && a.model.state.getActiveRequest()==original;
        var fresh=a.model.state.getPendingRequest();
        if(a.vm.submitted!=2 || fresh==null || fresh==original || fresh.getChannel()!=next || fresh.isCatchup())return false;
        a.deliver(original,"https://fixture.invalid/late");
        if(a.model.state.getPendingRequest()!=fresh)return false;
        String key="https://fixture.invalid/newPlayer";
        a.deliver(fresh,key);
        if(scoped)a.fingmiPipe.next.ready().accept(new Factory(){});
        return !matches && a.model.state.getPlayingRequest()==fresh && a.model.state.getPendingRequest()==null
            && key.equals(a.mPlaybackKey) && a.rejected==0;
    }
    static boolean ownerWithoutBinding(boolean replay,boolean alreadyResolved) {
        var screen=new Activity();
        screen.fingmiPipe.selected=false; // isolate direct playback and the real service admission
        var old=screen.begin(replay);
        if(alreadyResolved) screen.deliver(old,"https://fixture.invalid/old-player");
        int delivered=screen.direct;
        screen.bound=false;
        var duplicate=new Channel(old.getChannel().getGroup(),0);
        screen.model.selectChannel(duplicate);
        if(screen.vm.submitted!=1 || screen.model.state.getChannel()!=duplicate)return false;
        screen.deliver(old,"https://fixture.invalid/late");
        if(screen.direct!=delivered)return false;
        screen.bound=true;
        screen.model.onPlaybackServiceReady();
        var fresh=screen.model.state.getPendingRequest();
        if(fresh==null || fresh==old || fresh.getChannel()!=duplicate || fresh.isCatchup() || screen.vm.submitted!=2)return false;
        screen.deliver(fresh,"https://fixture.invalid/new");
        return screen.model.state.getPlayingRequest()==fresh && screen.direct==delivered+1;
    }
    static boolean retry(String event, boolean selected, boolean catchup, boolean earlyWorker, boolean bindFirst) {
        var a=new Activity();
        var vm=a.vm;
        a.fingmiPipe.selected=selected;
        Channel channel=new Channel(new Group("local"),0);
        vm.playbackState.setChannel(channel);
        var row=new EpgData();
        if(catchup)a.model.requestCatchup(row,38000);else a.model.requestLive();
        var original=vm.playbackState.getPendingRequest();
        Runnable worker=vm.worker;
        if(earlyWorker)worker.run();
        boolean same=event.equals("same");
        if(!same)a.retireLiveSource();
        var b=same?a:new Activity(vm);
        if(event.equals("twice")) b=new Activity(vm);
        b.fingmiPipe.selected=selected;
        boolean changed=event.equals("change");
        if(event.equals("reset"))b.model.reset();
        Channel replacement=changed?new Channel(new Group("changed"),1):null;
        if(changed)b.model.selectChannel(replacement);
        if(same) b.model.onPlaybackServiceReady();
        if(!earlyWorker)worker.run();
        for(var item:vm.pendingUi)b.model.onPlaybackResult(item);
        vm.pendingUi.clear();
        if(same) {
            return vm.submitted==1 && vm.playbackState.getPendingRequest()==null &&
                (selected?b.fingmiPipe.next!=null:b.direct==1);
        }
        if(b.direct!=0 || b.rejected!=0 || b.fingmiPipe.next!=null)return false;
        if(event.equals("reset")){
            b.model.onPlaybackServiceReady();
            return vm.submitted==1 && vm.playbackState.getPendingRequest()==null;
        }
        // A retained catalog can be replayed before binding, or after it.
        // Screen recreation reuses the rows of the retained catalog, not a newly parsed provider.
        var restored=changed?replacement:channel;
        if(!bindFirst){b.bound=false;b.model.selectChannel(restored);b.bound=true;}
        b.model.onPlaybackServiceReady();
        if(bindFirst)b.model.selectChannel(restored);
        b.model.onPlaybackServiceReady();
        LivePlayRequest resumed=vm.playbackState.getPendingRequest();
        boolean replay=catchup && !changed;
        if(resumed==original || resumed==null || vm.submitted!=2 || !resumed.matches(restored) ||
           resumed.isCatchup()!=replay || resumed.getPosition()!=(replay?38000:C.TIME_UNSET) ||
           (replay && resumed.getCatchupData()!=row))return false;
        b.deliver(original,"https://fixture.invalid/late");
        if(b.direct!=0 || b.rejected!=0 || b.fingmiPipe.next!=null)return false;
        vm.worker.run();
        if(vm.pendingUi.size()!=1)return false;
        b.model.onPlaybackResult(vm.pendingUi.remove(0));
        return vm.playbackState.getPlayingRequest()==resumed && vm.playbackState.getPendingRequest()==null &&
            b.rejected==0 && (selected?b.fingmiPipe.next!=null && b.direct==0:b.direct==1);
    }
    static boolean playhead(String prior,String phase,boolean web) {
        var a=new Activity();
        String key="https://fixture.invalid/selected";
        if(prior!=null)a.player.spec=new PlaySpec(prior,null);
        a.navigation=a.mPlaybackKey=prior;
        if(web)a.webView=new Activity.Web(true);
        Channel channel=new Channel(new Group("guide"),0);
        a.model.state.setChannel(channel);
        var row=new EpgData();
        a.model.requestCatchup(row,38000);
        LivePlayRequest first=a.model.state.getPendingRequest();
        if(!phase.equals("pending"))a.deliver(first,key);
        Pending opening=a.fingmiPipe.next;
        if(phase.equals("sameScreen")){
            a.model.onPlaybackServiceReady();
            return a.vm.submitted==1 && a.model.state.getPendingRequest()==null && a.fingmiPipe.next==opening;
        }
        if(phase.equals("accepted")||phase.equals("acceptedRebind")){
            a.webView=null; // real scoped entry stops the previous web playback
            opening.ready().accept(new Factory(){});
            if(a.player.starts!=1)return false;
        }
        if(phase.equals("handoff")||phase.equals("acceptedRebind")){
            a.retireLiveSource();
            var b=new Activity(a.vm);
            b.player.spec=a.player.spec;
            b.model.onPlaybackServiceReady();
            if(phase.equals("acceptedRebind"))return a.vm.submitted==1 && key.equals(b.navigation) &&
                b.model.state.getPendingRequest()==null;
            a=b;
        } else {
            a.model.refresh();
        }
        LivePlayRequest next=a.model.state.getPendingRequest();
        if(opening!=null && !phase.startsWith("accepted")){
            opening.ready().accept(new Factory(){});
            if(a.player.starts!=0)return false;
        }
        long target=phase.equals("accepted")?14321:38000;
        return a.vm.submitted==2 && next!=null && next!=first && next.isCatchup() &&
            next.getCatchupData()==row && next.getPosition()==target;
    }
    static class TvXrayStore {
        enum State {READY,DAMAGED}
        record Value(String groups,String channels,boolean builtin){}
        record Read(State state,Value value){}
        final Value settings;
        TvXrayStore(Value value){settings=value;}
        Read read(){return new Read(State.READY,settings);}
    }
    static class Rules {
        Object overrideOwner;
        Boolean overrideEnabled;
        TvXrayStore.Value host;
        void stop(){}
        void discardUncommittedPointer(){}
""" + extract(pipe,"clearManualSelection","toggle","automaticLive","prefers") + """
    }
    static class Menu {
        void hideGuide(){}
        final Rules fingmiPipe=new Rules();
        final LiveSourceAdmission.Owner liveSources=new LiveSourceAdmission.Owner();
        final LivePlaybackController mLive=new Activity().model;
        final Channel mChannel;
        Menu(){this(new Channel(new Group("news"),1));}
        Menu(Channel item){mChannel=item;}
""" + extract(tv,"fingmiGroup","fingmiIdentity","captureLiveSource","retireLiveSource","fingmiLiveAuto") + identity + """
        void click(){
""" + toggle + """
        }
        boolean numbered(boolean automatic,String mode) {
            fingmiPipe.host=new TvXrayStore.Value(automatic?"news,other":"","",false);
            mLive.state.setChannel(mChannel);
            mLive.state.setPendingRequest(LivePlayRequest.live(mChannel,0));
            click();
            if(captureLiveSource(mLive.state.getPendingRequest()).protectsRemotePointer()==automatic)return false;
            Channel next=switch(mode) {
                case "same" -> mChannel;
                case "line" -> { mChannel.index=0; yield mChannel; }
                case "duplicateNumber", "duplicateName" -> new Channel(mChannel.getGroup(),0,mChannel.getName(),mChannel.getNumber());
                case "number" -> new Channel(mChannel.getGroup(),1,"","002");
                case "named" -> new Channel(mChannel.getGroup(),1,"001","001");
                case "group" -> new Channel(new Group("other"),1,"","001");
                case "blank" -> new Channel(mChannel.getGroup(),1,"","");
                default -> throw new AssertionError();
            };
            boolean retain=mode.equals("same")||mode.equals("line");
            return captureLiveSource(LivePlayRequest.live(next,0)).protectsRemotePointer()==(automatic ^ retain);
        }
        boolean test(String rule,boolean oldReplay,boolean selectedReplay,boolean manual,boolean otherLine){
            fingmiPipe.host=new TvXrayStore.Value(rule.equals("group")?"News":"",
                switch(rule){case "custom" -> "tvbs";case "display" -> "line*";case "both" -> "TVBS,TVBS";default -> "";},
                rule.equals("builtin") || rule.equals("both"));
            var row=new EpgData();
            var state=mLive.state;
            state.setChannel(mChannel);
            state.setPlayingRequest(oldReplay?LivePlayRequest.catchup(mChannel,row,8):LivePlayRequest.live(mChannel,0),"old");
            var request=otherLine?LivePlayRequest.catchup(new Channel(mChannel.getGroup(),0),row,481):
                selectedReplay?LivePlayRequest.catchup(mChannel,row,481):LivePlayRequest.live(mChannel,0);
            state.setPendingRequest(request);
            var initial=captureLiveSource(request);
            boolean automatic=!selectedReplay && !rule.equals("none");
            if(initial.protectsRemotePointer()!=(automatic && !otherLine))return false;
            if(manual)fingmiPipe.toggle(fingmiLiveIdentity(),automatic);
            for(int click=1;click<=2;click++){
                click();
                var next=state.getPendingRequest();
                if(initial.isCurrent() || next==request || next.isCatchup()!=selectedReplay)return false;
                if(selectedReplay && (next.getCatchupData()!=row || next.getPosition()!=481))return false;
                initial=captureLiveSource(next);
                if(initial.protectsRemotePointer()!=(automatic ^ manual ^ (click==1)))return false;
                request=next;
            }
            return true;
        }
    }
    static boolean localLine(String source, boolean local, String mode) {
        Channel ch=new Channel(new Group("news"),0);
        ch.urls.set(0,source+"$label");
        var menu=new Menu(ch);
        menu.fingmiPipe.host=new TvXrayStore.Value(mode.equals("groups")?"news":"",
                mode.equals("station")?"tvbs":"", !mode.equals("station") && !mode.equals("groups"));
        menu.mLive.state.setChannel(ch);
        var request=LivePlayRequest.live(ch,0);
        menu.mLive.state.setPendingRequest(request);
        if(mode.equals("snapshot"))ch.urls.set(0,"https://fixture.invalid/changed");
        var ticket=menu.captureLiveSource(request);
        if(ticket.protectsRemotePointer()==local)return false;
        if(mode.equals("snapshot"))return menu.fingmiLiveAuto();
        if(menu.fingmiLiveAuto()==local)return false;
        menu.click();
        return menu.captureLiveSource(LivePlayRequest.live(ch,0)).protectsRemotePointer()==local;
    }
    static boolean localCommit(String url,String next) {
        var activity=new Activity();
        activity.fingmiPipe.selected=false;
        activity.localSelection=url;
        var request=activity.begin(false);
        var lease=activity.liveSources.current();
        if(!lease.acceptsSource(url) || lease.acceptsSource(url+".strm"))return false;
        activity.deliver(request,next);
        boolean same=url.equals(next);
        return activity.fingmiPipe.next==null && activity.direct==(same?1:0)
                && activity.rejected==(same?0:1) && activity.player.starts==0;
    }
    static boolean sourceFailure(boolean same,boolean replay,String phase,String failure){
        Activity a=new Activity();
        String key="https://fixture.invalid/choice";
        a.mPlaybackKey=same?key:"https://fixture.invalid/old";
        a.player.spec=new PlaySpec(a.mPlaybackKey,null);
        Service callback=a.player.callback;
        Object old=callback.networkWakeOwner();
        if(old==null)return false;
        if(phase.equals("direct"))a.fingmiPipe.selected=false;
        LivePlayRequest req=a.begin(replay);
        Runnable fire=()->{
            switch(failure){
                case "error" -> callback.onError("old");
                case "refresh" -> a.player.handleRefreshError(new PlaybackException());
                case "timeout" -> callback.onNetworkWakeRetryExpired(old,"offline");
            }
        };
        if(!phase.equals("extracting") && !phase.equals("direct")){
            var result=new Result(key);
            if(phase.equals("pointer"))result.held=a.liveSources.current();
            a.model.onPlaybackResult(new PlaybackResult<>(req,result));
            var open=a.fingmiPipe.next;
            if(phase.equals("lost"))a.bound=false;
            if(phase.equals("starting"))a.player.atStart=fire;
            if(phase.equals("declined")){
                open.failed().run();
                return a.rejected==1 && a.resets==1 && a.model.fallbacks==1 && a.vm.submitted==1;
            }
            if(phase.equals("starting") || phase.equals("active") || phase.equals("pointer"))open.ready().accept(new Factory(){});
        }
        if(!phase.equals("starting"))fire.run();
        boolean current=phase.equals("active") || phase.equals("starting");
        if(!current && failure.equals("refresh") && !phase.equals("lost")){
            // A failed refresh normally sets refreshAttempted. That flag changes
            // the next PlaySpec's cache headers if it leaks into startMediaItem.
            if(phase.equals("direct")){
                a.deliver(req,key);
                return a.direct==1 && !a.player.refreshAttempted && a.vm.submitted==1;
            }
            if(phase.equals("extracting"))a.deliver(req,key);
            if(phase.equals("pointer"))a.fingmiPipe.parsed.finish("https://fixture.invalid/media",Map.of(),false);
            else a.fingmiPipe.next.ready().accept(new Factory(){});
            if(a.player.starts!=1 || a.player.refreshAttempted)return false;
        }
        int changes=current && !failure.equals("refresh") ? 1:0;
        return a.resets==changes && a.model.fallbacks==changes &&
            a.vm.submitted==(current && failure.equals("refresh")?2:1);
    }
    static boolean ended(boolean live,boolean same,boolean catchup,String phase){
        var a=new Activity();
        String key=phase.equals("declined")?"https://fixture.invalid/disc.iso":"https://fixture.invalid/new";
        a.mPlaybackKey=same?key:"https://fixture.invalid/old";
        a.player.spec=new PlaySpec(a.mPlaybackKey,null);
        a.player.isLive=live;
        var req=a.begin(catchup);
        if(!phase.equals("extracting")){
            var result=new Result(key);
            if(phase.equals("resolving"))result.held=a.liveSources.current();
            a.model.onPlaybackResult(new PlaybackResult<>(req,result));
            Pending opening=a.fingmiPipe.next;
            if(phase.equals("resolving") || phase.equals("installed") || phase.equals("disc") || phase.equals("declined"))
                opening.ready().accept(new Factory(){});
            if(phase.equals("lost"))a.bound=false;
            if(phase.equals("resolving") && a.fingmiPipe.parsed==null)return false;
            if(phase.equals("declined") && a.player.starts!=0)return false;
            if(phase.equals("disc"))a.player.navigationPlaybackOngoing=true;
        }
        a.state(Player.STATE_ENDED);
        a.state(Player.STATE_ENDED);
        int expected=phase.equals("installed")?1:0;
        boolean guide=live || catchup;
        if(a.model.programmes!=(guide?expected:0) || a.model.channels!=(guide?0:expected))return false;
        if(phase.equals("oldThenNew")){
            a.fingmiPipe.next.ready().accept(new Factory(){});
            a.state(Player.STATE_READY);
            a.state(Player.STATE_ENDED);
            return a.model.programmes==(guide?1:0) && a.model.channels==(guide?0:1);
        }
        return true;
    }
    static boolean pointerInstall(String prior,String event){
        var a=new Activity();
        String pointer="https://fixture.invalid/source.strm";
        if(prior!=null)a.player.spec=new PlaySpec(prior,null);
        a.navigation=a.mPlaybackKey=prior;
        var req=a.begin(false);
        var result=new Result(pointer);
        result.held=a.liveSources.current();
        a.model.onPlaybackResult(new PlaybackResult<>(req,result));
        Pending opening=a.fingmiPipe.next;
        if(opening==null || a.hasPlaybackSession())return false;
        if(event.equals("lateOpen"))a.retireLiveSource();
        Factory attached=new Factory(){};
        opening.ready().accept(attached);
        if(event.equals("lateOpen"))return a.player.starts==0 && a.fingmiPipe.parsed==null && a.fingmiPipe.discarded==1;
        if(a.fingmiPipe.parsed==null || a.hasPlaybackSession())return false;
        switch(event){
            case "replace" -> a.begin(true);
            case "retire" -> a.retireLiveSource();
            case "lost" -> a.bound=false;
        }
        if(event.equals("reject"))a.fingmiPipe.parseFailed.run();
        else a.fingmiPipe.parsed.finish("https://fixture.invalid/"+(event.equals("disc")?"disc.iso":"movie"),Map.of(),false);
        if(event.equals("ready"))return a.player.starts==1 && a.hasPlaybackSession() && pointer.equals(a.navigation)
            && pointer.equals(a.mPlaybackKey) && a.player.spec.calls()==attached;
        return a.player.starts==0 && !a.hasPlaybackSession() && Objects.equals(a.mPlaybackKey,prior);
    }
    public static void main(String[] args) {
        int passed=0,total=0;
        Map<String,Integer> failures=new TreeMap<>();
        for(String prior:new String[]{null,"https://fixture.invalid/old","https://fixture.invalid/selected"})
            for(boolean catchup:List.of(false,true))
                for(String action:List.of("ready","currentError","swap","sameURL","swapError","lost","lostError",
                        "retire","retireError","currentReset","swapReset","retireReset","lostReset",
                        "disc","ordinary","staleResult","lateOn","lateOff")) {
                    total++;
                    if(test(prior,action,catchup))passed++;
                    else failures.merge(action,1,Integer::sum);
                }
        System.out.println("TV_LIVE_SOURCE_COMMIT "+passed+"/"+total+" JVM; first, replacement, replay, stale and decline");
        passed=total=0;
        for(boolean replay:List.of(false,true))for(boolean scoped:List.of(false,true))
            for(boolean installed:List.of(false,true))for(String mode:List.of("same","other","mutated","relabel","distinct","rebuilt","replaced-owner")){
                total++;
                if(sameLabel(replay,scoped,installed,mode))passed++;
                else failures.merge("same label "+mode,1,Integer::sum);
            }
        System.out.println("TV_LIVE_ROW_SOURCE "+passed+"/"+total+" JVM; same labels, changed source, retained screen and stale completion");
        passed=total=0;
        for(boolean replay:List.of(false,true))for(boolean resolved:List.of(false,true)){
            total++;
            if(ownerWithoutBinding(replay,resolved))passed++;
            else failures.merge("same-caption owner while unbound",1,Integer::sum);
        }
        System.out.println("TV_LIVE_ROW_BINDING "+passed+"/"+total+" JVM; same address, deferred service and stale completion");
        passed=total=0;
        for(String event:List.of("same","recreate","twice","reset","change"))
            for(boolean selected:List.of(false,true))for(boolean catchup:List.of(false,true))
                for(boolean early:List.of(false,true))for(boolean first:List.of(false,true)){
                    total++;
                    if(retry(event,selected,catchup,early,first))passed++;
                    else failures.merge(event,1,Integer::sum);
                }
        System.out.println("TV_LIVE_PENDING_OWNER "+passed+"/"+total+" JVM; service, retained screen and UI races");
        passed=total=0;
        for(String prior:new String[]{null,"https://fixture.invalid/old","https://fixture.invalid/selected"})
            for(boolean web:List.of(false,true))
                for(String phase:List.of("pending","opening","sameScreen","handoff","accepted","acceptedRebind")){
                    total++;
                    if(playhead(prior,phase,web))passed++;
                    else failures.merge(phase,1,Integer::sum);
                }
        System.out.println("TV_LIVE_PLAYHEAD "+passed+"/"+total+" JVM; extraction, install, refresh and handoff");
        passed=total=0;
        for(String prior:new String[]{null,"https://fixture.invalid/old","https://fixture.invalid/source.strm"})
            for(String event:List.of("ready","replace","retire","lateOpen","lost","disc","reject")){
                total++;
                if(pointerInstall(prior,event))passed++;
                else failures.merge("pointer "+event,1,Integer::sum);
            }
        System.out.println("TV_LIVE_POINTER_INSTALL "+passed+"/"+total+" JVM; synthetic resolver and player");
        passed=total=0;
        for(boolean live:List.of(false,true))for(boolean same:List.of(false,true))
            for(boolean catchup:List.of(false,true))
                for(String phase:List.of("extracting","opening","resolving","declined","lost","disc","oldThenNew","installed")){
                    total++;
                    if(ended(live,same,catchup,phase))passed++;
                    else failures.merge("end "+phase,1,Integer::sum);
                }
        System.out.println("TV_LIVE_MEDIA_END "+passed+"/"+total+" JVM; actual events and synthetic media states");
        passed=total=0;
        for(boolean same:List.of(false,true))for(boolean replay:List.of(false,true))
            for(String phase:List.of("extracting","direct","opening","pointer","lost","starting","active","declined"))
                for(String fault:List.of("error","refresh","timeout")){
                    if(phase.equals("declined") && !fault.equals("error"))continue;
                    total++;
                    if(sourceFailure(same,replay,phase,fault))passed++;
                    else failures.merge(phase+"-"+fault,1,Integer::sum);
                }
        System.out.println("TV_LIVE_FAILURE_EVENTS "+passed+"/"+total+" JVM; service callback and stale player");
        passed=total=0;
        for(String rule:List.of("none","custom","display","group","builtin","both"))
            for(boolean old:List.of(false,true))for(boolean replay:List.of(false,true))for(boolean manual:List.of(false,true))
                    for(boolean otherLine:List.of(false,true)){
                if(replay && otherLine)continue;
                total++;
                if(new Menu().test(rule,old,replay,manual,otherLine))passed++;
                else failures.merge(rule+" old="+old+" next="+replay,1,Integer::sum);
            }
        System.out.println("TV_LIVE_MANUAL_TOGGLE "+passed+"/"+total+" JVM; real user action, local rule inputs only");
        passed=total=0;
        for(boolean automatic:List.of(true,false))for(String mode:List.of("same","line","number","named","group","blank","duplicateNumber","duplicateName")){
            total++;
            var first=new Channel(new Group("news"),1,mode.equals("duplicateName")?"same-title":"",mode.equals("blank")?"":"001");
            if(new Menu(first).numbered(automatic,mode))passed++;
            else failures.merge("unnamed "+mode,1,Integer::sum);
        }
        System.out.println("TV_LIVE_NUMBERED "+passed+"/"+total+" JVM; actual row identity and handoff");
        passed=total=0;
        for(String mode:List.of("station","groups","builtin","snapshot")) {
            for(String url:List.of("http://192.168.1.8:8080/one","https://10.2.4.1/two","rtsp://172.16.0.1/cam",
                    "rtspt://172.31.255.1/live","HTTP://127.0.0.1/live","http://169.254.3.1/live",
                    "http://tv.local./live","http://LOCALHOST/live","http://[fc00::10]/live",
                    "rtsp://[fd01::1]/live","http://[fe80::1]/live","http://[::1]:7070/live")) {
                total++;
                if(localLine(url,true,mode))passed++;
                else failures.merge("local "+mode,1,Integer::sum);
            }
            for(String url:List.of("https://fixture.invalid/one","http://172.32.0.1/one","http://172.15.1.1/",
                    "http://192.169.0.1/","http://192.168.1.1.invalid/live","http://tv.local.invalid/",
                    "http://192.168.1.2/one.StrM?token=fixture","http://tv.local/one%2Estrm%20",
                    "http://10.0.0.3/test.torrent","https://127.0.0.1@fixture.invalid/live",
                    "https://10.0.0.1:99999/live","http://010.0.0.1/live","http://10.1:9000/live",
                    "https://[2001:db8::1]/","https://[::ffff:10.0.0.1]/","ftp://192.168.1.8/a",
                    "http://[fe80::1%25en0]/","http://[fec0::1]/","http://127.0.0.1/test.strm/")) {
                total++;
                if(localLine(url,false,mode))passed++;
                else failures.merge("protected "+mode,1,Integer::sum);
            }
        }
        System.out.println("TV_LIVE_LOCAL_LINES "+passed+"/"+total+" JVM; local lines, protected pointers, snapshot and manual selection");
        passed=total=0;
        for(String source:List.of("http://10.1.2.3/live","https://tv.local/list","rtsp://[fd00::1]/camera"))
            for(String result:List.of(source,source+".strm","https://fixture.invalid/changed","http://10.0.0.8/other")) {
                total++;
                if(localCommit(source,result))passed++;
                else failures.merge("local commit",1,Integer::sum);
            }
        System.out.println("TV_LIVE_LOCAL_COMMIT "+passed+"/"+total+" JVM; local route cannot authorize replacement result");
        if(!failures.isEmpty())throw new AssertionError(failures);
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    src = Path(temp) / "LiveCommit.java"
    src.write_text(code, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-encoding", "UTF-8",
                    "-d", temp, str(src),str(policy / "ChannelRules.java"),str(policy / "BuiltInStations.java")], check=True)
    subprocess.run(["java", "-cp", temp, "LiveCommit"], check=True)
