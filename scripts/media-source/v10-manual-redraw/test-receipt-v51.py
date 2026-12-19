"""Current V10 product test scope intentionally excludes the verified Repeat case."""
import pathlib,runpy,tempfile,unittest
HERE=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(HERE/"test-receipt-v50.py"))
C,A=T["C"],T["A"]
WHO,ABI,SHA=T["WHO"],T["ABI"],T["SHA"]
MANUAL,REDRAW,EARLIER_REPEAT=A["ORDER"]

class Current(unittest.TestCase):
 def test_current_two_cases_can_finish_without_repeating_proven_case(self):
    self.assertEqual(C["V10_OWNED_CONTROLS_CASES"],(MANUAL,REDRAW))
    self.assertEqual(C["V10_REDRAW_MANUAL_CASES"],(MANUAL,REDRAW,EARLIER_REPEAT))
    with tempfile.TemporaryDirectory(dir=HERE) as d:
       t=T["Test"]()
       r=t.begin(d,v10_owned_controls=True)
       for label in (MANUAL,REDRAW):
          r.case(ABI,label,"STARTED")
          self.assertEqual(t.simulate(r,label),(True,["initialized","cleaned"]))
          r.case(ABI,label,"VERIFIED")
       with self.assertRaises(ValueError):r.case(ABI,EARLIER_REPEAT,"STARTED")
       r.finish()
       b=r.load()
       self.assertEqual(b["v"],51)
       self.assertEqual(b["suite"],"TV593_ANDROID11_STOCK_ARM64_VOD_OWNED_CONTROLS")
       self.assertEqual(b["final"],"VERIFIED_TV_ARM64_VOD_OWNED_CONTROLS")
       self.assertEqual(set(b["tests"][ABI]["cases"]),{MANUAL,REDRAW})
       self.assertEqual(b["tests"][ABI]["apk_sha256"],SHA)
       raw=(r.folder/"receipt.json").read_bytes()
       self.assertEqual(C["decode"](raw,WHO),b)
       self.assertLess(len(raw),8192)

 def test_partial_cannot_forge_verified_row_or_jump_case(self):
    with tempfile.TemporaryDirectory(dir=HERE) as d:
       t=T["Test"]()
       r=t.begin(d,v10_owned_controls=True)
       r.case(ABI,MANUAL,"STARTED")
       with self.assertRaisesRegex(ValueError,"MANUAL_INCOMPLETE"):t.simulate(r,MANUAL,fail="short")
       r.case(ABI,MANUAL,"ASSERTION_NOT_MET")
       r.case(ABI,REDRAW,"STARTED")
       self.assertEqual(t.simulate(r,REDRAW,budget=450),(False,[]))
       r.case(ABI,REDRAW,"NOT_RUN")
       r.finish("INCOMPLETE_BATCH")
       self.assertEqual(r.load()["final"],"INCOMPLETE")
       self.assertEqual(r.load()["tests"][ABI]["proof"][MANUAL],
                        list(C["V10_OWNED_CONTROLS_STEPS"][MANUAL][:1]))

 def test_bad_scope_flags_are_not_interpreted_as_current_test(self):
    for more in ({"v10_redraw_manual":True,"regression":True},{"v10_playback_tail":True,"regression":True},
                 {"media":True,"regression":True},{"regression":False}):
       with self.subTest(more=more),tempfile.TemporaryDirectory(dir=HERE) as d:
          r=C["Receipt"](pathlib.Path(d)/"r",WHO)
          with self.assertRaisesRegex(ValueError,"LANE_MISMATCH"):r.start(v10_owned_controls=True,**more)
if __name__=="__main__":unittest.main(verbosity=2)
