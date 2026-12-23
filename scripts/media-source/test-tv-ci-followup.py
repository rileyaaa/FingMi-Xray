"""Historical and new narrow ARM64 follow-up receipt and isolation rehearsals (no guest)."""
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
A = runpy.run_path(str(HERE / "test-tv-ci-acceptance.py"))
C,L = A["CI"],A["L"]
WHO,APK = A["WHO"], A["APK"]
V = C["FOLLOWUP_VERSION"]
CASES = ("A02","V06_KEEP","N01_EXTERNAL","N01_PLAYER")
LAST = "VERIFIED_TV_ARM64_KEEP_WIFI_FOLLOWUP"
MARKER = b"mode=full\nscope=tv-followup\nrun=20261218t040000z-01\n"


class Followup(unittest.TestCase):
    def prepare(self, path):
        receipt = C["Receipt"](path, WHO)
        receipt.start(regression=True,followup=True)
        for x in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
            receipt.advance(x)
        return receipt

    def run_fake(self, **kwargs):
        t=A["Acceptance"]()
        t.prepare=self.prepare
        return t.rehearse(**kwargs)

    def test_exact_marker(self):
        self.assertTrue(L["tv_regression_marker"](MARKER))
        for raw in (MARKER+b"probe=xray-call\n", MARKER.replace(b"followup",b"followup-extra"),
                    MARKER.replace(b"040000",b"246060"),MARKER.replace(b"full",b"synthetic-media"),
                    MARKER+b"\n",MARKER.replace(b"01\n",b"00\n")):
            self.assertFalse(L["tv_regression_marker"](raw))
        self.assertFalse(L["xray_probe_marker"](MARKER))
        with tempfile.TemporaryDirectory() as folder:
            checkout=Path(folder); marker=checkout/".ac/fingmi593-tv-test"; marker.parent.mkdir()
            marker.write_bytes(MARKER)
            self.assertTrue(L["tv_followup"](checkout))
            self.assertFalse(L["tv_acceptance"](checkout))
            self.assertFalse(L["xray_probe"](checkout))
            self.assertEqual(L["select_mode"](checkout),"full")
            marker.write_bytes(MARKER.replace(b"followup",b"acceptance"))
            self.assertTrue(L["tv_acceptance"](checkout))
            self.assertFalse(L["tv_followup"](checkout))

    def test_only_owned_package_and_three_normal_cases(self):
        failed,body,trace=self.run_fake()
        self.assertEqual(failed,[])
        self.assertEqual(C["expected_abis"](V),("arm64-v8a",))
        self.assertEqual(C["case_order"](V),CASES)
        self.assertEqual(trace,["INSTALL","A02","FRESH","START","V06_KEEP","FRESH","START",
                                "N01_EXTERNAL","FRESH","START","N01_PLAYER","UNINSTALL"])
        self.assertEqual(body["v"],V)
        self.assertEqual(body["final"],LAST)
        self.assertEqual(body["tests"]["arm64-v8a"]["apk_sha256"],APK)

    def test_failure_retains_later_separate_success_and_no_legacy(self):
        failures,body,trace=self.run_fake(fails="N01_EXTERNAL")
        self.assertEqual(failures,["N01_EXTERNAL"])
        self.assertEqual(body["final"],"INCOMPLETE")
        cases=body["tests"]["arm64-v8a"]["cases"]
        self.assertEqual(cases["N01_EXTERNAL"],"ASSERTION_NOT_MET")
        self.assertEqual(cases["N01_PLAYER"],"VERIFIED")
        self.assertEqual(trace[-1],"UNINSTALL")

    def test_time_limit_can_only_return_not_run(self):
        failures,body,trace=self.run_fake(budget=2)
        self.assertEqual(failures,list(CASES[1:]))
        self.assertEqual(trace,["INSTALL","A02","UNINSTALL"])
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertTrue(all(body["tests"]["arm64-v8a"]["cases"][x]=="NOT_RUN" for x in CASES[1:]))

    def test_receipt_never_counts_other_cases_or_invalid_apk(self):
        with tempfile.TemporaryDirectory() as d:
            r=self.prepare(Path(d)/"receipt")
            with self.assertRaises(KeyError):r.install("armeabi-v7a","STARTED")
            r.install("arm64-v8a","STARTED")
            with self.assertRaises(ValueError):r.install("arm64-v8a","VERIFIED")
            r.install("arm64-v8a","VERIFIED",apk_sha256=APK)
            for name in ("P03_ENGINE","D09","A03-A07","N01_HOME"):
                with self.assertRaises(ValueError):r.case("arm64-v8a",name,"STARTED")
            with self.assertRaises(ValueError):r.case("arm64-v8a","V06_KEEP","STARTED")
            body=r.load()
            body["final"]=LAST
            with self.assertRaises(ValueError):C["encode"](body)
            good=C["encode"](r.load())
            with self.assertRaises(ValueError):C["decode"](good,dict(WHO,attempt="2"))
            self.assertLessEqual(len(good),8192)

    def test_approved_marker_cannot_reach_legacy_builder_or_new_trigger(self):
        p=HERE.parents[1]/".github/workflows/fingmi593-tv-test.yml"
        if not p.is_file():
            p=HERE.parents[2]/".github/workflows/fingmi593-tv-test.yml"
        s=p.read_text()
        self.assertEqual(s.count("grep -Eqx 'scope=tv-(acceptance|followup)'"),3)
        self.assertIn("test \"$GITHUB_RUN_ATTEMPT\" = 1",s)
        step=s.split("Type-check all TV App sources",1)[1].split("- name: Assemble both TV test ABIs",1)[0]
        choice=step[step.index("          if grep"):step.index("          export FINGMI_AAR")]
        self.assertRegex(choice,r"(?s)if grep -Eqx 'scope=tv-\(acceptance\|followup\)'.*?--stage-package\s+else")
        self.assertNotRegex(choice.split("else",1)[0],r"--runner|FINGMI_STAGE_BRIDGE")
        self.assertIn("path: ${{ runner.temp }}/tv-synth-export/receipt.json",s)
        for label in ("Select exactly one lane","Check the Android batch harness","Type-check all TV App sources"):
            step=s.split("- name: "+label,1)[1].split("      - name:",1)[0]
            block=step.split("        run: |\n",1)[1]
            sh="\n".join(x[10:] for x in block.splitlines() if x.startswith("          "))
            subprocess.run(["/bin/bash","-n"],input=sh,text=True,check=True,timeout=5)


class PostSweep(unittest.TestCase):
    version=C["POST_SWEEP_VERSION"]
    cases=("A02","N01_PLAYER","X14_OFF","L06_GUIDE","P03_ENGINE")
    config_pass="VERIFIED_TV_ARM64_POST_SWEEP_FOUR"

    def prepare(self,path):
        receipt=C["Receipt"](path,WHO)
        receipt.start(regression=True,post_sweep=True)
        for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
            receipt.advance(phase)
        return receipt

    def rehearse(self,**opts):
        t=A["Acceptance"]()
        t.prepare=self.prepare
        return t.rehearse(**opts)

    def test_four_prior_unmet_paths_only_and_one_install_check(self):
        failed,b,trace=self.rehearse()
        self.assertFalse(failed)
        self.assertEqual(C["expected_abis"](self.version),("arm64-v8a",))
        self.assertEqual(C["case_order"](self.version),self.cases)
        self.assertEqual(b["v"],self.version)
        self.assertEqual(b["final"],self.config_pass)
        self.assertEqual(b["tests"]["arm64-v8a"]["apk_sha256"],APK)
        self.assertEqual(trace,["INSTALL","A02","FRESH","START","N01_PLAYER",
                 "FRESH","START","X14_OFF","FRESH","START","L06_GUIDE",
                 "FRESH","START","P03_ENGINE","UNINSTALL"])

    def test_downstream_after_one_failure_and_no_coverage_for_budget_skip(self):
        failures,receipt,trace=self.rehearse(fails="N01_PLAYER")
        self.assertEqual(failures,["N01_PLAYER"])
        self.assertEqual(trace[-1],"UNINSTALL")
        self.assertEqual(receipt["tests"]["arm64-v8a"]["cases"],
                         dict.fromkeys(self.cases,"VERIFIED")|{"N01_PLAYER":"ASSERTION_NOT_MET"})
        failures,receipt,trace=self.rehearse(budget=2)
        self.assertEqual(failures,list(self.cases[1:]))
        self.assertEqual(receipt["final"],"INCOMPLETE")
        self.assertEqual(trace,["INSTALL","A02","UNINSTALL"])
        self.assertEqual(receipt["tests"]["arm64-v8a"]["cases"],dict.fromkeys(self.cases,"NOT_RUN")|{"A02":"VERIFIED"})

    def test_reject_legacy_case_wrong_digest_old_receipt_or_duplicate_attempt(self):
        with tempfile.TemporaryDirectory() as d:
            r=self.prepare(Path(d)/"a")
            r.install("arm64-v8a","STARTED")
            with self.assertRaises(ValueError):r.install("arm64-v8a","VERIFIED",apk_sha256="not a hash")
            r.install("arm64-v8a","VERIFIED",apk_sha256=APK)
            with self.assertRaises(ValueError):C["decode"](C["encode"](r.load()),dict(WHO,attempt="2"))
            for case in ("B01-B08","D09","X14_ON","V06_KEEP","N01_EXTERNAL","D07","MEDIA_DASH"):
                with self.subTest(case=case),self.assertRaises(ValueError):
                    r.case("arm64-v8a",case,"STARTED")
            with self.assertRaises(ValueError):
                C["Receipt"](Path(d)/"b",WHO).start(regression=True,post_sweep=True,guide_sweep=True)
            self.assertEqual(C["case_order"](17),CASES)
            self.assertNotEqual(C["completed_label"](r.load()),C["completed_label"]({"v":18}))
            self.assertLessEqual(len(C["encode"](r.load())),8192)


if __name__=="__main__":
    SourceReturn=runpy.run_path(str(HERE/"source-handoff/test-batch.py"))["SourceReturn"]
    SourceProfile=runpy.run_path(str(HERE/"source-handoff/test-profile-batch.py"))["SourceProfile"]
    unittest.main(verbosity=2)
