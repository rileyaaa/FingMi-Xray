"""Actual CI receipt schema and profile admission, no adb or live device."""
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from pathlib import Path
import runpy,sys,tempfile,unittest
from types import SimpleNamespace as N
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
R=runpy.run_path(str(HERE/"acceptance.py"))
C=runpy.run_path(str(HERE.parent/"tv-ci-receipt.py"))
J=runpy.run_path(str(HERE/"profile-journey.py"))
ABI="arm64-v8a"; CASE=J["CASE"]; SUM="a"*64
WHO={"run":"5601","attempt":"1","job":"android-test","source":"c"*40}
STEPS=J["STEPS"]
class Checks(unittest.TestCase):
    def setUp(self):
        scratch=tempfile.TemporaryDirectory(prefix="v06-test-")
        self.addCleanup(scratch.cleanup)
        self.root=Path(scratch.name)
        self.rep=C["Receipt"](self.root/"receipt",WHO)
        self.rep.start(regression=True,v06_profiles=True)
        for state in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
            self.rep.advance(state)
        self.rep.install(ABI,"STARTED");self.rep.install(ABI,"VERIFIED",apk_sha256=SUM)
        self.rep.case(ABI,CASE,"STARTED")
        self.tr=[];self.t=1111.0
    def harness(self,mode="OK",seconds=1090,sha=SUM,abi=ABI):
        dispatch=R["run"].__globals__
        def load(path):
            if not path.endswith("profile-journey.py"):
                return runpy.run_path(path)
            def app(guest,storage,vod,proof,keep,collection,clips,controls,report,*,scope,deadline):
                self.assertEqual(scope,(CASE,ABI,30,"1",SUM)); self.assertLessEqual(deadline-self.t,1120)
                self.tr.append("ACTUAL_TEST_FACADE")
                self.assertEqual(set(clips),{"north","south"})
                self.assertNotEqual(clips["north"],clips["south"])
                self.assertTrue(callable(vod["observed_episode"]) and callable(proof["parse"]) and
                                callable(collection["CollectionRun"]) and callable(storage["Driver"]))
                for code in (STEPS[:4] if mode=="PARTIAL" else ("NORMAL_EXIT",) if mode=="FAKE_FINAL" else STEPS):
                    report(code)
                return mode!="PARTIAL"
            return {**J,"run":app}
        @contextmanager
        def helper(driver,owned,who):
            self.assertEqual(who,WHO);self.tr.append("INSTALL_OWNED_HELPER")
            if mode=="TOO_LATE_AFTER_HELPER":
                self.t+=57.0
            try:yield (lambda *_:None) if mode!="NO_HELPER" else None
            finally:
                self.tr.append("REMOVE_OWNED_HELPER")
                if mode=="HELPER_CLEANUP_FAIL":raise ValueError("cleanup_not_confirmed")
        sink=StringIO()
        with patch.dict(dispatch,runpy=N(run_path=load),time=N(monotonic=lambda:self.t)),redirect_stdout(sink):
            res=R["run"](C,{"helper":helper,"MEDIA":runpy.run_path(str(HERE.parent/"tv-ci-media-proof.py"))},
                         {},self.rep,self.root/"arm64-v8a.apk",abi,sha,HERE.parent,deadline=self.t+seconds)
        return res,sink.getvalue().splitlines()
    def phases(self):return self.rep.load()["tests"][ABI].get("proof",{}).get(CASE,[])
    def test_exact_typed_receipt_only_after_owned_helper_removed(self):
        ok,stdout=self.harness()
        self.assertTrue(ok);self.assertEqual(self.tr,["INSTALL_OWNED_HELPER","ACTUAL_TEST_FACADE","REMOVE_OWNED_HELPER"])
        self.assertEqual(tuple(self.phases()),STEPS)
        self.assertEqual(stdout[-1],"arm64-v8a V06_PROFILE NORMAL_EXIT VERIFIED")
        self.rep.case(ABI,CASE,"VERIFIED");self.rep.finish()
        self.rep.export(self.root/"export","success")
        clean=(self.root/"export"/"receipt.json").read_bytes()
        result=C["decode"](clean,WHO)
        self.assertEqual(result["final"],"VERIFIED_TV_ARM64_VOD_PROFILES")
        self.assertLess(len(clean),8192)
    def test_wrong_identity_or_abi_never_installs_helper(self):
        for abi,sha in ((ABI,"f"*64),("armeabi-v7a",SUM)):
            with self.subTest(abi=abi,sha=sha),self.assertRaisesRegex(ValueError,"V06_PROFILE_ADMISSION"):
                self.harness(abi=abi,sha=sha)
        self.assertFalse(self.tr or self.phases())
    def test_low_budget_never_dispatches(self):
        self.assertFalse(self.harness(seconds=964)[0]);self.assertEqual(self.tr,[])
        self.assertFalse(self.harness(mode="TOO_LATE_AFTER_HELPER",seconds=970)[0])
        self.assertEqual(self.tr,["INSTALL_OWNED_HELPER","REMOVE_OWNED_HELPER"]);self.assertFalse(self.phases())
    def test_partial_results_immutable_and_never_finish_as_verified(self):
        with self.assertRaisesRegex(ValueError,"V06_PROFILE_INCOMPLETE"):
            self.harness(mode="PARTIAL")
        self.assertEqual(tuple(self.phases()),STEPS[:4])
        with self.assertRaises(ValueError):
            self.rep.case(ABI,CASE,"VERIFIED")
    def test_late_helper_cleanup_cannot_emit_exit(self):
        with self.assertRaisesRegex(ValueError,"cleanup_not_confirmed"):
            self.harness(mode="HELPER_CLEANUP_FAIL")
        self.assertEqual(tuple(self.phases()),STEPS[:-1])
    def test_forged_final_not_accepted(self):
        with self.assertRaisesRegex(ValueError,"V06_PROFILE_MILESTONE_ORDER"):
            self.harness(mode="FAKE_FINAL")
        self.assertFalse(self.phases())
    def test_absent_helper_cleans_and_does_not_dispatch(self):
        with self.assertRaisesRegex(ValueError,"V06_PROFILE_HELPER_ABSENT"):
            self.harness(mode="NO_HELPER")
        self.assertEqual(self.tr,["INSTALL_OWNED_HELPER","REMOVE_OWNED_HELPER"]);self.assertFalse(self.phases())


class ActualBatch(unittest.TestCase):
    """Real runner dispatch & typed receipt with an explicit fake normal Activity."""
    def test_one_profile_case_install_reset_and_both_uninstalls(self):
        tv=runpy.run_path(str(HERE.parent/"tv-emulator-test.py"))
        events=[];clock=N(monotonic=lambda:1400.0)
        @contextmanager
        def helper(guest,pair,who):
            events.append("HELPER_IN");self.assertEqual(who,WHO)
            try:yield lambda *a,**k:None
            finally:events.append("HELPER_OUT")
        media={"helper":helper,"MEDIA":runpy.run_path(str(HERE.parent/"tv-ci-media-proof.py"))}
        def read(path):
            if path.endswith("profile-journey.py"):
                def faux(guest,storage,vod,proof,keep,collection,clips,controls,mark,*,scope,deadline):
                    self.assertEqual(events[-1],"HELPER_IN")
                    self.assertEqual(scope,(CASE,ABI,30,"1",SUM))
                    events.append(("USER_JOURNEY_FACADE",deadline))
                    for step in STEPS:mark(step)
                    return True
                return {**J,"run":faux}
            a=runpy.run_path(path)
            if path.endswith("acceptance.py"):
                a["run"].__globals__.update(runpy=N(run_path=read),time=clock)
            return a
        def shell(*args,**kwargs):
            if args==("dumpsys","activity","lastanr"):return ""
            if args==("pm","clear",tv["PKG"]):
                events.append("RESET_OWNED_STOCK");return "Success"
            self.fail(("unscoped guest shell",args))
        def adb(*args,**kwargs):
            if args in (("logcat","-b","crash","-c"),("logcat","-d","-b","crash")):return ""
            if args==("uninstall",tv["PKG"]):
                events.append("STOCK_OUT");return "Success"
            self.fail(("unscoped fake ADB",args))
        def pack(abi,apk,expected):
            self.assertEqual((abi,apk.name,expected),(ABI,"arm64-v8a.apk",SUM))
            events.append("STOCK_IN")
        with tempfile.TemporaryDirectory(prefix="v06-exact-dispatch-") as d:
            where=Path(d)
            rep=C["Receipt"](where/"receipt",WHO)
            rep.start(regression=True,v06_profiles=True)
            for state in ("RUNNER_READY","AVD_READY","ANDROID_READY"):rep.advance(state)
            g=tv["batch"].__globals__
            with patch.dict(g,CI=C,REPORT=rep,MEDIA=media,runpy=N(run_path=read),time=clock,
                            shell=shell,adb=adb,package_info=pack,start=lambda:events.append("NORMAL_LAUNCH")),redirect_stdout(StringIO()) as logs:
                self.assertEqual(tv["batch"](ABI,where/(ABI+".apk"),where,SUM,regression=(None,2495.0)),[])
            self.assertEqual(events,["STOCK_IN","RESET_OWNED_STOCK","NORMAL_LAUNCH","HELPER_IN",
                                     ("USER_JOURNEY_FACADE",2450.0),"HELPER_OUT","STOCK_OUT"])
            self.assertEqual(rep.load()["tests"][ABI]["cases"],{CASE:"VERIFIED"})
            self.assertIn("arm64-v8a TV_ACCEPTANCE_CASE_START V06_PROFILE",logs.getvalue().splitlines())
            self.assertEqual(tuple(rep.load()["tests"][ABI]["proof"][CASE]),STEPS)
            rep.finish()
            result=rep.export(where/"export","success")
            self.assertEqual(result["final"],"VERIFIED_TV_ARM64_VOD_PROFILES")

if __name__=="__main__":unittest.main(verbosity=2)
