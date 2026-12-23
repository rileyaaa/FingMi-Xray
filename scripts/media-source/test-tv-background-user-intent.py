"""Host regression for background-off TV respecting a newer public MediaSession Play/Pause."""
from pathlib import Path
import hashlib
import runpy
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
SOURCE = "com/fongmi/android/tv/ui/activity/PlaybackActivity.java"
SERVICE = "com/fongmi/android/tv/service/PlaybackService.java"
BASELINE = "1d048385d1abe7c5b7ecd27505d54f21b9177f91"
HERE = Path(__file__).resolve().parent
BEFORE_DUPLICATE_PAUSE = "30b624886f461723432474d70c7296f0d6a54a93"

def method(source, anchor):
    start = source.index(anchor)
    first = source.index("{", start)
    level = 1
    for stop in range(first + 1, len(source)):
        level += (source[stop] == "{") - (source[stop] == "}")
        if not level:
            return source[start:stop + 1]
    raise ValueError(anchor)

def pin(path):
    b = path.read_bytes()
    return hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()

def main():
    mode = {(): "new", ("--expect-pinned-original",): "old",
            ("--expect-pinned-before-duplicate-pause",): "pre"}.get(tuple(sys.argv[1:]))
    needed = {"old": BASELINE, "pre": BEFORE_DUPLICATE_PAUSE}.get(mode)
    if mode is None or (needed is not None and pin(HERE/"tv-source.py") != needed):
        raise SystemExit("Negative controls require the corresponding exact pinned TV generator")
    stage = runpy.run_path(str(HERE/"tv-source.py"))
    app = REPO/"app/src/main/java"
    # Execute the real TV-only output transformer; shared source on disk stays unchanged.
    a = stage["comments"]((app/SOURCE).read_text(encoding="utf-8"))
    if "tv_background_explicit_pause_activity" in stage:
        a = stage["tv_background_explicit_pause_activity"](a)
    p = "\n".join(method(a, "    " + n) for n in (
        "private boolean shouldPausePlayback()", "private void pausePlayback()",
        "private boolean canResume(Player player)", "private record PlaybackResume(",
        "private void resumePlayback()", "protected void onStop()",
    ))
    if "private PlaybackResume takePendingPlaybackResume()" in a:
        p += "\n" + "\n".join(method(a, "    " + n) for n in (
            "private PlaybackResume takePendingPlaybackResume()", "private void onBackgroundPlaybackRestarted(",
        ))
    service = (app/SERVICE).read_text(encoding="utf-8")
    revision = ""
    if "tv_background_explicit_pause_service" in stage:
        service = stage["tv_background_explicit_pause_service"](service)
        assert "private long directSessionPauseRevision;" in service
        revision = method(service, "    public long directSessionPauseRevision()")
    session = method(service, "        protected ListenableFuture<?> handleSetPlayWhenReady(boolean playWhenReady)")
    with tempfile.TemporaryDirectory(prefix="tv-public-session-intent-") as d:
        d = Path(d)
        for name, raw in {
            "androidx/media3/ui/TvPlayerOutput.java": """package androidx.media3.ui;
              public class TvPlayerOutput { public static TvPlayerOutput of(Object v){ return new TvPlayerOutput(); }
                public void discMenu(Object m,Object listener){} }""",
            "okhttp3/Call.java":"package okhttp3;public interface Call {interface Factory {}}",
            "Proof.java": JAVA.replace("@ACTIVITY@", p).replace("@SESSION@", session).replace("@REVISION@", revision),
        }.items():
            f = d/name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(raw, encoding="utf-8")
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                        "-Xlint:-options","-d",str(d),*map(str,sorted(d.rglob("*.java")))],check=True)
        subprocess.run(["java","-cp",str(d),"Proof",mode],check=True)

JAVA = """
import java.util.*;
class MediaItem { final String mediaId; final Object localConfiguration;
    MediaItem(String id,Object local){mediaId=id;localConfiguration=local;}
}
interface Player {
    int STATE_READY=3,STATE_BUFFERING=2,STATE_ENDED=4,PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST=1;
    interface Listener{default void onPlayWhenReadyChanged(boolean play,int reason){}}
    boolean getPlayWhenReady(); int getPlaybackState(); MediaItem getCurrentMediaItem();
    void addListener(Listener l); void removeListener(Listener l); void setPlayWhenReady(boolean p);
}
class Engine implements Player {
    boolean play=true; int state=STATE_READY; final List<Listener> listeners=new ArrayList<>();
    MediaItem item=new MediaItem("P",new Object());
    public boolean getPlayWhenReady(){return play;} public int getPlaybackState(){return state;}
    public MediaItem getCurrentMediaItem(){return item;}
    public void addListener(Listener l){listeners.add(l);} public void removeListener(Listener l){listeners.remove(l);}
    int setPlayCalls;
    public void setPlayWhenReady(boolean p){setPlayCalls++;signal(p,PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST);}
    void signal(boolean p,int reason){if(play==p)return;play=p;
      for(var l:List.copyOf(listeners))l.onPlayWhenReadyChanged(p,reason);}
}
interface ListenableFuture<T>{}
class Futures{static ListenableFuture<?> immediateVoidFuture(){return new ListenableFuture<>(){};}}
class SessionBase{protected ListenableFuture<?> handleSetPlayWhenReady(boolean p){throw new AssertionError();}}
class Session extends SessionBase {
    final Normal player;
    Engine target;
    long directSessionPauseRevision;
    boolean external;
    int externallyForwarded;
    Session(Normal player){this.player=player;this.target=player.engine;}
    boolean hasExternalPlayback(){return external;}
    void dispatchPlayPause(boolean p){externallyForwarded++;}
    Engine getPlayer(){return target;}
    // Media3 BasePlayer.pause() -> setPlayWhenReady(false); the session's
    // available play/pause command routes to this exact application handler.
    void pause(){handleSetPlayWhenReady(false);}
    @REVISION@
    @SESSION@
}
class Lifecycle{enum State{CREATED,STARTED;boolean isAtLeast(State s){return compareTo(s)>=0;}}
    State state=State.CREATED;State getCurrentState(){return state;}
}
class PlayerSetting{static boolean off=true;static boolean isBackgroundOff(){return off;}}
class ActivityBase{protected void onStop(){}}
class Normal extends ActivityBase {
    final Lifecycle lifecycle=new Lifecycle();
    final Engine engine=new Engine();
    final Object view=new Object();
    final Session mService=new Session(this);
    final Set<Object> discMenuHeldKeys=new HashSet<>();
    PlaybackResume pendingResume;
    boolean pit,finish,binding=true,owner=true;
    okhttp3.Call.Factory route;
    int pauseCalls,resumeCalls,drops,attaches;
    Engine getPlayer(){return engine;} Normal player(){return this;} Object getPlayerView(){return view;}
    boolean isInPictureInPictureMode(){return pit;} boolean isFinishing(){return finish;}
    boolean isOwner(){return owner;} boolean isBindingOwner(){return binding;}
    boolean isNativePlaybackCurrent(){return owner&&binding;}
    boolean isWebPlaybackActive(){return false;} boolean isChangingConfigurations(){return false;}
    boolean isIsoPlaybackOngoing(){return false;}
    boolean isRedirect(){return false;} boolean shouldReclaim(){return false;}
    void reclaimPlayback(){throw new AssertionError("route not in fixture");}
    void pauseWebPlaybackForResume(){throw new AssertionError("Web route not in fixture");}
    Lifecycle getLifecycle(){return lifecycle;}
    void detachPlayerView(){drops++;} void attachPlayerView(){attaches++;}
    void pause(){pauseCalls++;engine.setPlayWhenReady(false);}
    void play(){resumeCalls++;engine.setPlayWhenReady(true);}
    okhttp3.Call.Factory getScopedPlaybackCalls(){return route;}
    boolean canResumeScopedPlayback(okhttp3.Call.Factory f){return false;}
    void returnToTv(){lifecycle.state=Lifecycle.State.STARTED;resumePlayback();}
    boolean pending(){return pendingResume!=null;}
    @ACTIVITY@
}
public class Proof {
    static void need(boolean ok,String why){if(!ok)throw new AssertionError(why);}
    static void explicit(boolean old,int playerState){
        var tv=new Normal();var session=tv.mService;
        tv.engine.state=playerState;
        tv.onStop();
        need(tv.pauseCalls==1&&tv.pending()&&!tv.engine.play,"background off genuinely parked");
        session.handleSetPlayWhenReady(true);session.handleSetPlayWhenReady(false);
        tv.returnToTv();
        need(tv.engine.play==old&&tv.resumeCalls==(old?1:0),"last plain MediaSession Pause must win");
        need(tv.engine.listeners.isEmpty()&&!tv.pending(),"retire exact ownership after foreground");
    }
    static void explicitPauseWhileParked(boolean fixed,int state){
        var tv=new Normal();tv.engine.state=state;tv.onStop();
        int commands=tv.engine.setPlayCalls;
        need(tv.pending()&&!tv.engine.play,"ordinary background-off first parked");
        tv.mService.pause();
        need(!tv.engine.play&&tv.engine.setPlayCalls==commands+1,"ordinary controller explicitly paused same state");
        tv.returnToTv();
        need(tv.engine.play!=fixed&&tv.resumeCalls==(fixed?0:1),"explicit duplicate pause must cancel pending auto-resume");
        need(tv.engine.listeners.isEmpty(),"pending callback is retired");
    }
    public static void main(String[] x){
        boolean old=x[0].equals("old"), fixed=x[0].equals("new");
        explicit(old,Player.STATE_READY);explicit(old,Player.STATE_BUFFERING);
        var ordinary=new Normal();
        ordinary.onStop();ordinary.onStop();
        need(ordinary.engine.listeners.size()==(old?0:1),"repeat stop does not duplicate observer");
        ordinary.engine.signal(true,91);ordinary.engine.signal(false,91);
        ordinary.returnToTv();
        need(ordinary.resumeCalls==1&&ordinary.engine.listeners.isEmpty(),"ordinary auto-return still plays");
        var prior=new Normal();prior.engine.play=false;prior.onStop();prior.returnToTv();
        need(prior.resumeCalls==0&&!prior.engine.play,"explicit pause before stop stays paused");
        var metadata=new Normal();metadata.onStop();
        metadata.engine.item=new MediaItem("P",metadata.engine.item.localConfiguration);
        metadata.returnToTv();
        need(metadata.resumeCalls==1,"metadata-only refresh does not replace the same occurrence");
        var replaced=new Normal();replaced.onStop();
        replaced.engine.item=new MediaItem("P",new Object());replaced.returnToTv();
        need(replaced.resumeCalls==0&&replaced.engine.listeners.isEmpty(),"replaced local item does not resume");
        var foreign=new Normal();foreign.onStop();foreign.binding=false;
        foreign.mService.handleSetPlayWhenReady(true);foreign.mService.handleSetPlayWhenReady(false);
        foreign.returnToTv();need(foreign.resumeCalls==0&&foreign.engine.listeners.isEmpty(),"changed binding never resumes");
        var scoped=new Normal();scoped.route=new okhttp3.Call.Factory(){};
        scoped.onStop();need(scoped.engine.listeners.isEmpty(),"never attach observer to scoped route");
        scoped.returnToTv();need(scoped.resumeCalls==0,"existing scoped owner result preserved");
        var pip=new Normal();pip.pit=true;pip.onStop();
        need(pip.pauseCalls==0&&pip.drops==0&&!pip.pending(),"PiP unchanged");
        var enabled=new Normal();PlayerSetting.off=false;enabled.onStop();enabled.returnToTv();
        need(enabled.pauseCalls==0&&enabled.resumeCalls==0&&enabled.engine.play,"background-on intent unchanged");
        PlayerSetting.off=true;
        explicitPauseWhileParked(fixed,Player.STATE_READY);
        explicitPauseWhileParked(fixed,Player.STATE_BUFFERING);
        var redirectedOutput=new Normal();redirectedOutput.onStop();
        redirectedOutput.mService.external=true;redirectedOutput.mService.pause();redirectedOutput.mService.external=false;
        redirectedOutput.returnToTv();
        need(redirectedOutput.resumeCalls==1&&redirectedOutput.mService.externallyForwarded==1,"external command still delegates, never cancels ordinary resume");
        var otherEngine=new Normal();otherEngine.onStop();otherEngine.mService.target=new Engine();
        otherEngine.mService.pause();otherEngine.mService.target=otherEngine.engine;otherEngine.returnToTv();
        need(otherEngine.resumeCalls==1,"an explicit pause for another player cannot cancel this one's resume");
        var temporarilyScoped=new Normal();temporarilyScoped.onStop();
        temporarilyScoped.route=new okhttp3.Call.Factory(){};
        temporarilyScoped.mService.pause();temporarilyScoped.route=null;temporarilyScoped.returnToTv();
        need(temporarilyScoped.resumeCalls==1,"scope-specific pause is not a direct-session revision");
        System.out.println("TV_BACKGROUND_USER_INTENT " + x[0] + " 15/15; MediaSession forwarding and Activity exact Java; device/engine doubles, not Android");
    }
}
"""
if __name__ == "__main__":
    main()
