"""Actual V02 safe package/receipt gate; stub stock guest only."""
from pathlib import Path
import runpy
import tempfile
import time
import unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE/"acceptance.py"))
C=runpy.run_path(str(HERE.parent/"tv-ci-receipt.py"))
L=runpy.run_path(str(HERE.parent/"tv-ci-lane.py"))
WHO={"run":"88","attempt":"1","job":"android-test","source":"f"*40}
CASE="V02_FILTER"
ABI="arm64-v8a"
APP="/data/app/~~ownedonly/fake593/base.apk"
SHA="e"*64
ORDER=A["ORDER"]

class Scope(unittest.TestCase):
    def setUp(self):
        f=tempfile.TemporaryDirectory();self.addCleanup(f.cleanup)
        self.d=Path(f.name);self.r=C["Receipt"](self.d/"receipt",WHO)
        self.r.start(regression=True,v02_filters=True)
        for x in ("RUNNER_READY","AVD_READY","ANDROID_READY"):self.r.advance(x)
        self.r.install(ABI,"STARTED");self.r.install(ABI,"VERIFIED",apk_sha256=SHA)
        self.r.case(ABI,CASE,"STARTED")
        self.input=[]
        self.digest=SHA
    def shell(self,*a,**k):
        self.input.append(a)
        if a==("pm","path","com.fongmi.android.tv"):return "package:"+APP
        self.assertEqual(a,("sha256sum",APP))
        return self.digest+"  "+APP
    def plan(self,seconds=950):
        return A["plan"](C,{"shell":self.shell},{},{},self.r,abi=ABI,expected=SHA,deadline=time.monotonic()+seconds)
    def test_single_stock_case_and_all_order_steps(self):
        def guest(_run,_storage,_vod,scope,step,*,deadline):
            self.assertEqual(scope,(CASE,ABI,30,"1",True,True))
            for s in ORDER:step(s)
            return True
        with patch.dict(A["G"],run=guest):self.assertIs(self.plan(),True)
        self.r.case(ABI,CASE,"VERIFIED");self.r.finish()
        d=self.r.load()
        self.assertEqual(d["final"],"VERIFIED_TV_ARM64_CATEGORY_FILTERS")
        self.assertEqual(d["tests"][ABI]["proof"][CASE],list(ORDER))
        self.assertEqual(tuple(d["tests"][ABI]["cases"]),(CASE,))
        self.assertLess(len(C["encode"](d)),8192)
    def test_early_body_only_never_claims_six_steps_and_bad_pin_stops(self):
        p=lambda *_a,**_k:self.fail("bad stock unexpectedly reached guest")
        with patch.dict(A["G"],run=p):
            self.digest="b"*64
            with self.assertRaisesRegex(ValueError,"CURRENT_APK_DIGEST"):self.plan()
        self.digest=SHA
        def guest(_r,_s,_v,_p,step,**_k):
            step("INITIAL_EMPTY")
            raise ValueError("V02_LOCAL_EMPTY_FILTER_UNREACHABLE")
        with patch.dict(A["G"],run=guest),self.assertRaisesRegex(ValueError,"FILTER_UNREACHABLE"):self.plan()
        row=self.r.load()["tests"][ABI]
        self.assertEqual(row["proof"][CASE],["INITIAL_EMPTY"])
        with self.assertRaises(ValueError):self.r.case(ABI,CASE,"VERIFIED")
    def test_short_and_mixed_scope_do_nothing(self):
        with patch.dict(A["G"],run=lambda *_a,**_k:self.fail("low time")):
            self.assertIs(self.plan(720),False)
        self.assertEqual(self.input,[])
        with self.assertRaises(ValueError):C["Receipt"](self.d/"unsafe",WHO).start(regression=True,v02_filters=True,p10_only=True)
    def test_no_armv7_install_or_external_playback_lane(self):
        m=self.d/".ac";m.mkdir();(m/"fingmi593-tv-test").write_text("mode=full\nscope=tv-category-filters\nrun=20261219t012100z-01\n")
        self.assertTrue(L["tv_category_filters"](self.d))
        self.assertTrue(L["tv_stock_only_pack"](self.d))
        self.assertFalse(L["tv_external_search"](self.d))
        self.assertFalse(L["tv_settings_prefs"](self.d))
        self.assertFalse(L["xray_probe"](self.d))
        self.assertEqual(C["expected_abis"](45),(ABI,))
        self.assertEqual(C["case_order"](45),(CASE,))


class RealBatch(unittest.TestCase):
    def test_real_dispatch_before_and_after_admission_identity(self):
        raw=runpy.run_path
        def shared(path):
            if Path(path).name in ("tv-ci-media.py","tv-ci-cue.py","tv-ci-media-assets.py"):return {}
            return raw(path)
        with patch.object(runpy,"run_path",shared):
            tv=shared(str(HERE.parent/"tv-emulator-test.py"))
        for mode,budget in (("good",970.),("short",780.),("wrong",970.)):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory(prefix="v02-stock-dispatch-") as d:
                d=Path(d);calls=[];watch={};r=C["Receipt"](d/"receipt",WHO)
                r.start(regression=True,v02_filters=True)
                for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
                def execute(path):
                    f=Path(path)
                    if f==HERE/"acceptance.py":return A
                    if f.name in ("tv-ci-source-storage.py","tv-ci-vod.py"):return {}
                    self.fail("batch invited a different test")
                def shell(*a,**_):
                    calls.append(a)
                    if a==("dumpsys","activity","lastanr"):return ""
                    if a==("pm","clear",tv["PKG"]):return "Success"
                    if a==("pm","path",tv["PKG"]):return "package:"+APP
                    if a==("sha256sum",APP):return (SHA if mode!="wrong" else "b"*64)+"  "+APP
                    self.fail(f"unexpected shell {a[0]}")
                def adb(*a,**_):
                    calls.append(a)
                    if a==("uninstall",tv["PKG"]):return "Success"
                    if a[:2] in (("logcat","-b"),("logcat","-d")):return ""
                    self.fail(f"unexpected ADB {a[0]}")
                def pack(abi,apk,expected):
                    self.assertEqual((abi,apk.name,expected),(ABI,"synthetic.apk",SHA));calls.append(("PACKAGE_CHECKED",))
                def start():
                    calls.append(("OWNED_START",));return "613"
                def guest(_t,_s,_v,facts,report,**_):
                    self.assertEqual(facts,(CASE,ABI,30,"1",True,True))
                    calls.append(("V02_ONLY",))
                    for mark in ORDER:report(mark)
                    return True
                with patch.dict(tv["batch"].__globals__,REPORT=r,adb=adb,shell=shell,start=start,package_info=pack), \
                        patch.object(tv["runpy"],"run_path",execute),patch.dict(A["G"],run=guest):
                    status=tv["batch"](ABI,d/"synthetic.apk",d,SHA,regression=(None,time.monotonic()+budget))
                out=r.load()["tests"][ABI]
                self.assertEqual(calls[-1],("uninstall",tv["PKG"]))
                if mode=="good":
                    self.assertEqual(status,[]);self.assertEqual(out["cases"],{CASE:"VERIFIED"})
                    self.assertEqual(out["proof"][CASE],list(ORDER));self.assertIn(("V02_ONLY",),calls)
                elif mode=="short":
                    self.assertEqual(status,[CASE]);self.assertEqual(out["cases"],{CASE:"NOT_RUN"})
                    self.assertFalse(out["proof"]);self.assertNotIn(("OWNED_START",),calls)
                    self.assertNotIn(("pm","clear",tv["PKG"]),calls);self.assertNotIn(("V02_ONLY",),calls)
                else:
                    self.assertEqual(status,[CASE]);self.assertEqual(out["cases"],{CASE:"ASSERTION_NOT_MET"})
                    self.assertFalse(out["proof"]);self.assertNotIn(("V02_ONLY",),calls)

if __name__=="__main__":unittest.main(verbosity=2)
