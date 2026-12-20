from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS

M=run_path("focused-preview-case.py")
proof=run_path(str((Path(__file__).resolve().parent.parent/"tv-ci-media-proof.py")))
C=M["C"]
WIN="video-fixture"
def point(t,status="PAUSED",position=13000,stamp=5000,**kw):
    return C["Sample"](float(t),WIN,NS(**(dict(owner=(461,10297,0),record_tag="exact_test",active=True,
         title="TITLE_MATCH",status=status,position=position,updated=stamp,speed=1. if status=="PLAYING" else 0.)|kw)))
def signal(v):
    return NS(returncode=0,stdout=f"INSTRUMENTATION_STATUS: probe={v}\nINSTRUMENTATION_STATUS_CODE: 1\n"
          "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
class Rig:
    def __init__(self,fail=None):
        self.now=100.;self.fail=fail;self.events=[];self.opened=0
    def clock(self):return self.now
    def window(self):return "alien" if self.fail=="foreign" else WIN
    def full_fresh_active_movie(self):return self.fail!="early"
    def owned_fullscreen(self,w):
        return w==WIN and (self.fail!="hide" or M["CANCEL_MODE"] not in self.events)
    def normal_pause(self,w):
        self.events.append("PAUSE");return self.fail!="pause"
    def paused_pair(self,w,*,deadline):
        self.now=102.1;return point(101),point(102)
    def open_overlay(self,w):
        self.opened+=1;self.events.append("MENU");self.now+=.35;return self.fail!="MENU"
    def probe(self,mode,w):
        assert w==WIN
        self.events.append(mode);self.now+=.3
        if mode==M["FOCUS"]:return signal("FOCUS_UNKNOWN" if self.fail=="FOCUS" else "P07_FOCUSED_BAR_WITNESSED")
        if mode==M["CANCEL_MODE"]:return signal("P07_TIMER" if self.fail=="TIMER" else C["ON_CANCEL"])
        if mode==M["COMMIT_MODE"]:
            if self.fail=="late":self.now+=3.0
            return signal(C["ON_COMMIT"])
        raise AssertionError(mode)
    def sample(self):
        self.now+=.04;return point(self.now,position=13200 if self.fail=="UNSTABLE" else 13000)
    def paused_after(self,w,*,not_before,deadline):
        self.now=not_before+1.09
        a=point(not_before+.1)
        b=point(self.now,position=22750 if self.fail=="JUMPED" else 13000)
        return a,b
    def playing_pair(self,w,*,deadline):
        self.now+=1.85
        target=14000 if self.fail=="RESUME_ONLY" else 23200
        return point(self.now-1.1,status="PLAYING",position=target,stamp=5620),point(
            self.now,status="PLAYING",position=target+1100,stamp=6720)
    def normal_back_and_release(self,w):
        self.events.append("RELEASE");return self.fail!="RELEASE"

def play(fail):
    kit=Rig(fail);out=[]
    try:status=M["run"](kit,proof,out.append,cut=500.,clock=kit.clock)
    except ValueError as err:status=str(err)
    return kit,out,status

k,o,s=play(None);assert s is True and tuple(o)==M["STEPS"]
assert k.events==["PAUSE","MENU",M["FOCUS"],M["CANCEL_MODE"],"MENU",M["FOCUS"],M["COMMIT_MODE"],"RELEASE"]
for fail,count,last in (("early",0,None),("foreign",0,None),("pause",0,"PAUSE"),("MENU",0,"MENU"),
      ("FOCUS",0,M["FOCUS"]),("UNSTABLE",0,M["FOCUS"]),("TIMER",1,M["CANCEL_MODE"]),
      ("hide",1,M["CANCEL_MODE"]),("JUMPED",1,M["CANCEL_MODE"]),("late",2,M["COMMIT_MODE"]),
      ("RESUME_ONLY",2,M["COMMIT_MODE"]),("RELEASE",3,"RELEASE")):
    k,o,s=play(fail)
    assert s is not True and len(o)==count and (k.events[-1] if k.events else None)==last,(fail,o,s)
print("P07_NORMAL_PREVIEW_CASE 1 full / 12 exact partial/refusal paths; fake device and real stock ledger only")

class FocusObservation(Rig):
    def __init__(self,marker):super().__init__(None);self.marker=marker
    def probe(self,mode,owner):
        if mode!=M["FOCUS"]:return super().probe(mode,owner)
        return NS(returncode=0,stdout=self.marker)
def refusal(marker):
    return f"INSTRUMENTATION_STATUS: probe={marker}\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n"
for gate in ("ENTRY","REOPEN"):
    for hint in sorted(M["FOCUS_FAILURES"]):
        x=FocusObservation(refusal(f"P07_FOCUS_{hint}_UNWITNESSED"))
        try:M["focused"](x,WIN,gate)
        except ValueError as error:assert str(error)==f"P07_{gate}_{hint}_UNWITNESSED"
        else:raise AssertionError("refused readiness was accepted")
        assert x.events==["MENU"]
for unknown in (refusal("P07_FOCUS_UNKNOWN_UNWITNESSED"),refusal("P07_FOCUS_UP_DISPATCH_UNWITNESSED")+"EXTRA"):
    x=FocusObservation(unknown)
    try:M["focused"](x,WIN,"ENTRY")
    except ValueError as error:assert str(error)=="P07_FOCUSED_BAR_UNWITNESSED"
    else:raise AssertionError("invalid finite reply")
print("P07_FOCUS_FINITE_NO_RAW_REPLY 10/10; no keys after failed focus")
