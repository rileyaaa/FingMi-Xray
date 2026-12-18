from http.client import HTTPConnection
from pathlib import Path
import runpy
import time
from types import SimpleNamespace
from urllib.parse import urlsplit
import unittest

P=Path(__file__).resolve().parent
R=runpy.run_path(str(P/"tv-ci-resource-runtime.py"))
H=runpy.run_path(str(P/"test-tv-ci-resource-budget.py"),run_name="fixture_context")
PKG,ABI,CASE=map(R.__getitem__,("PKG","ABI","CASE"))
TITLE=R["TITLE"]
LO=lambda:((1,"lo"),)
FULL=75489
HEADER="MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\n"


class FakeAndroid:
    def __init__(self,scenario="",clock=400):
        self.scenario=scenario
        self.now=clock
        self.phase="HOME"
        self.pid="610"
        self.opens=0
        self.backs=0
        self.points=0
        self.opened=None
        self.reverse=None
        self.bound=False
        self.commands=[]
        self.observations=[]
        self.who={"run":"333","attempt":"1"}
        self.report={"v":35,"identity":self.who.copy(),"phase":"ANDROID_READY","tests":{ABI:{
            "install":"VERIFIED","apk_sha256":"a"*64,"cases":{CASE:"STARTED"}}}}
        if scenario=="prior-attempt":
            self.who["attempt"]="2"
        if scenario=="failed-install":
            self.report["tests"][ABI]["install"]="FAILED"
        if scenario=="other-profile":self.report["v"]=34
        if scenario=="old-receipt":
            self.report["identity"]["run"]="444"

    def clock(self):
        return self.now

    def sleep(self,duration):
        assert 0<duration<10
        time.sleep(.001)  # allow the real loopback write receipt to settle
        self.now+=duration

    def adb(self,*args,timeout):
        self.commands.append(args)
        assert args[0]=="reverse"
        if args[1]=="--list":
            if self.scenario=="malformed-reverse-list":return None
            return ("virtual "+self.reverse+" "+self.reverse) if self.bound else ""
        if args[1]=="--no-rebind":
            assert args[2]==args[3] and not self.bound
            self.reverse=args[2]
            self.bound=self.scenario!="unconfirmed-bind"
        else:
            assert args==("reverse","--remove",self.reverse) and self.bound
            if self.scenario!="stale-route":self.bound=False

    def actual_fixture_requests(self,address,slice_body):
        u=urlsplit(address)
        assert u.scheme=="http" and u.hostname=="127.0.0.1" and u.port
        assert self.reverse==f"tcp:{u.port}"
        c=HTTPConnection("127.0.0.1",u.port,timeout=2)
        try:
            if self.scenario=="head-only":
                c.request("HEAD",u.path)
                resp=c.getresponse()
                assert resp.status==200 and resp.read()==b""
                return
            rr=[(0,351),(352,FULL-1)] if not slice_body else [(0,351)]
            for a,b in rr:
                c.request("GET",u.path,headers={"Range":f"bytes={a}-{b}"})
                resp=c.getresponse()
                assert resp.status==206 and len(resp.read())==b-a+1
        finally:
            c.close()

    def shell(self,*args,timeout,check=True):
        assert 0<timeout<=12
        self.commands.append(args)
        if args==("getprop","ro.build.version.sdk"):
            return "28" if self.scenario=="wrong-api" else "30"
        if args==("pidof",PKG):
            return "777" if self.backs and self.scenario=="new-pid" else self.pid
        if args==("dumpsys","window"):
            name=R["VIDEO"] if self.phase=="VIDEO" else R["HOME"]
            identity="ab2" if self.phase=="VIDEO" else ("b70" if self.backs and self.scenario=="new-home-window" else "bad")
            line=f"  mCurrentFocus=Window{{{identity} u0 {name}}}"
            if self.scenario=="two-windows" and self.phase=="VIDEO":
                return line+"\n"+line
            return line
        if args==("cat","/proc/uptime"):
            return f"{self.now:.2f} 620.01"
        if args==("dumpsys","meminfo","-s",self.pid):
            assert self.phase=="HOME"
            self.points+=1
            return H["raw"](98000,pid=self.pid)
        if args==("dumpsys","media_session"):
            if self.phase=="HOME":
                return "" if self.backs and self.scenario=="dropped-dump" else HEADER
            elapsed=self.now-self.opened
            pos=460+int(elapsed*1000)
            stamp=int(self.now*1000)
            if self.scenario=="stale":
                stamp=int(self.opened*1000)
                pos=460
            if self.scenario=="jumped" and elapsed>=1:
                pos+=10000
            label="Other local film" if self.scenario=="wrong-title" else TITLE
            pid="660" if self.scenario=="foreign-session" else self.pid
            active="false" if self.scenario=="stale-inactive" else "true"
            return (HEADER+f"    synth {PKG}/synth (userId=0)\n"
                    f"      ownerPid={pid}, ownerUid=10074, userId=0\n      package={PKG}\n"
                    f"      active={active}\n      metadata: size=3, description={label}, null, null\n"
                    f"      state=PlaybackState {{state=3, position={pos}, speed=1.0, updated={stamp}}}\n")
        if args[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
            assert not check and self.phase=="HOME"
            assert args[5]=="-d" and args[7:]==("-t","video/mp4","--es","title",TITLE,"-n",R["EXTERNAL"])
            self.opens+=1
            if self.scenario=="rejected-intent":
                return SimpleNamespace(returncode=0,stdout="Status: ok\nError: missing activity")
            self.phase="VIDEO"
            self.opened=self.now
            self.actual_fixture_requests(args[6], self.scenario=="partial-body")
            return SimpleNamespace(returncode=0,stdout="Status: ok")
        if args==("input","dpad","keyevent","KEYCODE_BACK"):
            assert not check and self.phase=="VIDEO"
            self.backs+=1
            if self.scenario=="rejected-back":
                return SimpleNamespace(returncode=1,stdout="refused")
            self.phase="HOME"
            return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(args[0])

    def execute(self, seconds=250,iso=LO):
        env={"PKG":PKG,"REPORT":SimpleNamespace(who=self.who,load=lambda:self.report),
             "shell":self.shell,"adb":self.adb}
        return R["run"](env,self.observations.append,seconds=seconds,isolated=True,now=self.clock,
                         sleep=self.sleep,isolation=iso)


class Verify(unittest.TestCase):
    def test_exact_five_public_open_and_back_with_real_loopback_range_bytes(self):
        f=FakeAndroid()
        ans=f.execute()
        self.assertEqual(ans,"N04_BOUNDED_HOSTED_SAMPLE_NO_UPWARD_TREND")
        self.assertEqual((f.opens,f.backs,f.points),(5,5,15))
        self.assertEqual(set(f.observations),R["FIXED"])
        self.assertEqual(f.commands[-2:],[ ("reverse","--remove",f.reverse),("reverse","--list")])
        self.assertFalse(f.bound)

    def test_reject_wrong_scope_or_budget_before_any_adb(self):
        for name in ("prior-attempt","failed-install","old-receipt","other-profile","uplink","short"):
            with self.subTest(name=name):
                f=FakeAndroid(name)
                self.assertIsNone(f.execute(seconds=219 if name=="short" else 250,
                    iso=(lambda:((1,"lo"),(2,"eth0"))) if name=="uplink" else LO))
                self.assertEqual((f.commands,f.observations),([],[]))

    def test_wrong_api_never_claims_port(self):
        f=FakeAndroid("wrong-api")
        self.assertIsNone(f.execute())
        self.assertEqual(f.commands,[("getprop","ro.build.version.sdk")])

    def test_cannot_claim_play_or_repeat_bad_selector_partial_wrong_title_stale(self):
        for name in ("head-only","partial-body","wrong-title","stale","jumped","two-windows",
                     "foreign-session","stale-inactive","rejected-intent"):
            with self.subTest(name=name):
                f=FakeAndroid(name)
                self.assertIsNone(f.execute())
                self.assertEqual((f.opens,f.backs,f.points), (1,0,0))
                self.assertEqual(f.observations,[])
                self.assertEqual(f.commands[-2:],[ ("reverse","--remove",f.reverse),("reverse","--list")])
                self.assertFalse(f.bound)

    def test_cannot_claim_release_after_rejected_back_dropped_dumps_or_replaced_owner(self):
        for name in ("rejected-back","new-pid","new-home-window","dropped-dump"):
            with self.subTest(name=name):
                f=FakeAndroid(name)
                self.assertIsNone(f.execute())
                self.assertEqual((f.opens,f.backs,f.points),(1,1,0))
                self.assertEqual(f.observations,[])
                self.assertEqual(f.commands[-2:],[ ("reverse","--remove",f.reverse),("reverse","--list")])
                self.assertFalse(f.bound)

    def test_loopback_custody_and_stale_mapping_never_return_complete(self):
        for case,reason in (("malformed-reverse-list","N04_REVERSE_LIST_UNWITNESSED"),
                            ("unconfirmed-bind","N04_REVERSE_NOT_CONFIRMED"),
                            ("stale-route","N04_REVERSE_CLEANUP_UNWITNESSED")):
            with self.subTest(case=case):
                f=FakeAndroid(case)
                with self.assertRaisesRegex(ValueError,"^"+reason+"$"):f.execute()
                if case!="stale-route":
                    self.assertFalse(f.opens)
                    self.assertNotIn(("reverse","--remove",f.reverse),f.commands)

    def test_successful_predicate_completing_past_deadline_cannot_be_reused(self):
        f=FakeAndroid()
        io=R["Adapter"]({},None,None,None,None,None,None,f.now+5,now=f.clock,sleep=f.sleep)
        def expensive():
            f.sleep(2)
            return "EXPIRED_SUCCESS"
        self.assertIsNone(io.wait(expensive,1))

if __name__=="__main__":
    unittest.main(verbosity=2)
