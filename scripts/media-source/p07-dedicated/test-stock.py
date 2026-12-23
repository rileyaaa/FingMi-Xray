import hashlib, runpy, time, unittest
from pathlib import Path
from types import SimpleNamespace as Reply
from contextlib import nullcontext
from urllib.request import Request, urlopen

D=Path(__file__).resolve().parent
S=runpy.run_path(str(D/"stock-driver.py"));r=S["W"]["deps"]();p=S["P"]
PKG=S["PKG"];TAG="androidx.media3.session.id."
TITLE=r.runtime["TITLE"];ABSENT="\n".join((r.runtime["MEDIA_HEAD"],"","0 sessions listeners.","Global priority session is null",
   "User Records:","Record for full_user=0","  Volume key long-press listener: null",
   "  Volume key long-press listener package: null","  Media key listener: null",
   "  Media key listener package: null","  OnMediaKeyEventDispatchedListener: added 0 listener(s)",
   "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)",
   "  Last MediaButtonReceiver: null","  Media button session is null",
   "  Sessions Stack - have 0 sessions:","Audio playback (lastly played comes first)",""))
class Shell:
    def __init__(self,origin,media,clip,scenario):
        self.origin,self.media,self.clip=origin,media,clip
        self.scenario=scenario;self.t=350000;self.pid="5555";self.start=0
        self.on=None;self.path=None;self.pub=0;self.pos=0;self.last=0;self.actions=[];self.pending_until=None
    def advance(self,d):
        self.t+=d
        self.t+=(10-self.t%10)%10
        if self.pending_until is not None and self.t>=self.pending_until:
            self.on="PLAYING";self.pub=self.last=self.t;self.pending_until=None
        if self.on=="PLAYING" and self.t-self.last>=900:
            self.pos+=self.t-self.last;self.last=self.t;self.pub=self.t
    def clock(self):return self.t/1000.
    def delay(self,s):self.advance(round(s*1000))
    def sh(self,*args,timeout,check=True):
        self.advance(50)
        if args==("pidof",PKG):return self.pid
        if args==("cat","/proc/uptime"):return "%d.%02d 0.00"%(self.t//1000,self.t%1000//10)
        if args==("dumpsys","window","displays"):
            win,activity=("aabb","VideoActivity") if self.on else ("88ee","HomeActivity")
            owner=f"    mCurrentFocus=Window{{{win} u0 {PKG}/.ui.activity.{activity}}}\n"
            prefix=S["HEAD"]+"\n  Display: mDisplayId=0 stacks=1\n"
            if self.on and self.scenario=="stale window":return prefix+"Last ANR\n"+owner
            if self.on and self.scenario=="wrong display":return prefix.replace("Id=0","Id=3")+owner
            return prefix+owner
        if args==("dumpsys","media_session"):
            if self.on is None:return ABSENT
            status=2 if self.on=="PAUSED" else 3
            hint=TAG if self.scenario!="foreign route" else "foreign"
            title=TITLE if self.scenario!="wrong title" else "AtlasWrongFixture"
            return "\n".join((r.runtime["MEDIA_HEAD"],"","1 sessions listeners.","Global priority session is null","User Records:",
              "Record for full_user=0","  Media key listener: null",f"  Media button session is {PKG}/{hint} (userId=0)",
              "  Sessions Stack - have 1 sessions:",f"    {TAG} {PKG}/{TAG} (userId=0)",
              f"      ownerPid={self.pid}, ownerUid=10168, userId=0",f"      package={PKG}","      active=true",
              f"      metadata: description={title}, null, null",
              f"      state=PlaybackState {{state={status}, position={self.pos}, speed={1. if status==3 else 0.}, updated={self.pub}}}",""))
        if args==("dumpsys","activity","services",S["S"]):
            kept=self.scenario=="service remains" and self.actions and self.actions[-1]=="KEYCODE_BACK"
            return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n"+("ServiceRecord{retained}" if self.on or kept else "(nothing)")
        if args[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
            assert self.on is None and not check and args[7:]==("-t","video/mp4","--es","title",TITLE,"-n",r.runtime["EXTERNAL"])
            self.path=args[6].removeprefix(self.origin)
            rng={"Range":"bytes=0-1000"} if self.scenario=="incomplete body" else {}
            with urlopen(Request(self.origin+self.path,headers=rng),timeout=2) as reply:
                data=reply.read();assert data==self.media[:len(data)]
            if rng=={}:
                stop=time.monotonic()+.75
                while time.monotonic()<stop and not self.clip.witnessed(self.path):time.sleep(.002)
                assert self.clip.witnessed(self.path)
            self.on="PAUSED" if self.scenario in ("initial pause then play","never plays") else "PLAYING"
            if self.scenario=="initial pause then play":self.pending_until=self.t+2900
            self.pub=self.last=self.t
            return Reply(returncode=0,stdout="Status: ok\nComplete")
        if args[:3]==("input","dpad","keyevent"):
            key=args[-1];assert not check
            self.actions.append(key)
            if key=="KEYCODE_BACK":assert self.on=="PLAYING";self.on=None
            else:
                if key==p["PAUSE"]:assert self.on=="PLAYING";self.on="PAUSED"
                if key==p["PLAY"]:assert self.on=="PAUSED";self.on="PLAYING"
                if key==p["FORWARD"]:assert self.on=="PAUSED";self.pos+=30000 if self.scenario=="duplicate forward" else 15000
                if key==p["REWIND"]:assert self.on=="PAUSED"; self.pos-=5000
                self.pub=self.last=self.t
            return Reply(returncode=0,stdout="")
        raise AssertionError(args)

class Cases(unittest.TestCase):
    def test_exact_stock_clip_adapter_with_real_transport_and_only_supported_remote(self):
        media=S["sealed"]()
        for scenario,keys,facts,reason in (("",(*p["KEYS"],"KEYCODE_BACK"),4,None),
            ("initial pause then play",(*p["KEYS"],"KEYCODE_BACK"),4,None),
            ("incomplete body",(),0,"FIRST_COMPLETE_BODY_UNWITNESSED"),
            ("foreign route",(),0,"FIRST_BUTTON_ROUTE_UNWITNESSED"),
            ("wrong title",(),0,"FIRST_SESSION_UNWITNESSED"),
            ("never plays",(),0,"FIRST_PLAYING_UNWITNESSED"),
            ("stale window",(),0,"FIRST_VIDEO_FOCUS_UNWITNESSED"),
            ("wrong display",(),0,"FIRST_VIDEO_FOCUS_UNWITNESSED"),
            ("duplicate forward",p["KEYS"][:2],1,"SEEK_DISTANCE_FORWARD_THIRTY_SECOND_DELTA"),
            ("service remains",(*p["KEYS"],"KEYCODE_BACK"),3,"RELEASE_OR_PROGRESS")):
            with self.subTest(scenario=scenario):
                clip=S["scoped_clip"](r,media);seen=[]
                with S["W"]["listener"](r,clip,r.fixture["Handler"],lambda _:nullcontext()) as origin:
                    guest=Shell(origin,media,clip,scenario)
                    x=S["Device"]({"PKG":PKG,"shell":guest.sh},origin,600.,clip,r,guest.pid,clock=guest.clock,sleep=guest.delay)
                    def run():
                        return p["journey"](x,seen.append,deadline=599.,title=TITLE,clock=guest.clock)
                    if reason is None:self.assertIs(run(),True);self.assertTrue(clip.quiet())
                    else:
                        with self.assertRaisesRegex(ValueError,"^P07_DEDICATED_"+reason+"$"):run()
                    self.assertEqual(tuple(guest.actions),keys)
                    self.assertEqual(tuple(seen),p["PHASES"][:facts])
if __name__=="__main__":
    # The existing preflight calls this file; keep the pinned old tests,
    # and add the independent stock adapter + scoped receipt gates only.
    loader=unittest.defaultTestLoader
    suite=loader.loadTestsFromTestCase(Cases)
    for name,case_class in (("test-stock-center.py","Spec"),("test-owned-admission.py","Gates")):
        scope=runpy.run_path(str(D/name))
        suite.addTests(loader.loadTestsFromTestCase(scope[case_class]))
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
