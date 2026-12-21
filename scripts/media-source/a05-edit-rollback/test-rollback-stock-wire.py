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
if __name__=="__main__":unittest.main(verbosity=2)
