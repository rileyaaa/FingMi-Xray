"""Retain the real TV engine preference across host JVMs with a file-backed Android prefs fixture.

The dispatch, engine creation, Android APIs and module presence are simulated. No network,
guest, codecs, actual Android preference file or protected playback paths are accessed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
ENGINE = runpy.run_path(str(HERE / "check-engine-owner.py"))
OWNER, FACTORY, POLICY, SOURCE = (ENGINE[k] for k in ("OWNER", "FACTORY", "POLICY", "SOURCE"))
SETTINGS = SOURCE / "com/fongmi/android/tv/setting/PlayerSetting.java"
PREFERS = Path("catvod/src/main/java/com/github/catvod/utils/Prefers.java")
MANIFEST_SHA = "31768c5e90d3249533367a34e06ae37c86feca23f4c595983b032530ff217919"
CHILD = dict(PATH="/usr/bin:/bin", LC_ALL="C")

STUBS = {
    **{k: v for k, v in ENGINE["STUBS"].items() if not k.endswith(".PlayerSetting")},
    "androidx.annotation.Nullable": "public @interface Nullable {}",
    "androidx.media3.common.C": """public final class C {
        public static final int TRACK_TYPE_AUDIO=1, TRACK_TYPE_VIDEO=2;
        public @interface TrackType {}
    }""",
    "androidx.media3.common.DecoderMode": "public enum DecoderMode {AUTO, SOFTWARE, HARDWARE}",
    "androidx.media3.ui.AspectRatioFrameLayout": """public final class AspectRatioFrameLayout {
        public static final int RESIZE_MODE_FILL=1, RESIZE_MODE_FIT=2, RESIZE_MODE_ZOOM=3;
    }""",
    "com.github.catvod.Runtime": "public final class Runtime { public static Object context() { return null; } }",
    "com.github.catvod.utils.RuntimeModule": """public enum RuntimeModule {
        MPV;
        public static boolean present;
        public boolean isInstalled() { return present; }
    }""",
    "com.fongmi.android.tv.setting.OutputSetting": """public final class OutputSetting {
        public static final int RENDER_SURFACE=0;
        public static boolean isTunnel() { return false; }
        public static void putRender(int value) { throw new AssertionError("unexpected output mutation"); }
    }""",
    "android.content.SharedPreferences": """public interface SharedPreferences {
        int getInt(String key, int fallback);
        default String getString(String k,String d) {throw new AssertionError("unexpected preference type");}
        default long getLong(String k,long d) {throw new AssertionError("unexpected preference type");}
        default float getFloat(String k,float d) {throw new AssertionError("unexpected preference type");}
        default boolean getBoolean(String k,boolean d) {throw new AssertionError("unexpected preference type");}
        Editor edit();
        interface Editor {
            Editor putInt(String key,int value);
            default Editor putString(String k,String v){throw new AssertionError("unexpected preference type");}
            default Editor putLong(String k,long v){throw new AssertionError("unexpected preference type");}
            default Editor putFloat(String k,float v){throw new AssertionError("unexpected preference type");}
            default Editor putBoolean(String k,boolean v){throw new AssertionError("unexpected preference type");}
            default Editor remove(String k){throw new AssertionError("unexpected preference removal");}
            void apply();
        }
    }""",
    "androidx.preference.PreferenceManager": """
        import android.content.SharedPreferences;
        import java.io.IOException;
        import java.io.UncheckedIOException;
        import java.nio.file.Files;
        import java.nio.file.Path;
        public final class PreferenceManager {
            public static int writes;
            private static final Path file = Path.of(System.getProperty("pref.fixture"));
            private static void key(String k) {
                if (!k.equals("player_engine")) throw new AssertionError("unexpected preference key");
            }
            private static final SharedPreferences PREF = new SharedPreferences() {
                public int getInt(String k, int d) {
                    key(k);
                    try { return Files.exists(file) ? Integer.parseInt(Files.readString(file)) : d; }
                    catch(IOException failure) { throw new UncheckedIOException(failure); }
                }
                public Editor edit() {
                    return new Editor() {
                        Integer staged;
                        public Editor putInt(String k, int v) { key(k); staged=v; return this; }
                        public void apply() {
                            if (staged==null) throw new AssertionError("missing engine preference");
                            try { Files.writeString(file, staged.toString()); writes++; }
                            catch(IOException failure) { throw new UncheckedIOException(failure); }
                        }
                    };
                }
            };
            public static SharedPreferences getDefaultSharedPreferences(Object ignored) { return PREF; }
        }""",
}

WITNESS = """
import androidx.media3.common.Player;
import androidx.preference.PreferenceManager;
import com.fongmi.android.tv.player.engine.*;
import com.fongmi.android.tv.player.media.PlaySpec;
import com.fongmi.android.tv.player.mpv.MpvPlayerEngine;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.github.catvod.utils.Prefers;
import com.github.catvod.utils.RuntimeModule;
import static com.fongmi.android.tv.player.engine.PlayerEngine.Type.*;
import static com.fongmi.android.tv.setting.PlayerSetting.*;

public final class RestartWitness {
    private static final Player.Listener LISTENER = new Player.Listener() {};
    private static final String BASE="http://127.0.0.1:19111";
    private static final PlaySpec HLS = item(BASE+"/index.m3u8","application/vnd.apple.mpegurl");
    private static final PlaySpec DASH = item(BASE+"/manifest.mpd","application/dash+xml");
    private static final PlaySpec MP4 = item(BASE+"/ordinary.mp4","video/mp4");
    private static final PlaySpec RTSP = item("rtsp://127.0.0.1:19111/ordinary.mp4",null);
    private static final PlaySpec RTSPT = item("RtSpT://127.0.0.1:19111/ordinary.mp4",null);
    static PlaySpec item(String uri,String mime) { return new PlaySpec(uri,mime,null,null); }
    static final class Manager {
        PlayerEngine engine=PlayerEngineFactory.create(LISTENER);
        PlaySpec spec;
        int restarts;
        boolean mpvDrmExoFallback;
        final Player.Listener listener=LISTENER;
        boolean isEmpty(){return spec==null;}
        void replaceEngine(PlayerEngine next){engine=next;}
        void restartCurrent(){restarts++;ensureEngine(spec);}
        void open(PlaySpec next){spec=next;ensureEngine(next);}
        static final class MpvUtil {
            static boolean checkInstalled() {return MpvPlayerEngine.isAvailable();}
        }
%MANAGER%
    }
    static void need(boolean b,String label){if(!b)throw new AssertionError(label);}
    static void raw(int expected){need(Prefers.getInt("player_engine",-1)==expected,"raw preference");}
    static void open(Manager m,PlaySpec item,PlayerEngine.Type want,boolean preload) {
        m.open(item);
        need(m.engine.getType()==want,"engine choice");
        need(PlayerEngineFactory.matches(m.engine,item),"matching engine");
        need(PlayerEngineFactory.canPreload(m.engine,item)==preload,"owner preload");
    }
    public static void main(String[] args) {
        String mode=args[0];
        RuntimeModule.present=MpvPlayerEngine.available=!mode.equals("missing");
        Manager m=new Manager();
        switch (mode) {
            case "seed" -> {
                raw(-1);
                open(m,MP4,EXO,true);
                m.setEngine(ENGINE_MPV);
                raw(ENGINE_MPV);
                open(m,MP4,MPV,true);
                need(PreferenceManager.writes==1,"explicit MPV preference");
            }
            case "adaptive" -> {
                raw(ENGINE_MPV);
                open(m,HLS,EXO,false);
                open(m,DASH,EXO,false);
                open(m,MP4,MPV,true);
                raw(ENGINE_MPV);
                need(PreferenceManager.writes==0,"adaptive must not rewrite pref");
            }
            case "old-rtsp-negative" -> {
                raw(ENGINE_MPV);
                open(m,RTSP,MPV,true);
                open(m,RTSPT,MPV,true);
                need(PreferenceManager.writes==0,"negative no preference mutation");
                System.out.println("PRODUCTION_BASELINE_DEFECT DIRECT_RTSP_AND_RTSPT_MP4_SUFFIX WRONG_ENGINE_AND_PRELOAD");
                System.exit(3);
            }
            case "missing" -> {
                raw(ENGINE_MPV);
                need(PlayerSetting.getEngine()==ENGINE_EXO,"effective fallback");
                open(m,MP4,EXO,true);
                m.setEngine(ENGINE_MPV);
                raw(ENGINE_MPV);
                need(PreferenceManager.writes==0,"unavailable module rewrote preference");
            }
            case "resume" -> {
                raw(ENGINE_MPV);
                open(m,MP4,MPV,true);
                open(m,RTSP,EXO,false);
                open(m,RTSPT,EXO,false);
                open(m,HLS,EXO,false);
                open(m,DASH,EXO,false);
                open(m,MP4,MPV,true);
                raw(ENGINE_MPV);
                need(PreferenceManager.writes==0,"owner rewrote preference");
            }
            case "explicit" -> {
                raw(ENGINE_MPV);
                open(m,RTSP,EXO,false);
                m.setEngine(ENGINE_EXO);
                raw(ENGINE_EXO);
                need(PreferenceManager.writes==1 && m.restarts==0,"explicit preference/restart");
            }
            case "final" -> {
                raw(ENGINE_EXO);
                open(m,HLS,EXO,false);
                open(m,DASH,EXO,false);
                open(m,MP4,EXO,true);
                need(PreferenceManager.writes==0,"explicit persisted preference overwritten");
            }
            default -> throw new AssertionError("unknown test role");
        }
        System.out.println("HOST_JVM_PASS "+mode+" no network or decoder");
    }
}
"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tree", type=Path)
    p.add_argument("fixture", type=Path)
    p.add_argument("--javac", required=True, type=Path)
    p.add_argument("--expect-baseline-defect", action="store_true")
    args = p.parse_args()
    tree = args.tree.resolve()
    java = args.javac.resolve()
    fixture = args.fixture.resolve()
    manifest = (fixture / "inputs.json").read_bytes()
    if hashlib.sha256(manifest).hexdigest() != MANIFEST_SHA:
        raise SystemExit("Unexpected synthetic fixture manifest")
    src = tree / "scripts/media-source"
    loader = runpy.run_path(str(src / "tv-ci-media-assets.py"))
    files = loader["load_assets"](fixture, json.loads(manifest)["identity"])
    if "/index.m3u8" not in files["HLS"] or "/manifest.mpd" not in files["DASH"]:
        raise SystemExit("Fixed HLS/DASH selector identifiers absent")
    print("PINNED_HLS_DASH_FIXTURE_MANIFEST_VERIFIED HOST_ROUTING_ONLY", flush=True)
    project = runpy.run_path(str(src / "tv-source.py"))["player_engine"]
    manager = (tree / SOURCE / OWNER / "PlayerManager.java").read_text(encoding="utf-8")
    method = "\n".join(ENGINE["extract"](manager, k, v) for k, v in
                       (("setEngine","public"),("ensureEngine","private")))
    with tempfile.TemporaryDirectory(prefix="tv-engine-restart-") as td:
        root = Path(td)
        cls = root / "classes"
        cls.mkdir()
        write = ENGINE["write"]
        sources = [tree / POLICY, tree / PREFERS, tree / SETTINGS,
                   write(root / FACTORY, project((tree / SOURCE / FACTORY).read_text(encoding="utf-8"))),
                   write(root / "RestartWitness.java", WITNESS.replace("%MANAGER%",method))]
        for fullname, body in STUBS.items():
            sources.append(write((root/fullname.replace(".","/")).with_suffix(".java"),
                                 "package "+fullname.rsplit(".",1)[0]+";\n"+body))
        sp.run((java,"--release","21","-Werror","-Xlint:all","-d",cls,*sources),
               env=CHILD, check=True,timeout=30)
        state = root / "fixture.preference"
        sequence = [("seed",b"1",0),("adaptive",b"1",0)]
        sequence += ([("old-rtsp-negative",b"1",3)] if args.expect_baseline_defect else
                    [("missing",b"1",0),("resume",b"1",0),("explicit",b"0",0),("final",b"0",0)])
        for phase, expected, rc in sequence:
            result = sp.run((java.with_name("java"),"-Dpref.fixture="+str(state),"-cp",cls,"RestartWitness",phase),
                            env=CHILD,check=False,timeout=10)
            if result.returncode != rc or state.read_bytes() != expected:
                raise SystemExit("Unexpected process or preference witness: "+phase)
    print("PREFERS_JAVA_AND_PLAYER_SETTING_REAL ; BACKEND_FILE_FIXTURE ; ANDROID_NOT_RUN ; NO_MEDIA_URL_OPENED")


if __name__ == "__main__":
    main()
