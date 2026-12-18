"""Exercise three precise normal cases through the real batch and receipt."""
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
MEDIA=runpy.run_path(str(D/"tv-ci-media.py"))
GROUP=CI["CONTINUITY_CASES"]
MODE=b"mode=full\nscope=tv-continuity\nrun=20261218t115351z-01\n"
WHO={"run":"1122","attempt":"1","job":"android-test","source":"b"*40}
ABI="arm64-v8a"

class Stop(Exception):pass

def req(ok,code):
    if not ok:raise Stop(code)


class Flow(unittest.TestCase):
    def verify(self,profile=29,*,low=False,fail=None):
        events=[]
        with TemporaryDirectory() as temp:
            root=Path(temp)
            apk=root/"arm64-v8a.apk"
            (root/"sample.mp4").write_bytes(b"SYNTHETIC")
            class Pack:
                def __getattr__(self,name):return lambda *args: events.append(name)
            def fake(name):
                names={"tv-ci-live-line.py":"L04_LINES","tv-ci-keep-site.py":"V06_SITE","tv-ci-speed-clock.py":"P07_SPEED"}
                short=Path(name).name
                def child(*args,**kw):
                    case=names[short]
                    self.assertEqual(kw["version"],profile)
                    if case=="P07_SPEED":self.assertEqual(bool(kw["optical"]),profile==29)
                    events.append(case)
                    if case==fail:return False
                    return True
                if short in names:return {"run":child,"make_alternate":lambda:b"fixture"}
                if short=="tv-ci-speed-capture.py":return {"fixture":lambda _p:b"attested-mp4"}
                if short in {"tv-ci-vod.py","tv-ci-keep.py","tv-ci-live-number.py","tv-ci-live-guide.py"}:
                    return {}
                if short=="tv-ci-vod-rtsp.py":
                    raise AssertionError("unexpected repeated RTSP")
                raise AssertionError("unexpected scope: "+short)
            @contextmanager
            def helper(*args):
                events.append("HELPER")
                yield lambda *_:True
                events.append("HELPER_CLEAN")
            def adb(*args,**kwargs):
                if args[:1]==("logcat",):return ""
                if args==("uninstall","com.fongmi.android.tv"):
                    events.append("OWNED_APK_REMOVED");return "Success"
                raise AssertionError("unexpected ADB")
            def shell(*args,**kwargs):
                if args==("dumpsys","activity","lastanr"):return ""
                if args==("pm","clear","com.fongmi.android.tv"):
                    events.append("FRESH_APP");return "Success"
                raise AssertionError("unexpected shell")
            who=dict(WHO)
            report=CI["Receipt"](root/"checkpoint",who)
            report.start(regression=True,continuity=True)
            for phase in CI["PHASES"][1:]:report.advance(phase)
            def install(abi,path,digest):
                if (abi,path,digest)!=(ABI,apk,"2"*64):raise AssertionError("signed pair identity")
                events.append("INSTALL_HASH")
            def no_calls(*a,**kw):
                raise AssertionError("legacy smoke/diagnostic must not execute")
            funcs=[n for n in parse(RUNNER.read_text()).body if isinstance(n,FunctionDef) and n.name=="batch"]
            env=dict(CI=CI,REPORT=report,MEDIA={"helper":helper,"MEDIA":{}},PKG="com.fongmi.android.tv",
                     package_info=install,adb=adb,shell=shell,start=lambda:events.append("STOCK_HOME"),
                     manifest=no_calls,resume_suite=no_calls,clean_activity=no_calls,draft_suite=no_calls,
                     failure_codes=lambda *_:(),time=time,require=req,Stop=Stop,__file__=str(RUNNER),Path=Path,
                     Dict=dict,sp=subprocess,ET=SimpleNamespace(ParseError=RuntimeError),
                     runpy=SimpleNamespace(run_path=fake))
            exec(compile(Module(funcs,[]),"NORMAL_STOCK_BATCH_CASES","exec"),env)
            with redirect_stdout(StringIO()) as out:
                failed=env["batch"](ABI,apk,root,"2"*64,
                   regression=({"MKV":{"/tracks.mkv":b""}},time.monotonic()+(24 if low else 530)))
            report.finish()
            return events,failed,report.load(),out.getvalue()

    def test_actual_closed_dispatch_exact_cases_without_a02_repetition(self):
        events,failed,body,out=self.verify()
        self.assertEqual(tuple(event for event in events if event in GROUP),GROUP)
        self.assertEqual(events.count("FRESH_APP"),3)
        self.assertEqual(events.count("STOCK_HOME"),3)
        self.assertEqual(events.count("INSTALL_HASH"),1)
        self.assertEqual(events.count("HELPER_CLEAN"),3)
        self.assertEqual(events[-1],"OWNED_APK_REMOVED")
        self.assertEqual(failed,[])
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_LINE_KEEP_SPEED")
        self.assertEqual(set(body["tests"]),{ABI})
        self.assertNotIn("TV_ACCEPTANCE_CASE_START A02",out)

    def test_partial_and_tight_budget_do_not_manufacture_coverage(self):
        for low,case in ((False,"P07_SPEED"),(True,None)):
            events,failed,body,out=self.verify(low=low,fail=case)
            expected=list(GROUP if low else (case,))
            self.assertEqual(failed,expected)
            self.assertEqual(body["final"],"INCOMPLETE")
            self.assertEqual(events[-1],"OWNED_APK_REMOVED")
            self.assertLessEqual(len(CI["encode"](body)),8192)
            if low:self.assertFalse(any(a in events for a in GROUP))

    def test_exact_attempt_selector_no_other_marker_mode_or_scope(self):
        self.assertTrue(LANE["tv_regression_marker"](MODE))
        self.assertFalse(LANE["xray_probe_marker"](MODE))
        for node in (MODE.replace(b"20261218",b"20261318"),MODE[:-1],MODE+b"x\n",
                     MODE.replace(b"-01",b"-00"),MODE.replace(b"full",b"synthetic-media")):
            self.assertFalse(LANE["tv_regression_marker"](node))
        y=(PROJECT/".github/workflows/fingmi593-tv-test.yml").read_text()
        self.assertEqual(y.count("av1-ab|stock-detail|av1-control|continuity"),2)
        self.assertEqual(y.count("scope=tv-continuity'"),1)
        self.assertIn('test "$GITHUB_RUN_ATTEMPT" = 1',y)
        self.assertIn('bash scripts/xray-android-repro/check-tv.sh --stage-package',y)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp); (folder/".ac").mkdir()
            tag=folder/".ac/fingmi593-tv-test"
            tag.write_bytes(MODE)
            self.assertTrue(LANE["tv_continuity"](folder))
            self.assertFalse(LANE["tv_stock_detail"](folder))
            self.assertFalse(LANE["tv_av1_control"](folder))
            self.assertEqual(LANE["select_mode"](folder),"full")
        self.assertEqual(CI["case_order"](28),("A02","P04_RTSP","P04_RTSPT","P05_H264_GRID_EXO",
              "P05_AV1_GRID_EXO","P05_H264_GRID_MPV","P05_AV1_GRID_MPV"))

    def test_live_line_private_timestamp_cannot_parse_as_speed_or_readback(self):
        prefix="INSTRUMENTATION_STATUS: probe="
        tail="\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
        def see(mode,mark):
            return MEDIA["parse_control_output"](mode,SimpleNamespace(stdout=prefix+mark+tail,returncode=0))
        self.assertEqual(see("LIVE_LINE_SELECT","LIVE_LINE_PRIVATE;90014").guest_ms,90014)
        self.assertTrue(see("LIVE_LINE_READ","LIVE_LINE_ALTERNATE_LABEL"))
        for mode,mark in (("LIVE_LINE_SELECT","LIVE_LINE_ALTERNATE_LABEL"),("LIVE_LINE_SELECT","SPEED_PRIVATE;90014"),
                          ("SPEED_TOGGLE","LIVE_LINE_PRIVATE;90014"),("LIVE_LINE_READ","LIVE_LINE_PRIVATE;90014")):
            self.assertFalse(see(mode,mark))

if __name__=="__main__":
    unittest.main(verbosity=2)
