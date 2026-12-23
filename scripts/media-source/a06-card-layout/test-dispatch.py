"""Actual v102 receipt and isolated one-case runner at an explicitly fake ADB boundary."""
import hashlib,io,re,runpy,subprocess,tempfile,textwrap,time,unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

D=Path(__file__).resolve().parent
M=D.parent
C=runpy.run_path(str(M/"tv-ci-receipt.py"))
T=runpy.run_path(str(M/"tv-emulator-test.py"))
J=runpy.run_path(str(D/"stock-layout-journey.py"))
V=102;ABI="arm64-v8a";CASE=J["CASE"]; P=J["PHASES"]
WHO={"run":"935713","attempt":"1","source":"a"*40,"job":"android-test"}
PAY=b"not an APK; SDK-free test of the stock-only dispatcher"
PIN=hashlib.sha256(PAY).hexdigest()

class Verify(unittest.TestCase):
    def test_exact_existing_marker_is_stock_only_with_new_evidence_version(self):
        reg=T["regression_version"]
        self.assertEqual((C["A06_CARD_LAYOUT_VERSION"],C["case_order"](V),C["expected_abis"](V),C["A06_CARD_LAYOUT_STEPS"]),
                         (V,(CASE,),(ABI,),{CASE:P}))
        self.assertEqual(C["case_order"](99),("A06_WALLPAPER_ROLLBACK",))
        with tempfile.TemporaryDirectory() as n:
            p=Path(n);(p/".ac").mkdir()
            (p/".ac/fingmi593-tv-test").write_bytes(b"mode=full\nscope=tv-settings-prefs\nrun=20261222t190000z-01\n")
            l=T["LANES"]
            self.assertTrue(l["tv_stock_only_pack"](p)); self.assertFalse(l["tv_stock_with_helper_pack"](p))
            with patch.dict(reg.__globals__,__file__=str(p/"scripts/media-source/tv-emulator-test.py")):
                self.assertEqual(reg("full"),111)
        workflow=M.parents[1]/".github/workflows/fingmi593-tv-test.yml"
        import hashlib
        b=workflow.read_bytes()
        self.assertEqual(hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest(),"c453d989f1d4c0c53602dffc535d04edd2ebbfd7")
        self.assertEqual(b.count(b"uses: actions/upload-artifact@"),1)
        self.assertEqual(b.count(b"path: ${{ runner.temp }}/tv-synth-export/receipt.json"),1)
        for block in re.findall(r"(?m)^        run: \|\n((?:^          [^\n]*\n|^\n)+)",b.decode()):
            proc=subprocess.run(["/usr/bin/bash","-n"],input=textwrap.dedent(block),check=True,capture_output=True,text=True,timeout=3)
            self.assertEqual(proc.stderr,"")
    def test_receipt_disallows_other_selectors_order_and_abi(self):
        with tempfile.TemporaryDirectory() as n:
            h=Path(n)
            for kwargs in ({"a06_card_layout":True},{"regression":True,"a06_card_layout":True,"a06_wall":True},
                           {"regression":True,"a06_card_layout":True,"v02_filters":True}):
                with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):
                    C["Receipt"](h/"invalid",WHO).start(**kwargs)
            r=C["Receipt"](h/"r",WHO);r.start(regression=True,a06_card_layout=True)
            for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(step)
            with self.assertRaises((KeyError,ValueError)):r.install("armeabi-v7a","STARTED")
            with self.assertRaises(ValueError):r.local_phase(ABI,CASE,P[0])
            r.install(ABI,"STARTED");r.install(ABI,"VERIFIED",apk_sha256=PIN);r.case(ABI,CASE,"STARTED")
            for invalid in (P[1],"A06_WALL_ANIMATED_ORIGINAL","SECRET_NOT_A_FIXED_LABEL"):
                with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                    r.local_phase(ABI,CASE,invalid)
            r.local_phase(ABI,CASE,P[0])
            with self.assertRaises(ValueError):r.case(ABI,CASE,"VERIFIED")

    def batch(self,which):
        with tempfile.TemporaryDirectory() as n:
            h=Path(n);apk=h/"arm64-v8a.apk";apk.write_bytes(PAY)
            q=C["Receipt"](h/"private",WHO);q.start(regression=True,a06_card_layout=True)
            for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):q.advance(step)
            flow=[];commands=[];now=1000.
            def shell(*args,timeout=0,check=True):
                commands.append(args)
                if args==("dumpsys","activity","lastanr"):return ""
                if args==("pm","clear",T["PKG"]):return "Success"
                raise AssertionError(args)
            def adb(*args,timeout=0,check=True):
                commands.append(args)
                if args==("uninstall",T["PKG"]):return "Success"
                if args in (("logcat","-d","-b","crash"),("logcat","-b","crash","-c")):return ""
                raise AssertionError(args)
            def pkg(abi,path,sha):
                self.assertEqual((abi,path,sha,path.read_bytes()),(ABI,apk,PIN,PAY));flow.append("STOCK")
            def run(root,tv,approval,*,pin,report,deadline,warm_offline):
                self.assertIs(warm_offline,True)
                self.assertEqual((root,approval,pin),(M,(CASE,ABI,30,"1",WHO["source"],True),PIN))
                self.assertGreaterEqual(deadline-now,865.)
                self.assertEqual(q.load()["tests"][ABI]["cases"],{CASE:"STARTED"})
                flow.append("ONLY_NEW_CARD_CASE")
                report(P[0])
                if which=="partial":raise ValueError("A06_LAYOUT_FRESH_CATALOGUE")
                report(P[1]);report(P[2])
                return "untrusted output" if which=="bad_final" else P[-1]
            def dispatch(path):
                self.assertEqual(Path(path),D/"bridge.py")
                return {"run":run,"CASE":CASE,"PHASES":P}
            with patch.dict(T["batch"].__globals__,CI=C,REPORT=q,shell=shell,adb=adb,package_info=pkg,
                 start=lambda:flow.append("HOME")),patch.object(runpy,"run_path",dispatch),patch.object(time,"monotonic",lambda:now),redirect_stdout(io.StringIO()):
                out=T["batch"](ABI,apk,h,PIN,regression=(None,now+(895. if which=="budget" else 1115.)))
            q.finish()
            body=q.export(h/"public","success" if which=="pass" else "failure")
            row=body["tests"][ABI]
            self.assertEqual(row["apk_sha256"],PIN)
            self.assertEqual(tuple(f.name for f in (h/"public").iterdir()),("receipt.json",))
            size=(h/"public/receipt.json").stat().st_size;self.assertLessEqual(size,8192)
            self.assertEqual(commands[-1],("uninstall",T["PKG"]))
            code={"pass":"VERIFIED","partial":"ASSERTION_NOT_MET","bad_final":"ASSERTION_NOT_MET","budget":"NOT_RUN"}[which]
            self.assertEqual(row["cases"],{CASE:code})
            self.assertEqual(flow,["STOCK"]+([] if which=="budget" else ["HOME","ONLY_NEW_CARD_CASE"]))
            self.assertEqual(tuple(row["proof"].get(CASE,[])),P[:{"pass":4,"partial":1,"bad_final":3,"budget":0}[which]])
            self.assertEqual(C["complete"](body),which=="pass")
            self.assertEqual(out,[] if which=="pass" else [CASE])
            if which=="pass":print("A06_FAKE_V102_RECEIPT_BYTES",size)
    def test_only_selected_case_and_scoped_cleanup(self):
        for which in ("pass","partial","bad_final","budget"):
            with self.subTest(which=which):self.batch(which)
    def test_owned_pair_reread_retains_strict_numbers_and_budget(self):
        import sys
        result=subprocess.run((sys.executable,"-I","-B",str(D/"test-settled-pair.py")),
            capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,(result.stdout+result.stderr)[-1800:])
        self.assertIn("A06_EXACT_PAIR_CONTRAST 17/17",result.stdout)
        print("A06_EXACT_PAIR_CONTRAST 17/17; host only",flush=True)
if __name__=="__main__":
    AvdProfileTests=runpy.run_path(str(D/"test-avd-profile.py"))["ProfileTests"]
    CategoryDispatch=runpy.run_path(str(D/"test-category-dispatch.py"))["CategoryDispatch"]
    unittest.main(verbosity=2)
