# SPDX-License-Identifier: GPL-3.0-only
"""Replay real time-bar listeners and native/Web seek ownership without Android or network."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
activity = (root / "ui/activity/PlaybackActivity.java").read_text()
browser = (root / "ui/custom/BrowserWebView.java").read_text()
media = Path(__file__).resolve().parents[2] / "open-media/src/main/java/androidx/media3/ui"
seek_view = (media / "PlayerSeekView.java").read_text()
window = (media / "TvSeekWindow.java").read_text()


def method(text, name, *, optional=False):
    matches = re.findall(r"(?ms)^    (?:@Override )?(?:public|protected|private) [^\n{]+\b" + name +
                         r"\([^\n]*\) \{.*?^    \}", text)
    if not matches and optional:
        return ""
    result, = matches
    return result


code = r"""
import java.util.function.LongConsumer;
import java.util.function.Consumer;
import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;
import java.util.function.Supplier;
import java.util.*;

public class WebScrub {
    @interface NonNull {}
    static class BrowserScripts {static String SEEK="%s";}
    static class C {static final long TIME_UNSET=Long.MIN_VALUE+1;}
    static class Player {
        static final int COMMAND_PLAY_PAUSE=1, COMMAND_GET_CURRENT_MEDIA_ITEM=2, COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM=3;
        long duration=20_000;
        boolean available=true,seekAvailable=true,ad;
        Runnable onSeek;
        final List<Long> seeks=new ArrayList<>();
        boolean isCommandAvailable(int command){return available && (command!=COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM || seekAvailable);}
        boolean isCurrentMediaItemSeekable(){return true;}
        boolean isPlayingAd(){return ad;}
        long getDuration(){return duration;}
        void seekTo(long x){seeks.add(x);if(onSeek!=null)onSeek.run();}
        void setPlayWhenReady(boolean play){}
    }
    static class MediaController extends Player {
        int plays;
        void setPlayWhenReady(boolean play){if(play)plays++;}
    }
    static class PlayerManager {
        Player nativePlayer=new Player();
        String id="episode-A";
        long attempt=7;
        Player getPlayer(){return nativePlayer;}
        String getPlaybackId(){return id;}
        long getPlaybackAttempt(){return attempt;}
    }
    record PlaybackState(long durationMs) {
        boolean isSeekable(){return durationMs>0;}
    }
    static class BrowserWebView {
        int loadGeneration=1,pageGeneration=1,relativeSeekGeneration;
        boolean released,failureReported,awaitingPlaybackStart;
        boolean playbackActive=true;
        PlaybackState playbackState=new PlaybackState(20_000);
        List<Long> positions=new ArrayList<>();
        void evaluateJavascript(String value, Consumer<String> ignored){
            positions.add(Math.round(Double.parseDouble(value)*1000));
        }
        void newLoad(){loadGeneration++;pageGeneration++;}
        void resumeVideo(){}
""" + "\n".join(method(browser,n,optional=True) for n in
                  ("seekVideo","captureSeekTarget","canSeekTarget","isCurrentLoad","isCurrentPageLoad")) + r"""
    }
    static class TimeBar {
        interface OnScrubListener {
            void onScrubStart(TimeBar t,long p);
            void onScrubMove(TimeBar t,long p);
            void onScrubStop(TimeBar t,long p,boolean canceled);
        }
        final List<OnScrubListener> listeners=new ArrayList<>();
        void addListener(OnScrubListener next){listeners.add(next);}
        void start(){listeners.forEach(x->x.onScrubStart(this,5_000));}
        void move(){listeners.forEach(x->x.onScrubMove(this,7_000));}
        void stop(long ms,boolean cancel){listeners.forEach(x->x.onScrubStop(this,ms,cancel));}
    }
    static """ + window[window.index("final class TvSeekWindow"):] + r"""
    static class NativeBar implements TimeBar.OnScrubListener {
        final TvSeekWindow window=new TvSeekWindow();
        final LongSupplier supplied=null;
        Supplier<BooleanSupplier> scrubGuardSupplier;
        Consumer<Player> afterScrubSeek;
        BooleanSupplier scrubAttempt;
        Player player;
        boolean attached=true;
        boolean isAttachedToWindow(){return attached;}
        void refresh(){}
        void bind(Player p){player=p;window.bind(p);syncWindow();}
        public void onScrubMove(TimeBar bar,long ms){}
""" + "\n".join(method(seek_view,n,optional=True) for n in
                  ("setNativeScrubPolicy","setScrubGuardSupplier","syncWindow","onScrubStart","onScrubStop")) + r"""
    }
    static class ComponentName {}
    static class PlaybackActivity {
        boolean scrubbing,binding=true,playbackReplaced,resumeWebPlaybackOnResume,initialized;
        Object mService=new Object();
        Object pendingResume;
        final State playbackPlayerState=new State();
        LongConsumer scrubCommit;
        static class State {void setValue(Object ignored){}}
        final TimeBar bar=new TimeBar();
        BrowserWebView webView=new BrowserWebView();
        MediaController mController=new MediaController();
        PlayerManager manager=new PlayerManager();
        final NativeBar nativeBar=new NativeBar();
        PlaybackActivity(){
            bar.addListener(nativeBar);
""" + ("nativeBar.setNativeScrubPolicy(this::captureNativeScrub, this::resumeNativeScrub);" if "setNativeScrubPolicy(" in seek_view else
        "nativeBar.setScrubGuardSupplier(this::captureNativeScrub);" if "setScrubGuardSupplier(" in seek_view else "") + r"""
            addSeekListener();
        }
        void bindNative(){webView=null;nativeBar.bind(mController);}
        PlayerManager player(){return manager;}
        PlaybackActivity getSeekView(){return this;}
        TimeBar getTimeBar(){return bar;}
        boolean isWebPlaybackActive(){return webView!=null&&webView.playbackActive;}
        boolean isBindingOwner(){return binding&&mService!=null;}
        boolean isOwner(){return true;}
        void onScrubbingChanged(boolean value){}
        void onPlaybackBindingReplaced(){}
        void pauseWebPlaybackForResume(){}
        void detachPlayerView(){}
        void setPlayer(Object ignored){}
        boolean isInPictureInPictureMode(){return false;}
        void finish(){throw new AssertionError();}
        void stopNativePlaybackForWeb(){}
        void clearDanmakuSource(){}
        void releaseController(){mController=null;}
""" + "\n".join(method(activity,n,optional=True) for n in
                  ("addSeekListener","beginScrub","onScrubStop","setScrubbing","onPlaybackReplaced",
                   "restoreWebPlayback","isPlaybackCurrent","isNativePlaybackCurrent",
                   "onServiceDisconnected","clearScrub","captureNativeScrub","resumeNativeScrub")) + r"""
    }
    static int cases,good;
    static void check(String label,Consumer<PlaybackActivity> run) {
        cases++;
        try {run.accept(new PlaybackActivity());good++;System.out.println("PASS "+label);}
        catch(AssertionError issue){System.out.println("FAIL "+label);}
    }
    static void need(boolean value){if(!value)throw new AssertionError();}
    public static void main(String[] args) {
        check("same-page absolute seek and clamp",a->{
            a.bar.start();a.bar.move();a.bar.stop(50_000,false);
            need(a.webView.positions.equals(List.of(20_000L))&&!a.scrubbing);
        });
        check("same-WebView replacement episode",a->{
            a.bar.start();a.webView.newLoad();a.bar.move();a.bar.stop(7_000,false);
            need(a.webView.positions.isEmpty()&&!a.scrubbing);
        });
        check("in-page navigation generation changed",a->{
            a.bar.start();a.webView.pageGeneration++;a.bar.stop(7_000,false);
            need(a.webView.positions.isEmpty());
        });
        check("replacement WebView instance",a->{
            a.bar.start();BrowserWebView old=a.webView;a.webView=new BrowserWebView();
            a.bar.stop(7_000,false);need(old.positions.isEmpty()&&a.webView.positions.isEmpty());
        });
        check("web gesture does not resume native replacement",a->{
            a.bar.start();a.webView.playbackActive=false;
            a.bar.stop(7_000,false);need(a.mController.plays==0);
        });
        check("normal native scrub still resumes",a->{
            a.bindNative();a.bar.start();a.bar.stop(7_000,false);
            need(a.mController.plays==1&&!a.scrubbing);
        });
        check("native gesture does not seek new web target",a->{
            a.webView=null;a.bar.start();a.webView=new BrowserWebView();
            a.bar.stop(7_000,false);need(a.webView.positions.isEmpty());
        });
        check("native gesture does not resume new controller",a->{
            a.webView=null;a.bar.start();a.mController=new MediaController();
            a.bar.stop(7_000,false);need(a.mController.plays==0);
        });
        check("canceled does not seek",a->{
            a.bar.start();a.bar.stop(7_000,true);
            need(a.webView.positions.isEmpty()&&!a.scrubbing);
        });
        check("lost playback binding does not seek",a->{
            a.bar.start();a.binding=false;a.bar.stop(7_000,false);
            need(a.webView.positions.isEmpty());
        });
        check("no seek target at gesture start",a->{
            a.webView.playbackState=new PlaybackState(0);
            a.bar.start();a.webView.playbackState=new PlaybackState(20_000);
            a.bar.stop(7_000,false);need(a.webView.positions.isEmpty());
        });
        check("failed page cannot receive late seek",a->{
            a.bar.start();a.webView.failureReported=true;a.bar.stop(7_000,false);
            need(a.webView.positions.isEmpty());
        });
        check("duplicate stop consumes at most one gesture",a->{
            a.bar.start();a.bar.stop(7_000,false);a.bar.stop(8_000,false);
            need(a.webView.positions.equals(List.of(7_000L)));
        });
        check("missing start does not arm seek",a->{
            a.bar.move();a.bar.stop(7_000,false);
            need(a.webView.positions.isEmpty()&&!a.scrubbing);
        });
        check("new gesture following replacement works",a->{
            a.bar.start();a.webView.newLoad();a.bar.stop(7_000,false);
            a.bar.start();a.bar.stop(12_000,false);
            need(a.webView.positions.equals(List.of(12_000L)));
        });
        check("Web view reclaimed after losing the playback binding",a->{
            a.bar.start();a.onPlaybackReplaced();a.binding=false;
            a.binding=true;a.restoreWebPlayback();
            a.bar.stop(7_000,false);
            need(a.webView.positions.isEmpty()&&!a.scrubbing);
            a.bar.start();a.bar.stop(12_000,false);
            need(a.webView.positions.equals(List.of(12_000L)));
        });
        check("late native stop after replacement does not resume the service",a->{
            a.webView=null;a.bar.start();a.onPlaybackReplaced();a.binding=false;
            a.bar.stop(7_000,false);need(a.mController.plays==0&&!a.scrubbing);
        });
        check("native begin before owning binding does not arm later play",a->{
            a.webView=null;a.binding=false;a.bar.start();a.binding=true;
            a.bar.stop(7_000,false);need(a.mController.plays==0);
        });
        check("Web view reconnect does not reuse a gesture from the previous service",a->{
            a.bar.start();a.onServiceDisconnected(new ComponentName());
            a.mService=new Object();a.mController=new MediaController();
            a.bar.stop(7_000,false);need(a.webView.positions.isEmpty()&&!a.scrubbing);
        });
        check("canceled gesture cannot be resurrected by another stop",a->{
            a.bar.start();a.bar.stop(7_000,true);a.bar.stop(8_000,false);
            need(a.webView.positions.isEmpty());
        });
        check("native episode change before controller events rejects seek and resume",a->{
            a.bindNative();a.bar.start();
            a.manager.id="episode-B";a.manager.attempt++;
            a.bar.move();a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty()&&!a.scrubbing);
        });
        check("native same-episode retry before controller events rejects old drag",a->{
            a.bindNative();a.bar.start();
            a.manager.attempt++;
            a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty());
        });
        check("native same-ID manager replacement cannot take old drag",a->{
            a.bindNative();a.bar.start();
            a.manager=new PlayerManager();
            a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty());
        });
        check("native replacement engine cannot take old drag",a->{
            a.bindNative();a.bar.start();
            a.manager.nativePlayer=new Player();
            a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty());
        });
        check("native missing playback id cannot arm a future drag",a->{
            a.bindNative();a.manager.id=null;a.bar.start();
            a.manager.id="created";a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty());
        });
        check("native correct owner seek clamped, resumes once",a->{
            a.bindNative();a.bar.start();a.mController.duration=8_000;
            a.bar.stop(11_000,false);a.bar.stop(7_000,false);
            need(a.mController.plays==1 && a.mController.seeks.equals(List.of(8_000L)));
        });
        check("native new drag can seek after stale retry gesture",a->{
            a.bindNative();a.bar.start();a.manager.attempt++;a.bar.stop(7_000,false);
            a.bar.start();a.bar.stop(9_000,false);
            need(a.mController.plays==1&&a.mController.seeks.equals(List.of(9_000L)));
        });
        check("native cancel cannot play or seek",a->{
            a.bindNative();a.bar.start();a.bar.stop(7_000,true);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty() && !a.scrubbing);
        });
        check("native release after unknown duration did not seek or resume",a->{
            a.bindNative();a.bar.start();a.mController.duration=C.TIME_UNSET;
            a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty());
        });
        check("native release after seek command revoked did not resume",a->{
            a.bindNative();a.bar.start();a.mController.seekAvailable=false;
            a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty());
        });
        check("native release during an ad did not resume",a->{
            a.bindNative();a.bar.start();a.mController.ad=true;
            a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty());
        });
        check("native release after detaching the seek view did not resume",a->{
            a.bindNative();a.bar.start();a.nativeBar.attached=false;
            a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.isEmpty());
        });
        check("an accepted native seek which immediately buffers still resumes",a->{
            a.bindNative();a.bar.start();
            a.mController.onSeek=()->{a.mController.duration=C.TIME_UNSET;a.mController.seekAvailable=false;};
            a.bar.stop(7_000,false);
            need(a.mController.plays==1 && a.mController.seeks.equals(List.of(7_000L)));
        });
        check("a new attempt during native seek never receives the old resume",a->{
            a.bindNative();a.bar.start();
            a.mController.onSeek=()->{a.manager.attempt++;};
            a.bar.stop(7_000,false);
            need(a.mController.plays==0 && a.mController.seeks.equals(List.of(7_000L)));
        });
        check("standalone view retains seek-only behavior without policy",a->{
            NativeBar bare=new NativeBar();MediaController c=new MediaController();bare.bind(c);
            bare.onScrubStart(a.bar,0);bare.onScrubStop(a.bar,7_000,false);
            need(c.plays==0 && c.seeks.equals(List.of(7_000L)));
        });
        System.out.printf("TV_WEB_SCRUB_OWNER %d/%d JVM_ONLY%n",good,cases);
        if(good!=cases)System.exit(1);
    }
}
"""

with TemporaryDirectory() as d:
    p = Path(d) / "WebScrub.java"
    p.write_text(code, encoding="utf-8")
    run = subprocess.run(["java", "-Dfile.encoding=UTF-8", p], check=False, timeout=35)
    raise SystemExit(run.returncode)
