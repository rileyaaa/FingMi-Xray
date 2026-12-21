from pathlib import Path
import runpy,sys,unittest,time
from urllib.request import urlopen
D=Path(__file__).resolve().parent
C=runpy.run_path(str(D/"rollback-journey.py"))
root=Path(sys.argv.pop()).resolve() if len(sys.argv)>1 else D.parent/"a05-selective-history"
R=runpy.run_path(str(root/"journey.py"))
APP=C["PACKAGE"]
PID="900"
MARK=C["REJECTED"]

def record(pid="900",name=APP,text=MARK):
 return ("Current Notification Manager state:\n  Toast Queue:\n"
         f"    TextToastRecord{{acef {pid}:{name}/u0a61 token=synthetic text=Configuration get failed\\n{text} duration=1}}\n"
         "\n  Notification List:\n")
def fetch(url):
 with urlopen(url,timeout=2) as r:
  assert r.status==200 and len(r.read())==int(r.headers["Content-Length"])
 time.sleep(.035)
class Tv:
 def __init__(self,mode,base,journal):
  self.case,self.home,self.journal=mode,base,journal
  self.events=[]
 def safe_owned(self):return self.case!="foreign"
 def save_a(self,old):
  self.events.append("SAVE_A")
  assert old==self.home+C["A"]
  fetch(old);fetch(self.home+R["SITES"]["A"])
  return PID,C["SOURCE"],time.monotonic()
 def enter_edit_owned(self,old,pid):
  assert old==self.home+C["A"] and pid==PID
  self.events.append("HELD")
  if self.case=="not-edit":return None
  return PID,"acd8"
 def type_as_user(self,view,old,bad):
  assert view==(PID,"acd8") and old==self.home+C["A"] and bad==self.home+C["REJECT_PATH"]
  if self.case=="early":fetch(bad)
  self.events.append("TYPE_ONLY")
 def confirm_edit_once(self,view,bad):
  assert view==(PID,"acd8")
  self.events.append("EDIT_OK");fetch(bad)
  if self.case=="two-errors":fetch(bad)
 def rejection_after(self,pid):
  s=record("901" if self.case=="foreign-notice" else pid,text="other" if self.case=="wrong-notice" else MARK)
  return time.monotonic() if C["owned_toast"](s,pid) else None
 def wait(self,fn,label,seconds):
  for _ in range(3):
   if (x:=fn()):return x
   time.sleep(.04)
  raise ValueError(label)
 def leave_settings_home(self,pid):
  assert pid==PID
  self.events.append("BACK")
  return self.case!="back-not-owned"
 def cold_open_expected(self,pid,uri,label):
  assert pid==PID and uri==self.home+C["A"] and label==C["SOURCE"]
  self.events.append("COLD")
  if self.case=="old-default-lost":
   fetch(self.home+C["REJECT_PATH"])
  else:
   fetch(self.home+R["SITES"]["A"])
  return PID if self.case=="unchanged-pid" else "913",label,time.monotonic()

class Test(unittest.TestCase):
 def trial(self,mode,outcome,length):
  with C["fixture"](R) as (base,journal):
   d=Tv(mode,base,journal);facts=[]
   def run():return C["flow"](d,base,journal,facts.append,deadline=time.monotonic()+620.)
   if outcome:
    with self.assertRaisesRegex(ValueError,"^"+outcome+"$"):run()
   else:
    r=run();self.assertEqual(r[0],"913");self.assertEqual(tuple(facts),C["PROOFS"][:2])
    self.assertEqual(d.events,["SAVE_A","HELD","TYPE_ONLY","EDIT_OK","BACK","COLD"])
   self.assertEqual(len(facts),length)
   return d.events
 def test_good_actual_http_and_stock_like_normal_keys(self):self.trial("good",None,2)
 def test_wrong_context_or_early_request_never_confirms_edit(self):
  for mode,why,n in (("foreign","A05_EDIT_TEST_SCOPE",0),("not-edit","A05_EDIT_NOT_CONFIRMED",1),
                     ("early","A05_EDIT_PREMATURE_REJECTION",1)):
   with self.subTest(mode=mode):
    self.assertNotIn("EDIT_OK",self.trial(mode,why,n))
 def test_error_toast_must_follow_single_fresh_http_response_and_owned_app_pid(self):
  for mode in ("foreign-notice","wrong-notice","two-errors"):
   with self.subTest(mode=mode):
    self.assertNotIn("BACK",self.trial(mode,"A05_EDIT_OWNED_SOURCE_ERROR_NOT_WITNESSED",1))
 def test_cold_requires_actual_new_A_body_new_pid_and_real_back(self):
  for mode in ("old-default-lost","unchanged-pid"):
   with self.subTest(mode=mode):
    self.assertIn("COLD",self.trial(mode,"A05_EDIT_COLD_DEFAULT_CHANGED",2))
  self.assertNotIn("COLD",self.trial("back-not-owned","A05_EDIT_NORMAL_BACK_NOT_WITNESSED",2))
 def test_raw_queue_whitelist(self):
  self.assertTrue(C["owned_toast"](record(),PID))
  for bad in (record(name="other.package"),record(pid="901"),record(text="improper"),record().split("\n\n")[0],
              record()+record(),record().replace("Current Notification Manager state:","Unknown scope")):
   self.assertFalse(C["owned_toast"](bad,PID))
if __name__=="__main__":unittest.main(verbosity=2)
