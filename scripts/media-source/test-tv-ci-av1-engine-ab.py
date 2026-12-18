
"""Independent local device doubles for normal engine settings and active UI; no Android."""
from pathlib import Path
from contextlib import contextmanager,redirect_stdout
from dataclasses import dataclass,replace
from io import StringIO
from tempfile import TemporaryDirectory
from unittest.mock import patch
import time
from types import SimpleNamespace
import runpy
import hashlib
import unittest

root=Path(__file__).parent
A=runpy.run_path(str(root/"tv-ci-av1-engine-ab.py"))
M=runpy.run_path(str(root/"tv-ci-media.py"))
C=runpy.run_path(str(root/"tv-ci-vod-codec.py"))

class Stop(Exception):pass
def require(b,k):
    if not b:raise Stop(k)
def wait(f,k,_t):
    maybe=f();require(maybe,k);return maybe

@dataclass(frozen=True)
class Play:
    owner:tuple=(21,30,0)
    record_tag:str="isolate"
    position:int=4000
    status:str="PLAYING"
    title:str="TITLE_MATCH"
    speed:float=1.

class Rig:
    IDs={"HomeActivity":"abc","SettingActivity":"def","SettingPlayerActivity":"9be"}
    def __init__(self,case=""):
        self.at="HomeActivity";self.engine="EXO";self.keys=[];self.pid="21";self.case=case
        self.started="home"
        if case=="preference inherited":self.engine="MPV"
    def sh(self,*args,**_):
        if args==("pidof",A["PKG"]):return self.pid
        assert args==("dumpsys","window")
        w=self.IDs[self.at]
        if self.case=="owner gone" and self.keys==["DPAD_CENTER"]:w="9bc"
        token=f"  mCurrentFocus=Window{{{w} u0 {A['PKG']}/.ui.activity.{self.at}}}"
        return token if self.case!="ambiguous" else token+"\n"+token
    def settings(self):self.at="SettingActivity"
    def op(self,which):
        assert which=="player" and self.at=="SettingActivity"
        self.at="SettingPlayerActivity"
    def key(self,tv,key,why):
        self.keys.append(key)
        if key=="DPAD_CENTER":
            assert self.at=="SettingPlayerActivity"
            if self.case!="toggle ignored":self.engine="MPV"
            if self.case=="process gone":self.pid="22"
            return
        assert key=="BACK"
        if self.case=="wrong exit":self.at="HomeActivity";return
        self.at="SettingActivity" if self.at=="SettingPlayerActivity" else "HomeActivity"
    def read(self,mode,timeout):
        assert self.at=="SettingPlayerActivity" and mode=="ENGINE_SETTING" and timeout==4
        return M["EngineSettingEvidence"](self.case!="unreadable","MOCK",self.engine)
    def go(self,name):
        t=dict(require=require,wait=wait,shell=self.sh,settings=self.settings,open_option=self.op)
        v=dict(PKG=A["PKG"],dpad_key=self.key)
        return A["choose"](t,v,self.read,name)

class Test(unittest.TestCase):
    def test_exo_default_and_one_normal_mpv_action(self):
        for name,planned in (("EXO",["BACK","BACK"]),("MPV",["DPAD_CENTER","BACK","BACK"])):
            r=Rig()
            self.assertEqual(r.go(name),name)
            self.assertEqual(r.keys,planned)
    def test_uncertain_settings_never_get_a_second_toggle(self):
        for tag,rc,effects in (
            ("ambiguous","NO_HOME_OWNER",[]),("preference inherited","SETTING_NOT_CONFIRMED",[]),
            ("unreadable","SETTING_NOT_CONFIRMED",[]),("toggle ignored","SETTING_NOT_CONFIRMED",["DPAD_CENTER"]),
            ("owner gone","SETTINGS_OWNER_REPLACED",["DPAD_CENTER"]),
            ("process gone","PROCESS_REPLACED",["DPAD_CENTER"]),
            ("wrong exit","BACK_WRONG_SETTINGS",["DPAD_CENTER","BACK"])):
            with self.subTest(tag=tag):
                r=Rig(tag)
                with self.assertRaisesRegex(Stop,rc):r.go("MPV")
                self.assertEqual(r.keys,effects)

    def test_engine_is_checked_on_actual_owner_not_merely_a_preference(self):
        for name in ("EXO","MPV"):
            ticks=iter((Play(),Play(position=4800)))
            expected=[]
            def view(label,timeout):
                self.assertEqual(timeout,8);expected.append(label);return True
            self.assertTrue(A["active"](name,view,lambda:next(ticks),
                 lambda a,b:(a.owner,a.record_tag)==(b.owner,b.record_tag),require))
            self.assertEqual(expected,["ENGINE_CHECK_"+name])
        ticks=iter((Play(),replace(Play(),record_tag="other")))
        with self.assertRaisesRegex(Stop,"SESSION_REPLACED"):
            A["active"]("MPV",lambda mode,timeout:True,lambda:next(ticks),lambda a,b:a.record_tag==b.record_tag,require)
        with self.assertRaisesRegex(Stop,"ENGINE_NOT_OBSERVED"):
            A["active"]("MPV",lambda mode,timeout:False,lambda:Play(),lambda a,b:True,require)

    def test_finite_wire_fails_wrong_signal_no_arbitrary_engine_text(self):
        for word,good in (("EXO",True),("MPV",True),("AUTO",False),("MPV\\nEXTRA",False)):
            r=SimpleNamespace(returncode=0,stdout="INSTRUMENTATION_STATUS: probe=ENGINE_SETTING_"+word+
                     "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
            outcome=M["parse_control_output"]("ENGINE_SETTING",r)
            self.assertEqual(bool(outcome),good)
            if good:self.assertEqual(outcome.engine,word)
        self.assertFalse(M["parse_control_output"]("ENGINE_SETTING",SimpleNamespace(returncode=1,stdout="MPV")))

class Wiring(unittest.TestCase):
    def test_exact_doorbell_and_case_order(self):
        S=runpy.run_path(str(root/"tv-ci-lane.py"))
        R=runpy.run_path(str(root/"tv-ci-receipt.py"))
        with TemporaryDirectory() as d:
            temp=Path(d);track=temp/".ac/fingmi593-tv-test";track.parent.mkdir()
            raw=b"mode=full\nscope=tv-av1-ab\nrun=20261218t103000z-01\n"
            track.write_bytes(raw)
            self.assertEqual(S["select_mode"](temp),"full")
            self.assertTrue(S["tv_av1_ab"](temp))
            for name in ("tv_natural","tv_coverage","tv_paging","tv_followup","xray_probe"):
                self.assertFalse(S[name](temp))
            for broken in (raw+b"probe=xray-call\n",raw+b"\n",raw.replace(b"103000",b"1034000")):
                track.write_bytes(broken)
                self.assertFalse(S["tv_av1_ab"](temp))
                with self.assertRaises(ValueError):S["select_mode"](temp)
            who={"run":"445","attempt":"1","source":"d"*40,"job":"android-test"}
            use=R["Receipt"](temp/"rc",who)
            with self.assertRaises(ValueError):use.start(regression=True,av1_ab=True,natural=True)
            use.start(regression=True,av1_ab=True)
            self.assertEqual(use.load()["suite"],R["AV1_AB_SUITE"])
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):use.advance(phase)
            with self.assertRaises((ValueError,KeyError)):use.install("armeabi-v7a","STARTED")
            use.install("arm64-v8a","STARTED")
            use.install("arm64-v8a","VERIFIED",apk_sha256="b"*64)
            with self.assertRaises((ValueError,KeyError)):use.case("arm64-v8a","P05_AV1","STARTED")
            for k in R["AV1_AB_CASES"]:
                use.case("arm64-v8a",k,"STARTED")
                self.assertFalse(R["complete"](use.load()))
                use.case("arm64-v8a",k,"VERIFIED")
            self.assertTrue(R["complete"](use.load()))

    def test_real_suite_uses_identical_authored_bytes_and_rejects_out_of_scope_profile(self):
        actual=C["run"]
        CState=C["paced_av1"]()
        R=runpy.run_path(str(root/"tv-ci-receipt.py"))
        who={"run":"448","attempt":"1","source":"d"*40,"job":"android-test"}
        parsed=[]
        for counter,case in enumerate(("P05_AV1_EXO","P05_AV1_MPV")):
            engine=("EXO","MPV")[counter]
            version=R["AV1_AB_VERSION"]
            def decide(tv,vod,controls,value):
                self.assertEqual(value,engine)
                parsed.append((case,"user-setting"))
                return value
            @contextmanager
            def payload(tv,first,second):
                self.assertEqual(first,b"authored MP4 peer")
                self.assertEqual(second,CState)
                parsed.append((case,hashlib.sha256(second).hexdigest()))
                raise Stop("HOST_STOP_BEFORE_CATALOG_BIND")
                yield
            who_state={"identity":who,"phase":"ANDROID_READY","v":version,
                       "tests":{"arm64-v8a":{"install":"VERIFIED","cases":{case:"STARTED"}}}}
            tv=dict(require=require,wait=wait,shell=lambda *a,**kw:self.fail("No device shell"),Stop=Stop,
                    REPORT=SimpleNamespace(who=who,load=lambda:who_state),CI={
                        "COVERAGE_VERSION":23,"PAGING_VERSION":24,"AV1_AB_VERSION":version})
            vod=dict(EPISODES=("E01","E02","E03"),MEDIA=("/p.mp4","/x.mkv","/n.mp4"),catalog_server=payload)
            with patch.object(C["socket"],"if_nameindex",return_value=[(1,"lo")]),patch.dict(actual.__globals__,{
                    "runpy":SimpleNamespace(run_path=lambda f:{"AB":A["AB"],"choose":decide})}):
                with self.assertRaisesRegex(Stop,"HOST_STOP_BEFORE_CATALOG_BIND"):
                    actual(tv,vod,{},case,b"authored MP4 peer",lambda *_:True,lambda *_:None,deadline=time.monotonic()+160.)
                who_state["v"]=R["PAGING_VERSION"]
                with self.assertRaisesRegex(Stop,"CODEC_SCOPE"):
                    actual(tv,vod,{},case,b"authored MP4 peer",lambda *_:True,lambda *_:None,deadline=time.monotonic()+160.)
        self.assertEqual(parsed,[("P05_AV1_EXO","user-setting"),("P05_AV1_EXO","1a1a807cf23ec5ef6354414d8ed897bae29f988ced893cff2d3ed67a05e0398c"),
                                ("P05_AV1_MPV","user-setting"),("P05_AV1_MPV","1a1a807cf23ec5ef6354414d8ed897bae29f988ced893cff2d3ed67a05e0398c")])

    def test_actual_batch_never_skips_mpv_because_exo_did_not_finish(self):
        R=runpy.run_path(str(root/"tv-ci-receipt.py"))
        S=runpy.run_path(str(root/"tv-emulator-test.py"))
        batch=S["batch"]
        with TemporaryDirectory() as d:
            folder=Path(d);(folder/"sample.mp4").write_bytes(b"local authored")
            who={"run":"446","attempt":"1","source":"d"*40,"job":"android-test"}
            rc=R["Receipt"](folder/"rc",who);rc.start(regression=True,av1_ab=True)
            for marker in ("RUNNER_READY","AVD_READY","ANDROID_READY"):rc.advance(marker)
            visited=[]
            @contextmanager
            def helper(*_):
                yield object()
            def shell(*a,**kw):
                if a==("pm","clear",S["PKG"]):return "Success"
                if a==("dumpsys","activity","lastanr"):return ""
                self.fail("new shell command outside simulated route")
            def adb(*a,**kw):
                if a==("uninstall",S["PKG"]):return "Success"
                if a[:1]==("logcat",):return ""
                self.fail("new adb command outside simulated route")
            def load(op):
                name=Path(op).name
                if name=="tv-ci-vod.py":return {}
                if name=="tv-ci-vod-pager.py":
                    def pager(*args,**kw):
                        visited.append("V02_CATEGORY")
                        return True
                    return {"run":pager}
                if name=="tv-ci-vod-rtsp.py":
                    def stream(*args,scheme,**kw):
                        visited.append({"rtsp":"P04_RTSP","rtspt":"P04_RTSPT"}[scheme])
                        return True
                    return {"run":stream}
                self.assertEqual(name,"tv-ci-vod-codec.py")
                def run(_env,_catalog,_media,case,*args,**kw):
                    visited.append(case)
                    return case=="P05_AV1_MPV"
                return {"run":run}
            env=dict(REPORT=rc,adb=adb,shell=shell,runpy=SimpleNamespace(run_path=load),
                start=lambda:None,package_info=lambda *_:visited.append("INSTALL"),
                manifest=lambda *_:visited.append("A02"),MEDIA={"MEDIA":{},"helper":helper})
            with StringIO() as wire,patch.dict(batch.__globals__,env),redirect_stdout(wire):
                result=batch("arm64-v8a",folder/"arm64.apk",folder,"c"*64,regression=({"MKV":{"/tracks.mkv":b"authored"}},time.monotonic()+675.))
                simulated=[z.split()[-1] for z in wire.getvalue().splitlines() if " TV_ACCEPTANCE_CASE_START " in z]
            self.assertEqual(visited,["INSTALL",*R["AV1_AB_CASES"]])
            self.assertEqual(simulated,list(R["AV1_AB_CASES"]))
            self.assertEqual(result,["P05_AV1_EXO"])
            self.assertEqual(rc.load()["tests"]["arm64-v8a"]["cases"]["P05_AV1_MPV"],"VERIFIED")
            self.assertFalse(R["complete"](rc.load()))
        print("HOST_AV1_PAIR_DISPATCH_ONLY; mock ADB, no Android evidence")

if __name__=="__main__":unittest.main(verbosity=2)
