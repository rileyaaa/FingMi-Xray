"""Actual Leanback translation settings activity with synthetic tabs, pre-draw, focus and input; no translation calls."""
import hashlib, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PATH=Path("app/src/leanback/java/com/fongmi/android/tv/ui/activity/TranslationServicesActivity.java")
def run(base,baseline):
  b=(base/PATH).read_bytes()
  if baseline:assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b,usedforsecurity=False).hexdigest()=="5ae6c7af23b7dbaeb58f2e66ac29bdba6ee3de4e"
  s=b.decode();anchor="public final class TranslationServicesActivity"
  code=(HERE/"preference-lifetime/TranslationFocus.java.in").read_text().replace("@@ACTIVITY@@",s[s.index(anchor):].replace(anchor,"static final class TranslationServicesActivity",1))
  assert "@@" not in code
  with TemporaryDirectory(prefix="tv593-translation-focus-") as scratch:
    p=Path(scratch)/"TranslationFocus.java";p.write_text(code)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",scratch,str(p)],check=True,timeout=30)
    assert int.from_bytes((Path(scratch)/"TranslationFocus.class").read_bytes()[6:8],"big")==61
    r=subprocess.run(["java","-cp",scratch,"TranslationFocus"],capture_output=True,text=True,timeout=10)
    print(r.stdout,end="")
    if r.stderr:print(r.stderr);return 5
    if baseline:return 0 if r.returncode==2 and r.stdout.startswith("TV_TRANSLATION_FOCUS_OWNER 3/17 FAILURES ") else 3
    return 0 if r.returncode==0 and "TV_TRANSLATION_FOCUS_OWNER 17/17 FAILURES " in r.stdout else 4
if __name__=="__main__":
  if len(sys.argv)==1:raise SystemExit(run(ROOT,False))
  assert len(sys.argv)==3 and sys.argv[1]=="baseline"
  raise SystemExit(run(Path(sys.argv[2]),True))
