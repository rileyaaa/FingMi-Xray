"""Check the private one-case package/selector and finite receipt without Android."""
import ast
from contextlib import contextmanager,redirect_stdout
import io
import os
from pathlib import Path
import runpy
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
MS=HERE.parent
W=runpy.run_path(str(HERE/"test-guide-scoped-wiring.py"))
CI=W["CI"]; D=W["D"]; ABI=W["ABI"]; PIN=W["SHA"]; WHO=W["WHO"]
VERSION=CI["GUIDE_LATE_ONLY_VERSION"]
CASE=D["CASES"][1]; STALE=D["CASES"][0]

class Scope(W["Wire"]):
    # Independently exercise the old v55 compatibility as well.
    def test_new_selector_accepts_only_first_attempt_and_old_scope_is_distinct(self):
        scope=W["static_functions"]({"tv_regression_mode","regression_version"})
        with TemporaryDirectory(prefix="guide-one-lane-") as tmp:
            root=Path(tmp); src=root/"scripts/media-source";src.mkdir(parents=True)
            scope["__file__"]=str(src/"tv-emulator-test.py")
            shutil.copyfile(MS/"tv-ci-lane.py",src/"tv-ci-lane.py")
            out=root/"out"
            selector=next(b for b in W["blocks"]() if 'printf \x27mode=%s\\n\x27' in b)
            self.marker(root,"tv-live-guide-late")
            self.assertEqual(scope["regression_version"]("full"),CI["GUIDE_SAME_STATION_VERSION"])
            self.assertTrue(W["LANES"]["tv_stock_with_helper_pack"](root))
            self.assertFalse(W["LANES"]["tv_stock_only_pack"](root))
            self.assertFalse(W["LANES"]["xray_probe"](root))
            for attempt in ("1","2"):
                out.write_text("")
                result=subprocess.run(["bash","-c",selector],cwd=root,
                    env={**os.environ,"GITHUB_OUTPUT":str(out),"GITHUB_RUN_ATTEMPT":attempt},
                    capture_output=True,text=True,timeout=5)
                if attempt=="1":
                    self.assertEqual(result.returncode,0,result.stderr)
                    self.assertEqual(out.read_text().splitlines(),["local_sources=true","mode=full"])
                else:self.assertNotEqual(result.returncode,0)
            self.marker(root,"tv-live-guide-lifetime")
            self.assertEqual(scope["regression_version"]("full"),CI["GUIDE_LOGO_RENDER_VERSION"])
            self.assertEqual(VERSION,59)
            self.marker(root,"tv-live-guide-late-other")
            self.assertFalse(W["LANES"]["tv_regression"](root))

    def test_one_runtime_and_one_package_route_no_fallback(self):
        code=ast.parse((MS/"tv-emulator-test.py").read_text())
        fn=next(n for n in code.body if isinstance(n,ast.FunctionDef) and n.name=="isolated")
        branch=[n for n in ast.walk(fn) if isinstance(n,ast.If) and isinstance(n.test,ast.Name) and n.test.id=="guide_late_only"]
        self.assertEqual(len(branch),1)
        self.assertEqual(len(branch[0].body),3)
        body=ast.unparse(ast.Module(body=branch[0].body,type_ignores=[]))
        self.assertIn("late_only=True",body);self.assertIn("local_apk, abi, local_pin",body)
        self.assertIn("guide-acceptance.py",body)
        for other in ("xray[","media_batch(","import_batch[","local_batch[","pins[abi]"):
            self.assertNotIn(other,body)
        for label in ("--package-guava","tv-test-apk.py assemble-l04"):
            step=next(b for b in W["blocks"]() if label in b)
            self.assertIn("live-guide-late",step)

    def launch(self,folder,deadline,kind="positive",*,expected=PIN,version=VERSION):
        class Stop(ValueError):pass
        r=CI["Receipt"](folder/"checkpoint",WHO)
        r.start(regression=True,guide_late_only=version==VERSION,guide_lifetime=version!=VERSION)
        for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(stage)
        calls=[];active=[]
        def install(abi,apk,sha):
            self.assertEqual((abi,sha),(ABI,PIN));calls.append("install");active.append(True)
        def adb(*args,**kw):
            self.assertEqual(args,("uninstall",D["APP"]));calls.append("uninstall");active.clear()
            return "Success"
        def shell(*args,**kw):
            self.assertEqual(args,("pm","list","packages",D["APP"]))
            return "package:"+D["APP"] if active else ""
        @contextmanager
        def dummy_gateway(runner,*args):yield runner
        @contextmanager
        def helper(*args):yield lambda *a:True
        def late(*args,**kwargs):
            self.assertIs(kwargs["timed_witness"],True);calls.append("late")
            args[-1]("OLD_BODY_FINISHED_B_RETAINED" if kind=="positive" else "OLD_CONNECTION_CLOSED_B_RETAINED")
            return True
        C=D["batch"];ns=C.__globals__;d=ns["drive"]
        stock={"clean_handoff":lambda *a:True,"fresh":lambda *a:True,"line_gateway":dummy_gateway,
               "same_install":lambda sh,sha:sha==PIN}
        def scripts(_,name):
            self.assertNotEqual(name,"tv-ci-guide-cross-day.py")
            return stock if name=="tv-ci-local-sources.py" else {}
        def run(path):
            self.assertEqual(Path(path).name,"guide-late-live.py")
            return {"run":late,"live_scoped_window":lambda tv,act:None}
        inject={"script":scripts,"drive":lambda *a,**k:d(*a,**k,clock=lambda:1000.,sleep=lambda _:None)}
        with patch.dict(ns,inject),patch.object(ns["socket"],"if_nameindex",lambda:[(1,"lo")]),patch.object(ns["runpy"],"run_path",side_effect=run),redirect_stdout(io.StringIO()):
            report=C(CI,{"PACKAGE":"synthetic-ui","helper":helper},{"shell":shell,"adb":adb,"package_info":install,"Stop":Stop},
                     r,MS/"arm64-v8a.apk",ABI,expected,MS,deadline,late_only=True)
        self.assertFalse(active)
        r.finish()
        return r,calls,report

    def test_new_mode_one_actual_dispatch_only_after_exact_package_and_valid_phase(self):
        with TemporaryDirectory(prefix="guide-one-positive-") as tmp:
            p=Path(tmp);r,calls,report=self.launch(p,1800.)
            self.assertEqual((calls,report),(["install","late","uninstall"],[]))
            self.assertEqual(CI["case_order"](VERSION),(CASE,))
            self.assertEqual(tuple(r.load()["tests"][ABI]["cases"]),(CASE,))
            result=r.export(p/"deliverable","success")
            self.assertEqual(result["final"],"VERIFIED_TV_ARM64_GUIDE_LATE_ONLY")
            self.assertEqual([v.name for v in (p/"deliverable").iterdir()],["receipt.json"])
            self.assertLess((p/"deliverable/receipt.json").stat().st_size,8192)

    def test_low_budget_and_closed_peer_do_not_count_or_retry(self):
        for deadline,kind,calls,code in ((1200.,"positive",["install","uninstall"],"NOT_RUN"),
                                         (1800.,"peer_closed",["install","late","uninstall"],"ASSERTION_NOT_MET")):
            with self.subTest(kind=kind),TemporaryDirectory(prefix="guide-one-refused-") as tmp:
                p=Path(tmp);r,logged,report=self.launch(p,deadline,kind)
                self.assertEqual((logged,report),(calls,[CASE]))
                self.assertEqual(r.load()["tests"][ABI]["cases"],{CASE:code})
                self.assertEqual(r.load()["final"],"INCOMPLETE")

    def test_old_envelope_and_wrong_hash_do_not_substitute_for_v59(self):
        for kwargs in ({"version":55},{"expected":"bad"}):
            with self.subTest(kwargs=kwargs),TemporaryDirectory(prefix="guide-one-bad-") as tmp:
                with self.assertRaisesRegex(ValueError,"^GUIDE_BATCH_SCOPE$"):
                    self.launch(Path(tmp),1800.,**kwargs)

if __name__=="__main__":unittest.main(verbosity=2)
