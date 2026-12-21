"""Actual private track actor + loopback server; device instrumentation has only fake fixed replies."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

D=Path(__file__).resolve().parent
Q=runpy.run_path(str(D/"test-view-admission.py"),run_name="fake_guest")
S=runpy.run_path(str(D/"view_stock.py"))
J=S["J"]
APP=S["APP"]; MODULE=S["MODULE"]; INST=S["INST"]
API={"ro.build.version.sdk":"30","ro.kernel.qemu":"1","ro.dalvik.vm.native.bridge":"libndk_translation.so","sys.boot_completed":"1"}
ROUTES={"ac3":1,"eac3":2,"aac":0}

class Scenario:
    def __init__(self,fault=""):
        self.fault=fault;self.clock=Q["Clock"]();self.device=None
        self.out=[];self.apps=[];self.opens=0;self.modal=None;self.focus=0;self.selected=0
        self.removed=False;self.reversed=False;self.body=None
    @contextmanager
    def reverse(self,_tv,port):
        assert not self.reversed
        self.reversed=True
        self.device=Q["Device"](f"http://127.0.0.1:{port}",self.clock,
                      "service_after_back" if self.fault=="no_release" else "normal")
        self.device.body=self.body
        try:yield
        finally:
            self.removed=True
            if self.fault=="cleanup":raise ValueError("REVERSE_NOT_CLEARED")
    def sh(self,*args,timeout=3,check=True):
        if args[0]=="getprop":
            return "28" if self.fault=="wrong_sdk" and args[1]=="ro.build.version.sdk" else API[args[1]]
        if args==("pm","list","instrumentation",MODULE):
            return f"instrumentation:{INST} (target={MODULE})"
        assert self.device is not None
        if args==("dumpsys","window") and self.modal is not None:
            return f" mCurrentFocus=Window{{{self.modal} u0 {APP}/.ui.activity.VideoActivity}}\n"
        if args==("input","dpad","keyevent","KEYCODE_BACK") and self.modal is not None:
            self.modal=None
            return SimpleNamespace(returncode=0,stdout="")
        if args[:5]==("am","instrument","-w","-r","-e"):
            assert self.modal is not None and not check
            mode=args[-2]
            if mode==J["READ"]:
                k=f"P06_FORMAT_PRIVATE;{self.selected};{self.focus}"
            else:
                to=J["CHOICES"].index(mode)
                self.apps.append(to)
                if self.focus==to:
                    if not (self.fault=="restore_unapplied" and to==0):self.selected=to
                    self.modal=None; k="P06_FORMAT_ENTER_ACK"
                elif self.focus<to:
                    self.focus+=1;k="P06_FORMAT_NAV_DOWN"
                else:
                    self.focus-=1;k="P06_FORMAT_NAV_UP"
            return SimpleNamespace(returncode=0,stdout="INSTRUMENTATION_STATUS: probe="+k+"\n"+
                                   "\n".join(J["W"]["FINISH"])+"\n")
        return self.device.shell(*args,timeout=timeout,check=check)
    def controls(self,mode,timeout):
        if mode=="OWNED_FULLSCREEN":return self.device.video and self.modal is None
        assert mode=="AUDIO" and self.device.video and self.modal is None
        self.opens+=1;self.modal=hex(512+self.opens)[2:];self.focus=self.selected
        return True
    def wait(self,pred,why,sec):
        end=self.clock.now()+sec
        while self.clock.now()<end:
            x=pred()
            if x:return x
            self.clock.sleep(.2)
        raise ValueError(why)
    def run(self,*,scope=S["SCOPE"]):
        who={"job":"android-test","attempt":"1"};pin="a"*64;helper="b"*64
        def need(ok,reason):
            if not ok:raise ValueError(reason)
        def install(_sh,pkg):
            return "d"*64 if self.fault=="wrong_apk" else (pin if pkg==APP else helper)
        state={"v":S["VERSION"],"identity":who,"phase":"ANDROID_READY",
               "tests":{"arm64-v8a":{"apk_sha256":pin,"install":"VERIFIED","cases":{S["CASE"]:"STARTED"}}}}
        tv={"shell":self.sh,"wait":self.wait,"require":need}
        engine={"choose":lambda *a:"EXO","active":lambda want,c,p,s,n: self.fault!="not_exo" and p() is not None}
        real=S["M"]["local_asset"]
        @contextmanager
        def served(*a,**k):
            with real(*a,**k) as (address,proof):
                self.body=proof
                yield address,proof
        with patch.dict(S["M"],local_asset=served):
            return S["view_once"](tv,{},engine,S["M"]["C"],self.controls,self.out.append,scope=scope,
                ci=SimpleNamespace(who=who,load=lambda:state),apk_sha=pin,helper_sha=helper,media=Q["ASSET"],
                size=len(Q["ASSET"]),sha=Q["SHA"],deadline=400.,observe={"installed":install},
                reverse=self.reverse,now=self.clock.now,sleep=self.clock.sleep,
                ports=lambda:((1,"lo"),(2,"eth0")) if self.fault=="not_isolated" else ((1,"lo"),))

class Stock(unittest.TestCase):
    def test_normal_five_phases_fresh_view_not_catalogue(self):
        x=Scenario();self.assertTrue(x.run())
        self.assertEqual(tuple(x.out),J["STEP"])
        self.assertEqual(x.selected,0)
        self.assertEqual(x.device.sends,["VIEW","BACK"])
        self.assertEqual(x.apps,[1,1,2,2,0,0,0])
        self.assertTrue(x.removed)
    def test_reverse_failure_cannot_grant_final_phase(self):
        x=Scenario("cleanup")
        with self.assertRaisesRegex(ValueError,"REVERSE_NOT_CLEARED"):x.run()
        self.assertEqual(tuple(x.out),J["STEP"][:4])
        self.assertTrue(x.removed)
    def test_missing_audio_restore_and_release_remain_separate(self):
        for f,p,code in (("restore_unapplied",3,"APPLIED_ROW_UNWITNESSED"),("no_release",4,"NORMAL_EXIT_UNWITNESSED")):
            with self.subTest(f=f):
                x=Scenario(f)
                with self.assertRaisesRegex(ValueError,code):x.run()
                self.assertEqual(tuple(x.out),J["STEP"][:p])
                self.assertTrue(x.removed)
    def test_candidate_does_not_run_outside_hosted_local_scope(self):
        for f,reason in (("not_isolated","HOSTED_SCOPE"),("wrong_apk","EXACT_PAIR"),("wrong_sdk","API_ABI")):
            with self.subTest(f=f):
                x=Scenario(f)
                with self.assertRaisesRegex(ValueError,reason):x.run()
                self.assertIsNone(x.device); self.assertEqual(x.out,[])
        x=Scenario()
        with self.assertRaisesRegex(ValueError,"HOSTED_SCOPE"):x.run(scope="tv-p06-track-pick")
        self.assertIsNone(x.device)
    def test_exo_preference_is_not_observed_exo(self):
        x=Scenario("not_exo")
        with self.assertRaisesRegex(ValueError,"ACTUAL_EXO"):x.run()
        self.assertEqual((x.apps,x.out,x.device.sends),([],[],["VIEW"]))
        self.assertTrue(x.removed)
if __name__=="__main__":unittest.main(verbosity=2)
