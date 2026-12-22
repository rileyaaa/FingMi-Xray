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
    must perform the single 1x playing, owned XML read with a stable WMS
    role. Pause is only for the independent composed viewport evidence.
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
    need(type(frozen) is Pub and d.full() is True and d.anchor_viewport() is True,
         "P05_PILOT_STILL_OWNED_PAUSED")
    held=d.session()
    need(same(held) and held.state=="PAUSED" and abs(held.pos-frozen.pos)<=160 and d.full() is True,
         "P05_PILOT_PAUSED_GEOMETRY_OWNER")
    send("DPAD_CENTER","FULLSCREEN_RESUME")
    active=d.wait(lambda:state("PLAYING",held.updated),"P05_PILOT_RESUME_UNWITNESSED",7.)
    need(type(active) is Pub and frozen.pos-160<=active.pos<=frozen.pos+2800 and d.full() is True,
         "P05_PILOT_RESUME_UNWITNESSED")
    def forward(after):
        a=state("PLAYING",after.updated)
        return a if a is not None and 170<=a.pos-after.pos<=4600 else None
    playing=d.wait(lambda:forward(active),"P05_PILOT_BEFORE_MENU_MOTION_UNWITNESSED",8.)
    # Stock playing hides the top player info/clock. Menu is an ordinary key
    # in the owned fullscreen, not a touch or accessibility-idle override.
    need(type(playing) is Pub and d.full() is True,"P05_PILOT_MENU_PLAYBACK_OWNER")
    send("MENU","OPEN_RAIL")
    owner,xml=d.read_rail()
    observed=clock()
    need(owner.pid==old.pid and owner.activity_record==old.activity and owner.wms_window==old.window
         and owner.video_session==old.record and owner.title==old.title and owner.state=="PLAYING",
         "P05_PILOT_RAIL_OWNER")
    def dispatch(k):
        send("DPAD_"+k,"OWNED_SCALE_WRITE" if k=="CENTER" else "OWNED_RAIL_NAVIGATION")
        return True
    outcome,ready=P["probe"](owner,expected,change=write,sample=d.read_rail,key=dispatch,wait=d.wait,
                       deadline=min(deadline-13.,clock()+35.),clock=clock,
                       initial_witness=(owner,xml,observed),with_rail=True)
    need(outcome==("Fill" if write else expected),"P05_PILOT_SCALE_UNWITNESSED")
    if d.full() is not True:
        # Let stock controls time out normally. Never toggle a rail that
        # might vanish between the last check and another MENU dispatch.
        need(type(ready) is P["Rail"] and ready.owner==owner and same(d.session()),
             "P05_PILOT_RAIL_EXIT_OWNER")
        def hidden():
            before=d.session()
            need(same(before) and before.state=="PLAYING","P05_PILOT_RAIL_EXIT_OWNER")
            return d.full()
        d.wait(hidden,"P05_PILOT_NATURAL_RAIL_CLOSE_UNWITNESSED",7.)
    note=d.session()
    need(same(note) and note.state=="PLAYING" and note.pos>=playing.pos and note.updated>=playing.updated
         and d.full() is True,"P05_PILOT_POST_MENU_PLAYBACK_OWNER")
    next=d.wait(lambda:forward(note),"P05_PILOT_REAL_MOTION_UNWITNESSED",8.)
    need(next is not None and same(next) and clock()<deadline,"P05_PILOT_REAL_MOTION_UNWITNESSED")
    return (outcome,next)
