"""One standard TV settings lane, real receipt/dispatch with a fake Android edge."""
import ast,hashlib,re,runpy,subprocess,tempfile,textwrap,time,unittest
from pathlib import Path
from unittest.mock import patch
D=Path(__file__).resolve().parent; M=D.parent
CI=runpy.run_path(str(M/"tv-ci-receipt.py"))
TV=runpy.run_path(str(M/"tv-emulator-test.py"))
W=runpy.run_path(str(D/"wall-hosted.py"))
ABI,CASE=W["ABI"],W["CASE"]
WHO={"run":"588193","attempt":"1","source":"1"*40,"job":"android-test"}
STEPS=W["J"]["STEPS"]
PAYLOAD=b"not an Android APK; only a test for runner dispatch"
PIN=hashlib.sha256(PAYLOAD).hexdigest()

class Checks(unittest.TestCase):
 def test_existing_exact_marker_remains_stock_only(self):
    reg=TV["regression_version"]
    self.assertEqual(CI["A06_WALL_STEPS"],{CASE:STEPS})
    self.assertEqual(CI["A06_INCOGNITO_VERSION"],96)
    self.assertEqual(CI["expected_abis"](99),(ABI,))
    with tempfile.TemporaryDirectory() as t:
     p=Path(t);(p/".ac").mkdir()
     f=p/".ac/fingmi593-tv-test"
     f.write_bytes(b"mode=full\nscope=tv-settings-prefs\nrun=20261222t071400z-01\n")
     lanes=TV["LANES"]
     self.assertTrue(lanes["tv_stock_only_pack"](p))
     self.assertFalse(lanes["tv_stock_with_helper_pack"](p))
     self.assertFalse(lanes["xray_probe"](p))
     # Swap only the path holding the already approved marker.
     with patch.dict(reg.__globals__,__file__=str(p/"scripts/media-source/tv-emulator-test.py")):
      self.assertEqual(reg("full"),99)
    w=(M.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()
    self.assertEqual(w.count("uses: actions/upload-artifact@"),1)
    self.assertEqual(w.count("path: ${{ runner.temp }}/tv-synth-export/receipt.json"),1)
    self.assertTrue(w.startswith('name: TV 593 isolated Android test (no release)\n"on":\n  push:\n    branches: [FingMi-Xray_5.9.3-clean]\n    paths: [\'.ac/fingmi593-tv-test\']\npermissions:\n  contents: read\n'))
    blocks=re.findall(r"(?m)^        run: \|\n((?:^          [^\n]*\n|^\n)+)",w)
    self.assertGreaterEqual(len(blocks),8)
    for shell in blocks:
     q=subprocess.run(["/usr/bin/bash","-n"],input=textwrap.dedent(shell),check=True,capture_output=True,text=True,timeout=3)
     self.assertEqual(q.stderr,"")
    known=ast.parse((M/"tv-emulator-test.py").read_text())
    prefs=next(n for n in ast.walk(known) if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=="prefs_only" for x in n.targets))
    self.assertIn("A06_WALL_VERSION",ast.unparse(prefs))
    self.assertIn("A06_INCOGNITO_VERSION",ast.unparse(prefs))
    W["J"]["pinned"]()
    for name in W["PIN"]:W["checked_module"](M,name)

 def test_false_evidence_stays_out_of_receipt(self):
    with tempfile.TemporaryDirectory() as t:
     root=Path(t)
     with self.assertRaises(ValueError):
      CI["Receipt"](root/"wrong",WHO).start(a06_wall=True)
     with self.assertRaises(ValueError):
      CI["Receipt"](root/"mixed",WHO).start(regression=True,a06_wall=True,a06_incognito=True)
     p=CI["Receipt"](root/"ok",WHO);p.start(regression=True,a06_wall=True)
     for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):p.advance(phase)
     for a in ("armeabi-v7a","x86_64"):
      with self.subTest(abi=a),self.assertRaises((KeyError,ValueError)):p.install(a,"STARTED")
     with self.assertRaises(ValueError):p.local_phase(ABI,CASE,STEPS[0])
     p.install(ABI,"STARTED");p.install(ABI,"VERIFIED",apk_sha256=PIN)
     p.case(ABI,CASE,"STARTED")
     for forged in ("A06_INCOGNITO_OFF_CONTROL_HISTORY",STEPS[1],"http://excluded.invalid/"):
      with self.subTest(forged=forged),self.assertRaises(ValueError):p.local_phase(ABI,CASE,forged)
     p.local_phase(ABI,CASE,STEPS[0])
     with self.assertRaises(ValueError):p.case(ABI,CASE,"VERIFIED")
     self.assertFalse(CI["complete"](p.load()))

 def stock_batch(self,kind):
    with tempfile.TemporaryDirectory() as t:
     root=Path(t);apk=root/"arm64-v8a.apk";apk.write_bytes(PAYLOAD)
     p=CI["Receipt"](root/"held",WHO);p.start(regression=True,a06_wall=True)
     for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):p.advance(phase)
     names=[]; touched=[];clock=1000.
     def shell(*cmd,timeout=0,check=True):
      touched.append(cmd)
      if cmd==("dumpsys","activity","lastanr"):return ""
      if cmd==("pm","clear",TV["PKG"]):return "Success"
      raise AssertionError("unexpected Android command")
     def adb(*cmd,timeout=0,check=True):
      touched.append(cmd)
      if cmd==("uninstall",TV["PKG"]):return "Success"
      if cmd[0]=="logcat":return ""
      raise AssertionError("unexpected Android command")
     def pkg(abi,path,sha):
      self.assertEqual((abi,path,sha,path.read_bytes()),(ABI,apk,PIN,PAYLOAD))
      names.append("INSTALL")
     def run(ci,tv,receipt,**kw):
      self.assertIs(ci,CI);self.assertIs(receipt,p)
      self.assertEqual((kw["abi"],kw["sha"],kw["version"],kw["root"]),(ABI,PIN,99,M))
      self.assertEqual(receipt.load()["tests"][ABI]["cases"],{CASE:"STARTED"})
      names.append("ONLY_WALLPAPER_CASE")
      for fact in STEPS[:1] if kind=="partial" else STEPS:
       p.local_phase(ABI,CASE,fact);kw["emit"](fact)
      return kind=="pass"
     def dispatch(path):
      self.assertEqual(Path(path),D/"wall-hosted.py")
      return {"run_ready":run,"CASE":CASE}
     with patch.dict(TV["batch"].__globals__, CI=CI, REPORT=p, shell=shell, adb=adb,
                 package_info=pkg,start=lambda:names.append("HOME")),patch.object(runpy,"run_path",dispatch),patch.object(time,"monotonic",lambda:clock):
      result=TV["batch"](ABI,apk,root,PIN,regression=(None,clock+(529 if kind=="budget" else 850)))
     p.finish()
     doc=p.export(root/"public","success")
     row=doc["tests"][ABI]
     self.assertEqual(row["apk_sha256"],PIN)
     self.assertEqual(tuple(f.name for f in (root/"public").iterdir()),("receipt.json",))
     self.assertLessEqual((root/"public/receipt.json").stat().st_size,8192)
     self.assertEqual(touched[-1],("uninstall",TV["PKG"]))
     status={"pass":"VERIFIED","partial":"ASSERTION_NOT_MET","budget":"NOT_RUN"}
     self.assertEqual(row["cases"],{CASE:status[kind]})
     self.assertEqual(names,["INSTALL"]+([] if kind=="budget" else ["HOME","ONLY_WALLPAPER_CASE"]))
     self.assertEqual(row["proof"].get(CASE,[]),list(STEPS[:{"pass":3,"partial":1,"budget":0}[kind]]))
     self.assertEqual(CI["complete"](doc),kind=="pass")
     self.assertEqual(result,[] if kind=="pass" else [CASE])
 def test_complete_partial_and_insufficient_time_are_distinct(self):
    for kind in ("pass","partial","budget"):
     with self.subTest(kind=kind):self.stock_batch(kind)

if __name__=="__main__":unittest.main(verbosity=2)
