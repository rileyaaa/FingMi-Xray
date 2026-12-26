"""Exact ordinary TV settings dialog classes with synthetic local UI callbacks. No Android, network or real data."""
import hashlib, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
D=Path("app/src/leanback/java/com/fongmi/android/tv/ui/dialog")
PINS={"BufferDialog":"7f182c763f8f1139b9cd9d198185987111031e44",
      "UaDialog":"94a81f7f22ce8a417f2ea86b2230f804d2ba685f",
      "DanmakuApiDialog":"214c6f6e8f58576de713710c00cd604cc784e423"}
def run(base,baseline):
  code=(HERE/"preference-lifetime/Harness.java.in").read_text()
  for cls,token in (("BufferDialog","BUFFER"),("UaDialog","UA"),("DanmakuApiDialog","DANMAKU")):
    b=(base/D/(cls+".java")).read_bytes()
    if baseline:assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b,usedforsecurity=False).hexdigest()==PINS[cls]
    s=b.decode();anchor="public class "+cls
    code=code.replace("@@"+token+"@@",s[s.index(anchor):].replace(anchor,"static class "+cls,1))
  h=""
  if not baseline:
    s=(base/D/"TvPreferenceDialogOwner.java").read_text();anchor="final class TvPreferenceDialogOwner"
    h=s[s.index(anchor):].replace(anchor,"static final class TvPreferenceDialogOwner",1)
  settings=(ROOT/"app/src/main/java/com/fongmi/android/tv/setting/DanmakuSetting.java").read_text()
  methods=[]
  for signature in ("public static String getApiUrl() {","public static void putApiUrl(String url) {","public static String getEffectiveApiUrl() {"):
    start=settings.index(signature);end=settings.index("\n    }",start)+len("\n    }")
    methods.append(settings[start:end])
  code=code.replace("@@OWNER@@",h).replace("@@DANMAKU_SETTING@@","\n".join(methods));assert "@@" not in code
  with TemporaryDirectory(prefix="tv593-preference-lifetime-") as scratch:
    p=Path(scratch)/"PreferenceLifetime.java";p.write_text(code)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",scratch,str(p)],check=True,timeout=30)
    assert int.from_bytes((Path(scratch)/"PreferenceLifetime.class").read_bytes()[6:8],"big")==61
    res=subprocess.run(["java","-cp",scratch,"PreferenceLifetime"]+(["legacy"] if baseline else []),capture_output=True,text=True,timeout=10)
    print(res.stdout,end="")
    if res.stderr:print(res.stderr);return 5
    if baseline:return 0 if res.returncode==2 and res.stdout.strip()=="TV_PREFERENCE_LIFETIME 12/32 FAILURES buffer_closed_old_change,buffer_rebind_old_slider,buffer_stop_resume_pending,buffer_detached,buffer_cancel,ua_cancel_then_old_confirm,ua_rebind_old_confirm,ua_rebind_old_editor,ua_duplicate_confirm,ua_state_saved,ua_stop_resume_pending,ua_stale_view_after_host_destroy,danmaku_parent_retired,danmaku_rebind_old_confirm,danmaku_cancel_then_old_confirm,danmaku_duplicate,danmaku_stop_resume,danmaku_cancel_callback,ua_retired_local_event,danmaku_retired_local_event" else 3
    return 0 if res.returncode==0 and "TV_PREFERENCE_LIFETIME 42/42 FAILURES " in res.stdout else 4
if __name__=="__main__":
  if len(sys.argv)==1:raise SystemExit(run(ROOT,False))
  assert len(sys.argv)==3 and sys.argv[1]=="baseline"
  raise SystemExit(run(Path(sys.argv[2]),True))
