"""Read-only proof for stock TV's dedicated seek keys, not timeline DPAD preview."""
from dataclasses import dataclass

PHASES=("P07_DEDICATED_PAUSE_SAME_SESSION","P07_DEDICATED_FORWARD_ONCE",
        "P07_DEDICATED_REWIND_ONCE","P07_DEDICATED_RESUME_AND_RELEASE")
PAUSE="KEYCODE_MEDIA_PAUSE"
PLAY="KEYCODE_MEDIA_PLAY"
FORWARD="KEYCODE_MEDIA_FAST_FORWARD"
REWIND="KEYCODE_MEDIA_REWIND"
KEYS=(PAUSE,FORWARD,REWIND,PLAY)
# Media3 1.11.1 pinned Exo default (not the product's ten-second UI preview).
STEP={FORWARD:15_000,REWIND:-5_000}
MAX_CLOCK=67_000

@dataclass(frozen=True)
class Reading:
    window:str
    pid:int
    record:str
    title:str
    status:str
    position:int
    published:int
    device:int
    rate:float|None

@dataclass(frozen=True)
class Event:
    key:str
    before:int
    after:int
    owner:Reading

def fail(code):raise ValueError("P07_DEDICATED_"+code)
def same(a,b):
    return type(a) is type(b) is Reading and (a.window,a.pid,a.record,a.title)==(b.window,b.pid,b.record,b.title)
def valid(a,title):
    return (type(a) is Reading and isinstance(a.window,str) and 1<=len(a.window)<=24 and type(a.pid) is int and a.pid>0
        and isinstance(a.record,str) and 1<=len(a.record)<=128 and a.title==title
        and a.status in ("PLAYING","PAUSED") and type(a.position) is int and 0<=a.position<MAX_CLOCK
        and type(a.device) is type(a.published) is int and 0<a.published<=a.device
        and (a.status!="PLAYING" or a.rate==1.))
def pause_hold(a,b):
    return (same(a,b) and a.status==b.status=="PAUSED" and 450<=b.device-a.device<=4200
        and b.published>=a.published and abs(a.position-b.position)<=120)
def playing_pair(a,b):
    if not same(a,b) or a.status!=b.status or b.status!="PLAYING":return False
    d=b.device-a.device; p=b.published-a.published; advance=b.position-a.position
    return 300<=d<=7000 and 200<=p<=6600 and 0<=a.device-a.published<=2800 and 0<=b.device-b.published<=2800 and 150<=advance<=p+950
def causal(event,b):
    return (type(event) is Event and same(event.owner,b) and event.owner.published<b.published
        and event.before<=b.published<=b.device and event.before<=event.after<=b.device
        and b.device-event.before<=8_500)
def seek_delta(event,b):
    if (not causal(event,b) or event.key not in STEP or event.owner.status!=b.status or b.status!="PAUSED"):
        return False
    return abs((b.position-event.owner.position)-STEP[event.key])<=450

def journey(io,report,*,deadline,title,clock):
    """The stock device adapter is read-only except the four exact controls and ordinary Back."""
    if deadline-clock()<120:fail("BUDGET")
    def read():
        if clock()+5>=deadline:fail("ACTIVE_CUTOFF")
        a=io.read()
        if a is None:return None
        if not valid(a,title):fail("BAD_SAMPLE")
        return a
    def gate(before,key):
        if clock()+17>=deadline:fail("KEY_BUDGET")
        now=read()
        if not same(before,now) or now.status!=before.status:fail("KEY_OWNER_CHANGED")
        if now.status=="PAUSED" and abs(now.position-before.position)>120:fail("KEY_POSITION_CHANGED")
        ev=io.key(key,now)
        if (type(ev) is not Event or ev.owner!=now or ev.key!=key or
            not (now.device<=ev.before<=ev.after<=ev.before+3000)):fail("KEY_ACK_AMBIGUOUS")
        return ev
    def next_for(ev,pred):
        def inspect():
            a=read()
            if a is None:return None
            if not same(a,ev.owner):fail("AFTER_KEY_OWNER")
            if a.published<ev.owner.published:fail("PUBLICATION_REWOUND")
            return a if pred(ev,a) else None
        return io.wait(inspect,8.6)
    if io.current_body_and_focus() is not True:fail("BODY_OR_FOCUS")
    a=io.wait(lambda:(v if (v:=read()) and v.status=="PLAYING" and 10000<=v.position<=26000 else None),28.)
    if a is None:fail("START_PLAYING")
    b=io.wait(lambda:(v if (v:=read()) and playing_pair(a,v) else None),8.6)
    if b is None:fail("START_CLOCK")
    ev=gate(b,PAUSE)
    paused=next_for(ev,lambda e,x: causal(e,x) and x.status=="PAUSED" and
        -160<=x.position-e.owner.position<=x.device-e.owner.device+950)
    if paused is None:fail("PAUSE_EDGE")
    hold=io.wait(lambda:(v if (v:=read()) and pause_hold(paused,v) else None),5.)
    if hold is None:fail("PAUSE_HOLD")
    report(PHASES[0])
    for key,phase in ((FORWARD,PHASES[1]),(REWIND,PHASES[2])):
        ev=gate(hold,key)
        first=None
        settled=None
        def settled_seek():
            nonlocal first,settled
            a=read()
            if a is None:
                first=settled=None
                return None
            if not same(a,ev.owner):fail("AFTER_KEY_OWNER")
            if a.published<ev.owner.published:fail("PUBLICATION_REWOUND")
            if first is not None and a.published<first.published:fail("PUBLICATION_REWOUND")
            if a.status!="PAUSED":
                first=settled=None
                return None
            if settled is not None:
                origin,latest=settled
                if a.published<latest.published:fail("PUBLICATION_REWOUND")
                if 0<=a.device-latest.device<=4200 and abs(a.position-origin.position)<=120:
                    settled=(origin,a)
                    return None
                first=settled=None
            if first is not None and pause_hold(first,a):
                settled=(first,a)
                if seek_delta(ev,first):return a
                # Keep waiting: a new pause publication may still supersede a mismatch.
                return None
            if (first is not None and 0<=a.device-first.device<450 and
                    abs(a.position-first.position)<=120):
                return None
            settled=None
            first=a if causal(ev,a) else None
            return None
        hold=io.wait(settled_seek,13.6)
        if hold is None:
            step="FORWARD" if key==FORWARD else "REWIND"
            if settled is not None:
                first,_=settled
                moved=first.position-ev.owner.position
                if key==FORWARD and abs(moved-2*STEP[key])<=420:
                    fail("SEEK_DISTANCE_FORWARD_THIRTY_SECOND_DELTA")
                if key==REWIND and abs(moved-2*STEP[key])<=420:
                    fail("SEEK_DISTANCE_REWIND_AMBIGUOUS_TEN")
            fail("SEEK_DISTANCE_"+step)
        report(phase)
    ev=gate(hold,PLAY)
    back=next_for(ev,lambda e,x:causal(e,x) and x.status=="PLAYING" and
        -160<=x.position-e.owner.position<=x.device-e.owner.device+950)
    if back is None:fail("RESUME_EDGE")
    next_one=io.wait(lambda:(v if (v:=read()) and playing_pair(back,v) else None),8.6)
    if next_one is None or io.back_and_release(next_one) is not True:fail("RELEASE_OR_PROGRESS")
    if clock()>=deadline:fail("RELEASE_DEADLINE")
    report(PHASES[-1])
    return True
