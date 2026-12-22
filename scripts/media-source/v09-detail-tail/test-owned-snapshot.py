"""V09 Android11 snapshot old/new positive and negative, no device/no input."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from unittest import TestCase,main
from unittest.mock import patch
import os,subprocess,tempfile

D=Path(__file__).resolve().parent
N=run_path(str(D.parent/"v09-local/normal.py"))
M=run_path(str(D/"owned-snapshot.py"))
APP=N["PKG"]
DOC=f'<hierarchy><node package="{APP}" resource-id="{APP}:id/text" class="android.widget.TextView" bounds="[1,1][80,180]" text="Synthetic" /></hierarchy>'
class Stop(RuntimeError): pass
class T:
 def __init__(self,kind,activity="VideoActivity"):
    self.t=100.;self.kind=kind;self.activity=activity
    self.allocated=[];self.dumps=[];self.removed=[];self.calls=[];self.owner=False
 def now(self):return self.t
 def wait(self,pred,label,t):
    q=pred()
    if q:return q
    raise Stop(label)
 def shell(self,*a,timeout=6,check=True):
    self.calls.append(a[0]);self.t+=.035
    if a==("pidof",APP):
        return "432" if self.kind!="WRONG_PID" else "999"
    if a==("dumpsys","window"):
        if self.kind=="BEFORE_OWNER_TIMEOUT":raise Stop("ADB_SHELL_TIMEOUT")
        if self.kind=="AFTER_OWNER_TIMEOUT" and self.dumps:raise Stop("ADB_SHELL_TIMEOUT")
        token="128a" if self.kind=="CHANGED" and self.dumps else "482d"
        name=self.activity if self.kind!="WRONG_ACTIVITY" else "HomeActivity"
        return f"  mCurrentFocus=Window{{{token} u0 {APP}/.ui.activity.{name}}}"
    assert (a[:2],check)==(("sh","-c"),False)
    mode=a[2]
    if mode==M["ALLOCATION"]:
        assert a[3]=="v09" and M["TOKEN"].fullmatch(a[4])
        self.allocated.append(a[4])
        if self.kind=="UNKNOWN_ALLOCATION":raise Stop("ADB_SHELL_TIMEOUT")
        return SimpleNamespace(returncode=0,stdout="V09_XML_OWNED\n")
    if mode==M["RETIRE"]:
        assert a[4]==self.allocated[-1]
        self.removed.append(a[4])
        return SimpleNamespace(returncode=self.kind=="CLEANUP",stdout="")
    self.dumps.append(timeout)
    if mode==M["CAPTURE"]:
        assert a[4]==self.allocated[-1]
        read=.9 if self.kind!="LATE" else 29.
        if self.kind=="JUST_AFTER_OLD_CAP":read=11.55
        if self.kind=="HOST_TIMEOUT" or read>timeout and self.kind!="LATE":raise Stop("ADB_SHELL_TIMEOUT")
        self.t+=read
        if self.kind=="DEVICE_IDLE":return SimpleNamespace(returncode=0,stdout="V09_XML_DEVICE_IDLE\n")
        if self.kind=="DEVICE_ROOT":return SimpleNamespace(returncode=0,stdout="V09_XML_DEVICE_ROOT\n")
        if self.kind=="RAW_FAILURE":return SimpleNamespace(returncode=6,stdout="ordinary unknown tool output can contain text")
        if self.kind=="UNKNOWN":return SimpleNamespace(returncode=0,stdout="unexpected prefix\n"+DOC)
        if self.kind=="HUGE":return SimpleNamespace(returncode=0,stdout="V09_XML_PAYLOAD\n"+DOC*10000)
        if self.kind=="FOREIGN_TREE":return SimpleNamespace(returncode=0,stdout="V09_XML_PAYLOAD\n"+DOC.replace(APP,"test.other"))
        return SimpleNamespace(returncode=0,stdout="V09_XML_PAYLOAD\n"+DOC)
    assert "uiautomator dump" in mode and timeout==11
    if self.kind=="JUST_AFTER_OLD_CAP":raise Stop("ADB_SHELL_TIMEOUT")
    return SimpleNamespace(returncode=0,stdout=DOC)
 def do(self,old=False,deadline=530.):
    tv={"shell":self.shell,"Stop":Stop,"wait":self.wait}
    g=N["Normal"] if old else M["reader"](N,clock=self.now,nonce=lambda:19333445511)
    tick=SimpleNamespace(monotonic=self.now,monotonic_ns=lambda:19333445511)
    with patch.dict(N["Normal"].token.__globals__,time=tick):
        return g(tv,{},432,deadline).snap(self.activity)

class Tests(TestCase):
 def test_real_old_source_vs_new_wait_margin_doesnt_assert_android_play(self):
    g=T("JUST_AFTER_OLD_CAP")
    with self.assertRaisesRegex(ValueError,"^V09_SNAPSHOT_ADB_TIMEOUT$"):g.do(old=True)
    self.assertEqual(g.dumps,[11])
    n=T("JUST_AFTER_OLD_CAP"); a=n.do()
    self.assertEqual(a[0],"482d");self.assertEqual(len(a[1]),1)
    self.assertEqual(n.dumps,[14.]);self.assertEqual(n.allocated,n.removed)
    self.assertNotIn("input",n.calls)

 def test_exact_owner_typed_device_and_host_fail_close_and_cleanup(self):
    for issue,expect,clean in (
      ("BEFORE_OWNER_TIMEOUT","BEFORE_OWNER_TIMEOUT",0),("AFTER_OWNER_TIMEOUT","AFTER_OWNER_TIMEOUT",1),
      ("HOST_TIMEOUT","HOST_TIMEOUT",1),("DEVICE_IDLE","DEVICE_IDLE",1),("DEVICE_ROOT","DEVICE_ROOT",1),
      ("RAW_FAILURE","UNWITNESSED",1),("UNKNOWN","UNWITNESSED",1),("HUGE","UNWITNESSED",1),
      ("CHANGED","OWNER_CHANGED",1),("UNKNOWN_ALLOCATION","ALLOC_ACK_TIMEOUT",0),("LATE","EXPIRED",1),
      ("CLEANUP","CLEANUP_UNWITNESSED",1)):
      for n,label in (("HomeActivity","HOME"),("SearchActivity","EDITOR"),("CollectActivity","RESULT"),("VideoActivity","VIDEO")):
       with self.subTest(issue=issue,activity=n):
        f=T(issue,n)
        with self.assertRaisesRegex(ValueError,"^V09_TAIL_"+label+"_XML_"+expect+"$"):f.do()
        self.assertEqual(len(f.removed),clean)
        self.assertNotIn("input",f.calls)
    for f in (T("FOREIGN_TREE"),T("WRONG_ACTIVITY"),T("WRONG_PID")):
        self.assertIsNone(f.do());self.assertNotIn("input",f.calls)
    f=T("no room")
    with self.assertRaisesRegex(ValueError,"TIME_BUDGET"):f.do(deadline=148.)
    self.assertFalse(f.calls)

 def test_actual_shell_translates_only_known_aosp_results_and_retires(self):
    with tempfile.TemporaryDirectory() as temp:
        src=Path(temp)
        fake=src/"uiautomator"
        fake.write_text("#!/bin/sh\n"+'''case "$MODE" in
    idle) echo "ERROR: could not get idle state." >&2 ;;
    root) echo "ERROR: null root node returned by UiTestAutomationBridge." >&2 ;;
    noise) echo "raw unrelated synthetic text" >&2 ;;
    normal) printf "%s\\n" "$XML" > "$2"; printf "UI hierchary dumped to: %s\\n" "$2" ;;
    esac''')
        fake.chmod(0o700)
        env={**os.environ,"PATH":str(src)+":"+os.environ["PATH"],"XML":DOC}
        for m,label in (("normal","V09_XML_PAYLOAD"),("idle","V09_XML_DEVICE_IDLE"),("root","V09_XML_DEVICE_ROOT"),
                       ("noise","")):
            with self.subTest(m):
                mine=src/("work"+m)
                cmd=["sh","-c"]
                alloc=subprocess.run(cmd+[M["ALLOCATION"],"v09",str(mine)],capture_output=True,text=True,check=True)
                self.assertEqual(alloc.stdout.strip(),"V09_XML_OWNED")
                self.assertEqual((mine.stat().st_mode & 0o777),0o700)
                got=subprocess.run(cmd+[M["CAPTURE"],"v09",str(mine)],capture_output=True,text=True,check=False,env={**env,"MODE":m})
                self.assertEqual(got.stderr,"")
                self.assertEqual(got.stdout.split("\n")[0],label)
                self.assertEqual(got.returncode,36 if m=="noise" else 0)
                self.assertEqual(DOC in got.stdout,m=="normal")
                subprocess.run(cmd+[M["RETIRE"],"v09",str(mine)],check=True)
                self.assertFalse(mine.exists())
if __name__=="__main__":main(verbosity=2)
