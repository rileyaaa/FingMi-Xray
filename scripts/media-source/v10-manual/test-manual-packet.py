import pathlib,runpy,sys,unittest
from types import SimpleNamespace as N
D=pathlib.Path(__file__).resolve().parent.parent
M=runpy.run_path(str(D/"tv-ci-media.py"))
def packet(name,done=True):
    return N(returncode=0,stdout="INSTRUMENTATION_STATUS: probe="+name+
             "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal="+("WITNESSED" if done else "NO_MATCH")+
             "\nINSTRUMENTATION_CODE: "+("-1" if done else "0")+"\n")
class TestManualWire(unittest.TestCase):
 def test_typed_packets(self):
    for m in M["V10_MANUAL_MODES"]:
       self.assertTrue(M["parse_control_output"](m,packet("V10_MANUAL_CONTROL_"+m[4:]+"_VERIFIED")))
    self.assertFalse(M["parse_control_output"]("V10_OP_OFF",packet("V10_MANUAL_CONTROL_ED_OFF_VERIFIED")))
 def test_refusals_strict_and_failed_never_passes(self):
    r=M["parse_control_output"]("V10_ED_AUTO",packet("V10_MANUAL_CONTROL_REFUSED_SIBLING_NOT_AUTO",False))
    self.assertEqual((bool(r),r.reason),(False,"SIBLING_NOT_AUTO"))
    self.assertFalse(M["parse_control_output"]("V10_OP_OFF",packet("V10_MANUAL_CONTROL_REFUSED_PRIVATE_DATA",False)))
    self.assertFalse(M["parse_control_output"]("V10_OP_OFF",packet("V10_MANUAL_CONTROL_OP_OFF_VERIFIED",False)))
    self.assertFalse(M["parse_control_output"]("V10_ED_ON",packet("V10_MANUAL_CONTROL_ED_ON_VERIFIED")))
 def test_same_root_gap_does_not_create_a_positive_packet(self):
    for code in ("INITIAL_OWNER_UNAVAILABLE","INITIAL_OWNER_CHANGED","INITIAL_PROJECTION_UNWITNESSED",
                 "INITIAL_VIEW_UNSTABLE","POST_OP_SHORTCUT_FOCUS_UNWITNESSED","POST_OP_SHORTCUT_VIEW_UNWITNESSED",
                 "PRE_KEY_OWNER_UNAVAILABLE","PRE_KEY_VIEW_CHANGED","POST_KEY_OWNER_UNAVAILABLE",
                 "POST_KEY_VIEW_UNWITNESSED","POST_MENU_VIEW_UNWITNESSED","POST_FOCUS_MOVE_VIEW_UNWITNESSED",
                 "POST_VALUE_VIEW_UNWITNESSED","FINAL_OWNER_UNAVAILABLE","FINAL_VIEW_CHANGED"):
       token="V10_MANUAL_CONTROL_REFUSED_"+code
       result=M["parse_control_output"]("V10_OP_OFF",packet(token,False))
       self.assertEqual((bool(result),result.reason),(False,code))
       self.assertFalse(M["parse_control_output"]("V10_OP_OFF",packet(token,True)))
if __name__=="__main__":unittest.main(verbosity=2)
