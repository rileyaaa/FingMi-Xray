import contextlib,io,json,pathlib,runpy,sys,tempfile,time,unittest
from types import SimpleNamespace as N
from unittest.mock import patch
H=pathlib.Path(__file__).resolve().parent
C=runpy.run_path(str(H.parent/"tv-ci-receipt.py"))
W=runpy.run_path(str(H/"acceptance.py"))
WHO={"run":"1947","attempt":"1","job":"android-test","source":"1"*40}
ABI="arm64-v8a";CASE="V10_SKIP_MANUAL";SHA="a"*64
STEPS=C["V10_SKIP_MANUAL_STEPS"][CASE]
class Test(unittest.TestCase):
 def begin(self,fp,variant="v10"):
    r=C["Receipt"](pathlib.Path(fp)/"r",WHO)
    r.start(regression=True,**({"v10_skip_manual":True} if variant=="v10" else {"v06_profiles":True}))
    for ph in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(ph)
    for stage in ("STARTED","VERIFIED"):r.install(ABI,stage,apk_sha256=SHA if stage=="VERIFIED" else None)
    return r
 def adapter(self,r,behavior="ok",*,budget=600):
    called=[]
    @contextlib.contextmanager
    def helper(*args):
       called.append("entered")
       try:yield lambda *a:None
       finally:
          row=r.load()["tests"][ABI]["proof"].get(CASE,[])
          self.assertEqual(len(row),3 if behavior!="short" else 1)
          called.append("cleaned")
          if behavior=="cleanup":raise ValueError("OWNED_HELPER_NOT_CLEAN")
    def simulate(guest,vod,proof,controls,record,*,scope,deadline,reverse,app_absence):
       self.assertEqual(scope,(CASE,ABI,30,"1",SHA))
       self.assertTrue(callable(controls) and callable(reverse) and callable(app_absence))
       for s in STEPS[:1] if behavior=="short" else STEPS:record(s)
       return behavior!="short"
    payload={CASE:None,"CASE":CASE,"STEPS":STEPS,"MIN":365,"run":simulate}
    defs={"v10-manual/manual-runtime.py":payload,"tv-ci-vod.py":{},"v06-profile/profile-journey.py":{"reverse":lambda *_:None},
          "v06-profile/session-release.py":{"app_absence_status":lambda *_:"COMPLETE_APP_ABSENT"}}
    def load(p):
       for k,v in defs.items():
          if p.endswith(k):return v
       raise ValueError("unexpected path")
    with patch.dict(W["run"].__globals__,runpy=N(run_path=load)),contextlib.redirect_stdout(io.StringIO()):
       return W["run"](C,{"helper":helper,"MEDIA":{}},{},r,pathlib.Path("fake.apk"),ABI,SHA,H,deadline=time.monotonic()+budget),called
 def test_success_keeps_only_one_tiny_matching_receipt(self):
    with tempfile.TemporaryDirectory() as d:
       r=self.begin(d);r.case(ABI,CASE,"STARTED")
       self.assertEqual(self.adapter(r),(True,["entered","cleaned"]))
       r.case(ABI,CASE,"VERIFIED");r.finish()
       b=r.load();self.assertEqual(b["final"],"VERIFIED_TV_ARM64_VOD_MANUAL_MARKERS")
       self.assertEqual(tuple(b["tests"][ABI]["proof"][CASE]),STEPS)
       self.assertLess((pathlib.Path(d)/"r"/"receipt.json").stat().st_size,8192)
       self.assertEqual(b["identity"],WHO)
       failed=r.export(pathlib.Path(d)/"failed","failure")
       self.assertEqual((failed["final"],failed["cause"]),("INCOMPLETE","PRIOR_STEP_FAILED"))
 def test_no_pass_through_half_result_or_unverified_uninstall(self):
    for mode,reason,kept in (("cleanup","OWNED_HELPER_NOT_CLEAN",3),("short","V10_MANUAL_INCOMPLETE",1)):
       with self.subTest(mode=mode),tempfile.TemporaryDirectory() as d:
          r=self.begin(d);r.case(ABI,CASE,"STARTED")
          with self.assertRaisesRegex(ValueError,reason):self.adapter(r,mode)
          self.assertEqual(len(r.load()["tests"][ABI]["proof"][CASE]),kept)
          with self.assertRaises(ValueError):r.case(ABI,CASE,"VERIFIED")
          r.case(ABI,CASE,"ASSERTION_NOT_MET");r.finish("INCOMPLETE_BATCH")
          self.assertEqual(r.load()["final"],"INCOMPLETE")
 def test_old_v46_scope_cannot_use_new_lane_and_low_budget_no_helper(self):
    with tempfile.TemporaryDirectory() as d:
       r=self.begin(d,"v06");r.case(ABI,"V06_PROFILE","STARTED")
       self.assertEqual(r.load()["v"],46)
       with self.assertRaisesRegex(ValueError,"V10_MANUAL_ADMISSION"):self.adapter(r)
    with tempfile.TemporaryDirectory() as d:
       r=self.begin(d);r.case(ABI,CASE,"STARTED")
       self.assertEqual(self.adapter(r,budget=449),(False,[]))
 def test_mode_and_failed_start_are_immutable(self):
    with tempfile.TemporaryDirectory() as d:
       r=C["Receipt"](pathlib.Path(d)/"r",WHO)
       with self.assertRaises(ValueError):r.start(regression=True,v10_skip_manual=True,v06_profiles=True)
       r.start(regression=True,v10_skip_manual=True);r.finish("INCOMPLETE_BATCH")
       self.assertEqual(r.load()["final"],"NOT_RUN")
       with self.assertRaises(ValueError):r.advance("RUNNER_READY")
 def test_no_scope_proof_from_wrong_abi_or_order(self):
    with tempfile.TemporaryDirectory() as d:
       r=self.begin(d);r.case(ABI,CASE,"STARTED")
       for abi,case,step in ((ABI,CASE,STEPS[1]),(ABI,"V06_PROFILE",STEPS[0]),("armeabi-v7a",CASE,STEPS[0])):
          with self.assertRaises((ValueError,KeyError)):r.local_phase(abi,case,step)
       self.assertFalse(r.load()["tests"][ABI]["proof"])
if __name__=="__main__":unittest.main(verbosity=2)
