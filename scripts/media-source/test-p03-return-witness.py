from dataclasses import replace
from pathlib import Path
import runpy
import unittest

D=Path(__file__).resolve().parent
E=runpy.run_path(str(D/'tv-ci-engine.py'))
A=E['Transition']
M=E['switch_return_readback']
EXACT=runpy.run_path(str(D/'test-tv-ci-engine.py'))
m=EXACT['timed']

class Cases(unittest.TestCase):
    def test_fixed_phases_leave_no_actual_engine_claim(self):
        before=m(24401,8280,"PAUSED");t=A(before,12.0,pause=True)
        after=m(24412,8900,"PAUSED")
        rows=((after,12.8,"PAUSED_AT_SAME_POSITION"),(replace(after,position=31000),13.8,"PAUSED_POSITION_MOVED"),
              (m(24425,8910,"PLAYING"),12.9,"NOW_PLAYING"),(after,27.0,"OUT_OF_BUDGET"),
              (m(24401,8280,"PAUSED"),12.8,"NO_NEW_PUBLICATION"),(None,12.8,"UNWITNESSED"),
              (m(24412,8900,"PAUSED",pid=2270),12.8,"OWNER_CHANGED"))
        for p,stamp,e in rows:
            with self.subTest(e=e):self.assertEqual(M(t,p,stamp),"P03_RETURN_MEDIA_"+e)
    def test_no_regression_stock_current_modes(self):
        for cause,expected in (("","VERIFIED"),("EXO_PICKER_REMAINS","TV_ENGINE_REMOTE_ENGINE_SWITCH_EXO_UNWITNESSED"),
                               ("EXO_DELAYED_RETURN","VERIFIED"),("EXO_KEY_REFUSED","TV_ENGINE_REMOTE_ENGINE_SWITCH_EXO_UNWITNESSED")):
            out,calls,events,notes=EXACT['rehearse'](cause)
            self.assertEqual(out,expected)
            self.assertEqual(calls.count("ENGINE_SWITCH_EXO"),1)
            self.assertNotIn("P03_RETURN_MEDIA_PAUSED_AT_SAME_POSITION",events)
    def test_owned_read_after_accepted_button_still_not_fullscreen_or_engine_proof(self):
        out,calls,events,notes=EXACT["rehearse"]("EXO_PICKER_REMAINS",return_witness=True)
        self.assertEqual(out,"TV_ENGINE_REMOTE_ENGINE_SWITCH_EXO_UNWITNESSED")
        self.assertEqual(calls.count("ENGINE_SWITCH_EXO"),1)
        self.assertEqual(calls[-1],"OWNED_FULLSCREEN")
        self.assertIn("P03_RETURN_MEDIA_PAUSED_AT_SAME_POSITION",notes)
        self.assertNotIn("MPV_TO_EXO_ACTUAL_SELECTION_AND_SAME_PAUSED_POSITION",events)
    def test_unaccepted_or_different_owner_has_no_postcommit_report(self):
        for cause in ("EXO_KEY_REFUSED","EXO_WRONG_WINDOW"):
            out,calls,events,notes=EXACT["rehearse"](cause,return_witness=True)
            self.assertNotEqual(out,"VERIFIED")
            self.assertEqual(calls[-1],"ENGINE_SWITCH_EXO")
            self.assertFalse(any(x.startswith("P03_RETURN_MEDIA_") for x in notes))
if __name__=="__main__":unittest.main(verbosity=2)
