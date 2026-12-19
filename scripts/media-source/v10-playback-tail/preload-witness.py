"""Bound an ordinary TV next-episode preload witness; no device or network client."""
from dataclasses import dataclass
from threading import Lock
from math import isfinite
import time

A,B="Atlas Episode One","Atlas Episode Two"
FIRST,SECOND="/atlas-ep01.mp4","/atlas-ep02.mp4"
RESOLVER_TWO,MEDIA_TWO,ADVANCED=("NEXT_RESOLVED_WHILE_FIRST_PLAYING","NEXT_MEDIA_FULL_WHILE_FIRST_PLAYING","NORMAL_NEXT_PLAYING_NO_NEW_RESOLUTION")

class Refused(ValueError):pass
def need(condition,reason):
    if not condition:raise Refused("V10_PRELOAD_"+reason)

@dataclass(frozen=True)
class Wire:
    label:str
    begin:float
    end:float
    full:bool=False

@dataclass(frozen=True)
class Read:
    seen:float
    episode:str
    window:str
    stats:object

class Journal:
    """Keep private bounded observations; never retain URLs, JSON or media bytes."""
    LIMIT=40
    def __init__(self,original,clock=time.monotonic):
        self.original=original
        self.clock=clock
        self.lock=Lock()
        self.rows=[]
        self.overflow=False
    def __getattr__(self,k):
        return getattr(self.original,k)
    def _seen(self,kind,begin,full=False):
        relevant=kind in ("play-1","play-2","play-3") if not full else kind in (FIRST,SECOND)
        if not relevant:return
        with self.lock:
            if len(self.rows)>=self.LIMIT:
                self.overflow=True
                return
            end=self.clock()
            self.rows.append(Wire(kind,begin,end,full))
    def complete(self,kind,begin):
        self.original.complete(kind,begin)
        self._seen(kind,begin)
    def complete_media_file(self,kind,begin):
        self.original.complete_media_file(kind,begin)
        self._seen(kind,begin,True)
    def readback(self):
        with self.lock:
            need(not self.overflow,"JOURNAL_FULL")
            return tuple(self.rows)

class Watch:
    """A receipt witness, not direct observation of enqueue, audio or decoder readiness."""
    def __init__(self,gate,pid,window,publication):
        need(type(gate) is float and isfinite(gate) and gate>0 and type(pid) is int and pid>0 and type(window) is str and 1<=len(window)<=16 and callable(publication),"SCOPE")
        self.gate,self.pid,self.window,self.publication=gate,pid,window,publication
        self.identity=None
        self.pre=None
        self.cut=None
        self.ack=None
    def validate(self,reading,episode):
        d=reading.stats
        need(type(reading.seen) is float and isfinite(reading.seen) and reading.seen>=self.gate and reading.window==self.window
          and reading.episode==episode and d.active is True and d.title=="TITLE_MATCH" and d.status=="PLAYING"
          and type(d.owner) is tuple and len(d.owner)==3 and d.owner[0]==self.pid and d.record_tag is not None
          and type(d.position) is int and d.position>=0 and type(d.updated) is int and .95<=(d.speed or 0)<=1.05,"CLOCK_OR_OWNER")
        identity=(d.owner,d.record_tag)
        if self.identity is None:self.identity=identity
        need(identity==self.identity,"MEDIA_SESSION_CHANGED")
    def joined(self,a,b,episode):
        self.validate(a,episode);self.validate(b,episode)
        diff=b.seen-a.seen
        need(.25<=diff<=10.0 and self.publication(a.stats,b.stats,diff)=="POSITION_ADVANCED","CLOCK_NOT_FORWARD")
    def relevant(self,wire):
        need(type(wire) is tuple and len(wire)<=Journal.LIMIT and all(type(e) is Wire and isfinite(e.begin) and
             isfinite(e.end) and self.gate<=e.begin<=e.end and e.label in ("play-1","play-2","play-3",FIRST,SECOND) and
             type(e.full) is bool and e.full==(e.label in (FIRST,SECOND)) for e in wire),"JOURNAL_SCOPE")
        return {k:tuple(e for e in wire if e.label==k) for k in ("play-1","play-2","play-3",FIRST,SECOND)}
    def preselect(self,a,b,wire):
        need(self.pre is None and self.cut is None,"DUPLICATE_CHOICE")
        self.joined(a,b,A)
        w=self.relevant(wire)
        need(len(w["play-1"])==1 and len(w["play-2"])==1 and not w["play-3"] and any(e.end<=a.seen for e in w[FIRST]),"RESOLVER_IDENTITY")
        first,e=w["play-1"][0],w["play-2"][0]
        need(e.begin-first.begin>=13 and a.seen<=e.begin<=e.end<=b.seen,"RESOLUTION_NOT_IN_FIRST_WINDOW")
        bodies=[u for u in w[SECOND] if e.begin<=u.begin and e.end<=u.end<=b.seen]
        if not bodies:return (RESOLVER_TWO,)
        need(0<=b.stats.position<=41500,"FIRST_TOO_NEAR_AUTO_END")
        self.pre=b,e
        return RESOLVER_TWO,MEDIA_TWO
    def sent(self,before,after,ack):
        need(self.pre is not None and self.cut is None and type(before) is float and type(after) is float and
             self.pre[0].seen<=before<=self.pre[0].seen+2.0 and 0<after-before<=9.0 and ack=="QUEUE_KEY_SENT","NEXT_KEY_UNWITNESSED")
        self.cut,self.ack=before,after
    def after(self,a,b,wire):
        need(self.cut is not None and self.ack is not None,"UNARMED")
        self.joined(a,b,B)
        need(self.ack<=a.seen<=self.ack+6 and b.seen<=self.cut+13 and 0<=a.stats.position<=5000,"NEXT_NOT_AFTER_KEY")
        need(self.pre[0].stats.position+(a.seen-self.pre[0].seen)*1100<55000,"NATURAL_SWITCH_NOT_EXCLUDED")
        w=self.relevant(wire)
        need(w["play-2"]==(self.pre[1],) and not w["play-3"],"RESOLVER_REISSUED")
        return ADVANCED
