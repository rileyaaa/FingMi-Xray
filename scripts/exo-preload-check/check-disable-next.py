# SPDX-License-Identifier: GPL-3.0-only
"""Run the active PlayerManager's next-episode preference/callback path in a JVM fixture."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
args = parser.parse_args()
base = args.root / "app/src/main/java/com/fongmi/android/tv"
manager = (base / "player/PlayerManager.java").read_text()
engine = (base / "player/exo/ExoPlayerEngine.java").read_text()
preloader = (base / "playback/vod/VodPreloader.java").read_text()
setting = base / "setting/PreloadSetting.java"


def methods(src, names, optional=False):
    out = []
    for name in names:
        matches = re.findall(r"(?ms)^    (?:private|public|protected)?[ ]*[\w.<>]+ "
                             + re.escape(name) + r"\([^;{}]*\) \{.*?^    \}", src)
        if not matches and optional:
            continue
        if len(matches) != 1:
            raise ValueError((name, len(matches)))
        out.extend(matches)
    return "\n".join(out)


def hook(line):
    found = re.findall(r"(?m)^        .*" + re.escape(line) + r".*;$", manager)
    if len(found) > 1:
        raise ValueError(line)
    return found[0] if found else ""


fields = "\n".join(re.findall(r"(?m)^    private final SharedPreferences[^;\n]+;\s*$", manager))
# If an observer is added, run its exact registration and unregistration statements.
attach = hook(".registerOnSharedPreferenceChangeListener(preloadPreferenceListener)") if fields else ""
detach = hook("unregisterOnSharedPreferenceChangeListener(preloadPreferenceListener)") if fields else ""

PREFERS = """
package com.github.catvod.utils;
import android.content.SharedPreferences;
import java.util.*;
public final class Prefers {
    private static final Prefs prefs=new Prefs();
    public static Prefs getPrefers(){return prefs;}
    public static boolean getBoolean(String k){return getBoolean(k,false);}
    public static boolean getBoolean(String k,boolean d){return prefs.values.getOrDefault(k,d);}
    public static int getInt(String k,int d){return d;}
    public static void put(String key,Object value){prefs.set(key,(boolean)value,true);}
    public static final class Prefs implements SharedPreferences {
        private final Map<String,Boolean> values=new HashMap<>();
        public final Set<OnSharedPreferenceChangeListener> observers=new LinkedHashSet<>();
        public void set(String k,boolean value,boolean notify){
            values.put(k,value);
            if(notify)send(k);
        }
        public void clear(){
            values.clear();send(null);
        }
        public void send(String key){
            for(var observer : List.copyOf(observers))observer.onSharedPreferenceChanged(this,key);
        }
        public void registerOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener f){observers.add(f);}
        public void unregisterOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener f){observers.remove(f);}
    }
}
"""
SHARED = """
package android.content;
public interface SharedPreferences {
    interface OnSharedPreferenceChangeListener {void onSharedPreferenceChanged(SharedPreferences p,String k);}
    void registerOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener f);
    void unregisterOnSharedPreferenceChangeListener(OnSharedPreferenceChangeListener f);
}
"""
TEST = """
import android.content.SharedPreferences;
import com.github.catvod.utils.Prefers;
import com.fongmi.android.tv.setting.PreloadSetting;
import java.util.*;

final class DisableNext {
    record PlaySpec(String id) { PlaySpec checkUa(){return this;} }
    record PendingPreload(PlaySpec spec,long startPositionMs,Object tag) {}
    static class Player { static final int STATE_READY=3; int state=STATE_READY; int getPlaybackState(){return state;} }
    static class PlayerEngineFactory {static boolean canPreload(PlayerEngine engine,PlaySpec spec){return true;}}
    static class TrackCursor {
        PlaySpec active=new PlaySpec("current");
        PlaySpec getCurrentMediaItem(){return active;}
    }
    record Admission(PlaySpec item) {boolean canConsume(PlaySpec observed){return observed==item;}}
    interface PlayerEngine {
        void clearPreload();
        boolean preload(PlaySpec spec,long start,Runnable f);
        boolean seekToNext();
    }
    static class ExoPlayerEngine implements PlayerEngine {
        final TrackCursor player=new TrackCursor();
        Admission preloadAdmission;
        PlaySpec pending; int starts, seeks, cancellations, offsetUpdates;
        Runnable error;
        public boolean preload(PlaySpec spec,long start,Runnable f){pending=spec;preloadAdmission=new Admission(spec);starts++;error=f;return true;}
        public void clearPreload(){pending=null;preloadAdmission=null;cancellations++;}
        [EXO]
        public boolean seekToNext(){seeks++;return pending!=null;}
        boolean updatePreloadedStartPosition(long d){offsetUpdates++;return pending!=null;}
    }
    static class Manager {
        PendingPreload pendingPreload, queuedPreload;
        final ExoPlayerEngine fixtureEngine=new ExoPlayerEngine();
        PlayerEngine engine=fixtureEngine;
        Player player=new Player();
        final List<Object> cancelled=new ArrayList<>();
        final Callback callback=new Callback();
        class Callback { void onPreloadError(Object tag){cancelled.add(tag);} }
        [FIELDS]
        Manager(){[INIT] [ATTACH]}
        void releaseFixture(){[DETACH]engine=null;player=null;}
        boolean canPreloadNext(){return PreloadSetting.shouldPreloadNextEpisode();}
        [MANAGER]
    }
    record Episode(String name) {}
    record Flag() {}
    record VodPlayRequest(Object tag) { boolean matches(String key,Flag f,Episode e){return e.name().equals("next");} }
    static class VodPlaybackState {
        record PreloadEntry(VodPlayRequest request) {boolean isPending(){return false;}}
        PreloadEntry ready;
        PreloadEntry getPreload(){return ready;}
        PreloadEntry consumePreload(String k,Flag f,Episode e){
            if(ready==null||!ready.request().matches(k,f,e))return null;
            PreloadEntry r=ready; ready=null;return r;
        }
        Flag getFlag(){return new Flag();}
    }
    static class Host {
        final Manager m;
        Host(Manager m){this.m=m;}
        String getVodKey(){return "catalog";}
        boolean canPreloadNext(){return m.canPreloadNext();}
        boolean seekToPreloaded(VodPlayRequest r){return m.seekToPreloaded(r.tag());}
    }
    static class Vod {
        final Host host;
        final VodPlaybackState state=new VodPlaybackState();
        int clears;
        Vod(Manager m){host=new Host(m);}
        void clear(){state.ready=null;clears++;}
        [VOD]
    }

    static final Object TAG=new Object();
    static final PlaySpec NEXT=new PlaySpec("next");
    static int seen,bad;
    static void check(String name,boolean pass){seen++;if(!pass)bad++;System.out.println((pass?"PASS ":"FAIL ")+name);}
    static Manager enabled(){
        PreloadSetting.putEnabled(true);
        PreloadSetting.putNextEpisodeEnabled(true);
        return new Manager();
    }
    static void pending(Manager m){m.player.state=2;m.preload(NEXT,0,TAG);}
    static void queued(Manager m){m.preload(NEXT,0,TAG);}
    static void remove(Manager m){m.releaseFixture();}
    public static void main(String[] args){
        Manager m=enabled(); queued(m); PreloadSetting.putNextEpisodeEnabled(false);
        check("disable next removes queue immediately and reports old tag",m.fixtureEngine.pending==null&&m.queuedPreload==null&&m.cancelled.equals(List.of(TAG)));
        check("active episode is untouched",m.fixtureEngine.player.active.id().equals("current")&&!m.seekToPreloaded(TAG));
        remove(m);

        m=enabled(); queued(m); PreloadSetting.putEnabled(false);
        check("global disable removes queued next episode",m.fixtureEngine.pending==null&&m.queuedPreload==null&&m.cancelled.equals(List.of(TAG)));
        remove(m);

        m=enabled(); pending(m); PreloadSetting.putNextEpisodeEnabled(false); m.player.state=3; m.startPreloadIfReady();
        check("disable while buffering retires pending slot before it starts",m.fixtureEngine.starts==0&&m.pendingPreload==null&&m.cancelled.equals(List.of(TAG)));
        remove(m);

        m=enabled(); pending(m); Prefers.getPrefers().set("preload_next_episode",false,false);
        m.player.state=3;m.startPreloadIfReady();
        check("readiness before queued preference delivery still rejects",m.fixtureEngine.starts==0);
        remove(m);

        m=enabled(); queued(m); Prefers.getPrefers().set("preload",false,false);
        check("skip-to-next before preference publication never seeks stale slot",!m.seekToPreloaded(TAG)&&m.fixtureEngine.seeks==0);
        remove(m);

        m=enabled(); queued(m); Prefers.getPrefers().set("preload",false,false);
        check("old offset request does not update disabled preload",!m.updatePreloadedStartPosition(TAG,9500)&&m.fixtureEngine.offsetUpdates==0);
        remove(m);

        m=enabled(); queued(m); Prefers.put("unrelated",false);
        check("unrelated pref does not change queue",m.fixtureEngine.pending==NEXT&&m.cancelled.isEmpty());
        check("enabled queue retains normal seek and offset",m.seekToPreloaded(TAG)&&m.updatePreloadedStartPosition(TAG,13));
        remove(m);

        m=enabled();queued(m);Prefers.getPrefers().clear();
        check("preference reset on Android 11 retires queue",m.fixtureEngine.pending==null&&m.cancelled.size()==1);
        remove(m);

        m=enabled();queued(m);Runnable oldError=m.fixtureEngine.error;
        PreloadSetting.putNextEpisodeEnabled(false);PreloadSetting.putNextEpisodeEnabled(true);
        Object fresh=new Object();m.preload(NEXT,0,fresh);
        oldError.run();
        check("re-enable allows new queue; late old error cannot retire it",m.seekToPreloaded(fresh)&&m.fixtureEngine.pending==NEXT);
        remove(m);

        m=enabled();queued(m);
        m.fixtureEngine.player.active=NEXT; // Position callback has not arrived at the manager.
        PreloadSetting.putEnabled(false);
        check("disable never retires the slot already promoted to current",
              m.fixtureEngine.player.active==NEXT&&m.fixtureEngine.preloadAdmission!=null&&m.queuedPreload!=null&&m.cancelled.isEmpty());
        remove(m);

        m=enabled();queued(m);var disk=Prefers.getPrefers();
        check("exactly one manager preference registration",disk.observers.size()==1);
        var late=disk.observers.stream().findFirst().orElse(null);
        remove(m);
        PreloadSetting.putNextEpisodeEnabled(false);
        if(late!=null)late.onSharedPreferenceChanged(disk,"preload_next_episode");
        check("manager release unregisters and a previously posted callback is harmless",disk.observers.isEmpty()&&m.cancelled.isEmpty());

        m=enabled(); queued(m);Vod v=new Vod(m);
        v.state.ready=new VodPlaybackState.PreloadEntry(new VodPlayRequest(TAG));
        Prefers.getPrefers().set("preload_next_episode",false,false);
        check("controller does not reuse a resolved preload once disabled",!v.seek(new Episode("next"))&&v.consume(new Episode("next"))==null&&v.state.ready==null);
        remove(m);

        m=enabled();queued(m);v=new Vod(m);
        v.state.ready=new VodPlaybackState.PreloadEntry(new VodPlayRequest(TAG));
        check("controller still accepts eligible already prepared episode",v.seek(new Episode("next"))&&v.consume(new Episode("next"))!=null);
        remove(m);
        System.out.printf("TV next-episode preload disable: %d/%d (JVM, no Android)%n",seen-bad,seen);
        if(bad!=0)System.exit(1);
    }
}
"""
TEST = TEST.replace("[FIELDS]", fields).replace("[INIT]", hook("preloadPreferences = ")).replace("[ATTACH]", attach).replace("[DETACH]", detach)
TEST = TEST.replace("[MANAGER]", methods(manager, ("preload", "seekToPreloaded", "updatePreloadedStartPosition",
    "clearPreload", "startPreloadIfReady", "onPreloadError")) + "\n" + methods(manager,
    ("onPreloadPreferenceChanged", "keepNextEpisodePreload"), optional=True))
TEST = TEST.replace("[VOD]", methods(preloader, ("seek", "consume")))
TEST = TEST.replace("[EXO]", methods(engine, ("isCurrentPreload",), optional=True))

with TemporaryDirectory(prefix="preload-disable-") as scratch:
    directory = Path(scratch)
    files = [setting]
    for name, code in (("DisableNext", TEST), ("SharedPreferences", SHARED), ("Prefers", PREFERS)):
        path = directory / (name + ".java")
        path.write_text(code)
        files.append(path)
    subprocess.run(["javac", "-proc:none", "-encoding", "UTF-8", "-d", str(directory), *map(str, files)], check=True)
    raise SystemExit(subprocess.run(["java", "-cp", str(directory), "DisableNext"], check=False).returncode)
