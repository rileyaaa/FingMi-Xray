"""Use real runner and both receipt schemas, with a synthetic Android boundary only."""
import hashlib
import io
import runpy
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

D=Path(__file__).resolve().parent
M=D.parent
C=runpy.run_path(str(M/"tv-ci-receipt.py"))
T=runpy.run_path(str(M/"tv-emulator-test.py"))
H=runpy.run_path(str(D/"category-hosted.py"))
ABI,CASE,STEPS=H["ABI"],H["CASE"],H["PHASES"]
WHO={"run":"953753","attempt":"1","source":"6"*40,"job":"android-test"}
PLAY=b"synthetic fixed bytes, SDK-free dispatcher only"
PIN=hashlib.sha256(PLAY).hexdigest()

class CategoryDispatch(unittest.TestCase):
    def test_exact_public_case_versions_keep_old_evidence_separate(self):
        self.assertEqual((C["case_order"](111),C["expected_abis"](111),C["SCOPED_STEPS"][111]),
                         ((CASE,),(ABI,),{CASE:STEPS}))
        with tempfile.TemporaryDirectory() as f:
            b=Path(f)
            for bad in (
                {"a06_category_size":True},
                {"regression":True,"a06_category_size":True,"a06_card_layout":True},
                {"regression":True,"a06_category_size":True,"v09_finite_detail":True},
                {"regression":True,"a06_category_size":True,"a07_direct_granted":True},
            ):
                with self.subTest(bad=bad),self.assertRaises(ValueError):
                    C["Receipt"](b/"no",WHO).start(**bad)
            old=C["Receipt"](b/"old",WHO);old.start(regression=True,a06_card_layout=True)
            self.assertEqual(old.load()["v"],102)
            new=C["Receipt"](b/"new",WHO);new.start(regression=True,a06_category_size=True)
            self.assertEqual(new.load()["v"],111)
            for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):new.advance(stage)
            with self.assertRaises((KeyError,ValueError)):new.install("armeabi-v7a","STARTED")
            with self.assertRaises(ValueError):new.local_phase(ABI,CASE,STEPS[0])
            new.install(ABI,"STARTED");new.install(ABI,"VERIFIED",apk_sha256=PIN)
            with self.assertRaises(ValueError):new.case(ABI,C["A06_CARD_LAYOUT_CASES"][0],"STARTED")
            new.case(ABI,CASE,"STARTED")
            for tag in (*STEPS[1:],"UNRECOGNIZED_LABEL"):
                with self.assertRaises(ValueError):new.local_phase(ABI,CASE,tag)

    def batch(self,style):
        with tempfile.TemporaryDirectory() as p:
            home=Path(p);apk=home/"arm64-v8a.apk";apk.write_bytes(PLAY)
            q=C["Receipt"](home/"owned",WHO);q.start(regression=True,a06_category_size=True)
            for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):q.advance(stage)
            action=[];cleanup=[];fake_now=1000.
            def shell(*a,**_):
                if a==("dumpsys","activity","lastanr"):return ""
                if a==("pm","clear",T["PKG"]):return "Success"
                raise AssertionError(a)
            def adb(*a,**_):
                if a==("uninstall",T["PKG"]):
                    cleanup.append(a)
                    return "not removed" if style=="cleanup" else "Success"
                if a in (("logcat","-d","-b","crash"),("logcat","-b","crash","-c")):return ""
                raise AssertionError(a)
            def install(abi,path,pin):
                self.assertEqual((abi,path,pin,path.read_bytes()),(ABI,apk,PIN,PLAY));action.append("INSTALL")
            def hosted(folder,tv,who,*,pin,report,deadline,passive):
                self.assertIs(passive,True)
                self.assertEqual((folder,pin,who),(M,PIN,(CASE,ABI,30,"1",WHO["source"],True)))
                self.assertGreaterEqual(deadline-fake_now,900.)
                self.assertEqual(q.load()["tests"][ABI]["cases"],{CASE:"STARTED"});action.append("CATEGORY")
                report(STEPS[0])
                if style=="partial":raise ValueError("A06_LAYOUT_WMS_LAYOUT_FIELDS_UNWITNESSED")
                for phase in STEPS[1:3]:report(phase)
                return "unrecognized return" if style=="final" else STEPS[-1]
            def only(path):
                self.assertEqual(Path(path),D/"category-hosted.py")
                return {"run":hosted,"CASE":CASE,"PHASES":STEPS}
            with patch.dict(T["batch"].__globals__,CI=C,REPORT=q,adb=adb,shell=shell,package_info=install,
                 start=lambda:action.append("HOME")),patch.object(runpy,"run_path",only),patch.object(time,"monotonic",lambda:fake_now),redirect_stdout(io.StringIO()):
                if style=="cleanup":
                    with self.assertRaisesRegex(T["Stop"],"TEST_UNINSTALL_FAILED"):
                        T["batch"](ABI,apk,home,PIN,regression=(None,fake_now+1119.))
                    q.finish("INCOMPLETE_BATCH")
                else:
                    failed=T["batch"](ABI,apk,home,PIN,regression=(None,fake_now+(905. if style=="time" else 1119.)))
                    self.assertEqual(failed,[] if style=="ok" else [CASE])
                    q.finish()
            data=q.export(home/"public","success" if style=="ok" else "failure")
            self.assertEqual(tuple(f.name for f in (home/"public").iterdir()),("receipt.json",))
            size=(home/"public/receipt.json").stat().st_size
            self.assertLessEqual(size,8192)
            row=data["tests"][ABI]
            self.assertEqual(row["apk_sha256"],PIN)
            self.assertEqual(tuple(row["proof"].get(CASE,[])),STEPS[:{"ok":4,"partial":1,"final":3,"time":0,"cleanup":4}[style]])
            self.assertEqual(data["final"],"VERIFIED_TV_ARM64_CATEGORY_SIZE" if style=="ok" else "INCOMPLETE")
            self.assertEqual(cleanup,[("uninstall",T["PKG"])])
            self.assertEqual(action,["INSTALL"]+([] if style=="time" else ["HOME","CATEGORY"]))
            if style=="ok":print("A06_FAKE_V111_SINGLE_RECEIPT_BYTES",size)

    def test_exclusive_route_cleanup_and_partial_trial(self):
        for style in ("ok","partial","final","time","cleanup"):
            with self.subTest(style=style): self.batch(style)

    def test_real_loopback_at_normal_guest_and_settings_boundary(self):
        p=subprocess.run((sys.executable,"-I","-B",str(D/"test-category-hosted.py")),capture_output=True,text=True,timeout=32)
        self.assertEqual(p.returncode,0,(p.stdout+p.stderr)[-1400:])
        self.assertIn("A06_CATEGORY_HOSTED_ADAPTER_REAL_LOOPBACK 17/17",p.stdout)
        print(p.stdout.strip())
        settle=subprocess.run((sys.executable,"-I","-B",str(D/"test-category-passive-settle.py")),capture_output=True,text=True,timeout=20)
        self.assertEqual(settle.returncode,0,(settle.stdout+settle.stderr)[-1200:])
        self.assertIn("A06_CATEGORY_API30_PASSIVE_LAYOUT_TRANSITION 14/14",settle.stdout)
        print(settle.stdout.strip())
        epoch=subprocess.run((sys.executable,"-I","-B",str(D/"test-category-ready-epoch.py")),capture_output=True,text=True,timeout=10)
        self.assertEqual(epoch.returncode,0,(epoch.stdout+epoch.stderr)[-1200:])
        self.assertIn("A06_CATEGORY_LAYOUT_EPOCH_CONTRAST 18/18",epoch.stdout)
        print(epoch.stdout.strip())

if __name__=="__main__":unittest.main(verbosity=2)
