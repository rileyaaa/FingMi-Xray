"""Passive single-episode repeat witness for the same synthetic 76-s TV clip."""
from pathlib import Path
import runpy

W=runpy.run_path(str(Path(__file__).resolve().with_name("preload-witness.py")))
A=W["A"]
OPEN_MS,TAIL_MS,DURATION_MS=12000,56000,76000
REPEAT_SEEN="SAME_EPISODE_REPEATED_FROM_OWN_OPENING"
class Refused(ValueError):pass
def need(ok,reason):
    if not ok:raise Refused("V10_REPEAT_"+reason)

class RepeatWatch:
    def __init__(self,before,after,wire,pid,window,gate,proof,control):
        need(control=="REPEAT_SELECTED_READBACK","CONTROL_NOT_WITNESSED")
        self.w=W["Watch"](gate,pid,window,proof)
        self.w.joined(before,after,A)
        need(OPEN_MS<=after.stats.position<=33000,"ARM_POSITION")
        self.previous=after
        self.loop=None
        self.done=False
        self.wire(wire)
    def wire(self,wire):
        history=self.w.relevant(wire)
        need(len(history["play-1"])==1 and not history["play-2"] and not history["play-3"] and
             bool(history[W["FIRST"]]) and not history[W["SECOND"]],"EVIDENCE_NOT_SINGLE_EPISODE")
    def feed(self,after,wire):
        self.wire(wire)
        self.w.validate(after,A)
        prior=self.previous
        delta=after.seen-prior.seen
        p,q=prior.stats,after.stats
        need(0<=delta<=8 and q.updated>=p.updated and not self.done,"CLOCK_ORDER")
        if q.updated==p.updated:
            need(q.position==p.position,"STALE_CHANGED")
            return None
        if self.loop is not None:
            need(q.position>=p.position,"REPEATED_BEFORE_PROOF")
            if self.w.publication(prior.stats,q,delta)!="POSITION_ADVANCED":return None
            need(q.position<=OPEN_MS+14000,"AFTER_OPENING_TOO_LATE")
            self.done=True
            return REPEAT_SEEN
        if q.position<p.position:
            est=p.position+delta*1000
            need(0<delta<=7.5 and TAIL_MS-9000<=p.position<=TAIL_MS+4200 and
                 TAIL_MS-3700<=est<=TAIL_MS+6400 and est<DURATION_MS-11000 and
                 OPEN_MS-900<=q.position<=OPEN_MS+5500 and p.position-q.position>=28000,
                 "EVIDENCE_NOT_MARKER_REWIND")
            self.loop=after
        else:
            need(q.position<=TAIL_MS+4200 and self.w.publication(p,q,delta)=="POSITION_ADVANCED","PRE_MARK_FORWARD")
        self.previous=after
        return None
