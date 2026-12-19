import contextlib,io,pathlib,runpy,tempfile,time,unittest
from types import SimpleNamespace as N
from unittest.mock import patch
HERE=pathlib.Path(__file__).resolve().parent
C=runpy.run_path(str(HERE.parent/"tv-ci-receipt.py"))
A=runpy.run_path(str(HERE/"acceptance.py"))
WHO={"run":"1851","attempt":"1","job":"android-test","source":"1"*40}
ABI="arm64-v8a";SHA="a"*64
ONE,TWO,THREE=A["ORDER"]
CASES=(ONE,TWO,THREE);STEPS=C["V10_REDRAW_MANUAL_STEPS"]

class Test(unittest.TestCase):
 def begin(self,path,**opts):
    q=C["Receipt"](pathlib.Path(path)/"r",WHO)
    q.start(regression=True,**(opts or {"v10_redraw_manual":True}))
    for ph in ("RUNNER_READY","AVD_READY","ANDROID_READY"):q.advance(ph)
    q.install(ABI,"STARTED")
    q.install(ABI,"VERIFIED",apk_sha256=SHA)
    return q
 def simulate(self,r,label,*,budget=650,fail="",mapping=None,expected=SHA):
    trace=[]
    mapping=(lambda *_:"") if mapping is None else mapping
    @contextlib.contextmanager
    def helper(*args):
       trace.append("initialized")
       try:yield lambda *a:None
       finally:
          proof=r.load()["tests"][ABI]["proof"].get(label,[])
          self.assertEqual(len(proof),len(STEPS[label])-1 if fail!="short" else 1)
          trace.append("cleaned")
          if fail=="uninstall":raise ValueError("UI_COMPANION_NOT_REMOVED")
    def run(*args,scope,deadline,reverse,app_absence):
       emit=args[-1]
       self.assertEqual(len(args),5 if label==ONE else 6)
       self.assertEqual(scope,(label,ABI,30,"1",expected))
       for s in STEPS[label][:1] if fail=="short" else STEPS[label]:emit(s)
       return fail!="short"
    obj={"CASE":label,"STEPS":STEPS[label],"MIN":A["MIN"][label],"run":run}
    board={A["RUNTIME"][label]:obj,"tv-ci-vod.py":{},"tv-ci-source-storage.py":{},
            "profile-journey.py":{"reverse":lambda *_:None},"session-release.py":{"app_absence_status":lambda *_:"COMPLETE_APP_ABSENT"}}
    def get(path):
       for k,v in board.items():
          if path.endswith(k):return v
       raise AssertionError("unapproved test module")
    with patch.dict(A["run"].__globals__,runpy=N(run_path=get)),contextlib.redirect_stdout(io.StringIO()):
       outcome=A["run"](C,{"helper":helper,"MEDIA":{}},{"adb":mapping},r,HERE/"fake.apk",ABI,expected,HERE,label,deadline=time.monotonic()+budget)
    return outcome,trace
 def test_normal_one_bounded_same_apk_receipt_with_three_proofs(self):
    with tempfile.TemporaryDirectory(dir=HERE) as d:
       r=self.begin(d)
       for label in CASES:
          r.case(ABI,label,"STARTED")
          self.assertEqual(self.simulate(r,label),(True,["initialized","cleaned"]))
          r.case(ABI,label,"VERIFIED")
       r.finish()
       doc=r.load();self.assertEqual(doc["final"],"VERIFIED_TV_ARM64_VOD_MANUAL_REDRAW")
       self.assertEqual(set(doc["tests"]),{ABI})
       self.assertEqual(doc["tests"][ABI]["apk_sha256"],SHA)
       self.assertEqual(doc["tests"][ABI]["proof"],{k:list(v) for k,v in STEPS.items()})
       self.assertLess((r.folder/"receipt.json").stat().st_size,8192)
       self.assertEqual(doc["identity"],WHO)
       failure=r.export(pathlib.Path(d)/"f","failure")
       self.assertEqual((failure["final"],failure["cause"]),("INCOMPLETE","PRIOR_STEP_FAILED"))
 def test_failed_normal_case_keeps_only_prefix_does_not_forgive_whole(self):
    with tempfile.TemporaryDirectory(dir=HERE) as d:
       r=self.begin(d)
       r.case(ABI,ONE,"STARTED")
       with self.assertRaisesRegex(ValueError,"MANUAL_INCOMPLETE"):self.simulate(r,ONE,fail="short")
       with self.assertRaises(ValueError):r.case(ABI,ONE,"VERIFIED")
       r.case(ABI,ONE,"ASSERTION_NOT_MET")
       r.case(ABI,TWO,"STARTED")
       self.assertTrue(self.simulate(r,TWO)[0]);r.case(ABI,TWO,"VERIFIED")
       r.case(ABI,THREE,"STARTED")
       self.assertEqual(self.simulate(r,THREE,budget=560),(False,[]))
       r.case(ABI,THREE,"NOT_RUN")
       r.finish("INCOMPLETE_BATCH")
       self.assertEqual(r.load()["final"],"INCOMPLETE")
       self.assertEqual(r.load()["tests"][ABI]["proof"][ONE],list(STEPS[ONE][:1]))
 def test_not_enough_time_wrong_checksum_or_wrong_scope_no_helper(self):
    with tempfile.TemporaryDirectory(dir=HERE) as d:
       r=self.begin(d)
       r.case(ABI,ONE,"STARTED")
       self.assertEqual(self.simulate(r,ONE,budget=405),(False,[]))
       with self.assertRaisesRegex(ValueError,"MANUAL_ADMISSION"):
           self.simulate(r,ONE,expected="b"*64)
    with tempfile.TemporaryDirectory(dir=HERE) as d:
       r=self.begin(d,v10_skip_manual=True)
       r.case(ABI,"V10_SKIP_MANUAL","STARTED")
       with self.assertRaisesRegex(ValueError,"MANUAL_ADMISSION"):
           self.simulate(r,ONE)
 def test_old_reverse_or_helper_failed_leaves_last_stage_unproved(self):
    for failure,reason,kept in (("mapping","INHERITED_MAPPING",0),("uninstall","UI_COMPANION_NOT_REMOVED",len(STEPS[ONE])-1)):
       with self.subTest(failure=failure),tempfile.TemporaryDirectory(dir=HERE) as d:
          r=self.begin(d);r.case(ABI,ONE,"STARTED")
          with self.assertRaisesRegex(ValueError,reason):
              self.simulate(r,ONE,fail=failure,
                            mapping=(lambda *args:"old") if failure=="mapping" else None)
          self.assertEqual(len(r.load()["tests"][ABI]["proof"].get(ONE,[])),kept)
          with self.assertRaises(ValueError):r.case(ABI,ONE,"VERIFIED")
 def test_repeat_before_redraw_or_with_crashed_previous_is_not_admitted(self):
    with tempfile.TemporaryDirectory(dir=HERE) as d:
       r=self.begin(d);r.case(ABI,ONE,"STARTED");r.case(ABI,ONE,"APP_CRASH_OR_ANR")
       r.case(ABI,TWO,"STARTED");r.case(ABI,TWO,"NOT_RUN")
       r.case(ABI,THREE,"STARTED")
       with self.assertRaisesRegex(ValueError,"MANUAL_ADMISSION"):
           self.simulate(r,THREE)
    cut=A["case_deadline"]
    self.assertEqual(cut(100.0,1240.0,ONE),580.0)
    self.assertEqual(cut(160.0,1240.0,TWO),820.0)
    self.assertEqual(cut(700.0,1240.0,THREE),1195.0)
    self.assertLess(cut(700.0,1240.0,THREE)-700.0,A["MIN"][THREE]+A["HANDOFF"])
 def test_no_mixing_old_media_and_new_flags(self):
    for flags in ({"v10_skip_manual":True,"regression":True},{"regression":False},{"media":True}):
       with self.subTest(flags=flags),tempfile.TemporaryDirectory(dir=HERE) as d:
          q=C["Receipt"](pathlib.Path(d)/"r",WHO)
          with self.assertRaisesRegex(ValueError,"LANE_MISMATCH"):
             q.start(v10_redraw_manual=True,**flags)
if __name__=="__main__":unittest.main(verbosity=2)
