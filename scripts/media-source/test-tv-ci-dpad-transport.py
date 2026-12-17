"""Exercise the actual 593 MKV transport proof through a synthetic read/dispatch boundary."""
from pathlib import Path
import runpy
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
M=runpy.run_path(str(HERE/"tv-ci-media.py"))
Read=M["MEDIA"]["Read"]
PKG=M["MEDIA"]["PKG"]
KEY=("input","dpad","keyevent","KEYCODE_DPAD_CENTER")

clock_reason=M["MEDIA"]["invalid_publication_class"]
base=Read("TITLE_MATCH","PLAYING",10000,1.0,12000,(253,11001,0),True,False,"fixture")
def periodic(pos,stamp):
    return Read("TITLE_MATCH","PLAYING",pos,1.0,stamp,base.owner,True,False,"fixture")
assert clock_reason(base,periodic(10150,12000),1.0,anchored=True)=="SAME_STAMP_DIFFERENT_SAMPLE"
assert clock_reason(base,periodic(17000,19000),7.0,anchored=True)=="PUBLISHER_INTERVAL_OUTSIDE_BOUND"
assert clock_reason(base,periodic(13000,15000),5.0,anchored=True)=="OBSERVATION_CLOCK_DRIFT"
assert M["MEDIA"]["publication_pair"](base,periodic(13000,15000),5.0,anchored=True)=="POSITION_PUBLICATION_INVALID"
print("MKV_CLOCK_DIAGNOSTIC 4/4; existing validity thresholds and verdict unchanged")

class Stop(Exception):
    pass

class Fake:
    def __init__(self, scenario):
        self.scenario=scenario
        self.started=11.0
        self.time=self.started
        self.events=[]
        self.gates=[]
        self.checks=0
        self.pause_when=None
        self.play_when=None

    def clock(self):
        return self.time

    def sleep(self,n):
        self.time+=n

    def ready(self):
        self.checks+=1
        if self.scenario=="MISSING_FULLSCREEN" or (self.scenario=="OVERLAY_BEFORE_RESUME" and self.checks==2):
            return False
        return True

    def pid(self):
        if self.scenario=="PID_CHANGED_BEFORE_PAUSE" and self.checks>=1:
            return 254
        if self.scenario=="PID_CHANGED_BEFORE_RESUME" and self.checks>=2:
            return 254
        return 253

    def snapshot(self, *, timeout=20):
        if self.scenario=="FOREIGN_SESSION_AFTER_READY" and self.checks>=1:
            return Read("TITLE_OTHER","PLAYING",12000,1.0,15000,(253,11001,0),True,False,"foreign")
        if self.scenario=="UNPAUSED_BEFORE_RESUME" and self.checks>=2:
            return Read("TITLE_MATCH","PLAYING",13000,1.0,15500,(253,11001,0),True,False,"fixture")
        if self.play_when is not None:
            ms=int(round(1000*(self.time-self.play_when)))
            if self.scenario=="NO_RESUME_PROGRESS":
                ms=min(850,ms)
            return Read("TITLE_MATCH","PLAYING",10090+ms,1.0,11050+ms,(253,11001,0),True,False,"fixture")
        if self.pause_when is not None and self.scenario not in ("KEY_REFUSED","UNCHANGED_STATE"):
            pos=10090 if self.scenario!="PAUSE_DRIFTS" else 10090+int((self.time-self.pause_when)*150)
            stamp=10900 if self.scenario!="PAUSE_DRIFTS" else 10900+int((self.time-self.pause_when)*150)
            return Read("TITLE_MATCH","PAUSED",pos,None,stamp,(253,11001,0),True,False,"fixture")
        return Read("TITLE_MATCH","PLAYING",10000,1.0,10700,(253,11001,0),True,False,"fixture")

    def shell(self,*args,**kwargs):
        if args==("pidof",PKG):
            return str(self.pid())
        assert args==KEY,args
        self.events.append(args)
        if len(self.events)==1:
            self.pause_when=self.time
        elif len(self.events)==2:
            self.play_when=self.time
        else:
            raise AssertionError("input repeated")
        return SimpleNamespace(returncode=1 if self.scenario=="KEY_REFUSED" else 0,stdout="")

    def run(self):
        retired=[]
        env=dict(shell=self.shell,PKG=PKG,foreground=lambda:True,Stop=Stop)
        return M["mkv_transport"](env,self.snapshot,self.sleep,self.clock,
            lambda reason:retired.append(reason) or False,gate=self.gates.append,
            direct_ready=None if self.scenario=="UNKNOWN_GLOBAL_ROUTE" else self.ready)

for name,expected,keys,checks in (
    ("VOD_FULLSCREEN",("VERIFIED","VERIFIED"),2,2),
    ("MISSING_FULLSCREEN",("NOT_RUN","NOT_RUN"),0,1),
    ("PID_CHANGED_BEFORE_PAUSE",("NOT_RUN","NOT_RUN"),0,1),
    ("FOREIGN_SESSION_AFTER_READY",("NOT_RUN","NOT_RUN"),0,1),
    ("PID_CHANGED_BEFORE_RESUME",("VERIFIED","NOT_RUN"),1,2),
    ("OVERLAY_BEFORE_RESUME",("VERIFIED","NOT_RUN"),1,2),
    ("UNPAUSED_BEFORE_RESUME",("VERIFIED","NOT_RUN"),1,2),
    ("UNCHANGED_STATE",("ASSERTION_NOT_MET","NOT_RUN"),1,1),
    ("PAUSE_DRIFTS",("ASSERTION_NOT_MET","NOT_RUN"),1,1),
    ("KEY_REFUSED",("ASSERTION_NOT_MET","NOT_RUN"),1,1),
    ("NO_RESUME_PROGRESS",("VERIFIED","ASSERTION_NOT_MET"),2,2),
    ("UNKNOWN_GLOBAL_ROUTE",("NOT_RUN","NOT_RUN"),0,0),
):
    f=Fake(name)
    outcome=f.run()
    assert (outcome,len(f.events),f.checks)==(expected,keys,checks),(name,outcome,f.events,f.gates)
    if name=="VOD_FULLSCREEN":
        assert f.gates==["PAUSE_VOD_DPAD_CENTER","RESUME_VOD_DPAD_CENTER"],f.gates
    if name=="UNKNOWN_GLOBAL_ROUTE":
        assert f.gates==["PAUSE_ROUTE_NOT_WITNESSED"],f.gates
    print("VOD_DPAD_TRANSPORT_DOUBLE",name,*outcome,"KEYS",keys)
