"""Reproduce normal TV JSON EPG across spring-forward in exact product Java.
Uses the already locked Gson, standard Java and only authored valid JSON. Android UI,
XMLTV and live providers are outside this host fixture.
"""
import hashlib
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory

SRC=Path(__file__).resolve().parent
REPO=SRC.parents[1]
APP=REPO/"app/src/main/java"
COORD="com/google/code/gson/gson/2.15.0/gson-2.15.0.jar"
STUBS={
 "android/text/TextUtils.java":"""
package android.text;
public final class TextUtils {
 public static boolean isEmpty(CharSequence a){return a==null||a.length()==0;}
}""",
 "androidx/annotation/Nullable.java":"package androidx.annotation; public @interface Nullable{}",
 "com/fongmi/android/tv/App.java":"""
package com.fongmi.android.tv;
public final class App {
 private static final com.google.gson.Gson g=new com.google.gson.Gson();
 public static com.google.gson.Gson gson(){return g;}
}""",
 "com/github/catvod/utils/Json.java":"""
package com.github.catvod.utils;
public final class Json {
 public static boolean isObj(String raw){
   // This fixture supplies only well-formed authored JSONObject bodies.
   return com.google.gson.JsonParser.parseString(raw).isJsonObject();
 }
}""",
 "com/github/catvod/utils/Trans.java":"""
package com.github.catvod.utils;
public final class Trans {
 public static boolean pass(){return true;}
 public static String s2t(String title){throw new AssertionError("No localization in clock fixture");}
}""",
 "com/fongmi/android/tv/api/parser/EpgParser.java":"""
package com.fongmi.android.tv.api.parser;
public final class EpgParser {
 public static com.fongmi.android.tv.bean.Epg getEpg(String s,String k,String d,java.time.ZoneId z){
    throw new AssertionError("No XML or malformed JSON in clock fixture");
 }
}""",
}
TARGETS=("com/fongmi/android/tv/bean/Epg.java","com/fongmi/android/tv/bean/EpgData.java",
         "com/fongmi/android/tv/utils/Formatters.java")
EXPECT_OLD={"DST_GAP_START_DOES_NOT_CREATE_GHOST FAIL","DST_GAP_END_SAME_DAY_DOES_NOT_CREATE_GHOST FAIL",
            "DST_GAP_END_NEXT_DAY_DOES_NOT_CREATE_GHOST FAIL","LORD_HOWE_GAP_IS_NOT_AN_AIRING FAIL"}

def pinned_gson():
    path=REPO/"m2"/COORD
    assert path.is_file() and not path.is_symlink()
    data=path.read_bytes()
    assert len(data)==316396
    sha=hashlib.sha256(data).hexdigest()
    assert f"{sha} {len(data)} central {COORD}" in (SRC/"assemble-maven.lock").read_text().splitlines()
    assert f"{sha} {path.name} https://repo.maven.apache.org/maven2/{COORD}" in (SRC/"app-dlna.lock").read_text().splitlines()
    return path

def run(variant, transform, jar):
    with TemporaryDirectory(prefix="tv593-epg-ordinary-") as scratch:
        root=Path(scratch)
        sources=dict(STUBS)
        for f in TARGETS:
            source=(APP/f).read_text()
            if f==TARGETS[0] and transform is not None:source=transform(source)
            sources[f]=source
        sources["com/fongmi/android/tv/bean/SyntheticZoneChecks.java"]=(SRC/"l06-guide/provider-timezone.java.in").read_text()
        for file,value in sources.items():
            path=root/file;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(value)
        out=root/"classes";out.mkdir()
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-proc:none",
                        "-cp",str(jar),"-d",str(out),*[str(root/f) for f in sources]],check=True,timeout=25)
        x=subprocess.run(["java","-cp",f"{out}:{jar}","com.fongmi.android.tv.bean.SyntheticZoneChecks"],
                        check=False,capture_output=True,text=True,timeout=15)
        failed={line for line in x.stdout.splitlines() if line.endswith(" FAIL")}
        if variant=="stock":
            assert x.returncode==2 and failed==EXPECT_OLD and "L06_PROVIDER_TIMEZONE_REAL_GSON_JVM 12/16" in x.stdout
        else:
            assert x.returncode==0 and not failed and "L06_PROVIDER_TIMEZONE_REAL_GSON_JVM 16/16" in x.stdout
        print(variant)
        print(x.stdout,end="")

if __name__=="__main__":
    jar=pinned_gson()
    tv=runpy.run_path(str(SRC/"tv-source.py"))
    run("stock",None,jar)
    run("generated",tv["live_guide_gap_times"],jar)
