"""The selected normal Android scope must not replay a verified case or claim a partial."""
from ast import FunctionDef,Module,parse
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import runpy
import subprocess
import time
import unittest

D=Path(__file__).resolve().parent
PROJECT=D.parents[1]
RUNNER=D/"tv-emulator-test.py"
CI=runpy.run_path(str(D/"tv-ci-receipt.py"))
LANE=runpy.run_path(str(D/"tv-ci-lane.py"))
GROUP=CI["FORMAT_EVIDENCE_CASES"]
MODE=b"mode=full\nscope=tv-format-evidence\nrun=20261218t115351z-01\n"
WHO={"run":"1122","attempt":"1","job":"android-test","source":"c"*40}
ABI="arm64-v8a"

class Stop(Exception):pass

def req(ok,code):
    if not ok:raise Stop(code)


class EvidencePlan(unittest.TestCase):
    def invoke(self,*,budget=550,failed=None):
        events=[]
        with TemporaryDirectory() as temp:
            root=Path(temp)
            apk=root/"arm64-v8a.apk"
            (root/"sample.mp4").write_bytes(b"SYNTHETIC")
            def fake(name):
                leaf=Path(name).name
                def child(env,vod,media,codec,engine,case,mp4,controls,report,note,**kw):
                    assert env["REPORT"] is os_report and kw["version"]==30
                    assert kw["deadline"]<=until and callable(kw["advisory"])
                    assert kw["fixtures"]==D/"fixtures"
                    assert isinstance(mp4,bytes) and case in GROUP
                    events.append(case)
                    return case!=failed
                def line_child(env,vod,numeric,guide,primary,alternate,controls,report,note,**kw):
                    self.assertEqual(kw["version"],30)
                    self.assertEqual(len(primary),8)
                    self.assertLessEqual(kw["deadline"],until)
                    events.append("L04_LINES")
                    return failed!="L04_LINES"
                if leaf=="tv-ci-format-pair.py":return {"run":child}
                if leaf=="tv-ci-live-line.py":return {"run":line_child,"make_alternate":lambda:b"alternate"}
                if leaf=="tv-ci-speed-capture.py":return {"fixture":lambda folder:b"PRIMARY!"}
                if leaf in ("tv-ci-vod.py","tv-ci-av1-engine-ab.py","tv-ci-vod-codec.py","tv-ci-live-guide.py","tv-ci-live-number.py"):return {}
                raise AssertionError("unexpected scope")
            @contextmanager
            def helper(*args):
                events.append("HELPER_STAGED")
                yield lambda *_:True
                events.append("HELPER_CLEAN")
            def adb(*args,**kw):
                if args[:1]==("logcat",):return ""
                if args==("uninstall","com.fongmi.android.tv"):
                    events.append("OWNED_APP_REMOVED");return "Success"
                raise AssertionError("unexpected adb")
            def shell(*args,**kw):
                if args==("dumpsys","activity","lastanr"):return ""
                if args==("pm","clear","com.fongmi.android.tv"):
                    events.append("FRESH");return "Success"
                raise AssertionError("unexpected shell")
            def package(abi,target,expected):
                assert (abi,target,expected)==(ABI,apk,"9"*64)
                events.append("ATTESTED_INSTALL")
            def forbidden(*a,**k):raise AssertionError("unexpected legacy routine or repeated H264/EXO")
            os_report=CI["Receipt"](root/"receipt",WHO)
            os_report.start(regression=True,format_evidence=True)
            for phase in CI["PHASES"][1:]:os_report.advance(phase)
            env=dict(CI=CI,REPORT=os_report,PKG="com.fongmi.android.tv",MEDIA={"helper":helper,"MEDIA":{}},
                     package_info=package,start=lambda:events.append("STOCK_STARTED"),
                     adb=adb,shell=shell,Stop=Stop,sp=subprocess,ET=SimpleNamespace(ParseError=LookupError),
                     require=req,time=time,__file__=str(RUNNER),runpy=SimpleNamespace(run_path=fake),
                     Path=Path,failure_codes=lambda *_:(),manifest=forbidden,resume_suite=forbidden,
                     draft_suite=forbidden,media_suite=forbidden,clean_activity=forbidden)
            fn=[n for n in parse(RUNNER.read_text()).body if isinstance(n,FunctionDef) and n.name=="batch"]
            exec(compile(Module(fn,[]),"FORMAT_EVIDENCE_REAL_BATCH","exec"),env)
            until=time.monotonic()+budget
            with redirect_stdout(StringIO()) as captured:
                missing=env["batch"](ABI,apk,root,"9"*64,regression=({},until))
            os_report.finish()
            return events,missing,os_report.load(),captured.getvalue()

    def test_exact_unrepeated_scope_and_completed_receipt(self):
        ops,missing,report,logs=self.invoke()
        self.assertEqual(tuple(s for s in ops if s in GROUP),GROUP)
        self.assertEqual(report["final"],"VERIFIED_TV_ARM64_FORMAT_EVIDENCE")
        self.assertEqual(set(report["tests"]),{ABI})
        self.assertEqual(ops.count("ATTESTED_INSTALL"),1)
        self.assertEqual(ops.count("FRESH"),4)
        self.assertEqual(ops.count("HELPER_CLEAN"),4)
        self.assertEqual(ops[-1],"OWNED_APP_REMOVED")
        self.assertEqual(missing,[])
        self.assertNotIn("TV_ACCEPTANCE_CASE_START A02",logs)

    def test_too_little_room_to_prepare_hardware_is_an_explicit_not_run(self):
        ops,missing,report,logs=self.invoke(budget=250)
        absent="P05_AV1_MPV_HARDWARE"
        self.assertEqual(tuple(s for s in ops if s in GROUP),tuple(c for c in GROUP if c!=absent))
        self.assertEqual(missing,[absent])
        self.assertEqual(report["tests"][ABI]["cases"][absent],"NOT_RUN")
        self.assertEqual(report["final"],"INCOMPLETE")
        self.assertIn("P05_AV1_MPV_HARDWARE NOT_RUN_TIME",logs)

    def test_no_app_launch_evidence_means_no_pass(self):
        _,missing,b,_=self.invoke(failed=GROUP[0])
        self.assertEqual(missing,[GROUP[0]])
        self.assertEqual(b["final"],"INCOMPLETE")
        self.assertLessEqual(len(CI["encode"](b)),8192)

    def test_selector_exact_and_no_xray_mode(self):
        self.assertTrue(LANE["tv_regression_marker"](MODE))
        self.assertFalse(LANE["xray_probe_marker"](MODE))
        for wrong in (MODE[:-1],MODE+b"x\n",MODE.replace(b"-01",b"-00"),
                      MODE.replace(b"20261218",b"20261318"),MODE.replace(b"mode=full",b"mode=synthetic-hls")):
            self.assertFalse(LANE["tv_regression_marker"](wrong))
        self.assertEqual(CI["case_order"](29),("L04_LINES","V06_SITE","P07_SPEED"))
        self.assertEqual(CI["case_order"](30),GROUP)
        source=(PROJECT/".github/workflows/fingmi593-tv-test.yml").read_text()
        self.assertEqual(source.count("av1-ab|stock-detail|av1-control|continuity|format-evidence"),2)
        build=(D/"tv-ci-media-helper.py").read_text()
        self.assertTrue(all(name in build for name in ("Av1Advertised.java","GridDiagnostic.java","MpvDecoderPanel.java")))

if __name__=="__main__":
    unittest.main(verbosity=2)
