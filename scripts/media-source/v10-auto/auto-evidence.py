"""V10 Auto marker evidence; read-only correlation, not a player substitute."""
from dataclasses import dataclass
import math

PRELUDE,TAIL,DURATION=12000,56000,76000
STEPS=("AUTO_OPENING_SKIPPED_AND_PLAYING","AUTO_ENDING_ADVANCED_EARLY")
EPISODES=("Atlas Episode One","Atlas Episode Two")
CLIPS=("/atlas-ep01.mp4","/atlas-ep02.mp4")

@dataclass(frozen=True)
class Moment:
    seen: float
    window: str
    episode: str
    read: object

class Refused(ValueError):pass

def need(ok,reason):
    if not ok:raise Refused("V10_AUTO_"+reason)

class Observe:
    def __init__(self,gate,pid,window,journal,proof,emit):
        need(type(gate) is float and math.isfinite(gate) and gate>0 and type(pid) is int and pid>0
             and type(window) is str and 0<len(window)<=16,"SCOPE")
        self.gate,self.pid,self.window,self.j,self.proof,self.emit=gate,pid,window,journal,proof,emit
        self.a=self.last=self.b=None
        self.opening=False;self.done=False
    def evidence(self,index):
        return (self.j.after("finished","play-"+str(index+1),self.gate) and
                self.j.after("full",CLIPS[index],self.gate))
    def feed(self,m):
        if m is None:return False
        q=m.read
        need(type(m.seen) is float and math.isfinite(m.seen) and m.seen>=self.gate and
             m.window==self.window and q.owner is not None and q.owner[0]==self.pid and q.active is True and
             q.status=="PLAYING" and q.title=="TITLE_MATCH" and q.record_tag is not None and
             type(q.position) is int and q.updated is not None and .95<=(q.speed or 0)<=1.05,"OWNER_OR_CLOCK")
        need(m.episode in EPISODES,"UNEXPECTED_EPISODE")
        if self.a is None:
            elapsed=m.seen-self.gate
            need(m.episode==EPISODES[0] and 0<=elapsed<=11 and PRELUDE-500<=q.position<=PRELUDE+11000
                 and q.position>elapsed*1100+2200,"OPENING_NOT_PROVEN")
            self.a=self.last=m
            return False
        first=self.a
        need((q.owner,q.record_tag)==(first.read.owner,first.read.record_tag),"MEDIA_SESSION_CHANGED")
        if m.episode==EPISODES[0]:
            need(self.b is None,"RETURNED_TO_OLD_EPISODE")
            old=self.last;delta=m.seen-old.seen
            need(delta>=0 and q.updated>=old.read.updated and q.position>=old.read.position,"OLD_POSITION_REGRESSED")
            if q.updated==old.read.updated:
                need(q.position==old.read.position,"STALE_OLD_POSITION_CHANGED")
                return False
            need(q.position<=TAIL+4200 and q.position-first.read.position<=(m.seen-first.seen)*1100+3100,
                 "OLD_POSITION_NOT_CONTINUOUS_OR_TOO_LATE")
            if not self.opening:
                if self.proof["publication_pair"](first.read,q,m.seen-first.seen)=="POSITION_ADVANCED" and self.evidence(0):
                    self.opening=True
                    self.emit(STEPS[0])
            self.last=m
            return False
        if self.b is None:
            old=self.last;delta=m.seen-old.seen
            est=old.read.position+delta*1000
            # A passive transition must be near the explicit metadata marker
            # and well before the independently verified 76-second file end.
            need(self.opening and 0<delta<=7.5 and TAIL-9000<=old.read.position<=TAIL+4200
                 and TAIL-3700<=est<=TAIL+6400 and est<DURATION-11000
                 and 0<=q.position<=5000 and q.updated>old.read.updated,"TAIL_NOT_PROVEN")
            self.b=m
            return False
        b=self.b
        need(q.position>=b.read.position and q.updated>=b.read.updated and m.seen>=b.seen,"NEW_POSITION_REGRESSED")
        if self.proof["publication_pair"](b.read,q,m.seen-b.seen)!="POSITION_ADVANCED" or not self.evidence(1):
            return False
        if not self.done:self.emit(STEPS[1])
        self.done=True
        return True
