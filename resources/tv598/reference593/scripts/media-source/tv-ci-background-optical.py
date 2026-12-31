"""Optional local X14 diagnostic. Raw wire/pixels are never passed to the receipt."""
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
from threading import Event, Thread
from time import monotonic

PIN=(2574137,"081cb57044f05945be7806ea7172328b4c9ace6032e75ceb7712d7801dfa343d")
TARGET="org.fingmi593.wholeproof/.WholeProof"
UNAVAILABLE="X14_OPTICAL_FIXTURE_UNAVAILABLE"
UNWITNESSED="X14_OPTICAL_UNWITNESSED"
CONTINUOUS="X14_OPTICAL_FRAME_CONTINUOUS"
GAP="X14_OPTICAL_FRAME_FORWARD_GAP"
OWNER_UNWITNESSED="X14_OPTICAL_OWNER_UNWITNESSED"
PROBE_UNWITNESSED="X14_OPTICAL_HELPER_FRAMES_UNWITNESSED"
CLOCK_UNWITNESSED="X14_OPTICAL_GUEST_CLOCK_UNWITNESSED"
TIMELINE_UNWITNESSED="X14_OPTICAL_CLOCK_PAIR_UNWITNESSED"
OBSERVER_UNAVAILABLE="X14_OPTICAL_OBSERVER_UNAVAILABLE"
PREFIX="INSTRUMENTATION_STATUS: probe=BG_CLOCK_PRIVATE;"
FINISH=("INSTRUMENTATION_STATUS_CODE: 1",
        "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1")


def fixture():
    p=Path(__file__).resolve().with_name("fixtures")/"x14-optical.mkv"
    try:
        if p.resolve(strict=True)!=p:
            return None
        with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK),"rb") as fd:
            s=os.fstat(fd.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid() or s.st_mode&0o022 or s.st_nlink!=1 or s.st_size!=PIN[0]:
                return None
            data=fd.read(PIN[0]+1)
            return data if (len(data),sha256(data).hexdigest())==PIN else None
    except (OSError,ValueError):
        return None


def private_samples(reply):
    raw=getattr(reply,"stdout",None)
    if getattr(reply,"returncode",None)!=0 or not isinstance(raw,str) or not 0<len(raw)<=1024:
        return ()
    lines=raw.splitlines()
    if len(lines)!=4 or tuple(lines[1:])!=FINISH or not lines[0].startswith(PREFIX):
        return ()
    rows=lines[0][len(PREFIX):].split("/")
    if not 3<=len(rows)<=9:
        return ()
    samples=[]
    for row in rows:
        if not re.fullmatch(r"[1-9][0-9]{0,11},[1-9][0-9]{0,11},(?:0|[1-9][0-9]{0,2})",row):
            return ()
        a,b,t=map(int,row.split(","))
        if not (0<=b-a<=120 and 0<=t<264 and (not samples or samples[-1][1]<a)):
            return ()
        samples.append((a,b,t*250))
    return tuple(samples) if samples[-1][1]-samples[0][0]<=3900 else ()


def offset(shell,clock):
    start=round(clock()*1000)
    raw=shell("cat","/proc/uptime",timeout=0.8)
    end=round(clock()*1000)
    if not isinstance(raw,str) or not 0<=end-start<=100:
        return None
    m=re.fullmatch(r"([0-9]{1,9})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}",raw)
    if m is None:
        return None
    tick=1000*int(m[1])+10*int(m[2])
    return start-tick-12,end-tick+2


def combine(x,y):
    if x is not None and y is not None:
        lo,hi=max(x[0],y[0]),min(x[1],y[1])
        if 0<=hi-lo<=115:
            return lo,hi
    return None


def classify(a,b,frames):
    if len(frames)<3 or a.wire is None or b.wire is None or a.media.speed!=1 or b.media.speed!=1:
        return UNWITNESSED
    if a.wire[1]>b.wire[0] or max(a.wire[1]-a.wire[0],b.wire[1]-b.wire[0])>260:
        return UNWITNESSED
    def closest(span):
        mid=sum(span)/2
        # Each whole frame interval must lie within 350 ms of the host read.
        nearby=[(abs((lo+hi)/2-mid),i) for i,(lo,hi,_) in enumerate(frames)
                if lo>=span[0]-350 and hi<=span[1]+350]
        return min(nearby)[1] if nearby else -1
    i,j=closest(a.wire),closest(b.wire)
    if not 0<=i<j<len(frames)-1:
        return UNWITNESSED
    (a0,a1,x),(b0,b1,y)=frames[i],frames[j]
    if abs(x-a.media.position)>550 or not 200<=b0-a1<=b1-a0<=1800:
        return UNWITNESSED
    follow=next(((l,h,z) for l,h,z in frames[j+1:]
                 if 200<=l-b1<=h-b0<=1500 and z>y and l-b1-250<=z-y<=h-b0+250),None)
    if follow is None:
        return UNWITNESSED
    if 0<y-x and b0-a1-250<=y-x<=b1-a0+250 and abs(y-b.media.position)>750:
        return CONTINUOUS
    if y-x>b1-a0+750 and abs(y-b.media.position)<=550:
        return GAP
    return UNWITNESSED


class Observation:
    def __init__(self,shell,verify,note,clock=monotonic,*,lead=None):
        self.shell,self.verify,self.note,self.clock=shell,verify,note,clock
        self.lead=lead
        self.thread=None
        self.frames=()
        self.pair=None
        self.closed=Event()
        self.armed=Event()
        self.reason=OBSERVER_UNAVAILABLE
        self.owner=None

    def read_private(self):
        # Host verifies the same paused PID first. In pre-arm mode the
        # foreground VideoActivity is not visible until the normal Return.
        # The attested helper does not capture any screenshot before that
        # exact synthetic Activity and window are independently identified.
        try:
            self.reason=OWNER_UNWITNESSED
            owner=self.verify() if self.lead is None else self.lead()
            if owner is None or self.closed.is_set():
                return
            self.reason=CLOCK_UNWITNESSED
            before=offset(self.shell,self.clock)
            if before is None or self.closed.is_set():
                return
            self.reason=PROBE_UNWITNESSED
            self.armed.set()
            result=self.shell("am","instrument","-w","-r","-e","mode","BG_CLOCK",TARGET,check=False,timeout=5.0)
            pixels=private_samples(result)
            if not pixels or self.closed.is_set():
                return
            self.reason=CLOCK_UNWITNESSED
            interval=combine(before,offset(self.shell,self.clock))
            if interval is None or self.closed.is_set():
                return
            self.reason=OWNER_UNWITNESSED
            after=self.verify()
            if after is None or (after!=owner if self.lead is None else after[1]!=owner):
                return
            self.owner=after
            lo,hi=interval
            self.frames=tuple((a+lo,b+hi,t) for a,b,t in pixels)
            self.reason=TIMELINE_UNWITNESSED
        except Exception:
            self.frames=()  # Diagnostic exceptions cannot substitute for an existing gate.
        finally:
            self.armed.set()

    def start(self):
        self.thread=Thread(target=self.read_private,name="x14-optical-private",daemon=True)
        try:
            self.thread.start()
        except RuntimeError:
            self.thread=None
        # Do not delay normal entry more than one short settling window.
        # Job time limits and existing visual/MediaSession gates stay intact.
        if self.lead is not None and self.thread is not None:
            self.armed.wait(timeout=0.35)

    def observe_failure(self,reference,failed):
        self.pair=(reference,failed)

    def finish(self):
        if self.thread is not None:
            if self.pair is None:
                self.closed.set()
            self.thread.join(timeout=6.0)
            self.closed.set()
        if self.pair is not None:
            try:
                code=self.reason if self.thread is not None and not self.thread.is_alive() else OBSERVER_UNAVAILABLE
                if self.frames:
                    a,b=self.pair
                    if self.lead is not None and (self.owner is None or
                            a.witness_window!=b.witness_window or a.witness_window!=self.owner[0][0]):
                        code=OWNER_UNWITNESSED
                    else:
                        interpreted=classify(a,b,self.frames)
                        code=TIMELINE_UNWITNESSED if interpreted==UNWITNESSED else interpreted
                self.note(code)
            except Exception:
                pass
