import pathlib,runpy,unittest
from types import SimpleNamespace as N
M=runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1]/"tv-ci-media.py"))
parse=M["parse_control_output"]
def packet(sig,token,code,rc=0):
 return N(returncode=rc,stdout="INSTRUMENTATION_STATUS: probe="+token+
          "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal="+sig+"\nINSTRUMENTATION_CODE: "+str(code)+"\n")
class Test(unittest.TestCase):
 def test_exact_repeat_positive(self):
    r=parse("REPEAT_ARM",packet("WITNESSED","REPEAT_SELECTED_READBACK",-1))
    self.assertEqual((bool(r),r.reason),(True,"VERIFIED"))
 def test_refusals_only_in_known_negative(self):
    for v in ("REPEAT_BUDGET","REPEAT_KNOWN_RAIL_NOT_WITNESSED","REPEAT_OWNER_CHANGED","REPEAT_FOCUS_CHANGED","REPEAT_STATE_NOT_NEW","REPEAT_KEY_NOT_ACKNOWLEDGED","REPEAT_INPUT_STALE","REPEAT_HELPER_UNAVAILABLE"):
       with self.subTest(v=v):
          r=parse("REPEAT_ARM",packet("NO_MATCH",v,0))
          self.assertEqual((bool(r),r.reason),(False,v))
 def test_no_recategorization_with_rejected_or_old_wire(self):
    for payload in (packet("WITNESSED","REPEAT_SELECTED_READBACK",-1,1),packet("WITNESSED","REPEAT_STATE_NOT_NEW",-1),
                 packet("NO_MATCH","REPEAT_SELECTED_READBACK",0),packet("WITNESSED","V10_MANUAL_CONTROL_OP_OFF_VERIFIED",-1)):
       self.assertFalse(parse("REPEAT_ARM",payload))
    self.assertTrue(parse("V10_OP_OFF",packet("WITNESSED","V10_MANUAL_CONTROL_OP_OFF_VERIFIED",-1)))
    self.assertFalse(parse("V10_OP_OFF",packet("WITNESSED","REPEAT_SELECTED_READBACK",-1)))
if __name__=="__main__":unittest.main(verbosity=2)
