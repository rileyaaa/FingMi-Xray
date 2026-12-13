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


def extract(path, *names):
    source = path.read_text(encoding="utf-8")
    if not names:
        return "static " + source[source.index("public "):]
    chunks = []
    for name in names:
        hits = re.findall(r"(?ms)^    (?:public|private|protected) [^\n]*?\b" + name +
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

code = """
import java.util.*;
import java.util.concurrent.Callable;
import java.util.concurrent.CancellationException;
import java.util.function.Consumer;
import java.util.function.Function;
class LiveCommit {
    @interface Nullable {} @interface NonNull {}
    record Group(String getName) {}
    record Channel(Group getGroup, int getIndex) {}
    record EpgData() {}
    record MediaMetadata() {}
    record Url(String v) {String uri(){return v;}}
    record Result(String getRealUrl) {
        boolean hasPosition(){return false;} long getPosition(){return 0;}
        boolean hasMsg(){return false;} String getMsg(){return "";}
        Url getUrl(){return new Url(getRealUrl);}
        Object getFormat(){return null;} Object getDrm(){return null;}
        boolean needParse(){return false;}
        LiveSourceAdmission.Ticket getHeldRemoteStrm(){return null;}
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
        void redirectPush(String s){throw new AssertionError();}
        void failPlayback(String s){throw new AssertionError();}
        EpgData getEpgData(LivePlayRequest r){return null;}
        MediaMetadata publishPlaybackMetadata(EpgData d){return new MediaMetadata();}
""" + extract(live / "LivePlaybackController.java", "onPlaybackResult", "cannotApply",
              "applyPlaybackResult", "startResolvedPlayback","onPlaybackServiceReady",
              "syncPlaybackMetadata","restorePlaybackIfNeeded","selectChannel","refresh",
              "requestLive","requestCatchup","requestPlayback","reset") + """
    }
    interface Factory {}
    record PlaySpec(String getKey, Factory calls) {
        static PlaySpec from(Result r,String key,MediaMetadata data){return new PlaySpec(key,null);}
        PlaySpec setEnding(long x){return this;} PlaySpec setInitialSpeed(Float x){return this;}
        PlaySpec scopedCalls(Factory factory){return new PlaySpec(getKey,factory);}
    }
    static class Player {
        PlaySpec spec; int starts;
        void start(PlaySpec item,long timeout,long position){spec=item;starts++;}
        void clearPreload(){}
""" + extract(main / "player/PlayerManager.java","getKey") + """
    }
    record Pending(Consumer<Factory> ready, Runnable failed, Runnable reset) {}
    static class Pipe {
        Pending next;
        int discarded,stopped;
        boolean selected=true;
        boolean prefers(Object id,boolean auto){return selected;}
        void stop(){stopped++;}
        void discardUncommittedPointer(){}
        void open(Consumer<Factory> ready, Runnable failed, Runnable reset){next=new Pending(ready,failed,reset);}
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
        final LiveViewModel vm;
        final LivePlaybackController model;
        Activity(){this(new LiveViewModel());}
        Activity(LiveViewModel vm) {
            this.vm=vm;
            model=vm.createPlaybackController(this,r->{
                retireLiveSource();
                return liveSources.replace(fingmiPipe.selected);
            },this::retireLiveSource);
        }
        boolean isPlaybackServiceReady(){return bound;}
        void restorePlaybackKey(String key){}
        void renderPlaybackMetadata(MediaMetadata data){}
        void renderChannelSelection(Channel c){}
        void preparePlaybackForRefresh(){}
        void onCatchupRequested(){}
        void showProgress(){}
        boolean hasPlaybackSession(){return false;}
        long getPlayerPosition(){return 0;}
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
        Activity getHome(){return this;} long getTimeout(){return 20;}
        void cancelSeek(){} void stopWebPlayback(){}
        void scopedPlaybackBlocked(){rejected++;}
        Object fingmiLiveIdentity(){return this;} boolean fingmiLiveAuto(){return true;}
        String getPlaybackError(Result r){return null;}
        long endingDurationMs(){return 0;} Float initialPlaybackSpeed(){return null;}
        void updateNavigationKey(String key){navigation=key;}
        void onError(String msg){rejected++;}
        boolean startWebPlayback(Result r){return false;}
        void startPlayer(String key,Result r,boolean parse,long timeout,long position,MediaMetadata data){direct++;}
        void startHeldLivePointer(Result r,long p,MediaMetadata m,LiveSourceAdmission.Ticket held){
            throw new AssertionError("not a pointer");
        }
""" + extract(tv,"getPlaybackKey","startPlayback","retireLiveSource").replace("com.fongmi.android.tv.player.extractor.Strm","Strm") + \
    extract(base,"isOwner","isBindingOwner","canAttachScopedHttpPlayback","startScopedHttpPlayback",
            "commitScopedHttpPlayback").replace("okhttp3.Call.Factory","Factory").replace(
            "com.fongmi.android.tv.playback.live.LiveSourceAdmission","LiveSourceAdmission") + """
        LivePlayRequest begin(boolean catchup) {
            var ch=new Channel(new Group("local"),0);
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
        if(changed)b.model.selectChannel(new Channel(new Group("changed"),1));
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
        var restored=changed?new Channel(new Group("changed"),1):new Channel(new Group("local"),0);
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
        for(String event:List.of("same","recreate","twice","reset","change"))
            for(boolean selected:List.of(false,true))for(boolean catchup:List.of(false,true))
                for(boolean early:List.of(false,true))for(boolean first:List.of(false,true)){
                    total++;
                    if(retry(event,selected,catchup,early,first))passed++;
                    else failures.merge(event,1,Integer::sum);
                }
        System.out.println("TV_LIVE_PENDING_OWNER "+passed+"/"+total+" JVM; service, retained screen and UI races");
        if(!failures.isEmpty())throw new AssertionError(failures);
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    src = Path(temp) / "LiveCommit.java"
    src.write_text(code, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-encoding", "UTF-8",
                    "-d", temp, str(src)], check=True)
    subprocess.run(["java", "-cp", temp, "LiveCommit"], check=True)
