"""P10-only typed envelope, scope, admission, and actual plan positive/negative."""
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
        self.r.start(regression=True,p10_only=True)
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
        def p10(*a,deadline,progress,fast_picker,optical_progress):
            self.assertTrue(fast_picker);self.assertIs(optical_progress,True);events.append(CASE)
            marks=CI["P10_ONLY_STEPS"][CASE]
            for x in marks:progress(x)
            a[-1]({"case":CASE,"diagnostic":"P10_OWNED_CHOOSER_RETURN_VERIFIED","phases":list(marks)})
        def local(n):
            self.assertFalse(n.startswith("v09/"))
            return {"p10-external/staging.py":{"verify":lambda *_:(self.p/"own.apk",SHA,"c"*64)},
                    "tv-ci-vod.py":{},"p10-external/tv-ci-external-player.py":{"Scope":lambda *x:x,"run":p10}}[n]
        maker=lambda **kw:A["plan"](CI,{"helper":helper,"MEDIA":{}},{},self.r,self.p/"arm64-v8a.apk",ABI,SHA,
                   limit,lambda key,x:self.r.local_phase(ABI,key,x),p10_only=True,**kw)
        with patch.dict(A["plan"].__globals__,load=local,bounded_device=bound):
            job=dict(maker());self.assertEqual(tuple(job),(CASE,));self.assertTrue(job[CASE]())
            with self.assertRaisesRegex(ValueError,"SCOPE"):maker(recent=True)
        self.assertEqual(events,["OWNED_HELPER",CASE])
        self.r.case(ABI,CASE,"VERIFIED");self.r.finish()
        d=self.r.load()
        self.assertEqual(d["final"],"VERIFIED_TV_ARM64_EXTERNAL_PLAYER_ONLY")
        self.assertEqual(d["tests"][ABI]["proof"][CASE],list(CI["P10_ONLY_STEPS"][CASE]))
        self.assertEqual(tuple(d["tests"][ABI]["cases"]),(CASE,))
        self.assertLess(len(CI["encode"](d)),8192)
    def test_no_guest_on_short_budget_or_unverified_package(self):
        def never(*_):raise AssertionError("test must not call any device helper")
        def job(sha,seconds):
            return dict(A["plan"](CI,{"helper":never},{},self.r,self.p/"arm64-v8a.apk",ABI,sha,
                   time.monotonic()+seconds,never,p10_only=True))[CASE]()
        with patch.dict(A["plan"].__globals__,load=never):
            self.assertFalse(job(SHA,405))
            with self.assertRaisesRegex(ValueError,"APK_IDENTITY"):job("c"*64,700)
        with self.assertRaises(ValueError):self.r.case(ABI,CASE,"VERIFIED")
    def test_exclusive_mode_and_receipt(self):
        m=self.p/".ac";m.mkdir();selector=m/"fingmi593-tv-test"
        selector.write_text("mode=full\nscope=tv-external-player\nrun=20261219t010402z-01\n")
        self.assertTrue(L["tv_external_player"](self.p));self.assertTrue(L["tv_external_search"](self.p))
        self.assertFalse(L["xray_probe"](self.p));self.assertFalse(L["tv_external_recent"](self.p))
        self.assertEqual(L["select_mode"](self.p),"full")
        self.assertEqual(CI["expected_abis"](CI["P10_ONLY_VERSION"]),(ABI,))
        with self.assertRaises(ValueError):CI["Receipt"](self.p/"invalid",WHO).start(p10_only=True,regression=True,external_recent=True)
        with self.assertRaises(ValueError):self.r.case(ABI,"V09_SEARCH_RECENT","STARTED")
    def test_pre_reset_p10_floor_and_combined_invariants(self):
        now=time.monotonic()
        self.assertFalse(A["admit_before_reset"](CASE,now+479,p10_only=True))
        self.assertTrue(A["admit_before_reset"](CASE,now+481,p10_only=True))
        self.assertFalse(A["admit_before_reset"](CASE,now+550))
        self.assertFalse(A["admit_before_reset"]("V09_SEARCH_RECENT",now+1100,p10_only=True))
if __name__=="__main__":unittest.main(verbosity=2)
