"""Actual selected stock-TV case plan under fake ADB; authenticated receipt rules."""
from ast import FunctionDef,Module,parse
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import re
import runpy
import subprocess
import time
import unittest

D=Path(__file__).resolve().parent
RUN=D/"tv-emulator-test.py"
C=runpy.run_path(str(D/"tv-ci-receipt.py"))
L=runpy.run_path(str(D/"tv-ci-lane.py"))
W={"run":"1199","attempt":"1","job":"android-test","source":"b"*40}
ABI="arm64-v8a"
GROUP=C["LOCAL_REPLAY_CASES"]
STEPS=C["LOCAL_REPLAY_STEPS"]
MARK=b"mode=full\nscope=tv-local-replay\nrun=20261218t130101z-01\n"


class Stop(Exception):
    pass


def req(x,msg):
    if not x:
        raise Stop(msg)


class ProofTest(unittest.TestCase):
    def actual_plan(self,mode="",budget=590):
        events=[]
        with TemporaryDirectory() as td:
            root=Path(td);apk=root/"arm64-v8a.apk"
            (root/"sample.mp4").write_bytes(b"no APK or player work")
            rec=C["Receipt"](root/"receipt",W)
            rec.start(regression=True,local_replay=True)
            for phase in C["PHASES"][1:]:
                rec.advance(phase)
            def fake(path):
                name=Path(path).name
                def replay(env,guide,vod,numeric,controls,report,mp4,*,deadline,version):
                    self.assertEqual((version,env["REPORT"]), (31,rec))
                    self.assertLessEqual(deadline,cutoff)
                    events.append("REPLAY")
                    if mode=="replay-fail":
                        report(STEPS[GROUP[0]][0]);raise Stop("L07_SCOPE")
                    if mode!="fake-pass":
                        for p in STEPS[GROUP[0]]:
                            report(p)
                    return True
                def storage(env,path,report,*,abi,confirmed_isolated,seconds):
                    self.assertEqual((env["REPORT"],path,abi,confirmed_isolated),(rec,root,ABI,True))
                    self.assertTrue(240<=seconds<=285)
                    events.append("STORAGE")
                    if mode=="permission-unavailable":
                        raise Stop("STORAGE_PERMISSION_TARGET_NOT_RUN")
                    if mode=="storage-partial":
                        report(STEPS[GROUP[1]][0]);raise Stop("STORAGE_CONFIG_CHANGED")
                    for p in STEPS[GROUP[1]]:
                        report(p)
                    return True
                if name=="tv-ci-live-replay.py":return {"stock_run":replay}
                if name=="tv-ci-source-storage.py":return {"run":storage}
                if name in ("tv-ci-live-guide.py","tv-ci-vod.py","tv-ci-live-number.py"):return {}
                raise AssertionError("Unexpected old route")
            @contextmanager
            def helper(*_):
                events.append("HELPER_INSTALLED")
                try:yield lambda *a,**k:True
                finally:events.append("HELPER_REMOVED")
            def adb(*args,**_):
                if args[:1]==("logcat",):return ""
                if args==("uninstall","com.fongmi.android.tv"):
                    events.append("APP_UNINSTALLED")
                    return "Success"
                raise AssertionError("Unexpected old route")
            def shell(*args,**_):
                if args==("dumpsys","activity","lastanr"):return ""
                if args==("pm","clear","com.fongmi.android.tv"):
                    events.append("FRESH")
                    return "Success"
                raise AssertionError("Unexpected old route")
            def verified(abi,p,d):
                self.assertEqual((abi,p,d),(ABI,apk,"9"*64))
                events.append("ATTESTED_INSTALL")
            def forbidden(*a,**k):
                raise AssertionError("old lane called")
            env=dict(CI=C,REPORT=rec,PKG="com.fongmi.android.tv",MEDIA={"helper":helper},re=re,
                     package_info=verified,start=lambda:events.append("STOCK_STARTED"),adb=adb,shell=shell,Stop=Stop,
                     sp=subprocess,ET=SimpleNamespace(ParseError=LookupError),require=req,time=time,__file__=str(RUN),
                     runpy=SimpleNamespace(run_path=fake),Path=Path,failure_codes=lambda *_:(),manifest=forbidden,
                     resume_suite=forbidden,draft_suite=forbidden,media_suite=forbidden,clean_activity=forbidden)
            syntax=[n for n in parse(RUN.read_text()).body if isinstance(n,FunctionDef) and n.name=="batch"]
            exec(compile(Module(syntax,[]),"LOCAL_REPLAY_REAL_BATCH","exec"),env)
            cutoff=time.monotonic()+budget
            with redirect_stdout(StringIO()) as logs:
                if mode=="fake-pass":
                    with self.assertRaisesRegex(ValueError,"LOCAL_REPLAY_PROOF_ORDER"):
                        env["batch"](ABI,apk,root,"9"*64,regression=({},cutoff))
                    missing=None
                else:
                    missing=env["batch"](ABI,apk,root,"9"*64,regression=({},cutoff))
            rec.finish()
            return events,missing,rec.load(),logs.getvalue()

    def test_exact_cases_signed_stock_and_revocation_by_uninstall(self):
        events,missing,body,raw=self.actual_plan()
        self.assertEqual(missing,[])
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_LOCAL_REPLAY")
        self.assertEqual(body["tests"][ABI]["proof"],{k:list(v) for k,v in STEPS.items()})
        self.assertEqual(events,["ATTESTED_INSTALL","FRESH","STOCK_STARTED","HELPER_INSTALLED","REPLAY",
                                "HELPER_REMOVED","FRESH","STOCK_STARTED","STORAGE","APP_UNINSTALLED"])
        self.assertNotIn("TV_ACCEPTANCE_CASE_START A02",raw)

    def test_special_access_unavailable_is_not_run_with_independent_replay(self):
        _,missing,body,_=self.actual_plan("permission-unavailable")
        self.assertEqual(missing,[GROUP[1]])
        self.assertEqual(body["tests"][ABI]["cases"],{GROUP[0]:"VERIFIED",GROUP[1]:"NOT_RUN"})

    def test_partial_keeps_only_actual_sequential_evidence(self):
        _,missing,body,_=self.actual_plan("storage-partial")
        self.assertEqual(missing,[GROUP[1]])
        self.assertEqual(body["tests"][ABI]["proof"][GROUP[1]],[STEPS[GROUP[1]][0]])
        self.assertEqual(body["tests"][ABI]["cases"][GROUP[1]],"ASSERTION_NOT_MET")
        _,missing,body,_=self.actual_plan("replay-fail")
        self.assertEqual(missing,[GROUP[0]])
        self.assertEqual(body["tests"][ABI]["cases"][GROUP[1]],"VERIFIED")

    def test_false_positive_cannot_open_next_case_or_escape_cleanup(self):
        events,_,body,_=self.actual_plan("fake-pass")
        self.assertNotIn("STORAGE",events)
        self.assertEqual(events[-1],"APP_UNINSTALLED")
        self.assertEqual(body["final"],"INCOMPLETE")

    def test_no_test_with_insufficient_budget(self):
        events,missing,body,_=self.actual_plan(budget=159)
        self.assertNotIn("REPLAY",events);self.assertNotIn("STORAGE",events)
        self.assertEqual(missing,list(GROUP))
        self.assertEqual(body["tests"][ABI]["proof"],{})

    def test_exact_first_attempt_marker_and_schema(self):
        self.assertTrue(L["tv_regression_marker"](MARK))
        self.assertFalse(L["xray_probe_marker"](MARK))
        old=C["case_order"](30)
        self.assertEqual(old,C["FORMAT_EVIDENCE_CASES"])
        self.assertEqual(C["case_order"](31),GROUP)
        for bad in (MARK[:-1],MARK+b"ignored\n",MARK.replace(b"12",b"20"),MARK.replace(b"-01",b"-00")):
            self.assertFalse(L["tv_regression_marker"](bad))


if __name__=="__main__":
    unittest.main(verbosity=2)
