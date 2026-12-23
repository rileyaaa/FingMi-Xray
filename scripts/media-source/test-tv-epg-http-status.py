"""Exact TV guide entry with two honest synthetic HTTP transports; no emulator or external requests."""
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
E=runpy.run_path(str(HERE/"test-tv-epg-empty-day.py"))
S=E["read_sources"]()
old=sys.argv[1:]==["--expect-pinned-original"]
if sys.argv[1:] and (not old or E["object_id"]((HERE/"tv-source.py").read_bytes())!="7263124fa3c839d04ed2dda4eb4e33b04e70359e"):
    raise SystemExit("Original contrasts require the exact pre-fix branch snapshot")
G=runpy.run_path(str(HERE/"tv-source.py"))
api=G["live_empty_guide_retry_api"](G["live_guide_cache_owner"](S["api/LiveApi.java"]))
epg=G["live_empty_guide_retry_data"](G["live_guide_gap_times"](S["bean/Epg.java"]))
root=ROOT/"app/src/main/java/com/fongmi/android/tv"
browse=(root/"browse/LiveBrowse.java").read_bytes()
if E["object_id"](browse)!="be51a8b9658d774de66af961577a539e92f03520":
    raise ValueError("Review the exact stock TV guide entry before reusing this contrast")
if b"LiveApi.getEpg(channel, live.getZoneId());" not in browse:
    raise ValueError("Same public guide entry must stay bound to stock TV browse")
http=(ROOT/"catvod/src/main/java/com/github/catvod/net/OkHttp.java").read_bytes()
if E["object_id"](http)!="daceb6ed191e98f78425b120fefa90c1546f3c14":
    raise ValueError("Review direct OkHttp transport before compiling this fixture")
methods=lambda text,pattern:re.findall(r"(?ms)^    "+pattern+r"[^\n]*\n.*?^    \}",text)
stock_http=methods(http.decode(),r"public static (?:String string|Call newCall)\(String url\)")
assert len(stock_http)==2
# Keep the production public read/publish functions, cache lock and date model
# verbatim. Only the unused branches and Android UI are outside this JVM test.
exported=api[api.index("    @NonNull\n    public static Epg getEpg"):api.index("    @NonNull\n    public static Result getUrl")]
internal=api[api.index("    private static String guideBody"):api.rindex("}")]
program=(HERE/"l06-guide-owner-cache/http-status-entry.java.in").read_text()
program=program.replace("/*EXACT_STOCK_TRANSPORT*/","\n".join(stock_http))
program=program.replace("/*EXACT_PRODUCT_ENTRY*/",(exported+internal).replace("@NonNull\n","").replace("@NonNull ",""))
cp=E["locked_classpath"]()
files={**E["STUBS"],
       "com/fongmi/android/tv/utils/Formatters.java":(root/"utils/Formatters.java").read_text(),
       "com/fongmi/android/tv/bean/Epg.java":epg,
       "com/fongmi/android/tv/bean/EpgData.java":S["bean/EpgData.java"],
       "com/fongmi/android/tv/bean/GuideHttpStatus.java":program}
with tempfile.TemporaryDirectory(prefix="tv-guide-normal-http-") as tmp:
    p=Path(tmp)
    for n,content in files.items():
        f=p/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(content)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","--add-modules","jdk.httpserver",
                    "-cp",cp,"-d",tmp,*map(str,sorted(p.rglob("*.java")))],check=True,timeout=36)
    subprocess.run(["java","--add-modules","jdk.httpserver","-cp",tmp+os.pathsep+cp,
                    "com.fongmi.android.tv.bean.GuideHttpStatus","old" if old else "new"],check=True,timeout=30)
