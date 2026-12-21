"""N04 bounded sustained ordinary playback proof, a pure future adapter.
No process commands, network, UI mutations, native reads or raw exports."""
from dataclasses import dataclass
import re

SPAN_MS=240_000
MIN_REAL_UPDATES=44
MAX_GAP_MS=7_200
MAX_POST_BODY=10_000
MONO_DRIFT=1_600
MAX_END_READING=8_000

@dataclass(frozen=True)
class Capture:
    stamp:int
    pid:str
    window:str
    player:object

@dataclass(frozen=True)
class Released:
    stamp:int
    pid:str
    window:str
    session_absent:bool
    service_absent:bool
    new_body_after_return:bool

def integer(n):return type(n) is int and n>0

class Continuous:
    """Accept the same bounded Android publication sequence throughout >=4min."""
    def __init__(self,proof,codec,pid,home,window):
        if (type(pid) is not str or re.fullmatch(r"[1-9][0-9]{0,9}",pid) is None or
            any(type(token) is not str or re.fullmatch(r"[a-f0-9]{1,16}",token) is None for token in (home,window))
            or home==window):
            raise ValueError("N04_SUSTAINED_OWNER")
        self.proof=proof;self.codec=codec;self.pid=pid;self.home=home;self.window=window
        self.first=self.last_update=self.last_read=None
        self.count=0;self.failed=False;self.finished=None;self.back=None
        self.release1=None;self.released=False

    def _read(self,x):
        if (type(x) is not Capture or x.pid!=self.pid or x.window!=self.window or
             not integer(x.stamp) or not self.codec["scope"](x.player,int(self.pid)) or
             not 0<=x.stamp-x.player.updated<=MAX_GAP_MS):
            return False
        return True

    def arm(self,first,*,attested_body_guest_tick):
        # The adapter must first attest a complete fresh HTTP body on its own
        # clock, then sample guest elapsed time. Never compare host vs guest clocks.
        if (self.failed or self.first is not None or not self._read(first) or not integer(attested_body_guest_tick)
            or not 0<=first.stamp-attested_body_guest_tick<=MAX_POST_BODY):
            self.failed=True
            return False
        self.first=self.last_update=self.last_read=first
        return True

    def observe(self,x):
        def refused():
            self.failed=True
            return "N04_SUSTAINED_CLOCK_NOT_WITNESSED"
        if (self.failed or self.first is None or self.back is not None or self.finished is not None
            or not self._read(x) or not 200<=x.stamp-self.last_read.stamp<=MAX_GAP_MS
            or not self.codec["same"](self.first.player,x.player)):
            return refused()
        self.last_read=x
        prev=self.last_update
        why=self.proof["publication_pair"](prev.player,x.player,(x.stamp-prev.stamp)/1000)
        if why=="POSITION_PUBLICATION_STALE":
            return "N04_SUSTAINED_OBSERVING" if x.stamp-prev.stamp<MAX_GAP_MS else refused()
        if why!="POSITION_ADVANCED":return refused()
        self.last_update=x
        self.count+=1
        elapsed=x.player.updated-self.first.player.updated
        moved=x.player.position-self.first.player.position
        if abs(elapsed-moved)>MONO_DRIFT:return refused()
        if elapsed<SPAN_MS:return "N04_SUSTAINED_OBSERVING"
        if self.count<MIN_REAL_UPDATES or abs((x.stamp-self.first.stamp)-elapsed)>MAX_GAP_MS:
            return refused()
        self.finished=x
        return "N04_SUSTAINED_SAME_TITLE_POSITION_ADVANCED"

    def acknowledge_normal_back(self,*,stamp,pid,window):
        if (self.failed or self.back is not None or self.finished is None or not integer(stamp)
            or pid!=self.pid or window!=self.window or not 0<=stamp-self.finished.stamp<=MAX_END_READING):
            self.failed=True
            return False
        # Caller owes one actual ordinary Back through the exact known window.
        self.back=stamp
        return True

    def returned(self,x):
        def refused():
            self.failed=True
            return "N04_SUSTAINED_BACK_NOT_WITNESSED"
        if (self.failed or self.back is None or self.released or type(x) is not Released
            or not integer(x.stamp) or not 0<x.stamp-self.back<=14_000 or x.pid!=self.pid or x.window!=self.home
            or x.session_absent is not True or x.service_absent is not True or x.new_body_after_return is not False):
            return refused()
        if self.release1 is None:
            self.release1=x
            return "N04_SUSTAINED_WAIT_SECOND_RELEASE"
        if not 300<=x.stamp-self.release1.stamp<=7000:return refused()
        self.released=True
        return "N04_SUSTAINED_SAME_HOME_AND_NO_SERVICE"
