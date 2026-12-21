"""Verify the v83 TV-only boundaries without installing, signing or touching Android."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest
D=Path(__file__).resolve().parent
BASE=D.parent
L=runpy.run_path(str(BASE/"tv-ci-lane.py"))
C=runpy.run_path(str(BASE/"tv-ci-receipt.py"))
P=runpy.run_path(str(D/"hosted-delete.py"))
ABI="arm64-v8a"
CASE=P["CASE"]
F=P["STEPS"]
WHO={"run":"12345","attempt":"1","source":"b"*40,"job":"android-test"}

class Receipt(unittest.TestCase):
    def test_lane_is_strict(self):
        fmt=b"mode=full\nscope=tv-a04-single-delete\nrun=20261221t000000z-21\n"
        for mark,ok in ((fmt,True),(fmt.replace(b"a04-single-delete",b"home-history-view"),False),
                        (fmt[:-1],False),(fmt+b"\n",False),(fmt.replace(b"-21",b"-00"),False)):
            with self.subTest(ok=ok),TemporaryDirectory() as t:
                path=Path(t);(path/".ac").mkdir();(path/".ac/fingmi593-tv-test").write_bytes(mark)
                self.assertEqual(L["tv_a04_single_delete"](path),ok)
                if ok:
                    self.assertEqual(L["select_mode"](path),"full")
                    self.assertTrue(L["tv_stock_with_helper_pack"](path))
                    self.assertFalse(L["tv_home_history_view"](path))
    def test_apk_and_facts_required_before_completion(self):
        for f,term in ((F,"VERIFIED"),(F[:1],"ASSERTION_NOT_MET")):
            with self.subTest(term=term),TemporaryDirectory() as d:
                p=Path(d);r=C["Receipt"](p/"working",WHO)
                r.start(regression=True,a04_single_delete=True)
                for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(stage)
                r.install(ABI,"STARTED");r.install(ABI,"VERIFIED",apk_sha256="0"*64)
                r.case(ABI,CASE,"STARTED")
                for x in f:r.local_phase(ABI,CASE,x)
                r.case(ABI,CASE,term);r.finish()
                out=r.export(p/"approved","success")
                built=p/"approved/receipt.json"
                self.assertLessEqual(built.stat().st_size,8192)
                self.assertEqual(out["tests"][ABI]["proof"],{CASE:list(f)})
                self.assertEqual(set(out["tests"]),{ABI})
                self.assertEqual(out["v"],83)
                self.assertEqual(out["final"],"VERIFIED_TV_ARM64_ONE_HISTORY_DELETE" if f==F else "INCOMPLETE")
    def test_budgets_and_legacy_are_distinct(self):
        self.assertEqual(C["HOME_HISTORY_VIEW_VERSION"],58)
        self.assertEqual(C["P03_RENDER_SWITCH_VERSION"],82)
        m=P["load"](BASE/"a04-home")
        self.assertEqual(m["WORK"],650.)
        self.assertEqual(m["SCOPED"]["MIN_SECONDS"],650.)
        self.assertEqual(m["WORK"]+m["BOOTSTRAP"]+m["APP_CLEAN"]+m["HELPER_CLEAN"]+28.,879.)
        self.assertEqual(C["case_order"](83),(CASE,))
        self.assertEqual(C["SCOPED_STEPS"][83],{CASE:F})

if __name__=="__main__":unittest.main(verbosity=2)
