"""Exact no-extra Android navigation dispatch through fake device observations."""
from pathlib import Path
from tempfile import TemporaryDirectory
import runpy
import unittest

HERE=Path(__file__).resolve().parent
T=runpy.run_path(str(HERE/"test-tv-ci-acceptance.py"))
C,L,WHO,APK=T["CI"],T["L"],T["WHO"],T["APK"]
V=C["NAVIGATION_VERSION"]
NAMES=("A02","L05_NUMBER","P07_SEEK")
MARKER=b"mode=full\nscope=tv-navigation\nrun=20261218t073500z-01\n"

class Navigation(unittest.TestCase):
    def setUp(self):
        self.runner=T["Acceptance"]()
        def ready(p,**_):
            r=C["Receipt"](p,WHO)
            r.start(regression=True,navigation=True)
            for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(stage)
            return r
        self.runner.prepare=ready

    def test_v22_executes_only_three_stock_normal_cases(self):
        self.assertEqual(C["case_order"](V),NAMES)
        self.assertEqual(C["expected_abis"](V),("arm64-v8a",))
        failed,b,trace=self.runner.rehearse(profile=V)
        self.assertEqual(failed,[])
        self.assertEqual(b["final"],"VERIFIED_TV_ARM64_STOCK_NAVIGATION")
        self.assertEqual(trace,["INSTALL","A02","FRESH","START","L05_NUMBER","FRESH","START","P07_SEEK","UNINSTALL"])
        self.assertEqual(b["tests"]["arm64-v8a"]["apk_sha256"],APK)
        self.assertEqual(C["case_order"](21),("A02","X14_OFF","L05_NUMBER"))

    def test_an_incomplete_remote_number_does_not_hide_later_seek(self):
        for opts,state in ((dict(fails="L05_NUMBER"),"ASSERTION_NOT_MET"),(dict(number_skips=True),"NOT_RUN")):
            failed,body,calls=self.runner.rehearse(profile=V,**opts)
            self.assertEqual(failed,["L05_NUMBER"])
            self.assertEqual(body["final"],"INCOMPLETE")
            self.assertEqual(body["tests"]["arm64-v8a"]["cases"],{"A02":"VERIFIED","L05_NUMBER":state,"P07_SEEK":"VERIFIED"})
            self.assertEqual(calls[-1],"UNINSTALL")
        failed,body,_=self.runner.rehearse(profile=V,budget=60)
        self.assertEqual(failed,["L05_NUMBER","P07_SEEK"])
        self.assertEqual(set(body["tests"]["arm64-v8a"]["cases"].values()),{"VERIFIED","NOT_RUN"})

    def test_marker_is_one_exact_normal_mode_not_an_alias_or_native(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            f=root/".ac/fingmi593-tv-test";f.parent.mkdir()
            f.write_bytes(MARKER)
            self.assertTrue(L["tv_navigation"](root))
            for mode in ("tv_remote","tv_return","xray_probe"):
                self.assertFalse(L[mode](root))
            self.assertEqual(L["select_mode"](root),"full")
            for bad in (MARKER+b"probe=xray-call\n",MARKER+b"\n",MARKER.replace(b"073500",b"246000")):
                f.write_bytes(bad)
                self.assertFalse(L["tv_navigation"](root))
                self.assertFalse(L["xray_probe"](root))
                with self.assertRaises(ValueError):L["select_mode"](root)
        workflow=(HERE.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()
        s=workflow.split("Type-check all TV App sources",1)[1].split("Assemble both TV test ABIs",1)[0]
        self.assertRegex(s.split("else",1)[0], r"scope=tv-[(]return[|]remote[|]navigation(?:[|]coverage)?(?:[|]paging)?[)]")
        self.assertIn("--stage-package",s.split("else",1)[0])
        self.assertNotIn("--runner",s.split("else",1)[0])
        self.assertIn('test "$GITHUB_RUN_ATTEMPT" = 1',workflow.split("Verify only publisher-locked",1)[0])


if __name__=="__main__":
    unittest.main(verbosity=2)
