from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as N
from xml.etree import ElementTree as E

D=Path(__file__).resolve().parent
B=run_path(str(D/"ordinary-reveal-stock.py"))
H=B["P"]
mock=run_path(str(D/"test-ordinary-reveal-facts.py"))
Q=run_path(str(D/"test-default-window-metrics.py"))
PKG=B["PKG"];owner=("1a2b",PKG,".ui.activity.HomeActivity")
class Driver:
    def __init__(self,scenario,side):
        self.t=100.;self.now=lambda:self.t;self.pid="25103";self.focus=side
        self.mode="home";self.scenario=scenario;self.actions=[];self.wms=0
    def owns(self,pkg,cls):
        assert pkg==PKG and cls=="HomeActivity"
        return ("3ba3",*owner[1:]) if self.scenario=="new_window" and self.actions else owner
    def journal(self,pid,now):
        assert pid==self.pid and now==self.t
        return ((2,"other") if self.scenario=="changed_ledger" and self.actions
                else (1,"this fully written local catalogue"))
    def verify(self):
        return not (self.scenario=="wrong_app" or (self.actions and self.scenario=="wrong_app_late"))
    def sh(self,*a,timeout,check=True):
        assert a==("sh","-c",B["S"]["W"]["COMMAND"]) and timeout>0
        self.wms+=1
        if self.wms==1 and self.scenario=="late_command":
            assert timeout<=17.
            self.t+=17.
        w,h=(1920,1078) if self.wms==2 and self.scenario=="metrics_changed" else (1920,1080)
        return Q["packet"](physical=(1080,1920),current=(w,h),app=(w,h),focus=owner)
    def snapshot(self,pkg,cls):
        assert self.owns(pkg,cls)==owner
        self.t+=.3
        r=E.fromstring(mock["wire"](self.mode,self.focus));root=r[0]
        nodes=list(root.iter("node"))
        if self.scenario=="truncated":nodes.pop()
        if self.scenario=="two_roots":nodes.append(E.Element("node"))
        return N(owner=owner,nodes=nodes)
    def key(self,focus,key):
        assert focus==owner
        self.actions.append(key)
        if key=="DPAD_DOWN":self.mode="card"
        elif key=="DPAD_UP":self.mode="home"
        elif key=="DPAD_RIGHT":assert self.focus==0;self.focus=1
        elif key=="DPAD_LEFT":assert self.focus==1;self.focus=0
        else:raise AssertionError("unexpected activation")

for s,n in (("normal",3),("metrics_changed",0),("truncated",0),("two_roots",0),("late_command",0),
            ("changed_ledger",1),("wrong_app",0),("wrong_app_late",1),("new_window",1)):
    for i in (0,1):
        d=Driver(s,i)
        token=d.journal(d.pid,d.now())
        finding=B["clip_finding"](mock["wire"]("home"),(owner,d.pid),token,(1920,1080),320,d.now())
        assert finding is not None
        try:got=B["run"](d,d.journal,d.verify,deadline=166.,finding=finding,clock=d.now)
        except ValueError as e:got=str(e)
        assert d.sh.__self__ is d
        assert len(d.actions)==n,(s,d.actions,got)
        if s=="normal":assert H["witness"](got)==((432,576),(432,576)),got
        else:assert isinstance(got,str) and (got.startswith("A06_REVEAL_") or got.startswith("A06_LAYOUT_")),got
print("A06_STOCK_METRICS_REVEAL_BRIDGE 18/18; exact WMS parser, app and receipt boundaries, fake Android")
