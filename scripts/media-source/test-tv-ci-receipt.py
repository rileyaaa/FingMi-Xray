#!/usr/bin/env python3
"""Offline failure-phase and receipt tests; does not start Android or contact network."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import copy
import runpy
import subprocess as sp
import sys
import tempfile
from types import SimpleNamespace
import unittest as ut
from unittest.mock import Mock, patch

HERE=Path(__file__).resolve().parent
TV=runpy.run_path(str(HERE/"tv-emulator-test.py"))
G=TV["main"].__globals__
C=TV["CI"]
ABIS, CASES=C["ABIS"], C["CASES"]
WHO=dict(run="100",attempt="1",source="a"*40,job="android-test")

class Diagnostics(ut.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.report=C["Receipt"](self.root/"tv-synth-receipt",WHO)
        self.report.start()
        lane_patch=patch.dict(TV["LANES"],xray_probe=Mock(return_value=False),tv_regression=Mock(return_value=False))
        lane_patch.start();self.addCleanup(lane_patch.stop)

    def android(self):
        for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
            self.report.advance(phase)

    def fake_apk(self,abi=ABIS[0]):
        f=self.root/(abi+".apk")
        data=b"synthetic-test-input"
        f.write_bytes(data)
        return f,hashlib.sha256(data).hexdigest()

    def expect_denied(self,body,reason):
        with self.assertRaisesRegex(ValueError,reason):
            C["encode"](body)

    def test_dual_abi_tv_regression_cannot_claim_full_validation(self):
        plan = C["REGRESSION_CASES"]
        report = C["Receipt"](self.root/"tv-regression", WHO)
        report.start(regression=True)
        for phase in C["PHASES"][1:]:
            report.advance(phase)
        for i, abi in enumerate(ABIS):
            report.install(abi,"STARTED")
            report.install(abi,"VERIFIED")
            for case in plan:
                report.case(abi,case,"STARTED")
                report.case(abi,case,"NOT_RUN" if i==1 and case=="MKV_VISUAL" else "VERIFIED")
            self.assertFalse(C["complete"](report.load()))
        copied = report.load()
        copied["tests"][ABIS[1]]["cases"]["MKV_VISUAL"]="VERIFIED"
        self.assertTrue(C["complete"](copied))
        self.assertEqual(C["completed_label"](copied),"VERIFIED_TV_REGRESSION")
        copied["final"]="VERIFIED_BATCH"
        with self.assertRaisesRegex(ValueError,"RUN_STATE"):
            C["check"](copied)
        with self.assertRaisesRegex(ValueError,"ABI_STATE"):
            report.case(ABIS[1],"D09","STARTED")
        report.finish()
        self.assertEqual(report.load()["final"],"INCOMPLETE")

    def test_catalog_receipt_requires_its_own_final_case_for_both_abis(self):
        receipt=C["Receipt"](self.root/"tv-catalog",WHO)
        receipt.start(regression=True,catalog=True)
        self.assertEqual(receipt.load()["v"],C["CATALOG_VERSION"])
        for phase in C["PHASES"][1:]:
            receipt.advance(phase)
        for abi in ABIS:
            receipt.install(abi,"STARTED")
            receipt.install(abi,"VERIFIED")
            for case in C["REGRESSION_CASES"]:
                receipt.case(abi,case,"STARTED")
                receipt.case(abi,case,"VERIFIED")
        self.assertFalse(C["complete"](receipt.load()))
        for abi in ABIS:
            receipt.case(abi,"VOD_DETAIL","STARTED")
            receipt.case(abi,"VOD_DETAIL","VERIFIED")
        body=receipt.load()
        self.assertTrue(C["complete"](body))
        body["v"]=C["REGRESSION_VERSION"]
        body["suite"]=C["REGRESSION_SUITE"]
        with self.assertRaisesRegex(ValueError,"ABI_STATE"):
            C["check"](body)
        receipt.finish()
        self.assertEqual(receipt.load()["final"],"VERIFIED_TV_CATALOG")

    def test_catalog_only_receipt_cannot_upgrade_to_the_full_sweep(self):
        receipt=C["Receipt"](self.root/"tv-vod-only",WHO)
        receipt.start(regression=True,catalog_focus=True)
        self.assertEqual(receipt.load()["v"],C["CATALOG_FOCUS_VERSION"])
        for phase in C["PHASES"][1:]:
            receipt.advance(phase)
        for abi in ABIS:
            receipt.install(abi,"STARTED")
            receipt.install(abi,"VERIFIED")
            for case in ("A02","VOD_DETAIL"):
                receipt.case(abi,case,"STARTED")
                self.assertFalse(C["complete"](receipt.load()))
                receipt.case(abi,case,"VERIFIED")
        with self.assertRaisesRegex(ValueError,"ABI_STATE"):
            receipt.case(ABIS[0],"MEDIA_HLS","STARTED")
        receipt.finish()
        body=receipt.load()
        self.assertEqual(body["final"],"VERIFIED_TV_CATALOG_ONLY")
        for key in ("VERIFIED_TV_CATALOG","VERIFIED_TV_REGRESSION","VERIFIED_BATCH"):
            with self.assertRaisesRegex(ValueError,"RUN_STATE"):
                C["check"]({**body,"final":key})
        with self.assertRaisesRegex(ValueError,"CASE_ORDER"):
            C["check"]({**body,"suite":C["CATALOG_SUITE"],"v":C["CATALOG_VERSION"],"final":"VERIFIED_TV_CATALOG"})

    def test_lifecycle_receipt_separates_incomplete_or_untested_from_verified_groups(self):
        receipt=C["Receipt"](self.root/"lifecycle",WHO)
        with self.assertRaisesRegex(ValueError,"RECEIPT_LANE_MISMATCH"):
            receipt.start(regression=True,catalog_focus=True,lifecycle=True)
        receipt.start(regression=True,lifecycle=True)
        self.assertEqual(receipt.load()["v"],C["LIFECYCLE_VERSION"])
        for phase in C["PHASES"][1:]:receipt.advance(phase)
        cases=("A02","P13","N01_HOME","N01_PLAYER","X14_OFF","X14_ON")
        for abi in ABIS:
            receipt.install(abi,"STARTED")
            receipt.install(abi,"VERIFIED")
            for case in cases:
                receipt.case(abi,case,"STARTED")
                outcome="NOT_RUN" if abi==ABIS[1] and case=="N01_PLAYER" else "VERIFIED"
                receipt.case(abi,case,outcome)
        self.assertFalse(C["complete"](receipt.load()))
        with self.assertRaisesRegex(ValueError,"ABI_STATE"):
            receipt.case(ABIS[1],"D09","STARTED")
        receipt.finish()
        body=receipt.load()
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertEqual(body["tests"][ABIS[1]]["cases"]["N01_PLAYER"],"NOT_RUN")
        with self.assertRaisesRegex(ValueError,"FALSE_COMPLETE"):
            C["check"]({**body,"final":"VERIFIED_TV_LIFECYCLE_ONLY"})
        # Only both ordered, all true lifecycle results may receive its scoped label.
        fixed=copy.deepcopy(body)
        fixed["tests"][ABIS[1]]["cases"]["N01_PLAYER"]="VERIFIED"
        fixed["cause"]=None
        fixed["final"]="VERIFIED_TV_LIFECYCLE_ONLY"
        self.assertTrue(C["complete"](fixed))
        C["check"](fixed)
        with self.assertRaisesRegex(ValueError,"RUN_STATE"):
            C["check"]({**fixed,"final":"VERIFIED_BATCH"})

    def test_recovery_scope_does_not_repeat_verified_lifecycle_groups(self):
        receipt=C["Receipt"](self.root/"recovery",WHO)
        receipt.start(regression=True,recovery=True)
        self.assertEqual(C["case_order"](receipt.load()["v"]),("A02","N01_HOME","N01_PLAYER","X14_ON"))
        for phase in C["PHASES"][1:]:receipt.advance(phase)
        for abi in ABIS:
            receipt.install(abi,"STARTED")
            receipt.install(abi,"VERIFIED")
            for key in C["RECOVERY_CASES"]:
                receipt.case(abi,key,"STARTED")
                receipt.case(abi,key,"VERIFIED")
        receipt.finish()
        self.assertEqual(receipt.load()["final"],"VERIFIED_TV_RECOVERY_ONLY")
        with self.assertRaisesRegex(ValueError,"RUN_STATE"):
            C["check"]({**receipt.load(),"final":"VERIFIED_TV_LIFECYCLE_ONLY"})

    def test_pre_android_never_pass(self):
        for phase in ("INITIAL","RUNNER_READY","AVD_READY"):
            body=self.report.load()
            if phase!="INITIAL":
                self.report.advance(phase)
                body=self.report.load()
            self.assertEqual(body["phase"],phase)
            self.expect_denied({**body,"final":"VERIFIED_BATCH"},"FALSE_COMPLETE")
            body["tests"][ABIS[0]]["install"]="VERIFIED"
            self.expect_denied(body,"ANDROID_NOT_VERIFIED")
        self.report.finish("ANDROID_BOOT_INCOMPLETE")
        body=self.report.load()
        self.assertEqual((body["final"],body["cause"]),("NOT_RUN","ANDROID_BOOT_INCOMPLETE"))
        self.assertTrue(all(not a["cases"] for a in body["tests"].values()))

    def test_no_package_proof_means_zero_case_evidence(self):
        self.android()
        f,h=self.fake_apk()
        with patch.dict(G,REPORT=self.report, adb=Mock(),shell=Mock(return_value="")):
            with self.assertRaisesRegex(TV["Stop"],"APK_INPUT_REFUSED"):
                TV["batch"](ABIS[0],f,self.root,"0"*64)
            G["adb"].assert_not_called()
        self.report.finish("APK_INPUT_REFUSED")
        body=self.report.load()
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertEqual(body["tests"][ABIS[0]],dict(install="STARTED",cases={}))
        body["tests"][ABIS[0]]["cases"]["A02"]="VERIFIED"
        self.expect_denied(body,"APK_NOT_VERIFIED")

    def test_install_gate_rejects_wrong_identity(self):
        f, h=self.fake_apk()
        base="/data/app/synthetic/base.apk"
        good=" versionCode=593 minSdk=24\n versionName=5.9.3\n primaryCpuAbi=arm64-v8a\n"
        cases=[(good,"package:"+base,h+"  "+base,None),
               (good,"package:"+base,h+"  /data/app/other/base.apk","INSTALLED_SHA256"),
               (good,"package:"+base,"0"*64+"  "+base,"INSTALLED_SHA256"),
               (good.replace("arm64-v8a","arm64-v8a_OTHER"),"package:"+base,h+"  "+base,"PACKAGE_VERSION_OR_ABI"),
               (good+" primaryCpuAbi=arm64-v8a\n","package:"+base,h+"  "+base,"PACKAGE_VERSION_OR_ABI"),
               (good.replace("versionName=5.9.3","versionName=5.9.0"),"package:"+base,h+"  "+base,"PACKAGE_VERSION_OR_ABI")]
        for info,p,digest,error in cases:
            with self.subTest(error=error,info=info), patch.dict(G,
                     shell=Mock(side_effect=["",p,digest,info]),
                     adb=Mock(return_value=SimpleNamespace(stdout="Success",returncode=0))):
                if error:
                    with self.assertRaisesRegex(TV["Stop"],error):
                        TV["package_info"](ABIS[0],f,h)
                else:
                    with contextlib.redirect_stdout(io.StringIO()):
                        TV["package_info"](ABIS[0],f,h)

    def test_case_status_remains_partial_after_crash(self):
        self.android()
        f,h=self.fake_apk()
        funcs=dict(manifest=Mock(),resume_suite=Mock(),draft_suite=Mock(),
                   qr_suite=Mock(),media_suite=Mock(),direct_live_suite=Mock(),clean_activity=Mock(),
                   start=Mock(),package_info=Mock(),
                   failure_codes=Mock(side_effect=[(),(),("NATIVE_SIGILL",),(),(),(),()]))
        funcs.update(adb=Mock(return_value="Success"),shell=Mock(return_value=""))
        with patch.dict(G,REPORT=self.report,**funcs), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(TV["batch"](ABIS[0],f,self.root,h),["B01-B08"])
            self.assertEqual(G["package_info"].call_count,2)
            self.assertTrue(all(call.args==(ABIS[0],f,h) for call in G["package_info"].call_args_list))
        self.report.finish("INCOMPLETE_BATCH")
        body=self.report.load()
        self.assertEqual(body["tests"][ABIS[0]]["cases"]["B01-B08"],"APP_CRASH_OR_ANR")
        self.assertEqual(body["tests"][ABIS[0]]["cases"]["D08"],"VERIFIED")
        self.assertEqual(body["tests"][ABIS[1]],dict(install="NOT_RUN",cases={}))
        self.assertEqual(body["final"],"INCOMPLETE")

    def test_real_runner_functions_injected_last_cleanup(self):
        # A proper completion must be preceded by the same private boot gates and ABI installs.
        self.report.advance("RUNNER_READY")
        self.report.advance("AVD_READY")
        pair=self.root/"test-pair"
        pair.mkdir()
        results={}
        for a in ABIS:
            f,h=self.fake_apk(a)
            f.rename(pair/f.name)
            results[a]=h
        path=pair/"signed-pair.json"
        path.write_text(json.dumps({"identity": WHO, "sha256": results}))
        path.chmod(0o600)
        proc=Mock()
        proc.poll.return_value=None
        def adb(*args,**kwargs):
            if args==("get-state",):return "device"
            return "Success"
        def shell(*args,**kwargs):
            return {("getprop","ro.build.version.sdk"):"30",
                    ("getprop","ro.product.cpu.abilist"):"x86_64,armeabi-v7a,arm64-v8a",
                    ("getprop","ro.dalvik.vm.native.bridge"):"libndk_translation.so",
                    ("settings","get","secure","show_ime_with_hard_keyboard"):"0"}.get(args,"")
        mocks=dict(native_probe_mode=Mock(return_value=False),probe=Mock(),sdk_tools=Mock(),call=Mock(),make_clip=Mock(),adb=adb,shell=shell,
                   wait=Mock(),manifest=Mock(),resume_suite=Mock(),draft_suite=Mock(),
                   qr_suite=Mock(),media_suite=Mock(),direct_live_suite=Mock(),clean_activity=Mock(),start=Mock(),
                   package_info=Mock(),failure_codes=Mock(return_value=()))
        with patch.dict(G, REPORT=self.report, **mocks), patch.object(TV["sp"], "Popen", return_value=proc), \
             contextlib.redirect_stdout(io.StringIO()):
            TV["isolated"](self.root,self.root,pair)
            self.assertGreater(len(G["package_info"].call_args_list),2)
        body=self.report.load()
        self.assertIsNone(body["final"])  # Child cannot claim that systemd accepted cleanup.
        self.assertTrue(C["complete"](body))
        self.assertTrue(all(v=="VERIFIED" for a in ABIS for v in body["tests"][a]["cases"].values()))
        self.assertLess((self.report.folder/"receipt.json").stat().st_size,8192)
        exported=self.root/"tv-synth-export"
        self.report.finish()
        self.assertEqual(self.report.export(exported, "success"), self.report.load())
        self.assertEqual([p.name for p in exported.iterdir()],["receipt.json"])
        self.assertEqual(C["Receipt"](exported,WHO).load(), self.report.load())

    def test_receipt_fail_closed_and_partial_preserved(self):
        self.android()
        self.report.install(ABIS[0],"STARTED")
        self.report.install(ABIS[0],"VERIFIED")
        self.report.case(ABIS[0],"A02","STARTED")
        self.report.case(ABIS[0],"A02","VERIFIED")
        self.report.case(ABIS[0],"A03-A07","STARTED")
        good=(self.report.folder/"receipt.json").read_bytes()
        tag=self.report.load()
        self.assertIsNone(tag["final"])
        self.assertEqual(tag["tests"][ABIS[0]]["cases"],{"A02":"VERIFIED","A03-A07":"STARTED"})
        for attack in (b"X"*8193,good[:-1],good.replace(b"VERIFIED",b"UNADVERTISED"),
                       good.replace(b'"v":1',b'"v":1,"private":"SECRET_OR_RAW_LOG"')):
            with self.assertRaises(ValueError):
                C["decode"](attack,WHO)
        with self.assertRaisesRegex(ValueError,"WRONG_RUN_OR_CHECKSUM"):
            C["decode"](good,{**WHO,"attempt":"2"})
        self.assertNotIn(b"SECRET_OR_RAW_LOG",good)

    def test_zerorc_without_android_receipt_is_failure(self):
        self.report.advance("RUNNER_READY")
        self.report.advance("AVD_READY")
        avd=self.root/"phone-avd"
        avd.mkdir()
        sdk=self.root/"sdk"
        sdk.mkdir()
        with patch.dict(os.environ,self.runner_environment(sdk),clear=True), patch.object(sys,"argv",
              ["tv-emulator-test.py","run", str(avd),str(self.root/"test-pair"),"--mode","full"]), \
              patch.dict(G,REPORT=None,private=Mock(return_value=None),call=Mock(return_value=WHO["source"])):
            with self.assertRaisesRegex(TV["Stop"],"ANDROID_RECEIPT_INCOMPLETE"):
                TV["main"]()
            G["private"].assert_called_once()
        self.assertIsNone(self.report.load()["final"])

    def runner_environment(self, sdk):
        return dict(RUNNER_ENVIRONMENT="github-hosted", RUNNER_OS="Linux", RUNNER_TEMP=str(self.root),
                    ANDROID_HOME=str(sdk), GITHUB_RUN_ID=WHO["run"], GITHUB_RUN_ATTEMPT=WHO["attempt"],
                    GITHUB_SHA=WHO["source"], GITHUB_JOB=WHO["job"])

    def all_case_evidence(self):
        self.report.advance("ANDROID_READY")
        for a in ABIS:
            self.report.install(a,"STARTED")
            self.report.install(a,"VERIFIED")
            for case in CASES:
                self.report.case(a,case,"STARTED")
                self.report.case(a,case,"VERIFIED")

    def outer_runner(self, outcome, checkout=WHO["source"], job=WHO["job"]):
        self.report.advance("RUNNER_READY")
        self.report.advance("AVD_READY")
        avd=self.root/"phone-avd"
        avd.mkdir()
        sdk=self.root/"sdk"
        sdk.mkdir()
        def child(*args, **kwargs):
            self.all_case_evidence()
            if outcome != "success":
                raise TV["Stop"]("ISOLATED_ISOLATED_FAILED")
        run=Mock(side_effect=child)
        with patch.dict(os.environ,{**self.runner_environment(sdk),"GITHUB_JOB":job},clear=True),              patch.object(sys,"argv",["tv-emulator-test.py","run",str(avd),str(self.root/"test-pair"),"--mode","full"]),              patch.dict(G,REPORT=None,private=run,call=Mock(return_value=checkout)):
            if outcome == "success":
                TV["entry"]()
            else:
                with self.assertRaises(SystemExit):
                    TV["entry"]()
        return run

    def test_normal_child_exit_is_the_only_successful_outer_finish(self):
        self.outer_runner("success").assert_called_once()
        self.assertEqual(self.report.load()["final"],"VERIFIED_BATCH")

    def test_native_diagnostic_cleanup_cannot_count_as_full_app(self):
        self.report.advance("RUNNER_READY")
        self.report.advance("AVD_READY")
        avd=self.root/"phone-avd";avd.mkdir()
        sdk=self.root/"sdk";sdk.mkdir()
        pair=self.root/"test-pair";pair.mkdir(mode=0o700)
        (pair/"owned-fixture").write_bytes(b"synthetic")
        def child(*args,**kwargs):
            self.report.advance("ANDROID_READY")
            for abi in ABIS:
                self.report.install(abi,"STARTED")
                self.report.install(abi,"VERIFIED")
        with patch.dict(os.environ,self.runner_environment(sdk),clear=True), \
             patch.object(sys,"argv",["tv-emulator-test.py","run",str(avd),str(pair),"--mode","full"]), \
             patch.dict(G,REPORT=None,private=Mock(side_effect=child),call=Mock(return_value=WHO["source"])), \
             patch.dict(TV["LANES"],xray_probe=Mock(return_value=True)), \
             contextlib.redirect_stdout(io.StringIO()):
            TV["main"]()
        self.assertFalse(pair.exists())
        body=self.report.load()
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertTrue(all(not body["tests"][a]["cases"] for a in ABIS))
        self.assertEqual(self.report.export(self.root/"export","success"),body)

    def test_nonzero_outer_exit_retains_cases_but_not_completion(self):
        self.outer_runner("failure").assert_called_once()
        body=self.report.load()
        self.assertTrue(C["complete"](body))
        self.assertEqual((body["final"],body["cause"]),("INCOMPLETE","ISOLATION_LAUNCH_FAILED"))
        out=self.report.export(self.root/"export","failure")
        self.assertEqual(out,body)
        self.assertEqual(len(list((self.root/"export").iterdir())),1)

    def test_wrong_checkout_never_dispatches(self):
        self.outer_runner("failure", checkout="c"*40).assert_not_called()
        body=self.report.load()
        self.assertEqual((body["final"],body["cause"]),("NOT_RUN","CI_SOURCE_MISMATCH"))
        self.assertTrue(all(not row["cases"] for row in body["tests"].values()))

    def test_wrong_job_identity_is_not_accepted(self):
        self.outer_runner("failure",job="different-job").assert_not_called()
        self.assertIsNone(self.report.load()["final"])

    def test_other_run_attempt_source_or_job_pair_is_not_current(self):
        pair=self.root/"test-pair"
        pair.mkdir()
        manifest=pair/"signed-pair.json"
        pins={a:"b" * 64 for a in ABIS}
        for field,value in (("run","101"),("attempt","2"),("source","c"*40),("job","different-job")):
            with self.subTest(field=field):
                manifest.write_text(json.dumps({"identity":{**WHO,field:value},"sha256":pins}))
                manifest.chmod(0o600)
                with self.assertRaisesRegex(ValueError,"APK_INPUT_REFUSED"):
                    C["signed_pair"](pair,WHO)
        manifest.write_text(json.dumps({"identity":WHO,"sha256":pins}))
        self.assertEqual(C["signed_pair"](pair,WHO),pins)

    def test_real_boot_gate_does_not_accept_a_booting_avd(self):
        self.report.advance("RUNNER_READY")
        self.report.advance("AVD_READY")
        pair=self.root/"test-pair"
        pair.mkdir()
        pins={}
        for abi in ABIS:
            file,checksum=self.fake_apk(abi)
            file.rename(pair/file.name)
            pins[abi]=checksum
        manifest=pair/"signed-pair.json"
        manifest.write_text(json.dumps({"identity":WHO,"sha256":pins}))
        manifest.chmod(0o600)
        proc=Mock()
        proc.poll.return_value=None
        def verify(predicate,label,seconds):
            self.assertFalse(predicate())
            raise TV["Stop"](label)
        shell=Mock(return_value=SimpleNamespace(returncode=0,stdout="0"))
        apk=Mock()
        with patch.dict(G,REPORT=self.report, probe=Mock(),sdk_tools=Mock(),call=Mock(),make_clip=Mock(),
                        adb=Mock(),shell=shell,wait=verify,package_info=apk),              patch.object(TV["sp"],"Popen",return_value=proc):
            with self.assertRaisesRegex(TV["Stop"],"ANDROID_BOOT_INCOMPLETE"):
                TV["isolated"](self.root,self.root,pair)
        apk.assert_not_called()
        shell.assert_called_once_with("getprop","sys.boot_completed",timeout=10,check=False)
        self.assertNotIn("VERIFIED",(self.report.folder/"receipt.json").read_text())

    def test_normal_build_fail_exports_only_a_fixed_not_run_summary(self):
        self.report.advance("RUNNER_READY")
        avd=self.root/"phone-avd"
        output=self.root/"GITHUB_OUTPUT"
        with patch.dict(os.environ,{**self.runner_environment(self.root),"GITHUB_OUTPUT":str(output),
                                   "TV_CI_JOB_STATUS":"failure"},clear=True),              patch.object(sys,"argv",["tv-emulator-test.py","export-receipt",str(avd),"--mode","full"]),              patch.dict(G,REPORT=None), contextlib.redirect_stdout(io.StringIO()) as stdout:
            TV["entry"]()
        self.assertEqual(output.read_text(),"checked=true\n")
        self.assertIn("NOT_RUN RUNNER_READY PRIOR_STEP_FAILED",stdout.getvalue())
        self.assertIsNone(self.report.load()["final"])
        export=self.root/"tv-synth-export"
        body=C["Receipt"](export,WHO).load()
        self.assertEqual((body["final"],body["cause"]),("NOT_RUN","PRIOR_STEP_FAILED"))
        self.assertEqual(sorted(x.name for x in export.iterdir()),["receipt.json"])

    def test_success_receipt_is_never_exported_as_verified_for_failed_job(self):
        self.report.advance("RUNNER_READY")
        self.report.advance("AVD_READY")
        self.all_case_evidence()
        self.report.finish()
        self.assertEqual(self.report.load()["final"],"VERIFIED_BATCH")
        for status,expected in (("failure","PRIOR_STEP_FAILED"),("cancelled","JOB_CANCELLED")):
            body=self.report.export(self.root/status,status)
            self.assertEqual((body["final"],body["cause"]),("INCOMPLETE",expected))
            self.assertTrue(C["complete"](body))
        with self.assertRaisesRegex(ValueError,"CI_JOB_STATUS"):
            self.report.export(self.root/"unknown","unexpected")
        self.assertFalse((self.root/"unknown").exists())

    def test_early_failure_classifier(self):
        cases={"SYSTEMD_REQUIRED":"SYSTEMD_REQUIRED","KVM_DEVICE_MISSING":"KVM_DEVICE_MISSING",
               "KVM_PERMISSION_OR_UNAVAILABLE":"KVM_PERMISSION_OR_UNAVAILABLE",
               "LOOPBACK_ONLY_REQUIRED":"LOOPBACK_ONLY_REQUIRED",
               "ISOLATED_PREFLIGHT-PROBE_FAILED":"ISOLATION_LAUNCH_FAILED",
               "EMULATOR_LICENSE_REQUIRED":"SDK_LICENSE_REQUIRED","AVD_CREATE_TIMEOUT":"AVD_CREATE_FAILED",
               "EMULATOR_EXITED_DURING_BOOT":"EMULATOR_EXITED_DURING_BOOT",
               "OFFICIAL_NATIVE_BRIDGE_REQUIRED":"OFFICIAL_NATIVE_BRIDGE_REQUIRED",
               "TEST_UNINSTALL_FAILED":"CLEANUP_FAILED","arbitrary source data":"RUNTIME_FAILURE"}
        self.assertEqual({k:C["failure"](k) for k in cases},cases)

if __name__=="__main__":
    ut.main(verbosity=2)
