"""Exact existing stock runner and receipt prove v96 doesn't enter another lane."""
import ast,hashlib,runpy,subprocess,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

D=Path(__file__).resolve().parent;M=D.parent
CI=runpy.run_path(str(M/"tv-ci-receipt.py"))
TV=runpy.run_path(str(M/"tv-emulator-test.py"))
B=runpy.run_path(str(D/"bridge.py"))
ABI,CASE=B["ABI"], B["CASE"]
WHO={"run":"528811","attempt":"1","source":"9"*40,"job":"android-test"}
APK="arm64-v8a.apk";LEAF="/data/app/~~synthetic/locally-made/base.apk"
PAYLOAD=b"for tests, this is not an apk"; PIN=hashlib.sha256(PAYLOAD).hexdigest()

class Cases(unittest.TestCase):
    def test_marker_is_existing_stock_pack_and_unchanged_workflow_shell_syntax(self):
        with tempfile.TemporaryDirectory() as d:
            project=Path(d);(project/".ac").mkdir()
            (project/".ac/fingmi593-tv-test").write_text("mode=full\nscope=tv-settings-prefs\nrun=20261222t052100z-01\n")
            L=TV["LANES"]
            self.assertTrue(L["tv_stock_only_pack"](project)); self.assertFalse(L["tv_stock_with_helper_pack"](project))
            self.assertFalse(L["xray_probe"](project))
            # Actual selector function normally reads its own checkout's
            # existing doorbell; supply a private fake path and no asset.
            self.assertTrue(L["tv_settings_prefs"](project))
        w=(M.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()
        self.assertEqual(w.count("uses: actions/upload-artifact@"),1)
        self.assertEqual(w.count("path: ${{ runner.temp }}/tv-synth-export/receipt.json"),1)
        self.assertEqual(w.count("scope=tv-settings-prefs"),1)
        self.assertTrue(w.startswith('name: TV 593 isolated Android test (no release)\n"on":\n  push:\n    branches: [FingMi-Xray_5.9.3-clean]\n    paths: [\'.ac/fingmi593-tv-test\']\npermissions:\n  contents: read\n'))
        import re,textwrap
        blocks=re.findall(r"(?m)^        run: \|\n((?:^          [^\n]*\n|^\n)+)",w)
        self.assertGreaterEqual(len(blocks),8)
        for shell in blocks:
            q=subprocess.run(["/usr/bin/bash","-n"],input=textwrap.dedent(shell),check=True,capture_output=True,text=True,timeout=3)
            self.assertEqual(q.stderr,"")
        known=ast.parse((M/"tv-emulator-test.py").read_text())
        prefs=next(n for n in ast.walk(known) if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=="prefs_only" for x in n.targets))
        self.assertIn("A06_INCOGNITO_VERSION",ast.unparse(prefs))
    def admit(self,issue):
        d={"v":96,"phase":"ANDROID_READY","final":None,"identity":dict(WHO),
            "tests":{ABI:{"install":"VERIFIED","apk_sha256":PIN,"cases":{CASE:"STARTED"},"proof":{}}}}
        touched=[]
        who=d["identity"]
        if issue=="attempt":who["attempt"]="2"
        if issue=="slot":d["tests"][ABI]["cases"]={"A06_UA_OUTBOUND_VIEW":"STARTED"}
        if issue=="prior":d["tests"][ABI]["proof"][CASE]=["wrong"]
        if issue=="record pin":d["tests"][ABI]["apk_sha256"]="1"*64
        def sh(*args,timeout):
            touched.append(args)
            if args[0]=="getprop":
                ret=B["PLATFORM"][B["SDK"].index(args[1])]
                return "28" if issue=="API" and args[1]==B["SDK"][0] else ret
            if args[0]=="pm":return "package:"+("/data/app/../base.apk" if issue=="path" else LEAF)
            if args[0]=="sha256sum":return ("2"*64 if issue=="bytes" else PIN)+"  "+LEAF
            if args[0]=="pidof":return "1007"
            raise AssertionError(args)
        def run():
            return B["admitted"](CI,{"PKG":TV["PKG"],"shell":sh},NS(who=who,load=lambda:d),
                "armeabi-v7a" if issue=="ABI" else ABI,PIN,95 if issue=="version" else 96,
                825. if issue=="budget" else 940.,clock=lambda:0.,
                interfaces=lambda:[(1,"lo"),(2,"eth0")] if issue=="network" else [(1,"lo")])
        return run,touched
    def test_identity_precedes_any_device_write(self):
        p,t=self.admit("")
        self.assertEqual(p(),"1007")
        self.assertEqual(len(t),7)
        for issue,tag in (("attempt","STOCK_SCOPE"),("ABI","STOCK_SCOPE"),("version","STOCK_SCOPE"),
             ("slot","STOCK_SCOPE"),("prior","STOCK_SCOPE"),("record pin","STOCK_SCOPE"),
             ("network","STOCK_SCOPE"),("budget","STOCK_TIME"),("API","PLATFORM"),
             ("path","STOCK_PACKAGE_PATH"),("bytes","STOCK_PACKAGE_HASH")):
            with self.subTest(issue=issue):
                p,t=self.admit(issue)
                with self.assertRaisesRegex(ValueError,"^A06_INCOGNITO_"+tag+"$"):p()
                if tag in {"STOCK_SCOPE","STOCK_TIME"}:self.assertEqual(t,[])

    def stock_batch(self,kind):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);file=root/APK;file.write_bytes(PAYLOAD);p=CI["Receipt"](root/"held",WHO)
            p.start(regression=True,a06_incognito=True)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):p.advance(phase)
            names=[];touch=[];phase=CI["A06_INCOGNITO_STEPS"][CASE];clock=1000.
            def shell(*cmd,timeout=0,check=True):
                touch.append(cmd)
                if cmd==("dumpsys","activity","lastanr"):return ""
                if cmd==("pm","clear",TV["PKG"]):return "Success"
                raise AssertionError(cmd)
            def adb(*cmd,timeout=0,check=True):
                touch.append(cmd)
                if cmd==("uninstall",TV["PKG"]):return "Success"
                if cmd[0]=="logcat":return ""
                raise AssertionError(cmd)
            def pkg(a,x,sha):
                self.assertEqual((a,x.name,sha),(ABI,APK,PIN));self.assertEqual(x.read_bytes(),PAYLOAD)
            def start():names.append("HOME")
            def run(backend,tv,rc,**kw):
                self.assertIs(backend,CI);self.assertIs(rc,p)
                self.assertEqual((kw["abi"],kw["apk_sha"],kw["version"]),(ABI,PIN,96))
                self.assertEqual(kw["media"],"checked-synthetic-fixture placeholder")
                names.append("ONLY_NORMAL_CASE")
                for label in phase[:1] if kind=="partial" else phase:
                    p.local_phase(ABI,CASE,label);kw["observer"](label)
                return kind=="pass"
            def dispatch(path):
                q=Path(path).name
                if q=="bridge.py":return {"run":run}
                if q=="long-play.py":return {"sealed":lambda:"checked-synthetic-fixture placeholder"}
                raise AssertionError("unexpected module: "+q)
            with patch.dict(TV["batch"].__globals__,CI=CI,REPORT=p,shell=shell,adb=adb,
                            package_info=pkg,start=start),patch.object(runpy,"run_path",dispatch),                  patch.object(time,"monotonic",lambda:clock):
                result=TV["batch"](ABI,file,root,PIN,regression=(None,clock+(830 if kind=="budget" else 930)))
            p.finish()
            rc=p.export(root/"public","success")
            row=rc["tests"][ABI];self.assertEqual(row["apk_sha256"],PIN)
            self.assertEqual(tuple(f.name for f in (root/"public").iterdir()),("receipt.json",))
            self.assertLess((root/"public/receipt.json").stat().st_size,8193)
            self.assertEqual(touch[-1],("uninstall",TV["PKG"]))
            if kind=="pass":
                self.assertEqual((result,row["cases"],names),([], {CASE:"VERIFIED"},["HOME","ONLY_NORMAL_CASE"]))
                self.assertEqual(tuple(row["proof"][CASE]),phase)
            elif kind=="budget":
                self.assertEqual((result,row["cases"],row["proof"],names),([CASE],{CASE:"NOT_RUN"},{},[]))
            else:
                self.assertEqual((result,row["cases"]),([CASE],{CASE:"ASSERTION_NOT_MET"}))
                self.assertEqual(tuple(row["proof"][CASE]),phase[:1])
            self.assertEqual(CI["complete"](rc),kind=="pass")
    def test_existing_batch_one_case_and_no_false_complete(self):
        for kind in ("pass","partial","budget"):
            with self.subTest(kind=kind):self.stock_batch(kind)

if __name__=="__main__":unittest.main(verbosity=2)
