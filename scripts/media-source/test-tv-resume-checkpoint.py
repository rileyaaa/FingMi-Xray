"""Exercise the emitted TV service checkpoint with a deterministic host scheduler.
No Android player, platform session or acceptance result is simulated here.
"""
from pathlib import Path
import runpy, subprocess, tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
APP=ROOT/"app/src/main/java/com/fongmi/android/tv"
g=runpy.run_path(str(HERE/"tv-source.py"))
service=(APP/"service/PlaybackService.java").read_text()
for f in ("tv_background_explicit_pause_service","tv_playback_control_session","tv_resume_session_service"):
    service=g[f](service)
activity=(APP/"ui/activity/PlaybackActivity.java").read_text()
for f in ("comments","tv_background_explicit_pause_activity","tv_direct_resume_content_owner","tv_catalog_playback_lifecycle","tv_scrub_window_owner","tv_resume_session_activity"):
    activity=g[f](activity)
assert activity.count("owner.observeDirectResume(current, resume.directPlaybackId());")==1
assert "private void releaseSession() {\n        cancelResumeCheckpoint();" in service
body=service[service.index("    private Runnable pendingResumeCheckpoint;"):service.index("    private void releaseSession()")]
stub="""
class Test {
    static class App {
        static Runnable task;
        static void post(Runnable r,long delay){check(task==null && delay>0);task=r;}
        static void removeCallbacks(Runnable r){if(task==r) task=null;}
        static void tick(){Runnable r=task;task=null;r.run();}
    }
    static class android {static class os {static class SystemClock { static long elapsedRealtime(){return 991;} }}}
    static class Bundle {
        long stamp;
        int retained=77;
        Bundle(Bundle b){if(b!=null) retained=b.retained;}
        void putLong(String k,long v){check(k.endsWith(".lastResumeProgressElapsedMs"));stamp=v;}
    }
    static class Session {
        Bundle extras=new Bundle(null); int writes;
        Bundle getSessionExtras(){return extras;}
        void setSessionExtras(Bundle b){check(b!=extras && b.retained==41 && b.stamp==991);writes++;extras=b;}
    }
    static class MediaItem{}
    static class Player {
        static final int COMMAND_GET_CURRENT_MEDIA_ITEM=1;
        MediaItem item=new MediaItem(); long pos=400; boolean ready=true,playing=true,readable=true;
        boolean isCommandAvailable(int c){return c==1 && readable;}
        MediaItem getCurrentMediaItem(){return item;}
        long getCurrentPosition(){return pos;}
        boolean isPlaying(){return playing;}
        boolean getPlayWhenReady(){return ready;}
    }
    Player p=new Player();
    class Manager {
        Player current=p; String id="a"; boolean live,released; Object calls; long attempt;
        Player getPlayer(){return current;}
        String getPlaybackId(){return id;}
        boolean isReleased(){return released;}
        long getPlaybackAttempt(){return attempt;}
        Object getScopedPlaybackCalls(){return calls;}
        boolean isLive(){return live;}
    }
    Manager player=new Manager(); Session session=new Session();
    long revision; boolean external;
    long directSessionPauseRevision(){return revision;}
    boolean hasExternalPlayback(){return external;}
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    @@METHODS@@
    void test(String mode){
        Session first=session; first.extras.retained=41;
        observeDirectResume(p,"a");
        Runnable original=App.task;
        check(original!=null); p.pos=1700;
        switch(mode){
            case "advanced" -> {}
            case "replaced" -> session=new Session();
            case "released" -> player.released=true;
            case "paused" -> p.ready=false;
            case "explicit" -> revision++;
            case "same-id-new-item" -> p.item=new MediaItem();
            case "other-engine" -> player.current=new Player();
            case "occurrence" -> player.id="b";
            case "attempt" -> player.attempt++;
            case "unreadable" -> p.readable=false;
            case "external" -> external=true;
            case "live" -> player.live=true;
            case "route" -> player.calls=new Object();
            case "stall" -> p.pos=400;
            case "backwards" -> p.pos=300;
            case "buffering","later" -> p.playing=false;
            case "retired" -> {cancelResumeCheckpoint();original.run();}
            case "rapid" -> {observeDirectResume(p,"a");p.pos+=800;original.run();check(first.writes==0);}
            default -> throw new AssertionError();
        }
        if(App.task!=null) App.tick();
        if(mode.equals("later")){check(first.writes==0);p.playing=true;}
        if(App.task!=null) App.tick();
        check(App.task==null);
        int expected=mode.equals("advanced")||mode.equals("later")||mode.equals("rapid")?1:0;
        check(first.writes==expected && session.writes==expected);
    }
    public static void main(String[] args){
        for(String mode:args)new Test().test(mode);
        System.out.println("TV_RESUME_CHECKPOINT host only "+args.length);
    }
}
"""
cases="advanced replaced released paused explicit same-id-new-item other-engine occurrence attempt unreadable external live route stall backwards buffering later retired rapid".split()
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/"Test.java"
    p.write_text(stub.replace("@@METHODS@@",body))
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(p)],check=True,timeout=30)
    subprocess.run(["java","-cp",td,"Test",*cases],check=True,timeout=15)
