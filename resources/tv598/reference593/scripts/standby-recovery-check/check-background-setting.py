# SPDX-License-Identifier: GPL-3.0-only
"""Replay the real TV setting and existing pause/park entry points on a fake UI queue."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[2] / "app/src"
main = root / "main/java/com/fongmi/android/tv"
tv = root / "leanback/java/com/fongmi/android/tv/ui/activity"
player_setting = (main / "setting/PlayerSetting.java").read_text()
base = (main / "ui/activity/PlaybackActivity.java").read_text()


def extract(source, *names):
    result = []
    for name in names:
        methods = re.findall(
            r"(?ms)^    (?:public |protected |private |static |final )*\w+ " + name +
            r"\([^\n]*\) \{.*?^    \}", source)
        if name in {"watchBackgroundPlayback","unwatchBackgroundPlayback","onBackgroundPreferenceChanged",
                    "applyBackgroundPlaybackOff","shouldApplyBackgroundPlaybackOff","onBackgroundPlaybackDisabled"} and not methods:
            continue
        method, = methods
        result.append(method)
    return "\n".join(result)


constants = "\n".join(re.findall(r"(?m)^    .*final (?:int|String) (?:MIN_BACKGROUND|MAX_BACKGROUND|KEY_BACKGROUND) = .*;$", player_setting))
setting = extract(player_setting, "getBackground", "putBackground", "isBackgroundOff", "isBackgroundOn")
methods = extract(base, "onStop", "shouldPausePlayback", "watchBackgroundPlayback", "unwatchBackgroundPlayback",
                  "onBackgroundPreferenceChanged", "shouldApplyBackgroundPlaybackOff", "applyBackgroundPlaybackOff", "onBackgroundPlaybackDisabled")
has_callbacks = "private void watchBackgroundPlayback(" in base
if has_callbacks:
    for life, action in (("onCreate", "watchBackgroundPlayback()"), ("onDestroy", "unwatchBackgroundPlayback()")):
        assert (action in extract(base, life)) or (life == "onCreate" and
            action in base.split("protected void onCreate(",1)[1].split("protected void onSaveInstanceState(",1)[0])
    callbacks = """
        SharedPreferences backgroundPrefs;
        final Runnable applyBackgroundSetting = this::applyBackgroundPlaybackOff;
        final SharedPreferences.OnSharedPreferenceChangeListener backgroundSetting = this::onBackgroundPreferenceChanged;
        void attach(){watchBackgroundPlayback();}
        void detach(){unwatchBackgroundPlayback();}
    """
else:
    callbacks = "void attach(){} void detach(){}"

PROBE = r"""
import java.util.*;

public class BackgroundSettingFixture {
    static class View {}
    static class Text {void setText(String s){}}
    static class Setting {static String getSwitch(boolean checked){return checked?"on":"off";}}
    static class App {
        static ArrayDeque<Runnable> queue=new ArrayDeque<>();
        static void removeCallbacks(Runnable work){queue.removeIf(item->item==work);}
        static void post(Runnable work){queue.addLast(work);}
        static void flush(){while(!queue.isEmpty())queue.removeFirst().run();}
    }
    static class Util {static boolean leanback=true;static boolean isLeanback(){return leanback;}}
    static class SharedPreferences {
        interface OnSharedPreferenceChangeListener {void onSharedPreferenceChanged(SharedPreferences p,String key);}
        final Set<OnSharedPreferenceChangeListener> listeners=new LinkedHashSet<>();
        void registerOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener v){listeners.add(v);}
        void unregisterOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener v){listeners.remove(v);}
    }
    static class Prefers {
        static SharedPreferences prefs;
        static Map<String,Integer> values;
        static SharedPreferences getPrefers(){return prefs;}
        static int getInt(String key,int fallback){return values.getOrDefault(key,fallback);}
        static void put(String key,int value){
            var old=values.put(key,value);
            if (!Objects.equals(old,value)) for(var v:List.copyOf(prefs.listeners)) v.onSharedPreferenceChanged(prefs,key);
        }
    }
    static class PlayerSetting {
""" + constants + setting + r"""
    }
    static class SettingPlayerActivity {
        final SettingPlayerActivity mBinding=this;
        final Text backgroundText=new Text();
""" + extract((tv / "SettingPlayerActivity.java").read_text(), "onBackground") + r"""
    }
    static class Lifecycle {
        enum State {
            CREATED, STARTED;
            boolean isAtLeast(State value){return ordinal()>=value.ordinal();}
        }
        State state=State.STARTED;
        State getCurrentState(){return state;}
    }
    static class Activity {
        final Lifecycle lifecycle=new Lifecycle();
        void onStop(){lifecycle.state=Lifecycle.State.CREATED;}
        Lifecycle getLifecycle(){return lifecycle;}
    }
    static class PlaybackActivity extends Activity {
        boolean binding=true,owner=true,finish,destroy,changing,pip,web,redirect;
        int pauses,parks;
        boolean retireOnPause;
        boolean isBindingOwner(){return binding;}
        boolean isOwner(){return owner;}
        boolean isFinishing(){return finish;}
        boolean isDestroyed(){return destroy;}
        boolean isChangingConfigurations(){return changing;}
        boolean isInPictureInPictureMode(){return pip;}
        boolean isWebPlaybackActive(){return web;}
        boolean isRedirect(){return redirect;}
        PlayerView getPlayerView(){return new PlayerView();}
        record PlayerView() {void setDiscMenuController(Object ignored){}}
        final Set<Object> discMenuHeldKeys=new HashSet<>();
        void detachPlayerView(){}
        void pausePlayback(){pauses++;if(retireOnPause)binding=false;}
""" + callbacks + methods + r"""
    }
    static class Pipe {int stops;void stop(){stops++;}}
    static class Clock {int stops;void stop(){stops++;}}
    static class Input {void cancelSeek(){}}
    static class LiveActivity extends PlaybackActivity {
        final Pipe fingmiPipe=new Pipe();
        final Clock mClock=new Clock();
        final Runnable mR2=()->{};
        void cancelLiveInput(){}
        void parkBackgroundPipe(){if(!changing&&!pip)parks++;}
""" + extract((tv / "LiveActivity.java").read_text(), "onStop", "onBackgroundPlaybackDisabled") + r"""
    }
    static class VideoActivity extends PlaybackActivity {
        final Pipe fingmiPipe=new Pipe();
        final Clock mClock=new Clock();
        final Input mInput=new Input();
        final Runnable mR3=()->{};
        void saveHistory(boolean exit){}
        void parkBackgroundPipe(){if(!changing&&!pip)parks++;}
""" + extract((tv / "VideoActivity.java").read_text(), "onStop", "onBackgroundPlaybackDisabled") + r"""
    }

    static int total,pass;
    static void check(String name,Runnable body) {
        total++;
        App.queue.clear();Prefers.prefs=new SharedPreferences();
        Prefers.values=new HashMap<>(Map.of("background",1));
        Util.leanback=true;
        try {body.run();pass++;System.out.println("PASS "+name);}
        catch(AssertionError ignored){System.out.println("FAIL "+name);}
    }
    static void need(boolean v){if(!v)throw new AssertionError();}
    static void toggle(){new SettingPlayerActivity().onBackground(new View());}
    static void stillRunning(PlaybackActivity a){
        a.attach();a.onStop();need(a.pauses==0&&a.parks==0);
    }
    public static void main(String[] args){
        check("setting off after Live was already stopped",()->{
            LiveActivity a=new LiveActivity();stillRunning(a);toggle();App.flush();
            need(a.pauses==1&&a.parks==1&&a.mClock.stops==1);
        });
        check("setting off after Video was already stopped",()->{
            VideoActivity a=new VideoActivity();stillRunning(a);toggle();App.flush();
            need(a.pauses==1&&a.parks==1&&a.mClock.stops==1);
        });
        check("paused WebView on its binding even without a native key",()->{
            VideoActivity a=new VideoActivity();a.web=true;a.owner=false;stillRunning(a);toggle();App.flush();
            need(a.pauses==1&&a.parks==1);
        });
        check("directly started foreground never stops on preference update",()->{
            VideoActivity a=new VideoActivity();a.attach();toggle();App.flush();
            need(a.pauses==0&&a.parks==0);
        });
        check("rapid off/on before dispatch leaves background allowed",()->{
            VideoActivity a=new VideoActivity();stillRunning(a);toggle();toggle();App.flush();
            need(a.pauses==0&&a.parks==0);
        });
        check("queued off not applied to a binding replaced meanwhile",()->{
            LiveActivity a=new LiveActivity();stillRunning(a);toggle();a.binding=false;App.flush();
            need(a.pauses==0&&a.parks==0);
        });
        check("owned pending route parks before its new native key attaches",()->{
            VideoActivity a=new VideoActivity();stillRunning(a);a.owner=false;toggle();App.flush();
            // Pause no other native player, but ask the owning Activity to park its own pending route.
            need(a.pauses==0&&a.parks==1);
        });
        check("PiP and configuration transition retain established treatment",()->{
            VideoActivity a=new VideoActivity();stillRunning(a);a.pip=true;toggle();App.flush();
            need(a.pauses==0&&a.parks==0);
            toggle();App.flush();a.pip=false;a.changing=true;toggle();App.flush();
            need(a.pauses==0&&a.parks==0);
        });
        check("background off on ordinary Activity stop still pauses and parks",()->{
            LiveActivity a=new LiveActivity();a.attach();toggle();App.flush();
            a.onStop();need(a.pauses==1&&a.parks==1);
        });
        check("unregister on destroy drops posted preference and later changes",()->{
            VideoActivity a=new VideoActivity();stillRunning(a);toggle();a.detach();App.flush();
            need(Prefers.prefs.listeners.isEmpty()&&a.pauses==0&&a.parks==0);
            toggle();toggle();App.flush();need(a.pauses==0&&a.parks==0);
        });
        check("unrelated/mobile preferences do not change live behavior",()->{
            Util.leanback=false;LiveActivity a=new LiveActivity();stillRunning(a);
            Prefers.put("size",0);toggle();App.flush();
            need(Prefers.prefs.listeners.isEmpty()&&a.pauses==0&&a.parks==0);
        });
        check("if pause hands off playback, do not park the new owner",()->{
            LiveActivity a=new LiveActivity();stillRunning(a);a.retireOnPause=true;toggle();App.flush();
            need(a.pauses==1&&a.parks==0);
        });
        System.out.printf("TV_BACKGROUND_SETTING %d/%d JVM_ONLY%n",pass,total);
        if(pass!=total)System.exit(1);
    }
}
"""
with TemporaryDirectory() as d:
    path = Path(d) / "BackgroundSettingFixture.java"
    path.write_text(PROBE, encoding="utf-8")
    run = subprocess.run(["java", "-Dfile.encoding=UTF-8", path], check=False, timeout=45)
    raise SystemExit(run.returncode)
