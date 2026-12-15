#!/usr/bin/env python3
"""Offline regression for the TV-generated engine factory and manager selection boundary."""
import argparse
from pathlib import Path
import re
import runpy
import subprocess as sp
import tempfile

OWNER = Path("com/fongmi/android/tv/player")
FACTORY = OWNER / "engine/PlayerEngineFactory.java"
POLICY = Path("open-media/src/main/java/androidx/media3/exoplayer/source/TvMediaPolicy.java")
SOURCE = Path("app/src/main/java")
STUBS = {
    "androidx.media3.common.Player": "public interface Player { interface Listener {} }",
    "androidx.media3.mpvplayer.MpvPlayer": "public final class MpvPlayer { public static boolean supportsDrm(Object item) { return Boolean.TRUE.equals(item); } }",
    "com.fongmi.android.tv.player.media.MediaItemFactory": "public final class MediaItemFactory { public static Object from(PlaySpec source) { return source.getDrm(); } }",
    "com.fongmi.android.tv.player.media.PlaySpec": """
        public record PlaySpec(String getUrl, String getFormat, Object getDrm, Object getScopedCalls) {
            public Location getUri() { return new Location(java.net.URI.create(getUrl)); }
            public PlaySpec checkUa() { return this; }
            public record Location(java.net.URI uri) {
                public String getScheme() { return uri.getScheme(); }
                public String getLastPathSegment() {
                    var path = uri.getPath(); return path == null || path.isEmpty() ? null : path.substring(path.lastIndexOf('/') + 1);
                }
            }
        }""",
    "com.github.catvod.utils.UriUtil": """public final class UriUtil {
        public static String scheme(String url) { return java.net.URI.create(url).getScheme(); }
    }""",
    "com.fongmi.android.tv.setting.PlayerSetting": """public final class PlayerSetting {
        public static final int ENGINE_EXO=0, ENGINE_MPV=1;
        public static int stored, writes;
        public static boolean isMpv() { return stored==ENGINE_MPV; }
        public static void putEngine(int value) { stored=value; writes++; }
    }""",
    "com.fongmi.android.tv.player.engine.PlayerEngine": """public interface PlayerEngine {
        enum Type { EXO, MPV }
        Type getType();
        default boolean needsRebuild() { return false; }
        default boolean canReuseForPreload() { return true; }
    }""",
    "com.fongmi.android.tv.player.exo.ExoPlayerEngine": """public final class ExoPlayerEngine implements com.fongmi.android.tv.player.engine.PlayerEngine {
        public ExoPlayerEngine(androidx.media3.common.Player.Listener ignored) {}
        public Type getType() { return Type.EXO; }
    }""",
    "com.fongmi.android.tv.player.mpv.MpvPlayerEngine": """public final class MpvPlayerEngine implements com.fongmi.android.tv.player.engine.PlayerEngine {
        public static boolean available=true;
        public static boolean isAvailable() { return available; }
        public MpvPlayerEngine(androidx.media3.common.Player.Listener ignored) {}
        public Type getType() { return Type.MPV; }
    }""",
}

WITNESS = """
import androidx.media3.common.Player;
import com.fongmi.android.tv.player.engine.*;
import com.fongmi.android.tv.player.media.PlaySpec;
import com.fongmi.android.tv.player.mpv.MpvPlayerEngine;
import com.fongmi.android.tv.setting.PlayerSetting;
import java.util.List;
import java.util.Locale;
import static com.fongmi.android.tv.player.engine.PlayerEngine.Type.*;
import static com.fongmi.android.tv.setting.PlayerSetting.*;

public final class EngineOwnerWitness {
    int regular, rtsp, transition, failures, rtspFailures;
    private static final Player.Listener LISTENER = new Player.Listener() {};

    // Only the ordinary state/engine adapters are synthetic; the two real manager routines
    // are copied verbatim below and invoke the complete generated PlayerEngineFactory.
    static final class Manager {
        PlayerEngine engine = PlayerEngineFactory.create(LISTENER);
        PlaySpec spec;
        int replacements, restarts;
        boolean mpvDrmExoFallback;
        final Player.Listener listener = LISTENER;
        boolean isEmpty() { return spec == null; }
        void replaceEngine(PlayerEngine replacement) { this.engine=replacement; replacements++; }
        void restartCurrent() { restarts++; ensureEngine(spec); }
        void open(PlaySpec spec) { this.spec=spec; ensureEngine(spec); }
        static final class MpvUtil {
            static boolean checkInstalled() { return MpvPlayerEngine.isAvailable(); }
        }
%MANAGER%
    }

    record Test(String url, String mime, Object drm, boolean sourceOwns, boolean alwaysExo) {
        PlaySpec spec() { return new PlaySpec(url,mime,drm,null); }
    }
    void expect(boolean ok, String what, boolean isRtsp) {
        if (!ok) {
            if(isRtsp) rtspFailures++; else failures++;
            if(failures+rtspFailures<=8) System.out.println("MISMATCH " + what);
        }
    }
    void route(Test row, boolean prefer, boolean available, boolean isRtsp) {
        final var exo = row.sourceOwns || row.alwaysExo || !prefer || !available;
        final var want = exo ? EXO : MPV;
        var spec=row.spec();
        int writes=PlayerSetting.writes;
        var actual=PlayerEngineFactory.create(spec,LISTENER);
        var wantEngine=PlayerEngineFactory.create(want,LISTENER);
        var otherEngine=PlayerEngineFactory.create(want==EXO?MPV:EXO,LISTENER);
        var cannotReuse=new PlayerEngine() {
            public Type getType() { return want; }
            public boolean needsRebuild() { return true; }
            public boolean canReuseForPreload() { return false; }
        };
        expect(actual.getType()==want, "create " + row.url + " pref=" + prefer + " available=" + available, isRtsp);
        expect(PlayerEngineFactory.matches(wantEngine,spec), "matches right owner", isRtsp);
        expect(!PlayerEngineFactory.matches(otherEngine,spec) && !PlayerEngineFactory.matches(null,spec)
                && !PlayerEngineFactory.matches(cannotReuse,spec), "reject stale or contrary engine", isRtsp);
        expect(PlayerEngineFactory.canPreload(wantEngine,spec)==!row.sourceOwns, "owner preload", isRtsp);
        expect(!PlayerEngineFactory.canPreload(otherEngine,spec)
                && !PlayerEngineFactory.canPreload(cannotReuse,spec), "contrary/unavailable preload", isRtsp);
        expect(PlayerSetting.writes==writes, "factory never stored a preference", false);
        if(isRtsp) rtsp++; else regular++;
    }
    void run() {
        var ordinary=List.of(
            new Test("http://example.invalid/prog.MP4",null,null,false,false),
            new Test("https://example.invalid/prog.mkv",null,null,false,false),
            new Test("content://fixture/prog.MP4",null,null,false,false),
            new Test("file:///media/prog.mp4",null,null,false,false),
            new Test("https://example.invalid/rtsp-rtspt.mp4?scheme=rtsp",null,null,false,false),
            new Test("https://example.invalid/live.M3U8?fallback=film.mp4",null,null,true,true),
            new Test("https://example.invalid/live.mPd",null,null,true,true),
            new Test("https://example.invalid/prog.mp4","application/dash+xml",null,true,true),
            new Test("https://example.invalid/prog.mp4","APPLICATION/X-MPEGURL; charset=utf-8",null,true,true),
            new Test("https://example.invalid/opaque","application/octet-stream",null,true,true),
            new Test("smb://fixture/prog.mp4",null,null,false,true),
            new Test("https://example.invalid/film.mp4",null,Boolean.FALSE,false,true),
            new Test("https://example.invalid/film.mp4",null,Boolean.TRUE,false,false));
        for (var lang: List.of(Locale.US, Locale.forLanguageTag("tr-TR"), Locale.TAIWAN)) {
            Locale.setDefault(lang);
            for(boolean available:new boolean[]{false,true}) {
                MpvPlayerEngine.available=available;
                for(boolean prefer:new boolean[]{false,true}) {
                    stored=prefer?ENGINE_MPV:ENGINE_EXO;
                    for(var item:ordinary) route(item,prefer,available,false);
                    for(String transport:List.of("rtsp","rtspt","RTSP","RtSpT"))
                        for(String path:List.of("live","capture.MP4","video.m3u8","archive.mpd"))
                            for(String mime:new String[]{null,"application/x-rtsp","video/mp4"})
                                route(new Test(transport+"://example.invalid/"+path,mime,null,true,true),prefer,available,true);
                }
            }
        }
        MpvPlayerEngine.available=true;
        PlayerSetting.stored=ENGINE_MPV;
        PlayerSetting.writes=0;
        var manager=new Manager();
        var mp4=ordinary.get(0).spec();
        var hls=ordinary.get(5).spec();
        var dash=ordinary.get(6).spec();
        var scoped=new PlaySpec("rtspt://example.invalid/scoped",null,null,new Object());
        var rtspSpec=new PlaySpec("RTSP://example.invalid/recorded.MP4",null,null,null);
        var rtspt=new PlaySpec("rtspt://example.invalid/live",null,null,null);
        manager.open(mp4);
        expect(manager.engine.getType()==MPV, "ordinary MP4",false); transition++;
        manager.open(scoped);
        expect(manager.engine.getType()==EXO && stored==ENGINE_MPV && writes==0, "scoped owner and preference",false); transition++;
        manager.open(rtspSpec);
        expect(manager.engine.getType()==EXO && stored==ENGINE_MPV && writes==0, "direct RTSP and preference",true); transition++;
        manager.setEngine(ENGINE_MPV);
        expect(manager.engine.getType()==EXO && writes==1 && manager.restarts==0, "MPV kept for the next item, no RTSP restart",true); transition++;
        manager.open(rtspt);
        expect(manager.engine.getType()==EXO && stored==ENGINE_MPV && writes==1, "RTSPT and preference",true); transition++;
        manager.open(hls); manager.open(dash);
        expect(manager.engine.getType()==EXO && stored==ENGINE_MPV && writes==1, "HLS/DASH do not rewrite preference",false); transition++;
        manager.open(mp4);
        expect(manager.engine.getType()==MPV && stored==ENGINE_MPV && writes==1, "restore user's MPV",false); transition++;
        manager.setEngine(ENGINE_EXO);
        expect(manager.engine.getType()==EXO && stored==ENGINE_EXO && writes==2, "explicit ordinary change",false); transition++;
        manager.open(hls); manager.open(mp4);
        expect(manager.engine.getType()==EXO && stored==ENGINE_EXO && writes==2, "restore explicit Exo",false); transition++;
        System.out.printf("TV_ENGINE_FACTORY regular=%d rtsp=%d transitions=%d regular_failures=%d rtsp_failures=%d%n",
                          regular,rtsp,transition,failures,rtspFailures);
        if (failures>0) System.exit(1);
        if (rtspFailures>0) System.exit(3);
    }
    public static void main(String[] args) { new EngineOwnerWitness().run(); }
}
"""

def extract(manager, name, visibility):
    found = re.findall(r"(?ms)^    " + visibility + r" void " + name
                       + r"\([^)\n]*\) \{.*?^    \}", manager)
    if len(found) != 1:
        raise RuntimeError("Changed PlayerManager boundary: " + name)
    return found[0]

def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("tree", type=Path)
    cli.add_argument("--javac", type=Path, required=True)
    cli.add_argument("--expect-negative-control", action="store_true")
    args=cli.parse_args()
    tree=args.tree.resolve()
    java=args.javac.resolve()
    manager=(tree/SOURCE/OWNER/"PlayerManager.java").read_text(encoding="utf-8")
    project=runpy.run_path(str(tree/"scripts/media-source/tv-source.py"))["player_engine"]
    generated=project((tree/SOURCE/FACTORY).read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="tv-engine-owner-") as tmp:
        out=Path(tmp)
        java_files=[write(out/FACTORY,generated), tree/POLICY,
                    write(out/"EngineOwnerWitness.java", WITNESS.replace("%MANAGER%", "\n".join([
                        extract(manager,"setEngine","public"), extract(manager,"ensureEngine","private")])))]
        for name, body in STUBS.items():
            package,_,_=name.rpartition(".")
            java_files.append(write((out/name.replace(".", "/")).with_suffix(".java"),
                                    "package "+package+";\n"+body+"\n"))
        sp.run([java,"--release","17","-Werror","-Xlint:all","-d",out,*java_files],check=True,timeout=30)
        r=sp.run([java.with_name("java"),"-cp",out,"EngineOwnerWitness"],timeout=15,check=False)
        expected=3 if args.expect_negative_control else 0
        if r.returncode!=expected:
            raise SystemExit(f"Unexpected JVM exit: got {r.returncode}, expected {expected}")
        print("TV_ENGINE_FACTORY_NEGATIVE_CONTROL observed" if expected else "TV_ENGINE_FACTORY_PASS")

if __name__=="__main__":
    main()
