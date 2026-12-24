"""TV return-evidence semantics with mock ADB, no TV/native probe or external network."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import re
import runpy
import subprocess
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
W=runpy.run_path(str(HERE/"tv-ci-n01-witness.py"))
R=runpy.run_path(str(HERE/"tv-ci-recovery.py"))
C=runpy.run_path(str(HERE/"tv-ci-receipt.py"))
L=runpy.run_path(str(HERE/"tv-ci-lane.py"))
A=runpy.run_path(str(HERE/"test-tv-ci-acceptance.py"))
WHO,APK=A["WHO"],A["APK"]
MARKER=b"mode=full\nscope=tv-return\nrun=20261218t061600z-01\n"
CUTOFF=["CALLBACK_LOST","LOSS_CONFIRMED","ERROR_RECEIVED","ERROR_ELIGIBLE","VIDEO_ADMIT_ALLOW",
        "ERROR_CLAIMED","ACTIVE_RETURN_CONFIRMED","PREPARE_ENTER","PREPARE_RETURN"]


class Stop(Exception):
    pass


class Return(unittest.TestCase):
    def prepare(self,path):
        receipt=C["Receipt"](path,WHO)
        receipt.start(regression=True,return_witness=True)
        for name in ("RUNNER_READY","AVD_READY","ANDROID_READY"):
            receipt.advance(name)
        return receipt

    def test_receipt_exactly_two_tv_cases_plus_same_owned_install(self):
        self.assertEqual(C["expected_abis"](C["RETURN_WITNESS_VERSION"]),("arm64-v8a",))
        self.assertEqual(C["case_order"](C["RETURN_WITNESS_VERSION"]),("A02","N01_PLAYER","X14_OFF"))
        self.assertEqual(C["case_order"](C["POST_SWEEP_VERSION"]),("A02","N01_PLAYER","X14_OFF","L06_GUIDE","P03_ENGINE"))
        with TemporaryDirectory() as directory:
            receipt=self.prepare(Path(directory)/"receipt")
            abi="arm64-v8a"
            receipt.install(abi,"STARTED")
            receipt.install(abi,"VERIFIED",apk_sha256=APK)
            for name,outcome in (("A02","VERIFIED"),("N01_PLAYER","ASSERTION_NOT_MET"),("X14_OFF","NOT_RUN")):
                receipt.case(abi,name,"STARTED")
                receipt.case(abi,name,outcome)
            body=receipt.load()
            self.assertFalse(C["complete"](body))
            self.assertEqual(body["suite"],"TV593_ANDROID11_SYNTHETIC_ARM64_RETURN_WITNESS")
            self.assertLess(len(C["encode"](body)),8192)
            self.assertEqual(body["tests"][abi]["apk_sha256"],APK)
            with self.assertRaises(ValueError):
                receipt.case(abi,"P03_ENGINE","STARTED")
            with self.assertRaises(ValueError):
                receipt.case(abi,"L06_GUIDE","STARTED")

    def test_atomic_bounded_evidence_cannot_turn_failure_into_pass(self):
        with TemporaryDirectory() as directory:
            path=Path(directory)
            receipt=self.prepare(path/"receipt")
            abi="arm64-v8a"
            receipt.install(abi,"STARTED")
            receipt.install(abi,"VERIFIED",apk_sha256=APK)
            with self.assertRaises(ValueError):
                receipt.return_trace(abi,"N01_PLAYER","N01_TRACE_PREPARE_RETURNED")
            receipt.case(abi,"A02","STARTED")
            receipt.case(abi,"A02","VERIFIED")
            receipt.case(abi,"N01_PLAYER","STARTED")
            for value in ("VERIFIED","https://example.invalid/raw","N01_TRACE_CUSTOM"):
                with self.assertRaises(ValueError):
                    receipt.return_trace(abi,"N01_PLAYER",value)
            receipt.return_trace(abi,"N01_PLAYER","N01_TRACE_PREPARE_RETURNED")
            with self.assertRaises(ValueError):
                receipt.return_trace(abi,"N01_PLAYER","N01_TRACE_ERROR_BEFORE_CALLBACK")
            receipt.case(abi,"N01_PLAYER","ASSERTION_NOT_MET")
            receipt.case(abi,"X14_OFF","STARTED")
            with self.assertRaises(ValueError):
                receipt.return_trace(abi,"X14_OFF","N01_TRACE_PREPARE_RETURNED")
            receipt.return_trace(abi,"X14_OFF","X14_OPTICAL_FRAME_CONTINUOUS")
            receipt.case(abi,"X14_OFF","ASSERTION_NOT_MET")
            receipt.finish()
            seen=receipt.export(path/"export","failure")
            raw=(path/"export/receipt.json").read_bytes()
            self.assertEqual((len(list((path/"export").iterdir())),seen["final"]),(1,"INCOMPLETE"))
            self.assertLessEqual(len(raw),8192)
            self.assertEqual(C["decode"](raw,WHO)["tests"][abi]["diagnostics"],
                             {"N01_PLAYER":"N01_TRACE_PREPARE_RETURNED","X14_OFF":"X14_OPTICAL_FRAME_CONTINUOUS"})
            self.assertEqual(seen["tests"][abi]["cases"]["N01_PLAYER"],"ASSERTION_NOT_MET")
            owner=dict(WHO,attempt="2")
            with self.assertRaises(ValueError):
                C["decode"](raw,owner)

    def test_mock_batch_dispatch_is_exact_and_never_masks_failure(self):
        fake=A["Acceptance"]()
        fake.prepare=lambda path,**_:self.prepare(path)
        for failed_case in ("", "N01_PLAYER", "X14_OFF"):
            failed,b,trace=fake.rehearse(fails=failed_case,profile=C["RETURN_WITNESS_VERSION"])
            self.assertEqual(trace,["INSTALL","A02","FRESH","START","N01_PLAYER","FRESH","START","X14_OFF","UNINSTALL"])
            self.assertEqual(failed,[failed_case] if failed_case else [])
            self.assertEqual(b["final"],"INCOMPLETE" if failed_case else "VERIFIED_TV_ARM64_RETURN_WITNESS")
            body=b["tests"]["arm64-v8a"]
            if failed_case:
                self.assertEqual(body["cases"][failed_case],"ASSERTION_NOT_MET")
            self.assertEqual(body["apk_sha256"],APK)

    def test_marker_cannot_select_native_probe_even_with_ambiguous_input(self):
        old=MARKER.replace(b"tv-return",b"tv-followup")
        with TemporaryDirectory() as directory:
            checkout=Path(directory)
            marker=checkout/".ac/fingmi593-tv-test"
            marker.parent.mkdir()
            for raw in (MARKER,old,MARKER+b"probe=xray-call\n",MARKER.replace(b"061600",b"241600"),
                        MARKER.replace(b"01\n",b"00\n"),MARKER.replace(b"tv-return",b"tv-return-unknown"),b"mode=full\n"):
                marker.write_bytes(raw)
                self.assertEqual(L["tv_return"](checkout),raw==MARKER)
                self.assertEqual(L["tv_followup"](checkout),raw==old)
                self.assertFalse(L["xray_probe"](checkout))
                if raw in (MARKER,old,b"mode=full\n"):
                    self.assertEqual(L["select_mode"](checkout),"full")
                else:
                    with self.assertRaises(ValueError):
                        L["select_mode"](checkout)

    def test_workflow_retains_old_package_only_branch_both_checks(self):
        # Match the actual guard semantics, not one obsolete spelling of an
        # otherwise legitimate OR-list. Never execute a workflow or its build.
        file=(HERE.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()

        def gate(section, first, body):
            start=section.index(first)
            condition, tail=section[start:].split("; then\n",1)
            lines=condition.removeprefix("if ").splitlines()
            conditions=[]
            for i,line in enumerate(lines):
                part=line.strip()
                if i<len(lines)-1:
                    self.assertTrue(part.endswith(" ||"))
                    part=part[:-3]
                if i==0 and part.startswith('[ "$mode"'):
                    self.assertEqual(part,
                        '[ "$mode" = synthetic-hls ] || [ "$mode" = synthetic-media ] || [ "$mode" = synthetic-mkv ]')
                    continue
                match=re.fullmatch(r"grep -(Eqx|Fxq) '(scope=[a-z0-9()|?_-]+)' \.ac/fingmi593-tv-test",part)
                self.assertIsNotNone(match,"Unsupported command or guard structure")
                conditions.append(match.groups())
            # A real grep matches three exact ordinary return/remote/navigation
            # markers. It receives only fixed synthetic lines, never commands.
            for scope in ("return","remote","navigation"):
                matched=[]
                for opt,expr in conditions:
                    result=subprocess.run(["grep","-"+opt,expr],input=f"scope=tv-{scope}\n",text=True,
                                          capture_output=True,timeout=2)
                    self.assertIn(result.returncode,(0,1))
                    matched.append(result.returncode==0)
                self.assertTrue(any(matched),scope)
            actual=[]
            for line in tail.splitlines():
                part=line.strip()
                if part in ("else","fi"):break
                if part:actual.append(part)
            self.assertEqual(actual,[body])

        def check(workflow):
            step=workflow.split("Type-check all TV App sources",1)[1].split("Assemble both TV test ABIs",1)[0]
            gate(step,"if grep -Eqx 'scope=tv-(acceptance|followup)'",
                 "bash scripts/xray-android-repro/check-tv.sh --stage-package")
            select=workflow.split("Select exactly one lane",1)[1].split("Verify only publisher-locked dependencies",1)[0]
            gate(select,'if [ "$mode" = synthetic-hls ]','test "$GITHUB_RUN_ATTEMPT" = 1')
        check(file)
        # Preserve fail-closed behavior. No change to the workflow itself.
        for bad in (file.replace("scope=tv-(return|remote|navigation|coverage|paging)",
                                 "scope=tv-(remote|navigation|coverage|paging)"),
                    file.replace("bash scripts/xray-android-repro/check-tv.sh --stage-package",
                                 "bash scripts/xray-android-repro/check-tv.sh --runner"),
                    file.replace('test "$GITHUB_RUN_ATTEMPT" = 1','true'),
                    file.replace("scope=tv-(return|remote|navigation|coverage|paging)' .ac/fingmi593-tv-test ||",
                                 "scope=tv-(return|remote|navigation|coverage|paging)' .ac/fingmi593-tv-test &&")):
            self.assertNotEqual(bad,file)
            with self.assertRaises((AssertionError,ValueError)):
                check(bad)

    def invoke(self, *, enabled=True, readbacks=None, windows=None, stop_after=False):
        owner=SimpleNamespace(kind="VideoActivity",pid=88,token="abc")
        log=[*readbacks] if readbacks is not None else ["","\n".join(CUTOFF)]
        wins=[x or owner for x in windows] if windows is not None else [owner]*4
        calls,notes=[],[]
        def adb(*a,**k):
            calls.append((a,k))
            got=log.pop(0)
            if isinstance(got,Exception):raise got
            return got
        wrapper=R["optional_recovery_trace"]
        tv=dict(adb=adb,Stop=Stop)
        with patch.dict(wrapper.__wrapped__.__globals__,window=lambda *_:wins.pop(0)):
            with wrapper(tv,owner,notes.append,enabled=enabled):
                if stop_after:raise Stop("ORIGINAL_FUNCTIONAL_FAILURE")
        return calls,notes

    def test_only_one_pid_tag_before_and_after(self):
        calls,notes=self.invoke()
        self.assertEqual(calls,[(W["logcat_args"]("88"),{"timeout":4})]*2)
        self.assertEqual(notes,["N01_TRACE_PREPARE_RETURNED"])

    def test_missing_or_unallowlisted_readback_cannot_supply_pass(self):
        self.assertEqual(self.invoke(enabled=False),([],[]))
        self.assertEqual(self.invoke(readbacks=("",Stop("EXCLUDED")))[1],["N01_TRACE_UNAVAILABLE"])
        self.assertEqual(self.invoke(readbacks=("", "https://synthetic-data.invalid/?t=example"))[1],["N01_TRACE_UNAVAILABLE"])
        other=SimpleNamespace(kind="VideoActivity",pid=89,token="def")
        self.assertEqual(self.invoke(windows=[None,None,other])[1],["N01_TRACE_OWNER_CHANGED"])
        with self.assertRaisesRegex(Stop,"ORIGINAL_FUNCTIONAL_FAILURE"):
            self.invoke(stop_after=True)

    def test_normal_race_and_handled_path_keep_separate_diagnostics(self):
        S,C2=W["snapshot"],W["classify"]
        empty=S("","22")
        def check(frames,tag):
            self.assertEqual(C2(empty,S("\n".join(frames),"22"),active_owner=True),tag)
        failed=["ERROR_RECEIVED","ERROR_ELIGIBLE","VIDEO_ADMIT_REJECT","ERROR_SURFACED"]
        check(failed+["CALLBACK_LOST","LOSS_CONFIRMED"],"N01_TRACE_ERROR_BEFORE_CALLBACK")
        check(["CALLBACK_LOST",*failed[:2],"LOSS_ACTIVE_STALE",*failed[2:],"LOSS_CONFIRMED"],
              "N01_TRACE_ERROR_BEFORE_PROOF_STALE_ACTIVE")
        check(CUTOFF,"N01_TRACE_PREPARE_RETURNED")
        check(CUTOFF[:-1],"N01_TRACE_PREPARE_ENTERED_ONLY")
        check(CUTOFF[:-2]+["PREPARE_REJECT"],"N01_TRACE_CLAIMED_RETRY_REJECTED")
        check(CUTOFF[:2],"N01_TRACE_ERROR_COUNT_UNKNOWN")
        for why in ("ENGINE_HANDLED_REFRESH","ENGINE_HANDLED_RECOVERED"):
            check([why],"N01_TRACE_"+why)
            check([why,why],"N01_TRACE_ERROR_COUNT_UNKNOWN")
        for why in ("NO_SCOPE","NO_PLAY_WITNESS","ALREADY_USED","ERROR_KIND","PLAYER_STATE"):
            check(["ERROR_RECEIVED","DENY_"+why,"ERROR_SURFACED"],"N01_TRACE_DENY_"+why)


if __name__=="__main__":
    unittest.main(verbosity=2)
