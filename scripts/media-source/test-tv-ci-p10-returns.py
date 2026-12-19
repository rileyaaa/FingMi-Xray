"""P10 remaining-only envelope, exact marker, admission and isolated plan."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import tempfile
import time
import unittest
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
CI,L,A=(runpy.run_path(str(HERE/n)) for n in ("tv-ci-receipt.py","tv-ci-lane.py","tv-ci-external-search.py"))
WHO={"run":"444","attempt":"1","source":"a"*40,"job":"android-test"}
ABI="arm64-v8a"
SHA="b"*64
CASE="P10_EXTERNAL"
class Scope(unittest.TestCase):
    def setUp(self):
        a=tempfile.TemporaryDirectory();self.addCleanup(a.cleanup);self.p=Path(a.name)
        self.r=CI["Receipt"](self.p/"receipt",WHO)
        self.r.start(regression=True,p10_returns=True)
        for x in ("RUNNER_READY","AVD_READY","ANDROID_READY"):self.r.advance(x)
        self.r.install(ABI,"STARTED");self.r.install(ABI,"VERIFIED",apk_sha256=SHA);self.r.case(ABI,CASE,"STARTED")
    def test_scoped_relative_caps_and_exact_stages(self):
        limit=time.monotonic()+650
        events=[]
        @contextmanager
        def helper(*_):
            events.append("OWNED_HELPER");yield lambda *_:True
        @contextmanager
        def bound(e,cut,clean):
            self.assertEqual(cut,limit-A["P10_POST_EVIDENCE"])
            self.assertEqual(clean,cut+15)
            yield e
        def p10(*a,deadline,progress,fast_picker,optical_progress,recover_missing_focus,returns_only):
            self.assertTrue(fast_picker);self.assertIs(optical_progress,True);events.append(CASE)
            self.assertIs(recover_missing_focus,True);self.assertIs(returns_only,True)
            marks=CI["P10_RETURNS_STEPS"][CASE]
            for x in marks:progress(x)
            a[-1]({"case":CASE,"diagnostic":"P10_OWNED_EXTERNAL_RESULTS_VERIFIED","phases":list(marks)})
        def local(n):
            self.assertFalse(n.startswith("v09/"))
            return {"p10-external/staging.py":{"verify":lambda *_:(self.p/"own.apk",SHA,"c"*64)},
                    "tv-ci-vod.py":{},"p10-external/tv-ci-external-player.py":{"Scope":lambda *x:x,"run":p10}}[n]
        maker=lambda **kw:A["plan"](CI,{"helper":helper,"MEDIA":{}},{},self.r,self.p/"arm64-v8a.apk",ABI,SHA,
                   limit,lambda key,x:self.r.local_phase(ABI,key,x),p10_returns=True,**kw)
        with patch.dict(A["plan"].__globals__,load=local,bounded_device=bound):
            job=dict(maker());self.assertEqual(tuple(job),(CASE,));self.assertTrue(job[CASE]())
            with self.assertRaisesRegex(ValueError,"SCOPE"):maker(recent=True)
        self.assertEqual(events,["OWNED_HELPER",CASE])
        self.r.case(ABI,CASE,"VERIFIED");self.r.finish()
        d=self.r.load()
        self.assertEqual(d["final"],"VERIFIED_TV_ARM64_EXTERNAL_RESULTS_ONLY")
        self.assertEqual(d["tests"][ABI]["proof"][CASE],list(CI["P10_RETURNS_STEPS"][CASE]))
        self.assertEqual(tuple(d["tests"][ABI]["cases"]),(CASE,))
        self.assertLess(len(CI["encode"](d)),8192)
    def test_no_guest_on_short_budget_or_unverified_package(self):
        def never(*_):raise AssertionError("test must not call any device helper")
        def job(sha,seconds):
            return dict(A["plan"](CI,{"helper":never},{},self.r,self.p/"arm64-v8a.apk",ABI,sha,
                   time.monotonic()+seconds,never,p10_returns=True))[CASE]()
        with patch.dict(A["plan"].__globals__,load=never):
            self.assertFalse(job(SHA,405))
            with self.assertRaisesRegex(ValueError,"APK_IDENTITY"):job("c"*64,700)
        with self.assertRaises(ValueError):self.r.case(ABI,CASE,"VERIFIED")
    def test_exclusive_mode_and_receipt(self):
        m=self.p/".ac";m.mkdir();selector=m/"fingmi593-tv-test"
        selector.write_text("mode=full\nscope=tv-external-returns\nrun=20261219t010402z-01\n")
        self.assertTrue(L["tv_external_returns"](self.p));self.assertTrue(L["tv_external_search"](self.p))
        self.assertFalse(L["tv_external_player"](self.p))
        self.assertNotIn("CHOOSER_CANCEL_CONTINUED",CI["P10_RETURNS_STEPS"][CASE])
        self.assertFalse(L["xray_probe"](self.p));self.assertFalse(L["tv_external_recent"](self.p))
        self.assertEqual(L["select_mode"](self.p),"full")
        self.assertEqual(CI["expected_abis"](CI["P10_RETURNS_VERSION"]),(ABI,))
        with self.assertRaises(ValueError):CI["Receipt"](self.p/"invalid",WHO).start(p10_only=True,regression=True,p10_returns=True)
        with self.assertRaises(ValueError):self.r.case(ABI,"V09_SEARCH_RECENT","STARTED")
    def test_no_full_receipt_on_partial_or_foreign_cancellation(self):
        self.assertEqual(CI["P10_ONLY_STEPS"][CASE][:2]+CI["P10_ONLY_STEPS"][CASE][3:],CI["P10_RETURNS_STEPS"][CASE])
        for x in CI["P10_RETURNS_STEPS"][CASE][:2]:
            self.r.local_phase(ABI,CASE,x)
        with self.assertRaises(ValueError):
            self.r.local_phase(ABI,CASE,"CHOOSER_CANCEL_CONTINUED")
        self.r.case(ABI,CASE,"ASSERTION_NOT_MET"); self.r.finish()
        b=self.r.export(self.p/"result","failure")
        self.assertEqual(b["final"],"INCOMPLETE")
        self.assertEqual([x.name for x in (self.p/"result").iterdir()],["receipt.json"])

    def test_existing_workflow_no_extra_trigger_and_same_cleanup_scope(self):
        import os, subprocess
        y=(HERE.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text().splitlines()
        self.assertEqual(y.count("    paths: ['.ac/fingmi593-tv-test']"),1)
        trigger="\n".join(y);self.assertNotIn("workflow_dispatch:",trigger)
        self.assertEqual(trigger.count("actions/upload-artifact"),1)
        commands=[]
        for n,line in enumerate(y):
            if line!="        run: |":continue
            next_lines=[]
            for x in y[n+1:]:
                if x and not x.startswith("          "):break
                next_lines.append(x[10:])
            commands.append("\n".join(next_lines)+"\n")
        for sh in commands:subprocess.run(["bash","-n"],input=sh,text=True,check=True,timeout=3)
        main=next(s for s in commands if "printf 'mode=" in s)
        stage=next(s for s in commands if "--package-only --package-guava" in s)
        safe=next(s for s in commands if "check-tv.sh --stage-package" in s)
        for text in (main,stage,safe):self.assertIn("external-returns",text)
        self.assertIn("if: ${{ always() && steps.lane.outputs.external_search == 'true' }}",trigger)

    def test_pre_reset_p10_floor_and_combined_invariants(self):
        now=time.monotonic()
        self.assertFalse(A["admit_before_reset"](CASE,now+479,p10_only=True))
        self.assertTrue(A["admit_before_reset"](CASE,now+481,p10_only=True))
        self.assertFalse(A["admit_before_reset"](CASE,now+550))
        self.assertFalse(A["admit_before_reset"]("V09_SEARCH_RECENT",now+1100,p10_only=True))
if __name__=="__main__":unittest.main(verbosity=2)
