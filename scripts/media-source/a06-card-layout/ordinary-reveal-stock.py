"""Private standard stock adapter for proposed A06 extra reveal; no CI or install entry."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree as E
import math,time
D=Path(__file__).resolve().parent
P=run_path(str(D/"ordinary-reveal-facts.py"))
stock=D
S=run_path(str(stock/"layout-snapshot.py"))
PKG=P["PKG"]; Frame=P["Frame"]

def need(ok,why):
    if not ok:raise ValueError("A06_REVEAL_BRIDGE_"+why)

def owned_tree(nodes):
    # Rebuild only this already owned unfiltered tree. Lack of a visible
    # title is accounted for by the separate before/after proof, not
    # by allowing a partial insert or a different application's root.
    need(type(nodes) is list and 8<=len(nodes)<=1100 and len(set(nodes))==len(nodes),"TREE")
    kids={v for n in nodes for v in n if v.tag=="node"}
    anchors=[n for n in nodes if n not in kids]
    need(len(anchors)==1 and set(anchors[0].iter("node"))==set(nodes),"TREE")
    out=E.Element("hierarchy");out.append(anchors[0])
    raw=E.tostring(out,encoding="unicode")
    need(not "<!" in raw and len(raw)<=120000,"TREE")
    return raw

@dataclass(frozen=True)
class ClipFinding:
    frame:object
    header_route:bool=False

def clip_finding(xml,entrance,token,screen,dpi,at):
    if (type(token) is not tuple or len(token)!=2 or token[0] not in (1,2)
        or (screen,dpi)!=((1920,1080),320)):return None
    frame=Frame((entrance[0][0],entrance[1]),token,(screen,dpi),at,xml)
    try:P["home"](frame,clipped=True)
    except ValueError as e:
        if str(e)!="A06_REVEAL_CLIP_NOT_PROVEN":return None
        try:P["home"](frame,clipped=True,header_route=True)
        except ValueError:return None
        return ClipFinding(frame,True)
    return ClipFinding(frame)

class Bridge:
    scope="A06_WARM_EXTRA_SYNTHETIC"
    def __init__(self,stock_driver,catalogue_read,verify_app,*,deadline,finding,clock=time.monotonic):
        self.driver=stock_driver;self.catalogue=catalogue_read;self.app=verify_app;self.clock=clock
        now=clock()
        need(type(deadline) is float and math.isfinite(deadline) and 50.<=deadline-now<=85.
             and callable(catalogue_read) and callable(verify_app),"ACTIVE_BUDGET")
        self.deadline=deadline;self.current=S["owner"](self.driver)
        need(self.current is not None and self.app() is True,"STOCK_IDENTITY")
        self.expected=(self.current[0][0],self.current[1])
        self.token=self.live_receipt()
        need(type(finding) is ClipFinding and type(finding.frame) is Frame and
             finding.frame.owner==self.expected and self.token==finding.frame.source_receipt
             and type(self.token) is tuple and len(self.token)==2 and self.token[0] in (1,2)
             and 0<=self.clock()-finding.frame.at<=3.5,"EXTRA_EPOCH")
    def now(self):return self.clock()
    def live_owner(self):
        current=S["owner"](self.driver)
        return self.expected if current==self.current else None
    def live_receipt(self):
        if self.live_owner()!=self.expected:return None
        return self.catalogue(self.current[1],self.clock())
    @contextmanager
    def active_shell(self,stop):
        # The disposable stock driver is serial. Clip each normal command,
        # but leave its separate owned-XML removal in the existing cleanup
        # channel even if the observation itself expires.
        original=self.driver.sh
        def call(*args,timeout=20.,check=True):
            left=stop-self.clock()
            need(left>.10,"COMMAND_BUDGET")
            answer=original(*args,timeout=min(timeout,left),check=check)
            need(self.clock()<stop,"COMMAND_BUDGET")
            return answer
        self.driver.sh=call
        try:yield
        finally:self.driver.sh=original
    def capture(self,stop):
        need(type(stop) is float and 0<stop-self.clock()<=17. and stop<=self.deadline,"READ_BUDGET")
        with self.active_shell(stop):
            need(self.live_receipt()==self.token,"READ_OWNER")
            before=S["W"]["read"](self.driver.sh,self.current[0],stop,clock=self.clock)
            need(self.live_owner()==self.expected and self.clock()<stop,"READ_OWNER")
            body=self.driver.snapshot(PKG,"HomeActivity")
            need(body is not None and body.owner==self.current[0] and self.clock()<stop,"WINDOW")
            raw=owned_tree(body.nodes)
            after=S["W"]["read"](self.driver.sh,self.current[0],stop,clock=self.clock)
            need(after==before and self.live_receipt()==self.token and self.clock()<stop,"DISPLAY_OR_RECEIPT")
            return Frame(self.expected,self.token,(before.screen,before.density),self.clock(),raw)
    def read(self,*,deadline):
        return self.capture(min(deadline,self.clock()+17.0))
    def key(self,owner,key):
        with self.active_shell(self.deadline):
            need(owner==self.expected and self.clock()<self.deadline and
                 key in ("DPAD_DOWN","DPAD_RIGHT","DPAD_LEFT","DPAD_UP") and
                 self.live_receipt()==self.token and self.app() is True and
                 self.clock()<self.deadline,"KEY_OWNER")
            self.driver.key(self.current[0],key)
            return True

def run(stock_driver,catalogue_read,verify_app,*,deadline,finding,clock=time.monotonic):
    d=Bridge(stock_driver,catalogue_read,verify_app,deadline=deadline,finding=finding,clock=clock)
    result=P["contrast"](d,owner=d.expected,source_receipt=d.token,deadline=deadline,header_route=finding.header_route)
    P["witness"](result)
    if finding.header_route:
        print("A06_EXTRA_HEADER_ROUTE_GEOMETRY_WITNESSED",flush=True)
    return result
