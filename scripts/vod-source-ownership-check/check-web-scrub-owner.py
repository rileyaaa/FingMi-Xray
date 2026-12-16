# SPDX-License-Identifier: GPL-3.0-only
"""Replay the TV time bar's real listeners and WebView seek gate, with no WebView or network."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
activity = (root / "ui/activity/PlaybackActivity.java").read_text()
browser = (root / "ui/custom/BrowserWebView.java").read_text()


def method(text, name, *, optional=False):
    matches = re.findall(r"(?ms)^    (?:public|protected|private) [^\n{]+\b" + name +
                         r"\([^\n]*\) \{.*?^    \}", text)
    if not matches and optional:
        return ""
    result, = matches
    return result


code = r"""
import java.util.function.LongConsumer;
import java.util.function.Consumer;
import java.util.*;

public class WebScrub {
    @interface NonNull {}
    static class BrowserScripts {static String SEEK="%s";}
    static class Player {static int COMMAND_PLAY_PAUSE=1;}
    static class MediaController {
        int plays;
        boolean available=true;
        boolean isCommandAvailable(int command){return available;}
        void setPlayWhenReady(boolean play){if(play)plays++;}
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
        OnScrubListener listener;
        void addListener(OnScrubListener next){listener=next;}
        void start(){listener.onScrubStart(this,5_000);}
        void move(){listener.onScrubMove(this,7_000);}
        void stop(long ms,boolean cancel){listener.onScrubStop(this,ms,cancel);}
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
        PlaybackActivity(){addSeekListener();}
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
                   "onServiceDisconnected","clearScrub")) + r"""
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
            a.webView=null;a.bar.start();a.bar.stop(7_000,false);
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
