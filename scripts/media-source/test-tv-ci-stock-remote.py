"""One ordinary remote/control lane and version-specific report, no real guest."""
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy
import unittest

HERE=Path(__file__).resolve().parent
T=runpy.run_path(str(HERE/"test-tv-ci-acceptance.py"))
C,L,WHO,APK=T["CI"],T["L"],T["WHO"],T["APK"]
MARKER=b"mode=full\nscope=tv-remote\nrun=20261218t070900z-01\n"
V=C["STOCK_REMOTE_VERSION"]

class StockRemote(unittest.TestCase):
    def setUp(self):
        self.test=T["Acceptance"]()
        def start(path,**_):
            r=C["Receipt"](path,WHO)
            r.start(regression=True,stock_remote=True)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
            return r
        self.test.prepare=start

    def test_remote_lane_is_stock_exact_and_one_attempt_only(self):
        self.assertTrue(L["tv_regression_marker"](MARKER))
        self.assertFalse(L["xray_probe_marker"](MARKER))
        with TemporaryDirectory() as path:
            fake=Path(path);marker=fake/".ac/fingmi593-tv-test";marker.parent.mkdir()
            marker.write_bytes(MARKER)
            self.assertTrue(L["tv_remote"](fake))
            self.assertFalse(L["tv_return"](fake))
            self.assertFalse(L["xray_probe"](fake))
            self.assertEqual(L["select_mode"](fake),"full")
            for odd in (MARKER+b"probe=xray-call\n",MARKER+b"\n",MARKER.replace(b"070900",b"246001")):
                marker.write_bytes(odd)
                self.assertFalse(L["tv_remote"](fake))
                with self.assertRaises(ValueError):L["select_mode"](fake)
        y=(HERE.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()
        self.assertIn("scope=tv-(return|remote|navigation)",y.split("test \"$GITHUB_RUN_ATTEMPT\" = 1",1)[0])
        java_check=y.split("Type-check all TV App sources",1)[1].split("Assemble both TV",1)[0]
        self.assertIn("scope=tv-(return|remote|navigation)",java_check.split("else",1)[0])
        self.assertIn("--stage-package",java_check.split("else",1)[0])
        self.assertNotIn("--runner",java_check.split("else",1)[0])
        stock=(HERE/"tv-test-apk.py").read_text().split("if module(\"ci-lane\")[\"tv_return\"]",1)[1]
        self.assertNotIn("tv_remote",stock.split('deps = A["modules"]',1)[0])

    def test_actual_harness_dispatch_three_exact_cases_no_repeats(self):
        failed,body,calls=self.test.rehearse(profile=V)
        self.assertEqual(C["case_order"](V),("A02","X14_OFF","L05_NUMBER"))
        self.assertEqual(C["case_order"](C["RETURN_WITNESS_VERSION"]),("A02","N01_PLAYER","X14_OFF"))
        self.assertEqual(failed,[])
        self.assertEqual(calls,["INSTALL","A02","FRESH","START","X14_OFF","FRESH","START","L05_NUMBER","UNINSTALL"])
        row=body["tests"]["arm64-v8a"]
        self.assertEqual(row["apk_sha256"],APK)
        self.assertEqual(row["cases"],dict.fromkeys(C["case_order"](V),"VERIFIED"))
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_STOCK_REMOTE_RETURN")

    def test_timing_budget_and_number_without_playback_are_not_pass(self):
        for kw in (dict(number_skips=True),dict(budget=72)):
            failed,body,calls=self.test.rehearse(profile=V,**kw)
            self.assertIn("L05_NUMBER",failed)
            self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["L05_NUMBER"],"NOT_RUN")
            self.assertEqual(body["final"],"INCOMPLETE")

    def test_number_must_not_hide_the_independent_off_failure(self):
        failed,body,calls=self.test.rehearse(profile=V,fails="X14_OFF")
        self.assertEqual(failed,["X14_OFF"])
        self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["X14_OFF"],"ASSERTION_NOT_MET")
        self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["L05_NUMBER"],"VERIFIED")
        self.assertEqual(calls[-1],"UNINSTALL")

if __name__=="__main__":
    unittest.main(verbosity=2)
