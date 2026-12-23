"""Measure the normal VOD category grid, not the hidden Home recommendation row."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
from runpy import run_path
from threading import Thread, RLock
from urllib.parse import parse_qsl, urlsplit
import math
import time

D=Path(__file__).resolve().parent
C=run_path(str(D/"catalogue.py"))
P=run_path(str(D/"card-layout-facts.py"))
V=run_path(str(D.parent/"tv-ci-vod.py"))
TITLE="Atlas test grouping"
EXPECTED={"ac":"detail","t":"layout","pg":"1"}
PRI=(2,3,3,2)
PKG=P["PKG"]

def need(ok,reason):
    if not ok:raise ValueError("A06_CATEGORY_SIZE_"+reason)

class CategoryLedger(C["Ledger"]):
    def __init__(self):
        super().__init__()
        self.lane=RLock()
        self.category=[]
        self.category_fault=False
    def done(self,start,stop,data):
        with self.lane:
            if (len(self.category)>=24 or type(start) is not float or start>stop
                    or sha256(data).hexdigest()!=C["PIN"]):
                self.category_fault=True
                return
            self.category.append((start,stop))
    def one_completed(self,after,before):
        with self.lane:
            choices=[(a,b) for a,b in self.category if after<=a<=b<=before]
            return choices[0] if len(choices)==1 and not self.category_fault else None

class CategoryHandler(C["Handler"]):
    def do_GET(self):
        try:raw=urlsplit(self.path)
        except ValueError:return super().do_GET()
        if raw.path!=C["CAT"] or not raw.query:return super().do_GET()
        try:bits=parse_qsl(raw.query,strict_parsing=True,keep_blank_values=True,max_num_fields=3)
        except ValueError:return super().do_GET()
        if raw.scheme or raw.netloc or raw.fragment or len(bits)!=3 or dict(bits)!=EXPECTED:
            return super().do_GET()
        start=time.monotonic()
        data=C["BODY"]
        self.send_response(200)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        try:self.wfile.write(data);self.wfile.flush()
        except OSError:return
        self.server.ledger.done(start,time.monotonic(),data)

@contextmanager
def fixture():
    with ThreadingHTTPServer(("127.0.0.1",0),CategoryHandler) as server:
        server.ledger=CategoryLedger()
        t=Thread(target=server.serve_forever,kwargs={"poll_interval":.04},daemon=True);t.start()
        try:yield f"http://127.0.0.1:{server.server_port}",server.ledger
        finally:
            server.shutdown();t.join(1)
            need(not t.is_alive(),"HTTP_CLEANUP")

@dataclass(frozen=True)
class Reading:
    window:str
    pid:str
    screen:tuple
    dpi:int
    index:int
    start:float
    done:float
    sampled:float
    cards:tuple

def frame(nodes,*,window,pid,screen,dpi,index,expected_request,t):
    need(type(nodes) is list and 10<=len(nodes)<=1100 and len(set(nodes))==len(nodes)
         and all(n.get("package")==PKG for n in nodes) and type(window) is str and P["WINDOW"].fullmatch(window)
         and type(pid) is str and P["PID"].fullmatch(pid) and type(t) is float and math.isfinite(t)
         and type(expected_request) is tuple and len(expected_request)==2
         and 0<expected_request[0]<=expected_request[1]<=t,"FRAME_OWNER")
    parents={v:n for n in nodes for v in n if v.tag=="node"}
    root=tuple(n for n in nodes if n not in parents)
    need(len(root)==1 and P["bounds"](root[0])==(0,0,*screen)
         and set(nodes)<=set(root[0].iter("node")),"FULL_VIEWPORT")
    design=P["design"](screen,dpi,index)
    measured=[]
    for title in C["ITEMS"]:
        status,proof=V["category_card"](nodes,category=TITLE,show=title)
        need(status=="READY" and proof is not None and proof.focus=="tab","TAB_OR_CARD_UNWITNESSED")
        card=proof.card.owner
        item=proof.card.label
        image=tuple(n for n in card if P["rid"](n,"image") and P["active"](n))
        need(len(image)==1 and image[0].get("class") in ("android.widget.ImageView",
             "com.google.android.material.imageview.ShapeableImageView") and parents.get(item) is card,
             "POSTER_ROLE")
        picture,name,body=P["bounds"](image[0]),P["bounds"](item),P["bounds"](card)
        header,tab,pager,grid=proof.layout
        need(P["inside"](grid,body) and P["inside"](body,picture) and P["inside"](body,name)
             and picture[0]==body[0] and picture[2]==body[2] and picture[3]<=name[1],
             "POSTER_CLIPPED")
        dims=(picture[2]-picture[0],picture[3]-picture[1])
        need(all(abs(a-b)<=1 for a,b in zip(dims,design)),"POSTER_SIZE")
        measured.append((proof.layout,parents.get(card),body,picture,dims))
    a,b=measured
    need(a[0]==b[0] and a[1] is b[1] and a[1] is not None and a[2][2]<=b[2][0]
         and abs(a[3][1]-b[3][1])<=1,"CARD_ROW")
    return Reading(window,pid,screen,dpi,index,*expected_request,t,tuple((m[2],m[3],m[4]) for m in measured))

def assert_sequence(epochs):
    need(type(epochs) is tuple and len(epochs)==4,"EPOCH_TOTAL")
    for idx,pair in zip(PRI,epochs):
        need(type(pair) is tuple and len(pair)==2,"EPOCH_PAIR")
        a,b=pair
        key=lambda q:(q.window,q.pid,q.screen,q.dpi,q.index,q.start,q.done,q.cards)
        need(type(a) is Reading and type(b) is Reading and a.index==idx and key(a)==key(b)
             and .18<=b.sampled-a.sampled<=13.,"EPOCH_STABLE")
    rows=[q[0] for q in epochs]
    a,b,c,d=rows
    need(a.pid==b.pid and len({a.pid,c.pid,d.pid})==3 and len({v.window for v in rows})==4
         and len({(v.screen,v.dpi) for v in rows})==1 and
         all(epochs[i][1].sampled<epochs[i+1][0].start for i in range(3)),"OWNED_CATEGORY_TRANSITIONS")
    dims=lambda r:tuple(v[-1] for v in r.cards)
    need(dims(a)==dims(d) and dims(b)==dims(c) and
         all(n[0]-o[0]>=23 and n[1]-o[1]>=22 for n,o in zip(dims(b),dims(a))),"RESIZE_NOT_RETAINED")
    return True

def visit(d,tv,ledger,identity,index,*,deadline,clock=time.monotonic,sleep=time.sleep,metrics=None,passive=False):
    """One ordinary category visit after a separately witnessed stock preference read."""
    M=run_path(str(D/"default-window-metrics.py"))
    metrics=M["read"] if metrics is None else metrics
    need(type(index) is int and index in (2,3) and type(deadline) is float and math.isfinite(deadline)
         and 43<=deadline-clock()<=1120 and callable(identity) and identity() is True,
         "VISIT_BUDGET")
    clock_pid=d.pid
    need(type(clock_pid) is str and P["PID"].fullmatch(clock_pid),"VISIT_PID")
    home=d.screen("HomeActivity")
    def owns(owner,cls):
        return (d.pid==clock_pid and d.owns(PKG,cls)==owner and
                d.sh("pidof",PKG,timeout=3)==clock_pid and clock()<deadline)
    def verify_home():
        need(owns(home,"HomeActivity"),"HOME_OWNER")
    def home_surface():
        verify_home()
        s=d.snapshot(PKG,"HomeActivity")
        if s is None or s.owner!=home:return None
        verify_home()
        return V["home_state"](s.nodes,source=C["TITLE"])
    def guard(value,reason):
        need(value,str(reason).removeprefix("VOD_"))
    # Real checked user-remote navigation: no input tap, direct Activity
    # launch, Home recommendation, or synthetic refocusing of the app.
    scoped={**tv,"require":guard,"shell":d.sh,"wait":d.wait}
    V["acquire_home_vod"](scoped,home_surface,verify_home,lambda _:None)
    focus=home_surface()
    need(focus is not None and focus.focus=="vod","ENTRY_FOCUS")
    verify_home()
    arm=clock()
    V["dpad_key"](scoped,"DPAD_CENTER")
    win=d.screen("VodActivity")
    need(win!=home and owns(win,"VodActivity"),"VOD_OWNER")
    chosen=d.wait(lambda:ledger.one_completed(arm,clock()) if owns(win,"VodActivity") else None,
                  "A06_CATEGORY_SIZE_FRESH_EXACT_BODY",14)
    def sample():
        need(owns(win,"VodActivity"),"FRAME_OWNER_CHANGED")
        limit=min(deadline,clock()+16.5)
        before=metrics(d.sh,win,limit,clock=clock)
        read=d.snapshot(PKG,"VodActivity")
        need(read is not None and read.owner==win and owns(win,"VodActivity"),"FRAME_SURFACE")
        after=metrics(d.sh,win,limit,clock=clock)
        end=clock()
        need(before==after and end<limit and ledger.one_completed(arm,end)==chosen and identity() is True,
             "READBACK_ORIGIN")
        return frame(read.nodes,window=win[0],pid=clock_pid,screen=after.screen,dpi=after.density,
                     index=index,expected_request=chosen,t=end)
    if passive:
        need(type(passive) is bool,"PASSIVE_FLAG")
        W=run_path(str(D/"category-passive-settle.py"))
        def anchored():
            return owns(win,"VodActivity") and ledger.one_completed(arm,clock())==chosen
        def check(read,window_metrics,end):
            need(read.owner==win and anchored() and identity() is True,"FRAME_SURFACE")
            return frame(read.nodes,window=win[0],pid=clock_pid,screen=window_metrics.screen,
                         dpi=window_metrics.density,index=index,expected_request=chosen,t=end)
        l,r,waited=W["packet_pair"](d.sh,win,anchored,lambda:d.snapshot(PKG,"VodActivity"),
                                   check,min(deadline,clock()+34.25),clock=clock,sleep=sleep)
        if waited:print("A06_CATEGORY_WMS_PASSIVE_REOBSERVED",flush=True)
    else:
        l=sample();sleep(.25);r=sample()
    need(l.cards==r.cards and l.screen==r.screen and l.dpi==r.dpi and .18<=r.sampled-l.sampled<=13.,
         "STABLE_CATEGORY_GEOMETRY")
    need(owns(win,"VodActivity"),"LEAVE_CATEGORY_OWNER")
    d.back(win)
    need(d.screen("HomeActivity")==home and owns(home,"HomeActivity") and identity() is True,
         "CATEGORY_BACK_TO_ORIGIN")
    return l,r
