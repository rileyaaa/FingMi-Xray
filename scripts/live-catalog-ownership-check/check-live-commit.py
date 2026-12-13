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


code = """
import java.util.*;
import java.util.concurrent.Callable;
import java.util.concurrent.CancellationException;
import java.util.function.Consumer;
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
    static class Resolution {
        final LivePlaybackState state=new LivePlaybackState();
        final Activity host;
        Resolution(Activity host){this.host=host;}
        void redirectPush(String s){throw new AssertionError();}
        void failPlayback(String s){throw new AssertionError();}
        EpgData getEpgData(LivePlayRequest r){return null;}
        MediaMetadata publishPlaybackMetadata(EpgData d){return new MediaMetadata();}
""" + extract(live / "LivePlaybackController.java", "onPlaybackResult", "cannotApply",
              "applyPlaybackResult", "startResolvedPlayback") + """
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
    record Pending(Consumer<Factory> ready, Runnable failed) {}
    static class Pipe {
        Pending next;
        int discarded,stopped;
        boolean selected=true;
        boolean prefers(Object id,boolean auto){return selected;}
        void stop(){stopped++;}
        void open(Consumer<Factory> ready, Runnable failed){next=new Pending(ready,failed);}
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
        final Resolution model = new Resolution(this);
        final Pipe fingmiPipe = new Pipe();
        final LiveSourceAdmission.Owner liveSources=new LiveSourceAdmission.Owner();
        final Set<Integer> discMenuHeldKeys=new HashSet<>();
        final Activity mInput=this;
        final Player player=new Player();
        boolean bound=true;
        int rejected,direct;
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
""" + extract(tv,"getPlaybackKey","startPlayback").replace("com.fongmi.android.tv.player.extractor.Strm","Strm") + \
    extract(base,"isOwner","isBindingOwner","canAttachScopedHttpPlayback","startScopedHttpPlayback",
            "commitScopedHttpPlayback").replace("okhttp3.Call.Factory","Factory").replace(
            "com.fongmi.android.tv.playback.live.LiveSourceAdmission","LiveSourceAdmission") + """
        LivePlayRequest begin(boolean catchup) {
            var ch=new Channel(new Group("local"),0);
            var request=catchup?LivePlayRequest.catchup(ch,new EpgData(),0):LivePlayRequest.live(ch,0);
            model.state.setChannel(ch);
            model.state.setPendingRequest(request);
            liveSources.replace(fingmiPipe.selected);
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
            case "swap", "swapError" -> a.begin(catchup);
            case "sameURL" -> a.deliver(a.begin(catchup),key);
            case "retire", "retireError" -> a.liveSources.retire();
            case "lost", "lostError" -> a.bound=false;
        }
        Factory media=new Factory(){};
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
    public static void main(String[] args) {
        int passed=0,total=0;
        Map<String,Integer> failures=new TreeMap<>();
        for(String prior:new String[]{null,"https://fixture.invalid/old","https://fixture.invalid/selected"})
            for(boolean catchup:List.of(false,true))
                for(String action:List.of("ready","currentError","swap","sameURL","swapError","lost","lostError",
                        "retire","retireError","disc","ordinary","staleResult","lateOn","lateOff")) {
                    total++;
                    if(test(prior,action,catchup))passed++;
                    else failures.merge(action,1,Integer::sum);
                }
        System.out.println("TV_LIVE_SOURCE_COMMIT "+passed+"/"+total+" JVM; first, replacement, replay, stale and decline");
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
