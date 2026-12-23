"""Same-day TV EPG negative cache; ordinary synthetic localhost and a host clock double."""
import hashlib
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
BASE=ROOT/"app/src/main/java/com/fongmi/android/tv"
PINNED={
    "api/LiveApi.java":"dad76ea50524025c323a97096d95131dcabd7975",
    "bean/Epg.java":"1d6354ab299a398270ee82d7be3fd402fa376635",
    "bean/EpgData.java":"3e7b88e29255017f5066ea0f92b9e959148b4800",
}
JARS=(
    "com/google/code/gson/gson/2.15.0/gson-2.15.0.jar",
    "com/squareup/okhttp3/okhttp-jvm/5.5.1/okhttp-jvm-5.5.1.jar",
    "com/squareup/okio/okio-jvm/3.18.1/okio-jvm-3.18.1.jar",
    "org/jetbrains/kotlin/kotlin-stdlib/2.1.21/kotlin-stdlib-2.1.21.jar",
)

def object_id(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

def read_sources():
    result={}
    for name,want in PINNED.items():
        raw=(BASE/name).read_bytes()
        if object_id(raw)!=want:
            raise ValueError("Review the current TV EPG source before using this precise contrast")
        result[name]=raw.decode()
    return result

def locked_classpath():
    compiler=set((HERE/"app-dlna.lock").read_text().splitlines())
    assemble=set((HERE/"assemble-maven.lock").read_text().splitlines())
    result=[]
    for path in JARS:
        f=ROOT/"m2"/path
        if not f.is_file() or f.is_symlink() or f.stat().st_size>2_000_000:
            raise ValueError("Use the existing hash-locked project JAR, not a tool-supplied download")
        b=f.read_bytes()
        h=hashlib.sha256(b).hexdigest()
        if (f"{h} {len(b)} central {path}" not in assemble or
                f"{h} {f.name} https://repo.maven.apache.org/maven2/{path}" not in compiler):
            raise ValueError("Dual lock refused a supplied preflight JAR")
        result.append(str(f))
    return os.pathsep.join(result)

STUBS={
    "android/text/TextUtils.java":"""package android.text;
      public final class TextUtils {public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}}""",
    "android/os/SystemClock.java":"""package android.os;
      public final class SystemClock {private static long now;
        public static void set(long t){now=t;}public static long elapsedRealtime(){return now;}}""",
    "androidx/annotation/Nullable.java":"package androidx.annotation; public @interface Nullable {}",
    "com/fongmi/android/tv/App.java":"""package com.fongmi.android.tv;
      public final class App {public static com.google.gson.Gson gson(){return new com.google.gson.Gson();}}""",
    "com/fongmi/android/tv/api/parser/EpgParser.java":"""package com.fongmi.android.tv.api.parser;
      public final class EpgParser {
        public static com.fongmi.android.tv.bean.Epg getEpg(String s,String k,String d,java.time.ZoneId z){
          if(s!=null&&s.isEmpty())return new com.fongmi.android.tv.bean.Epg();
          throw new AssertionError("XML is not part of this JSON fixture");
        }
      }""",
    "com/github/catvod/utils/Trans.java":"""package com.github.catvod.utils;
      public final class Trans {public static boolean pass(){return true;}public static String s2t(String value){return value;}}""",
    # The ordinary JSON fixture uses standard objects or the empty string.
    # Keep object-vs-empty classification separate from actual Epg Gson parsing.
    "com/github/catvod/utils/Json.java":"""package com.github.catvod.utils;
      public final class Json {
        public static boolean isObj(String s){
          try {return s!=null&&!s.isEmpty()&&com.google.gson.JsonParser.parseString(s).isJsonObject();}
          catch(com.google.gson.JsonParseException bad){return false;}
        }
      }""",
}

def main():
    generator=HERE/"tv-source.py"
    old=sys.argv[1:]==["--expect-pinned-original"]
    if sys.argv[1:] and (not old or object_id(generator.read_bytes())!="a6c3255d013353273cc581cc1bb53a28066346de"):
        raise SystemExit("Negatives require the pinned pre-fix generator")
    raw=read_sources()
    engine=runpy.run_path(str(generator))
    api=engine["live_guide_cache_owner"](raw["api/LiveApi.java"])
    epg=engine["live_guide_gap_times"](raw["bean/Epg.java"])
    if "live_empty_guide_retry_api" in engine:
        api=engine["live_empty_guide_retry_api"](api)
        epg=engine["live_empty_guide_retry_data"](epg)
    methods=re.findall(r"(?ms)^    private static [\w<>]+ (?:fetchEpgDay|guideBody|hasDay)\([^\n]*\n?.*?^    \}",api)
    if len(methods)!=5:raise ValueError("Expected the five stock guide method bodies")
    template=(HERE/"l06-guide-owner-cache/empty-day-gson-http.java.in").read_text()
    cp=locked_classpath()
    files={**STUBS,
          "com/fongmi/android/tv/utils/Formatters.java":(BASE/"utils/Formatters.java").read_text(),
          "com/fongmi/android/tv/bean/Epg.java":epg,
          "com/fongmi/android/tv/bean/EpgData.java":raw["bean/EpgData.java"],
          "com/fongmi/android/tv/bean/GuideHttp.java":template.replace(
            "/*SCOPE_METHODS*/","\n".join(m.replace("@NonNull ","") for m in methods)),
    }
    with tempfile.TemporaryDirectory(prefix="tv-normal-epg-json-") as t:
        root=Path(t)
        for name,content in files.items():
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","--add-modules","jdk.httpserver",
                        "-cp",cp,"-d",str(root),*map(str,sorted(root.rglob("*.java")))],check=True,timeout=36)
        subprocess.run(["java","--add-modules","jdk.httpserver","-cp",str(root)+os.pathsep+cp,
                        "com.fongmi.android.tv.bean.GuideHttp","stock" if old else "candidate"],check=True,timeout=30)

if __name__=="__main__":
    main()

