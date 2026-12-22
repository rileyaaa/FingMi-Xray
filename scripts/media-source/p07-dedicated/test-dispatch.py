"""Wire-level checkpoints of the exact existing P07 selector and stock-only v97 device visit."""
import hashlib,pathlib,runpy,subprocess,tempfile,time,unittest
from unittest.mock import patch
D=pathlib.Path(__file__).resolve().parent;M=D.parent
C=runpy.run_path(str(M/"tv-ci-receipt.py"));TV=runpy.run_path(str(M/"tv-emulator-test.py"))
ABI="arm64-v8a";CASE="P07_DEDICATED_MEDIA_KEYS";WHO={"run":"529700","attempt":"1","source":"1"*40,"job":"android-test"}
APK=f"{ABI}.apk";PAYLOAD=b"Test placeholder, not a signed APK";PIN=hashlib.sha256(PAYLOAD).hexdigest()

class Cases(unittest.TestCase):
    def test_only_exact_existing_role(self):
        with tempfile.TemporaryDirectory() as directory:
            p=pathlib.Path(directory);(p/".ac").mkdir()
            (p/".ac/fingmi593-tv-test").write_text("mode=full\nscope=tv-focused-timebar\nrun=20261222t053700z-01\n")
            L=TV["LANES"]
            self.assertTrue(L["tv_focused_timebar"](p));self.assertFalse(L["tv_stock_with_helper_pack"](p));self.assertTrue(L["tv_stock_only_pack"](p))
            self.assertFalse(L["xray_probe"](p))
            # Same pre-existing P07 marker; it now permits only the original stock APK, no helper.
        self.assertEqual(C["case_order"](67),("P07_FOCUSED_TIMEBAR",))
        self.assertEqual(C["case_order"](97),(CASE,))
        w=(M.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()
        self.assertEqual(w.count("uses: actions/upload-artifact@"),1)
        self.assertEqual(w.count("path: ${{ runner.temp }}/tv-synth-export/receipt.json"),1)
        self.assertTrue(w.startswith('name: TV 593 isolated Android test (no release)\n"on":\n  push:\n    branches: [FingMi-Xray_5.9.3-clean]\n    paths: [\'.ac/fingmi593-tv-test\']\npermissions:\n  contents: read\n'))
        import re,textwrap
        for shell in re.findall(r"(?m)^        run: \|\n((?:^          [^\n]*\n|^\n)+)",w):
            subprocess.run(["/usr/bin/bash","-n"],input=textwrap.dedent(shell),check=True,capture_output=True,text=True,timeout=3)

    def actual_batch(self,verdict):
        with tempfile.TemporaryDirectory() as directory:
            p=pathlib.Path(directory);file=p/APK;file.write_bytes(PAYLOAD)
            rc=C["Receipt"](p/"held",WHO);rc.start(regression=True,p07_dedicated=True)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):rc.advance(phase)
            names=[];calls=[];phases=C["P07_DEDICATED_STEPS"][CASE]
            def sh(*args,timeout=0,check=True):
                calls.append(args)
                if args==("pm","clear",TV["PKG"]):return "Success"
                if args==("dumpsys","activity","lastanr"):return ""
                raise AssertionError(args)
            def adb(*args,timeout=0,check=True):
                calls.append(args)
                if args==("uninstall",TV["PKG"]):return "Success"
                if args[0]=="logcat":return ""
                raise AssertionError(args)
            def pkg(abi,source,sha):
                self.assertEqual((abi,source.name,source.read_bytes(),sha),(ABI,APK,PAYLOAD,PIN))
            def driver(ci,env,report,**kw):
                self.assertEqual((ci["P07_DEDICATED_VERSION"],report.who,kw["abi"],kw["apk_sha"],kw["version"]),(97,WHO,ABI,PIN,97))
                self.assertEqual(env["PKG"],TV["PKG"]);names.append("ONLY_STOCK_DRIVER")
                for x in (phases[:2] if verdict=="partial" else phases):
                    report.local_phase(ABI,CASE,x);kw["emit"](x)
                return verdict!="partial"
            def module(path):
                if pathlib.Path(path).parts[-2:]==("p07-dedicated","stock-driver.py"):return {"run":driver}
                raise AssertionError(path)
            with patch.dict(TV["batch"].__globals__,CI=C,REPORT=rc,shell=sh,adb=adb,
                            start=lambda:names.append("CLEAN_HOME"),package_info=pkg),patch.object(runpy,"run_path",module),patch.object(time,"monotonic",lambda:1000.):
                failed=TV["batch"](ABI,file,p,PIN,regression=(None,1234. if verdict=="budget" else 1600.))
            rc.finish(); body=rc.export(p/"out","success")
            expect={"success":("VERIFIED",phases),"partial":("ASSERTION_NOT_MET",phases[:2]),"budget":("NOT_RUN",())}[verdict]
            row=body["tests"][ABI]
            self.assertEqual(row["cases"],{CASE:expect[0]})
            self.assertEqual(tuple(row["proof"].get(CASE,[])),expect[1])
            self.assertEqual(C["complete"](body),verdict=="success")
            self.assertEqual(failed,[] if verdict=="success" else [CASE])
            self.assertEqual(names,[] if verdict=="budget" else ["CLEAN_HOME","ONLY_STOCK_DRIVER"])
            self.assertEqual(calls[-1],("uninstall",TV["PKG"]))
            self.assertLessEqual((p/"out/receipt.json").stat().st_size,8192)
            self.assertEqual(tuple(f.name for f in (p/"out").iterdir()),("receipt.json",))

    def test_stock_install_no_helper_same_lane_and_prefix(self):
        for case in ("success","partial","budget"):
            with self.subTest(case=case):self.actual_batch(case)

if __name__=="__main__":unittest.main(verbosity=2)
