from pathlib import Path
from types import SimpleNamespace as N
import runpy,unittest
D=Path(__file__).resolve().parent
P=runpy.run_path(str(D/"rollback-stock-driver.py"))
A="\n".join(("INSTRUMENTATION_STATUS: probe=EDIT_AND_HELD_RELEASE","INSTRUMENTATION_STATUS_CODE: 1",
 "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"))+"\n"
class Test(unittest.TestCase):
 def test_one_exact_synthetic_helper_ack(self):
  self.assertTrue(P["held_ack"](N(returncode=0,stdout=A)))
  for out,code in ((A,1),(A+A,0),(A.replace("EDIT_AND_HELD_RELEASE","EDIT_WINDOW_LATE"),0),
     (A.replace("WITNESSED","NO_MATCH"),0),(A.replace("-1","0"),0),(A+"additional lines\n",0),
     ("x"*1201,0),("companion\n"+A,0),(A[:44],0)):
   self.assertFalse(P["held_ack"](N(returncode=code,stdout=out)))
 def test_edit_root_pending_after_cancelled_up_never_acknowledges(self):
  fixed="EDIT_POST_RELEASE_WINDOW_UNWITNESSED"
  refused=A.replace("EDIT_AND_HELD_RELEASE",fixed).replace("signal=WITNESSED","signal=NO_MATCH").replace("CODE: -1","CODE: 0")
  wire=lambda s:P["held_status"](N(returncode=0,stdout=s))
  self.assertEqual("A05_EDIT_HELD_"+fixed,wire(refused))
  self.assertEqual("A05_EDIT_OWNED_HOLD_NOT_PROVEN",wire(A.replace("EDIT_AND_HELD_RELEASE",fixed)))
  self.assertEqual("A05_EDIT_OWNED_HOLD_NOT_PROVEN",wire(refused.replace("CODE: 0","CODE: -1")))
  self.assertEqual("A05_EDIT_OWNED_HOLD_NOT_PROVEN",wire(refused.replace(fixed,"UNKNOWN_WINDOW")))
  self.assertFalse(P["held_ack"](N(returncode=0,stdout=refused)))
 def test_safe_released_window_is_only_no_match(self):
  wire=P["held_status"]
  raw=("INSTRUMENTATION_STATUS: probe=EDIT_RELEASED_SAFE_UI_PENDING\nINSTRUMENTATION_STATUS_CODE: 1\n"
       "INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n")
  self.assertEqual("A05_EDIT_HELD_EDIT_RELEASED_SAFE_UI_PENDING",wire(N(returncode=0,stdout=raw)))
  self.assertFalse(P["held_ack"](N(returncode=0,stdout=raw)))
  forged=raw.replace("NO_MATCH","WITNESSED").replace("CODE: 0","CODE: -1")
  self.assertEqual("A05_EDIT_OWNED_HOLD_NOT_PROVEN",wire(N(returncode=0,stdout=forged)))
if __name__=="__main__":unittest.main(verbosity=2)
