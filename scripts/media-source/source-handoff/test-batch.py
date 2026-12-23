"""A new same-APK result never certifies the earlier 19-case release run."""
from pathlib import Path
import runpy,subprocess,tempfile,unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE.parent/"test-tv-ci-acceptance.py"))
C,WHO,APK=A["CI"],A["WHO"],A["APK"]

class SourceReturn(unittest.TestCase):
    version=C["SOURCE_RETURN_VERSION"]
    def rehearse(self,**kw):
        t=A["Acceptance"]()
        def prepare(path,*,profile):
            self.assertEqual(profile,self.version)
            r=C["Receipt"](path,WHO)
            r.start(regression=True,post_sweep=True,source_return=True)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
            return r
        t.prepare=prepare
        return t.rehearse(profile=self.version,**kw)

    def test_same_install_only_two_fresh_cases_with_strict_phases(self):
        failed,receipt,trace=self.rehearse()
        self.assertEqual(failed,[])
        self.assertEqual(trace,["INSTALL","A02","FRESH","START","VOD_SOURCE_HANDOFF",
                                "FRESH","START","X14_OFF","UNINSTALL"])
        self.assertEqual(receipt["v"],self.version)
        self.assertEqual(receipt["final"],"VERIFIED_TV_ARM64_SOURCE_AND_RETURN")
        row=receipt["tests"]["arm64-v8a"]
        self.assertEqual(row["apk_sha256"],APK)
        self.assertEqual(row["proof"],{k:list(v) for k,v in C["SOURCE_RETURN_STEPS"].items()})
        self.assertLessEqual(len(C["encode"](receipt)),8192)
        changed=receipt|{"tests":{"arm64-v8a":row|{"proof":{"X14_OFF":row["proof"]["X14_OFF"]}}}}
        with self.assertRaises(ValueError):C["encode"](changed)
        self.assertEqual(C["case_order"](C["POST_SWEEP_VERSION"]),("A02","N01_PLAYER","X14_OFF","L06_GUIDE","P03_ENGINE"))

    def test_insufficient_source_window_leaves_only_x14_evidence(self):
        failed,receipt,trace=self.rehearse(budget=750)
        self.assertEqual(failed,["VOD_SOURCE_HANDOFF"])
        self.assertNotIn("VOD_SOURCE_HANDOFF",trace)
        row=receipt["tests"]["arm64-v8a"]
        self.assertEqual(row["cases"]["VOD_SOURCE_HANDOFF"],"NOT_RUN")
        self.assertEqual(row["cases"]["X14_OFF"],"VERIFIED")
        self.assertNotIn("VOD_SOURCE_HANDOFF",row["proof"])
        self.assertEqual(trace[-1],"UNINSTALL")
        self.assertEqual(receipt["final"],"INCOMPLETE")

    def test_no_recount_or_hidden_dispatch_after_failed_source_or_timer(self):
        failed,receipt,trace=self.rehearse(fails="VOD_SOURCE_HANDOFF")
        self.assertEqual(failed,["VOD_SOURCE_HANDOFF"])
        self.assertEqual(receipt["tests"]["arm64-v8a"]["cases"]["VOD_SOURCE_HANDOFF"],"ASSERTION_NOT_MET")
        self.assertEqual(receipt["tests"]["arm64-v8a"]["cases"]["X14_OFF"],"VERIFIED")
        failed,receipt,trace=self.rehearse(budget=5)
        self.assertEqual(failed,["VOD_SOURCE_HANDOFF","X14_OFF"])
        self.assertEqual(trace,["INSTALL","A02","UNINSTALL"])
        self.assertEqual(receipt["tests"]["arm64-v8a"]["proof"],{})

    def test_ordinary_source_entry_and_quick_return_negative_controls(self):
        for name in ("test-late.py","test-wire.py","test-stock-adapter.py","test-entry.py","test-hosted.py","test-off-quick-return.py"):
            with self.subTest(name=name):
                subprocess.run(["python3","-I","-B",str(HERE/name)],check=True,timeout=12)

    def test_source_receipt_must_be_explicit_normal_followup(self):
        with tempfile.TemporaryDirectory() as t:
            for mix in (dict(regression=True,source_return=True),
                        dict(regression=True,post_sweep=True,source_return=True,guide_sweep=True)):
                with self.assertRaises(ValueError):C["Receipt"](Path(t)/"blocked",WHO).start(**mix)
            # Keep exact existing marker syntax and v19's historical meaning.
            where=Path(t);p=where/".ac";p.mkdir()
            (p/"fingmi593-tv-test").write_bytes(b"mode=full\nscope=tv-followup\nrun=20261223t160001z-01\n")
            fn=A["RUNNER"]["regression_version"]
            with patch.dict(fn.__globals__,{"__file__":str(where/"scripts/media-source/tv-emulator-test.py")}):
                self.assertEqual(fn("full"),C["SOURCE_PROFILE_VERSION"])
                self.assertEqual(C["case_order"](self.version),("A02","VOD_SOURCE_HANDOFF","X14_OFF"))
                self.assertEqual(fn("synthetic-media"),None)

if __name__=="__main__":unittest.main(verbosity=2)
