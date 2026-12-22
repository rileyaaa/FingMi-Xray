"""Normal fullscreen then two Back boundaries through exact WMS/UI helpers."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as Arg
from unittest import TestCase, main
from unittest.mock import patch

D=Path(__file__).resolve().parent;B=D.parent
J=run_path(str(D/"journey.py"))
V=run_path(str(B/"tv-ci-vod.py"));M=run_path(str(B/"tv-ci-media.py"))
P=run_path(str(B/"tv-ci-media-proof.py"));R=run_path(str(B/"l05-channel/release.py"))
FIX=run_path(str(D/"test-journey.py"))
APP=J["APP"];TITLE=V["EPISODES"][1]
SHAPE="0,0,50,20/0,40,300,80/0,82,300,110/0,82,50,110/60,82,110,110/0,40,60,80/62,40,122,80/124,40,184,80"

def reply(signal,ok=True):
    return Arg(returncode=0,stdout=f"INSTRUMENTATION_STATUS: probe={signal}\nINSTRUMENTATION_STATUS_CODE: 1\n"+
      ("INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n" if ok else
       "INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n"))

class PathProof:
    def __init__(self,case):
        self.case=case;self.pid="5512";self.current="VideoActivity";self.token="ce21"
        self.view="DETAIL";self.keys=[];self.proofs=[];self.now=100.0;self.start=None
        self.open=False;self.full=False;self.end=None;self.exited=False;self.focus=2
    def clock(self):return self.now
    def sleep(self,v):
        assert v>=0
        self.now+=v
    def sample(self):
        clock=self.clock()
        if self.start is None:return J["Sample"](clock,0,0,("0A",),"PREPARED")
        if self.case=="no-sender":return J["Sample"](clock,0,0,("0A",),"PREPARED")
        if self.case=="eof" and self.exited:self.sleep(13.0)
        elapsed=max(0.,self.now-self.start)
        con=() if self.exited else ("01",)
        return J["Sample"](self.now,int(elapsed*12)+1,int(elapsed*1e6),con,"STREAMING")
    def key(self,key):
        self.keys.append(key)
        if key=="DPAD_CENTER":
            if self.start is None:self.start=self.now
            elif not self.full and not self.open:
                self.full=self.open=True;self.view="FULL"
            else:raise AssertionError("double fullscreen attempt")
        elif key=="BACK":
            if self.full:
                self.full=False;self.view="DETAIL";self.focus=1 if self.case=="wrong-return-focus" else 2
                if self.case=="wrong-return-owner":self.token="e83a"
            elif self.open:
                self.current,self.token="VodActivity","ed72"
                self.exited=True
            else:raise AssertionError("back before fullscreen")
        else:raise AssertionError(key)
    def shell(self,*a,timeout=4,check=True):
        self.sleep(.02)
        if a==("dumpsys","window"):return f"  mCurrentFocus=Window{{{self.token} u0 {APP}/{APP}.ui.activity.{self.current}}}"
        if a==("pidof",APP):return self.pid
        if a[:3]==("input","dpad","keyevent"):
            self.key(a[-1].removeprefix("KEYCODE_"))
            return Arg(returncode=0,stdout="")
        if a[:3]==("dumpsys","activity","services"):
            return R["SERVICE_HEAD"]+"\n"+(f"  * ServiceRecord{{33d4 u0 {R['COMPONENT']}}}" if self.case=="service-retained" else "  (nothing)")
        assert a==("dumpsys","media_session"),a
        if self.exited and self.case!="session-retained":
            return FIX["FIRST"]+"  Media button session is null\n  Sessions Stack - have 0 sessions:\n"+FIX["LAST"]
        title=V["EPISODES"][0] if self.case=="wrong-episode" else TITLE
        assert self.start is not None
        return FIX["FIRST"]+f"""  Media button session is {APP}/Fixture (userId=0)
  Sessions Stack - have 1 sessions:
    Fixture {APP}/Fixture (userId=0)
      ownerPid={self.pid}, ownerUid=10371, userId=0
      package={APP}
      launchIntent=null
      mediaButtonReceiver=null
      active=true
      flags=3
      rating type=0
      controllers: 0
      state=PlaybackState {{state=3, position=-1, buffered position=-1, speed=0.0, updated=200000, actions=543, custom actions=[], active item id=2, error=null}}
      audioAttrs=null
      volumeType=1, controlType=2, max=15, current=3
      metadata: count=3, description={V["SHOW"]}, {title}
      queueTitle=null, size=0
"""+FIX["LAST"]
    def wait(self,f,why,seconds):
        until=self.now+seconds
        while self.now<until:
            value=f()
            if value:return value
            self.sleep(.23)
        raise ValueError(why)
    def controls(self,mode,*,timeout):
        assert timeout>=1.
        self.sleep(.28)
        if mode=="VOD_DETAIL":
            loc="62,40,122,80" if self.focus==2 else "0,40,60,80"
            msg=f"VOD_DETAIL_READY;48;123;R;episode,E{self.focus},{loc};{SHAPE}"
            raw=reply(msg) if self.view=="DETAIL" else reply("VOD_DETAIL_NOT_READY",False)
        elif mode=="OWNED_FULLSCREEN":
            denied=(self.case=="cannot-fullscreen" or self.case=="cannot-close-overlay" and
                    self.start is not None and self.now-self.start>13)
            raw=reply("OWNED_FULLSCREEN_READY") if self.full and not denied else reply("OWNED_FULLSCREEN_NOT_READY",False)
        elif mode in J["VISION"]["WINDOW_MODES"]:
            raw=reply("GRID_NOT_WITNESSED",False) if mode.endswith("LATE") and self.case=="no-composed-late" else reply(mode)
        else:raise AssertionError(mode)
        return M["parse_control_output"](mode,raw)
    def execute(self):
        tv=dict(shell=self.shell,wait=self.wait,require=J["need"],Stop=ValueError)
        owner=V["DetailOwner"](self.pid,self.token)
        # Reuse real current window, Detail, normal input and release. Only
        # pre-play catalogue navigation and the ADB/guest boundary are doubled.
        def open_once(*a):
            return J["VO"]["open_once"](*a,clock=self.clock)
        def first_back(*a):
            return J["VO"]["first_back"](*a,clock=self.clock)
        def optics(*a,**k):
            return J["VISION"]["read"](*a,**k,clock=self.clock,sleep=self.sleep)
        shadow=dict(input_catalog=lambda *_:owner,time=Arg(monotonic=self.clock),
                    VO={**J["VO"],"open_once":open_once,"first_back":first_back},
                    VISION={**J["VISION"],"read":optics})
        with patch.dict(J["exercise"].__globals__,shadow):
            return J["exercise"](tv,V,P,self.controls,self,"localhost-synthetic",None,R,
                                 self.proofs.append,lambda _:True,self.now+60.,visual=True)

class Tests(TestCase):
    def test_owned_full_normal_return_and_release(self):
        app=PathProof("good");self.assertTrue(app.execute())
        self.assertEqual(app.keys,["DPAD_CENTER","DPAD_CENTER","BACK","BACK"])
        self.assertEqual(app.proofs,list(J["VISUAL_STEPS"][:2]))
        self.assertTrue(app.exited)
    def test_reject_before_any_new_unauthorized_key(self):
        for label,keys,hits,reason in (
          ("wrong-episode",["DPAD_CENTER"],1,"P04_RTMP_VISUAL_EPISODE_NOT_READY"),
          ("no-sender",["DPAD_CENTER"],1,"P04_RTMP_VISUAL_EPISODE_NOT_READY"),
          ("cannot-fullscreen",["DPAD_CENTER","DPAD_CENTER"],1,"P04_RTMP_VISUAL_FULLSCREEN_NOT_WITNESSED"),
          ("no-composed-late",["DPAD_CENTER","DPAD_CENTER"],1,"P04_VISUAL_CONTROL_BUDGET"),
          ("cannot-close-overlay",["DPAD_CENTER","DPAD_CENTER"],2,"P04_RTMP_VISUAL_FIRST_BACK_UNWITNESSED"),
          ("wrong-return-focus",["DPAD_CENTER","DPAD_CENTER","BACK"],2,"P04_RTMP_VISUAL_NORMAL_DETAIL_UNWITNESSED"),
          ("wrong-return-owner",["DPAD_CENTER","DPAD_CENTER","BACK"],2,"VOD_DETAIL_OWNER_CHANGED_WINDOW"),
          ("session-retained",["DPAD_CENTER","DPAD_CENTER","BACK","BACK"],2,"P04_RTMP_DID_NOT_RELEASE"),
          ("service-retained",["DPAD_CENTER","DPAD_CENTER","BACK","BACK"],2,"P04_RTMP_DID_NOT_RELEASE"),
          ("eof",["DPAD_CENTER","DPAD_CENTER","BACK","BACK"],2,"P04_RTMP_DID_NOT_RELEASE"),
        ):
            with self.subTest(label):
                app=PathProof(label)
                with self.assertRaisesRegex(ValueError,"^"+reason+"$"):app.execute()
                self.assertEqual(app.keys,keys)
                self.assertEqual(len(app.proofs),hits)
        print("P04_V93_ORDINARY_FULLSCREEN_AND_TWO_BACK 11/11 integrated real parser, only guest doubled")

if __name__=="__main__":main(verbosity=2)
