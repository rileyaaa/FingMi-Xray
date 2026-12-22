"""P05 stock ordinary-key pilot over a separately verified same-APK adapter."""
from dataclasses import dataclass,replace
from pathlib import Path
from runpy import run_path
import math

P=run_path(str(Path(__file__).with_name("normal-scale-picker.py")))

def need(ok,status):
    if not ok:raise ValueError(status)

@dataclass(frozen=True)
class Pub:
    pid:int
    uid:int
    activity:str
    window:str
    record:str
    title:str
    state:str
    updated:int
    pos:int

def control(d,expected,*,write,deadline,clock):
    """Caller admits the isolated APK and helper; no direct device access here.

    d.full() must run only the existing signed OWNED_FULLSCREEN. d.read_rail()
    must perform the single paused, owned XML read with a stable WMS role.
    A Center on the visible scale row is never sent in the cold-read path.
    """
    need(type(write) is bool and expected in P["NAMES"] and (not write or expected=="Original")
         and type(deadline) is float and math.isfinite(deadline) and 23<=deadline-clock()<=130,"P05_PILOT_TIME")
    old=d.session()
    need(type(old) is Pub and old.state=="PLAYING" and old.pos>=0 and d.full() is True,
         "P05_PILOT_OWNED_BASELINE")
    def same(x):
        return type(x) is Pub and (x.pid,x.uid,x.activity,x.window,x.record,x.title)==(
            old.pid,old.uid,old.activity,old.window,old.record,old.title)
    def state(want,after):
        x=d.session()
        need(same(x) and clock()<deadline,"P05_PILOT_OWNER")
        return x if x.state==want and x.updated>after else None
    def send(k,context):
        need(clock()<deadline and d.key(k,context) is True,"P05_PILOT_KEY_UNWITNESSED")
    latest=d.session()
    need(same(latest) and latest.state=="PLAYING" and old.updated<=latest.updated
         and old.pos<=latest.pos<=old.pos+4500,"P05_PILOT_OWNED_BASELINE")
    send("DPAD_CENTER","FULLSCREEN_PAUSE")
    frozen=d.wait(lambda:state("PAUSED",latest.updated),"P05_PILOT_PAUSE_UNWITNESSED",7.)
    need(type(frozen) is Pub and d.full() is True,"P05_PILOT_STILL_OWNED_PAUSED")
    send("MENU","OPEN_RAIL")
    owner,xml=d.read_rail()
    observed=clock()
    need(owner.pid==old.pid and owner.activity_record==old.activity and owner.wms_window==old.window
         and owner.video_session==old.record and owner.title==old.title and owner.state=="PAUSED",
         "P05_PILOT_RAIL_OWNER")
    def dispatch(k):
        send("DPAD_"+k,"OWNED_SCALE_WRITE" if k=="CENTER" else "OWNED_RAIL_NAVIGATION")
        return True
    outcome,ready=P["probe"](owner,expected,change=write,sample=d.read_rail,key=dispatch,wait=d.wait,
                       deadline=min(deadline-13.,clock()+35.),clock=clock,
                       initial_witness=(owner,xml,observed),with_rail=True)
    need(outcome==("Fill" if write else expected),"P05_PILOT_SCALE_UNWITNESSED")
    if d.full() is not True:
        # ready has two equal post-key owned samples. The actor performs
        # another fresh independent focus/label check before closing.
        need(type(ready) is P["Rail"] and ready.owner==owner and same(d.session()),
             "P05_PILOT_RAIL_EXIT_OWNER")
        send("MENU","CLOSE_RAIL")
    note=d.session()
    need(same(note) and note.state=="PAUSED" and d.full() is True,"P05_PILOT_RESUME_OWNER")
    send("DPAD_CENTER","FULLSCREEN_RESUME")
    active=d.wait(lambda:state("PLAYING",note.updated),"P05_PILOT_RESUME_UNWITNESSED",7.)
    need(type(active) is Pub and d.full() is True,"P05_PILOT_RESUME_UNWITNESSED")
    def forward():
        a=state("PLAYING",active.updated)
        return a if a is not None and 170<=a.pos-active.pos<=4600 else None
    next=d.wait(forward,"P05_PILOT_REAL_MOTION_UNWITNESSED",8.)
    need(next is not None and same(next) and clock()<deadline,"P05_PILOT_REAL_MOTION_UNWITNESSED")
    return (outcome,next)
