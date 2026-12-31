"""Read-only stock snapshots plus ordinary bounded live-channel and guide transitions."""
from pathlib import Path
import math
import runpy
import time

here=Path(__file__).resolve().parent
E=runpy.run_path(str(here/"same_channel_proof.py"))
STOCK_STATIONS={"A":"Fixture0","B":"Fixture1"}
NAV={"A":("LG_LIST","LG_ROWS"),"B":("LG_SECOND_LIST","LG_SECOND_ROWS")}

class Refused(ValueError):pass

class Actor:
    def __init__(self,owner,read,query,key,expected,*,clock=time.monotonic,cut,evidence=E):
        if (type(expected) is not tuple or len(expected)!=2 or type(expected[0]) is not int
            or expected[0]<=0 or type(expected[1]) is not str or not 0<len(expected[1])<=150
            or any(not callable(x) for x in (owner,read,query,key,clock))
            or type(evidence) is not dict or not {"Player","Rows","PROGRAMMES"}<=evidence.keys()
            or type(cut) is not float or not math.isfinite(cut) or not 30.<cut-clock()<=260.):
            raise Refused("L06_SAME_CHANNEL_ACTOR_SCOPE")
        self.owner,self.read,self.query,self.key=owner,read,query,key
        self.expected,self.clock,self.cut=expected,clock,cut
        self.evidence=evidence
        self.stage=0
        self.pane_attempt=set()
        self.drawer=None
        self.rechecked=False
        self.exiting=False
    def live(self,at=None):
        boundary=self.cut if at is None else min(at,self.cut)
        if not self.clock()<boundary or self.owner()!=self.expected or not self.clock()<boundary:
            raise Refused("L06_SAME_CHANNEL_OWNER_OR_DEADLINE")
    def control(self,mode,cut):
        self.live(cut)
        seconds=min(2.8,cut-self.clock())
        if seconds<0.28:raise Refused("L06_SAME_CHANNEL_CONTROL_BUDGET")
        result=self.query(mode,timeout=seconds)
        self.live(cut)
        if result is not True:raise Refused("L06_SAME_CHANNEL_STOCK_CONTROL_UNWITNESSED")
    def current(self,station,cut):
        if station not in STOCK_STATIONS:raise Refused("L06_SAME_CHANNEL_STATION_SCOPE")
        self.live(cut)
        seconds=min(3.,cut-self.clock())
        if seconds<.24:raise Refused("L06_SAME_CHANNEL_READ_BUDGET")
        result=self.read(STOCK_STATIONS[station],timeout=seconds)
        self.live(cut)
        pid,win=self.expected
        if (getattr(result,"title",None)!="TITLE_MATCH" or getattr(result,"status",None)!="PLAYING"
            or getattr(result,"active",None) is not True or type(getattr(result,"owner",None)) is not tuple
            or len(result.owner)!=3 or result.owner[0]!=pid or result.owner[2]!=0
            or type(getattr(result,"position",None)) is not int or result.position<0
            or type(getattr(result,"updated",None)) is not int or result.updated<=0
            or type(getattr(result,"record_tag",None)) is not str or not 0<len(result.record_tag)<=150):
            raise Refused("L06_SAME_CHANNEL_EXACT_STATION_UNWITNESSED")
        return self.evidence["Player"](pid,win,result.record_tag,station,self.clock(),result.updated,result.position,True)
    def one_key(self,key,cut):
        self.live(cut)
        if min(cut,self.cut)-self.clock()<0.8:
            raise Refused("L06_SAME_CHANNEL_KEY_BUDGET")
        sent_at=self.clock();self.key(key)
        self.live(cut)
        return sent_at
    def shift(self,source,target):
        if (self.stage,source,target) not in ((0,"A","B"),(1,"B","A")):
            raise Refused("L06_SAME_CHANNEL_DUPLICATE_TRANSITION")
        cut=self.cut-19.
        self.current(source,cut);self.control("LG_PLAYER",cut);self.control("LNAV",cut)
        self.current(source,cut)
        self.stage+=1 # never repeat an ambiguous ADB key result
        return self.one_key("DPAD_DOWN" if source=="A" else "DPAD_UP",cut)
    def open_rows(self,station):
        if (self.stage,station) not in ((1,"B"),(2,"A")) or self.stage in self.pane_attempt:
            raise Refused("L06_SAME_CHANNEL_GUIDE_TRANSITION")
        cut=self.cut-19.
        list_mode,row_mode=NAV[station]
        self.current(station,cut);self.control("LG_PLAYER",cut);self.control("LNAV",cut)
        self.current(station,cut)
        self.pane_attempt.add(self.stage) # no repeat on ambiguous delivery
        self.one_key("DPAD_CENTER",cut);self.control(list_mode,cut)
        t=self.one_key("DPAD_RIGHT",cut)
        # Unchanged stock guide auto-closes after five seconds. No key is
        # ever sent against the expiring overlay; only bounded readback.
        read_cut=min(cut,t+4.6)
        self.control(row_mode,read_cut)
        pid,win=self.expected
        observed=self.clock()
        self.drawer=(station,observed,read_cut)
        return self.evidence["Rows"](pid,win,station,observed,self.evidence["PROGRAMMES"][station])
    def read_after_release(self,released_at):
        if (self.stage!=2 or self.rechecked or self.drawer is None or self.drawer[0]!="A"
            or type(released_at) is not float or not math.isfinite(released_at)
            or not self.drawer[1]<released_at<self.clock()<self.drawer[2]):
            raise Refused("L06_SAME_CHANNEL_RECHECK_SCOPE")
        self.control("LG_ROWS",self.drawer[2])
        self.rechecked=True
        pid,win=self.expected
        return self.evidence["Rows"](pid,win,"A",self.clock(),self.evidence["PROGRAMMES"]["A"])
    def exit_live(self):
        if (self.exiting or not self.rechecked or self.stage!=2 or self.drawer is None
            or self.clock()<self.drawer[2]+.8):
            raise Refused("L06_SAME_CHANNEL_EXIT_NAVIGATION_SCOPE")
        cut=self.cut-11.
        self.current("A",cut);self.control("LG_PLAYER",cut);self.current("A",cut)
        self.live(cut)
        if cut-self.clock()<.8:raise Refused("L06_SAME_CHANNEL_KEY_BUDGET")
        # This normal Back is expected to change the window to Home. Never
        # compare it to an old player token afterwards or send another Back.
        self.exiting=True
        sent_at=self.clock();self.key("BACK")
        return sent_at
