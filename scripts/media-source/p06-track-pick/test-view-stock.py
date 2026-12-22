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
M=runpy.run_path(str(D.parent/"tv-ci-media.py"))
SNAP=S["O"]["P"]
APP=S["APP"]; MODULE=S["MODULE"]; INST=S["INST"]
API={"ro.build.version.sdk":"30","ro.kernel.qemu":"1","ro.dalvik.vm.native.bridge":"libndk_translation.so","sys.boot_completed":"1"}
ROUTES={"ac3":1,"eac3":2,"aac":0}

class Scenario:
    def __init__(self,fault=""):
        self.fault=fault;self.clock=Q["Clock"]();self.device=None
        self.out=[];self.apps=[];self.opens=0;self.modal=None;self.focus=0;self.selected=0
        self.removed=False;self.reversed=False;self.body=None
        self.surface="FULL" if self.fault=="already_full" else "COMPACT"
        self.xml_path=None;self.exit_count=0;self.reads=0
        self.empty_refusals=0;self.audio_actions=0;self.compact_reads=0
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
        if args==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
            assert self.device.video and not self.modal and self.surface=="COMPACT" and not check
            self.device.sends.append("CENTER")
            if self.fault!="unobserved_full_after_center":self.surface="FULL"
            return SimpleNamespace(returncode=0,stdout="")
        if args==("input","dpad","keyevent","KEYCODE_BACK") and self.modal is None:
            assert self.device.video and not check
            self.exit_count+=1
            if self.surface=="FULL":
                self.surface="FULL" if self.fault=="stayed_full_after_back" else "COMPACT"
                self.device.sends.append("BACK_FULL")
                return SimpleNamespace(returncode=0,stdout="")
        if SNAP["FILE"].fullmatch(args[-1]):
            assert not check and self.device.video and self.modal is None
            def output(s="",rc=0):return SimpleNamespace(stdout=s,returncode=rc)
            if args[0]=="test":return output(rc=0 if args[1]=="-e" and self.xml_path else 1)
            if args[:2]==("uiautomator","dump"):
                assert self.xml_path is None
                self.xml_path=args[-1]; self.reads+=1
                self.clock.t+=1.1
                return output("UI hierchary dumped")
            if args[:2]==("rm","-f"):
                assert self.xml_path==args[-1]
                self.xml_path=None;return output()
            assert self.xml_path==args[-1]
            f=(self.surface=="COMPACT" and self.fault!="wrong_compact_focus")
            current="Atlas593" if not (self.exit_count==1 and self.fault=="wrong_compact_after_back") else "Other"
            width=1280 if self.surface=="FULL" else 800
            data=(f'<?xml version="1.0" encoding="UTF-8"?><hierarchy rotation="0"><node package="{APP}" '
                  f'resource-id="{APP}:id/progressLayout" bounds="[0,0][1280,640]" enabled="true" focused="false">'
                  f'<node package="{APP}" resource-id="{APP}:id/video" class="android.widget.FrameLayout"'
                  f' bounds="[0,0][{width},450]" focused="{str(f).lower()}" clickable="true" focusable="true" enabled="true"/>'
                  f'<node package="{APP}" resource-id="{APP}:id/name" bounds="[860,22][1120,64]"'
                  f' text="{current}" enabled="true" focused="false"/></node></hierarchy>')
            if args[:3]==("stat","-c","%s"):return output(str(len(data.encode())))
            if args[0]=="cat":return output(data)
            raise AssertionError(args)
        if args==("dumpsys","window") and self.modal is not None:
            return f" mCurrentFocus=Window{{{self.modal} u0 {APP}/.ui.activity.VideoActivity}}\n"
        if args==("input","dpad","keyevent","KEYCODE_BACK") and self.modal is not None:
            self.modal=None
            return SimpleNamespace(returncode=0,stdout="")
        if args[:6]==("am","instrument","-w","-r","-e","mode") and args[-2]=="P06_COMPACT_READ_ONLY":
            assert self.modal is None and self.device.video and not check
            self.compact_reads+=1
            status=("GEOMETRY" if self.surface!="COMPACT" else
                    "TITLE" if self.exit_count==1 and self.fault=="wrong_compact_after_back" else
                    "NO_INPUT_FOCUS" if self.fault=="wrong_compact_focus" else "FOCUSED")
            if self.fault=="forged_compact_packet":
                return SimpleNamespace(returncode=0,stdout="P06_COMPACT_READ_FOCUSED")
            proof=status=="FOCUSED"
            return SimpleNamespace(returncode=0,stdout=(
                "INSTRUMENTATION_STATUS: probe=P06_COMPACT_READ_"+status+"\nINSTRUMENTATION_STATUS_CODE: 1\n"+
                ("INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1" if proof else
                 "INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0")+"\n"))
        if args[:5]==("am","instrument","-w","-r","-e"):
            assert self.modal is not None and not check
            mode=args[-2]
            for_case=mode==J["CHOICES"][1] and self.selected==0
            empty_at_select=for_case and (self.fault=="empty_repeat" or
                self.fault in ("empty_once","empty_changed_focus","empty_changed_owner","empty_late",
                                "empty_forged","partial_ack") and not self.empty_refusals)
            empty_at_read=(self.fault=="empty_at_read" and self.opens==2 and mode==J["READ"]
                           and not self.empty_refusals)
            if empty_at_select or empty_at_read:
                self.empty_refusals+=1
                rc=0
                tail=J["W"]["FAIL_FINISH"]
                reason="P06_FORMAT_REJECT_WINDOW_EMPTY"
                if self.fault=="empty_changed_focus": self.focus=2
                if self.fault=="empty_changed_owner": self.modal="af00"
                if self.fault=="empty_late":self.clock.t=373.
                if self.fault=="empty_forged":tail=J["W"]["FINISH"]
                if self.fault=="partial_ack":
                    reason="P06_FORMAT_REJECT_INPUT"
                    self.audio_actions+=1  # a partially acknowledged key may already have taken effect
                return SimpleNamespace(returncode=rc,stdout="INSTRUMENTATION_STATUS: probe="+reason+"\n"+
                                       "\n".join(tail)+"\n")
            if mode==J["READ"]:
                k=f"P06_FORMAT_PRIVATE;{self.selected};{self.focus}"
            else:
                to=J["CHOICES"].index(mode)
                self.apps.append(to)
                self.audio_actions+=1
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
        if mode=="OWNED_FULLSCREEN":
            full=self.device.video and self.modal is None and self.surface=="FULL"
            tag="OWNED_FULLSCREEN_READY" if full else "OWNED_FULLSCREEN_NOT_READY"
            if self.fault=="invalid_helper_protocol": tag="UNKNOWN"
            text=("INSTRUMENTATION_STATUS: probe="+tag+"\nINSTRUMENTATION_STATUS_CODE: 1\n"+
                  ("INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1" if full else
                   "INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0")+"\n")
            return M["parse_control_output"](mode,SimpleNamespace(returncode=0,stdout=text))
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
        self.assertEqual(x.device.sends,["VIEW","CENTER","BACK_FULL","BACK"])
        self.assertEqual((x.exit_count,x.xml_path),(2,None))
        self.assertEqual((x.reads,x.compact_reads),(0,2)) # same scoped read-only helper for compact entry and exit
        self.assertEqual(x.apps,[1,1,2,2,0,0,0])
        self.assertTrue(x.removed)
    def test_window_empty_has_one_guarded_read_only_recovery(self):
        for fault in ("empty_once","empty_at_read"):
            with self.subTest(fault=fault):
                x=Scenario(fault)
                self.assertTrue(x.run())
                self.assertEqual(tuple(x.out),J["STEP"])
                self.assertEqual((x.empty_refusals,x.audio_actions),(1,7))
                self.assertEqual(x.apps,[1,1,2,2,0,0,0])
                self.assertEqual(x.device.sends,["VIEW","CENTER","BACK_FULL","BACK"])
    def test_empty_window_recovery_stops_on_unproven_identity_or_ack(self):
        for fault,reason,attempts,possible in (
            ("empty_repeat","WINDOW_EMPTY",2,0),
            ("empty_changed_focus","EMPTY_RECOVERY_FOCUS_CHANGED",1,0),
            ("empty_changed_owner","MODAL_OWNER_CHANGED",1,0),
            ("empty_late","EMPTY_RECOVERY_NOT_ADMITTED",1,0),
            ("empty_forged","HELPER_RESULT_UNWITNESSED",1,0),
            ("partial_ack","PANEL_INPUT",1,1)):
            with self.subTest(fault=fault):
                x=Scenario(fault)
                with self.assertRaisesRegex(ValueError,reason):x.run()
                self.assertEqual(tuple(x.out),J["STEP"][:1])
                self.assertEqual((x.empty_refusals,x.audio_actions),(attempts,possible))
                self.assertFalse(x.apps)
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
        self.assertEqual((x.apps,x.out,x.device.sends),([],[],["VIEW","CENTER"]))
        self.assertTrue(x.removed)
    def test_fullscreen_already_observed_does_not_send_center(self):
        p=Scenario("already_full");self.assertTrue(p.run())
        self.assertEqual(p.device.sends,["VIEW","BACK_FULL","BACK"])
        self.assertEqual(tuple(p.out),J["STEP"])
    def test_missing_compact_focus_invalid_helper_or_full_cannot_send_blind_keys(self):
        for fault,code,sends in (("wrong_compact_focus","COMPACT_DIRECT_NO_INPUT_FOCUS",["VIEW"]),
             ("forged_compact_packet","COMPACT_DIRECT_PROTOCOL",["VIEW"]),
             ("invalid_helper_protocol","FULLSCREEN_HELPER_UNAVAILABLE",["VIEW"]),
             ("unobserved_full_after_center","FULLSCREEN_NOT_WITNESSED",["VIEW","CENTER"])):
            with self.subTest(fault=fault):
                p=Scenario(fault)
                with self.assertRaisesRegex(ValueError,code):p.run()
                self.assertEqual((p.device.sends,p.out,p.opens,p.xml_path),(sends,[],0,None))
                self.assertTrue(p.removed)
    def test_first_back_not_release_or_second_action_authorization(self):
        for fault in ("stayed_full_after_back","wrong_compact_after_back"):
            with self.subTest(fault=fault):
                p=Scenario(fault)
                with self.assertRaisesRegex(ValueError,"NORMAL_EXIT_UNWITNESSED"):p.run()
                self.assertEqual(p.device.sends,["VIEW","CENTER","BACK_FULL"])
                self.assertEqual((tuple(p.out),p.exit_count,p.xml_path),(J["STEP"][:4],1,None))
                self.assertTrue(p.removed)
if __name__=="__main__":
    ScopeTail=runpy.run_path(str(D/"test-compact-release.py"))["Tests"]
    unittest.main(verbosity=2)
