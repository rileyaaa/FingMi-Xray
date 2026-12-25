"""Actual runner/receipt integration with synthetic adapter and device doubles."""
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import math,runpy,subprocess,tempfile,time,unittest
HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE.parent/"test-tv-ci-acceptance.py"))
C,WHO,APK=A["CI"],A["WHO"],A["APK"]
P=runpy.run_path(str(HERE/"profile-batch.py"))

class SourceProfile(unittest.TestCase):
    V=C["SOURCE_PROFILE_VERSION"]
    CASES=C["SOURCE_PROFILE_CASES"]
    def prepare(self,path,*,profile):
        self.assertEqual(profile,self.V)
        r=C["Receipt"](path,WHO)
        r.start(regression=True,post_sweep=True,source_return=True,source_profile=True)
        for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
        return r

    def run_batch(self,**kw):
        t=A["Acceptance"]();t.prepare=self.prepare
        return t.rehearse(profile=self.V,**kw)

    def test_one_installed_stock_source_and_backup_with_distinct_settlement(self):
        fails,b,trace=self.run_batch(budget=1110)
        self.assertEqual(fails,[])
        self.assertEqual(trace,["INSTALL","A02","FRESH","START","VOD_SOURCE_SWITCH","FRESH",
                                "START","A05_SOURCE_BACKUP","UNINSTALL"])
        row=b["tests"]["arm64-v8a"]
        self.assertEqual(row["apk_sha256"],APK)
        self.assertEqual(row["proof"],{k:list(v) for k,v in C["SOURCE_PROFILE_STEPS"].items()})
        self.assertEqual(row["source_settlement"],"A_TRANSPORT_CLOSED_AFTER_B_ACCEPTED")
        self.assertEqual(b["final"],"VERIFIED_TV_ARM64_SOURCE_PROFILE")
        self.assertLessEqual(len(C["encode"](b)),8192)
        C["decode"](C["encode"](b),WHO)
        # A normal cancellation never becomes strict v124 late-complete proof.
        changed=b|{"v":C["SOURCE_RETURN_VERSION"],"suite":C["SOURCE_RETURN_SUITE"]}
        with self.assertRaises(ValueError):C["encode"](changed)
        for val in (None,"PASS","NOT_RUN"):
            changed=b|{"tests":{"arm64-v8a":dict(row,source_settlement=val)}}
            with self.subTest(val=val),self.assertRaises(ValueError):C["encode"](changed)

    def test_unmet_switch_keeps_only_backup_and_short_budget_never_claims(self):
        fails,b,trace=self.run_batch(budget=1110,fails="VOD_SOURCE_SWITCH")
        self.assertEqual(fails,["VOD_SOURCE_SWITCH"])
        self.assertEqual(b["tests"]["arm64-v8a"]["cases"]["A05_SOURCE_BACKUP"],"VERIFIED")
        self.assertEqual(b["final"],"INCOMPLETE")
        self.assertEqual(trace[-1],"UNINSTALL")
        fails,b,trace=self.run_batch(budget=900)
        self.assertEqual(fails,["VOD_SOURCE_SWITCH"])
        self.assertNotIn("VOD_SOURCE_SWITCH",trace)
        self.assertEqual(b["tests"]["arm64-v8a"]["cases"]["A05_SOURCE_BACKUP"],"VERIFIED")
        fails,b,trace=self.run_batch(budget=5)
        self.assertEqual(fails,list(self.CASES[1:]))
        self.assertEqual(trace,["INSTALL","A02","UNINSTALL"])
        self.assertIsNone(b["tests"]["arm64-v8a"]["source_settlement"])

    def test_strict_settlement_and_identity(self):
        with tempfile.TemporaryDirectory() as d:
            r=self.prepare(Path(d)/"result",profile=self.V)
            r.install("arm64-v8a","STARTED");r.install("arm64-v8a","VERIFIED",apk_sha256=APK)
            r.case("arm64-v8a","A02","STARTED");r.case("arm64-v8a","A02","VERIFIED")
            r.case("arm64-v8a","VOD_SOURCE_SWITCH","STARTED")
            for val in C["SOURCE_PROFILE_OUTCOMES"]:
                with self.assertRaises(ValueError):r.source_settlement("arm64-v8a",val)
            for p in C["SOURCE_PROFILE_STEPS"]["VOD_SOURCE_SWITCH"][:2]:
                r.local_phase("arm64-v8a","VOD_SOURCE_SWITCH",p)
            r.source_settlement("arm64-v8a","A_BODY_FLUSHED_AFTER_B_ACCEPTED")
            with self.assertRaises(ValueError):r.source_settlement("arm64-v8a","A_TRANSPORT_CLOSED_BEFORE_B_ACCEPTED")
            with self.assertRaises(ValueError):r.case("arm64-v8a","VOD_SOURCE_SWITCH","VERIFIED")
            r.local_phase("arm64-v8a","VOD_SOURCE_SWITCH",C["SOURCE_PROFILE_STEPS"]["VOD_SOURCE_SWITCH"][-1])
            r.case("arm64-v8a","VOD_SOURCE_SWITCH","VERIFIED")
            raw=C["encode"](r.load())
            with self.assertRaises(ValueError):C["decode"](raw,dict(WHO,attempt="2"))
            for flags in ({"regression":True,"source_profile":True},{"regression":True,"post_sweep":True,"source_profile":True}):
                with self.assertRaises(ValueError):C["Receipt"](Path(d)/"blocked",WHO).start(**flags)

    def test_bounded_source_and_reserve(self):
        for left,ok in ((1054.,False),(1055.,True),(1100.,True),(1121.,False)):
            with self.subTest(left=left):
                cut=P["source_deadline"](10.,10.+left)
                self.assertEqual(cut is not None,ok)
                if ok:self.assertGreaterEqual(10.+left-cut,675.)

    def test_fractional_monotonic_exact_caps_and_one_ulp_over(self):
        for now in (82.04379562043796,132.04379562043795,928.051094890511):
            for span in (1055.,1100.,1120.):
                with self.subTest(now=now,span=span):
                    end=now+span
                    cut=P["source_deadline"](now,end)
                    self.assertIsNotNone(cut)
                    self.assertGreaterEqual(cut,now+P["SOURCE_MIN"])
                    self.assertLessEqual(cut,now+P["SOURCE_MAX"])
                    self.assertLessEqual(cut,end-P["STORAGE_RESERVE"])
            self.assertIsNone(P["source_deadline"](now,math.nextafter(now+1120.,math.inf)))
            self.assertIsNone(P["source_deadline"](now,now+1054.))
        for now,end in ((math.nan,1120.),(0.,math.inf),(0.,0.),(-1.,-2.),(0,1120.)):
            self.assertIsNone(P["source_deadline"](now,end))

    def test_current_followup_marker_selects_source_profile_not_historic_followup(self):
        # A historical v17 batch rehearsal is not proof of the active selector.
        # Preserve the real current scope, without assigning a new lane.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            marker=root/".ac/fingmi593-tv-test"
            marker.parent.mkdir()
            marker.write_bytes(b"mode=full\nscope=tv-followup\nrun=20261225t005807z-01\n")
            resolve=A["RUNNER"]["regression_version"]
            with patch.dict(resolve.__globals__,{"__file__":str(root/"scripts/media-source/tv-emulator-test.py")}):
                self.assertEqual(resolve("full"),self.V)
            self.assertEqual(C["case_order"](self.V),self.CASES)
            self.assertNotEqual(self.V,C["FOLLOWUP_VERSION"])

    def test_absolute_admission_uses_same_cap_without_touching_guest_on_refusal(self):
        now=82.04379562043796
        deadline=now+P["SOURCE_MAX"]
        class ReachedSyntheticBoundary(Exception):pass
        calls=[]
        def fake_shell(*args,**kwargs):
            calls.append((args,kwargs))
            raise ReachedSyntheticBoundary()
        start=P["run_source"]
        args=({"shell":fake_shell},"arm64-v8a",APK,HERE.parent,None,None)
        with patch.dict(start.__globals__,{"time":SimpleNamespace(monotonic=lambda:now)}):
            with self.assertRaises(ReachedSyntheticBoundary):start(*args,deadline=deadline)
            self.assertEqual(len(calls),1)
            for denied in (math.nextafter(deadline,math.inf),now,float("inf"),float("nan")):
                with self.subTest(denied=denied),self.assertRaises(ValueError):
                    start(*args,deadline=denied)
            self.assertEqual(len(calls),1)

    def test_finishing_only_after_reverse_and_apk_readback(self):
        for mode in ("complete","closed","wrong-pin","foreign-route","residual","wrong-enum","absent-final","changed-api"):
            with self.subTest(mode=mode):
                facts=[];obs=[];trace=[];reverse_state=[""]
                props={"sys.boot_completed":"1","ro.build.version.sdk":"30",
                       "ro.kernel.qemu":"1","ro.dalvik.vm.native.bridge":"libndk_translation.so"}
                def shell(*x,timeout):
                    self.assertEqual(x[0],"getprop")
                    return props[x[1]]
                def adb(*x,timeout):
                    self.assertEqual(x,("reverse","--list"));return reverse_state[0]
                @contextmanager
                def reverse(tv,port):
                    reverse_state[0]="this round";trace.append("reverse")
                    try:yield
                    finally:
                        trace.append("cleanup")
                        if mode!="residual":reverse_state[0]=""
                g=SimpleNamespace(setup=lambda a:trace.append("setup"),
                      switch=lambda a,b:trace.append("seed"),home=lambda a:a=="south",d=None)
                def flow(g,wire,wait,report,cut):
                    trace.append("switch")
                    for fact in P["S"]["FACTS"][:2 if mode=="absent-final" else 3]:report(fact)
                    if mode=="changed-api":props["ro.build.version.sdk"]="28"
                    result=P["S"]["OUTCOMES"][0 if mode=="complete" else 3]
                    return P["S"]["Result"]("UNKNOWN" if mode=="wrong-enum" else result,mode=="complete")
                original=P["S"]["flow"];P["S"]["flow"]=flow
                try:
                    hook={"Fixture":lambda origin,*args:SimpleNamespace(origin=origin),
                          "BOOT":"/atlas-profiles.json","reverse":reverse}
                    args=({"shell":shell,"adb":adb,"wait":None},hook,{}, {},g,APK,facts.append,obs.append)
                    kw=dict(deadline=time.monotonic()+400.,installed=lambda sh,x:mode!="wrong-pin",
                         interfaces=lambda:[(1,"lo")]+([(2,"eth0")] if mode=="foreign-route" else []))
                    if mode in ("complete","closed"):
                        self.assertTrue(P["run_owned"](*args,**kw))
                        self.assertEqual(facts,list(P["S"]["FACTS"]))
                        self.assertEqual(obs,[P["S"]["OUTCOMES"][0 if mode=="complete" else 3]])
                        self.assertEqual(trace[-1],"cleanup")
                    else:
                        with self.assertRaises(ValueError):P["run_owned"](*args,**kw)
                        self.assertNotIn(P["S"]["FACTS"][-1],facts)
                        self.assertFalse(obs)
                finally:P["S"]["flow"]=original

    def test_current_live_last_station_publication(self):
        subprocess.run(["python3","-I","-B",str(HERE.parent/"live-station-owner/check.py")],
                       check=True,timeout=45)

    def test_local_normal_source_flow(self):
        subprocess.run(["python3","-I","-B",str(HERE/"test-source-switch-outcomes.py")],
                       check=True,timeout=25)
if __name__=="__main__":unittest.main(verbosity=2)
