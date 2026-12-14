# SPDX-License-Identifier: GPL-3.0-only
"""Offline v1 profile -> TV editor -> real store -> live ticket, in separate JVMs."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[1]
tv = root / "app/src/leanback/java/com/fingmi593/tv"
live = root / "app/src/main/java/com/fongmi/android/tv/playback/live"
activity = root / "app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java"
policy = root / "tv-extension/src/main/java/com/fingmi593/policy"
beans = here.parent / "live-catalog-ownership-check/model-fixture"
editor = here.parent / "settings-trust-save-check"

# Only the framework types used by the existing RestartWitness and TvXrayStore.
# No Android classes, device preferences, key custody or JNI are accessed.
stubs = {
    "android.content.Context": """public abstract class Context {
        public static final int MODE_PRIVATE=0;
        public abstract Context getApplicationContext();
        public abstract SharedPreferences getSharedPreferences(String name,int mode);
    }""",
    "android.content.ContextWrapper": "public abstract class ContextWrapper extends Context {public ContextWrapper(Context c){}}",
    "android.content.SharedPreferences": """public interface SharedPreferences {
        boolean contains(String s); java.util.Map<String,?> getAll(); String getString(String k,String d); Editor edit();
        interface Editor {
            Editor putString(String k,String v); Editor putBoolean(String k,boolean v);
            Editor putInt(String k,int v); Editor putFloat(String k,float v); Editor putLong(String k,long v);
            Editor putStringSet(String k,java.util.Set<String> v); Editor remove(String k); boolean commit();
        }
    }""",
    "android.security.keystore.KeyGenParameterSpec": """
    public record KeyGenParameterSpec(String getKeystoreAlias) implements java.security.spec.AlgorithmParameterSpec {
        public static class Builder {
            private final String alias;
            public Builder(String name,int purpose){alias=name;}
            public Builder setBlockModes(String... modes){return this;}
            public Builder setEncryptionPaddings(String... pads){return this;}
            public Builder setRandomizedEncryptionRequired(boolean v){return this;}
            public KeyGenParameterSpec build(){return new KeyGenParameterSpec(alias);}
        }
    }""",
    "android.security.keystore.KeyProperties": """public class KeyProperties {
        public static final int PURPOSE_ENCRYPT=1, PURPOSE_DECRYPT=2;
        public static final String KEY_ALGORITHM_AES="AES", BLOCK_MODE_GCM="GCM", ENCRYPTION_PADDING_NONE="NoPadding";
    }""",
    "android.util.Base64": """public class Base64 {
        public static final int NO_WRAP=2;
        public static byte[] decode(String t,int mode){return java.util.Base64.getDecoder().decode(t);}
        public static String encodeToString(byte[] t,int mode){return java.util.Base64.getEncoder().encodeToString(t);}
    }""",
    # Reversible field codec, intentionally not JSON interoperability evidence.
    "org.json.JSONObject": """import java.util.*; import java.io.*;
    public class JSONObject {
        private final Properties data = new Properties();
        public JSONObject(){}
        public JSONObject(String s) throws IOException {data.load(new StringReader(s));}
        public JSONObject put(String name,Object v){data.setProperty(name,v.toString());return this;}
        public String getString(String k){return Objects.requireNonNull(data.getProperty(k));}
        public int getInt(String k){return Integer.parseInt(getString(k));}
        public boolean getBoolean(String k){return Boolean.parseBoolean(getString(k));}
        public String toString(){
            var w=new StringWriter();
            try {data.store(w,null);} catch(IOException e){throw new UncheckedIOException(e);}
            return w.toString();
        }
    }""",
    "com.fingmi593.tv.TrustWitness": """final class TrustWitness {
        static final String NORMAL="normal", OTHER="other", OLD="old", OLD_LABEL="label", BAD_NATIVE="bad";
    }""",
}


def methods(source, *names):
    text = source.read_text(encoding="utf-8")
    for name in names:
        body, = re.findall(r"(?ms)^    (?:public|private) \S+ " + name + r"\(.*?^    \}", text)
        yield body


def project(work):
    for full, stub in stubs.items():
        package, _, cls = full.rpartition(".")
        (work / (cls + ".java")).write_text(f"package {package};\n{stub}\n", encoding="utf-8")
    settings = (tv / "TvXraySettings.java").read_text(encoding="utf-8")
    for field in ("builtin", "groups", "channels"):
        if not re.search(rf" {field} = (?:option|field)\(.* current\.{field}\(\)", settings):
            raise ValueError("editor no longer restores " + field)
    subprocess.run([sys.executable, "-I", editor / "extract-methods.py", root, work / "EditorProjection.java"], check=True)
    bodies = [
        *methods(tv / "TvPlaybackPipe.java", "clearManualSelection", "prefers", "automaticLive"),
        *methods(activity, "fingmiIdentity", "retireLiveSource", "captureLiveSource"),
    ]
    template = (here / "LiveRules.java").read_text(encoding="utf-8")
    (work / "LiveRules.java").write_text(template.replace("// Insert TV method bodies here.", "\n".join(bodies)),
                                         encoding="utf-8")
    # Reuse the same controlled disk, in-memory rollback and key fixtures as the SDK replay.
    source = (here / "RestartWitness.java").read_text(encoding="utf-8")
    prefix, _ = source.split("        switch (scenario) {")
    (work / "RestartWitness.java").write_text(prefix + """
        LiveRules.run(p.context(), aliasFile, owned.getFileName().toString(), scenario,
                () -> p.outcomes.addAll(List.of(Commit.FALSE_AFTER_MEMORY, Commit.CONFIRMED)));
        check(p.outcomes.isEmpty(), "failed edit and rollback must actually execute");
    }
}
""", encoding="utf-8")


with tempfile.TemporaryDirectory(prefix="tv-rule-handoff-") as scratch:
    work = Path(scratch)
    project(work)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-encoding", "UTF-8", "-proc:none", "-Xlint:all,-classfile,-options,-serial", "-Werror", "-d", work,
                    *sorted(work.glob("*.java")), *sorted(beans.rglob("*.java")), tv / "TvXrayStore.java",
                    live / "LivePlayRequest.java", live / "LiveSourceAdmission.java",
                    *(policy / (name + ".java") for name in ("DraftInput", "SettingWrites", "SettingsEpoch",
                                                            "ChannelRules", "BuiltInStations"))], check=True)
    for cohort in ("off-empty", "off-custom", "on-empty", "on-custom"):
        (work / cohort).mkdir()
        for phase in ("seed", "cancel", "rollback", "save", "reopen"):
            subprocess.run(["java", "-cp", work, "com.fingmi593.tv.RestartWitness", phase, work / cohort],
                           check=True, timeout=15)
    print("TV_RULE_HANDOFF 4 profiles x 5 JVMs; v1 fixture, editor, rollback, live admission; host only")
