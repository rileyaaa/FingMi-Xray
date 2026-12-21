import runpy,time,unittest
from pathlib import Path
from types import SimpleNamespace as NS
D=Path(__file__).resolve().parent
N=runpy.run_path(str(D/"bounded-snapshot.py"))
X=runpy.run_path(str(D.parent/"v09-local/normal.py"))
APP=X["PKG"]
XML='<hierarchy><node package="'+APP+'" enabled="true" resource-id="'+APP+':id/text" bounds="[0,0][100,30]"/></hierarchy>'
class T:
 def __init__(self,mode):
  self.mode=mode;self.phase="EDITOR";self.calls=[];self.active="ab13"
  self.tv={"shell":self.shell, "Stop":ValueError}
 def token(self):return "SettingActivity",self.active
 def reserve(self,n):
  if self.mode=="budget":raise ValueError("BUDGET")
 def shell(self,*argv,timeout,check):
  self.calls.append(argv)
  if self.mode=="host-hung" or (self.mode=="slow" and timeout<=11.2):raise ValueError("ADB_SHELL_TIMEOUT")
  if self.mode=="owner":self.active="db13"
  kinds={"idle":"A05_ANDROID_IDLE","null":"A05_ANDROID_NO_ROOT","missing":"A05_TREE_MISSING",
    "broken":"<hierarchy>bad</h>", "foreign":XML.replace(APP,"some.other")}
  return NS(stdout=kinds.get(self.mode,XML),returncode=0)
class Tests(unittest.TestCase):
 def test_same_latency_old_loses_capture_bounded_new_keeps_only_exact_owned(self):
  old=X["Normal"].snap
  d=T("slow")
  with self.assertRaisesRegex(ValueError,"V09_SNAPSHOT_ADB_TIMEOUT"):
   old(d,"SettingActivity")
  d=N["viewer"](T,X["locally_scoped"])("slow")
  self.assertEqual(d.snap("SettingActivity")[0],"ab13");self.assertEqual(len(d.calls),1)
 def test_finite_boundary_no_raw_and_no_foreign_window_success(self):
  cases={"idle":"ANDROID_NOT_IDLE","null":"ANDROID_NULL_ROOT","missing":"TREE_MISSING","broken":"TREE_UNWITNESSED",
    "foreign":"TREE_SCOPE","owner":"OWNER_CHANGED","host-hung":"HOST_UI_DUMP_TIMEOUT"}
  for kind,cause in cases.items():
   with self.subTest(kind=kind):
    d=N["viewer"](T,X["locally_scoped"])(kind)
    with self.assertRaisesRegex(ValueError,"^A05_EDITOR_"+cause+"$"):
     d.snap("SettingActivity")
    self.assertEqual(len(d.calls),1)
 def test_tight_budget_never_starts_a_dump(self):
  d=N["viewer"](T,X["locally_scoped"])("budget")
  with self.assertRaisesRegex(ValueError,"BUDGET"):d.snap("SettingActivity")
  self.assertEqual(d.calls,[])
if __name__=="__main__":unittest.main(verbosity=2)
