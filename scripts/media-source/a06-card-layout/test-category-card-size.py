"""IPv4 loopback type-1 body + synthetic accessibility hierarchy (not Android)."""
from dataclasses import replace
from pathlib import Path
from runpy import run_path
from urllib.error import HTTPError
from urllib.request import urlopen
import time
from xml.etree.ElementTree import Element, SubElement

D=Path(__file__).resolve().parent
C=run_path(str(D/"category-card-size.py"))
K=C["C"];P=C["P"];PKG=C["PKG"]
SCREEN=(1280,720)
DPI=320

def shape(index,mode="valid"):
    def n(parent,id,bounds,class_="android.view.View",**kw):
        attrs={"package":PKG,"resource-id":PKG+":id/"+id,"class":class_,
               "bounds":"[%d,%d][%d,%d]"%bounds,"enabled":"true"}
        attrs.update(kw)
        return SubElement(parent,"node",attrs) if parent is not None else Element("node",attrs)
    root=n(None,"root",(0,0,*SCREEN))
    header=n(root,"recycler",(8,0,1272,64))
    tab=n(header,"text",(22,8,315,59),text=C["TITLE"] if mode!="wrong-tab" else "not target",
          focused="false" if mode=="card-focus" else "true",focusable="true")
    pager=n(root,"pager",(8,65,1272,716))
    grid=n(pager,"recycler",(8,66,1271,715))
    row=n(grid,"row_content",(8,75,1270,620))
    for i,label in enumerate(K["ITEMS"]):
        w,h=P["design"](SCREEN,DPI,index)
        x=30+i*(w+32);y=95
        card=n(row,"root",(x,y,x+w,y+h+60),focusable="true",clickable="true",
               focused="true" if mode=="card-focus" and i==0 else "false")
        name_ok=label if not (i==1 and mode=="duplicate") else K["ITEMS"][0]
        n(card,"image",(x,y,x+w-(30 if mode=="clip" else 0),y+h-(30 if mode=="small" else 0)),
          class_="android.widget.ImageView" if mode!="bad-image" else "android.widget.TextView")
        n(card,"name",(x,y+h+4,x+w,y+h+51),text=name_ok)
    if mode=="wrong-package":tab.set("package","invalid.example")
    return list(root.iter("node"))

def frame(mode="valid",i=2):
    return C["frame"](shape(i,mode),window="a17",pid="412",screen=SCREEN,dpi=DPI,index=i,
                      expected_request=(12.,13.),t=13.75)
assert frame().cards[0][-1]==P["design"](SCREEN,DPI,2)
assert frame(i=3).cards[0][-1]==P["design"](SCREEN,DPI,3)
for variant in ("wrong-tab","card-focus","duplicate","clip","small","wrong-package","bad-image"):
    try:frame(variant)
    except ValueError:pass
    else:raise AssertionError(variant)
# Category request start is separately ordered, real new response per enter.
def fetch(ori,path,expect):
    try:
        with urlopen(ori+path,timeout=3) as x:
            b=x.read()
            assert x.status==expect and len(b)==int(x.headers["Content-Length"])
            return b
    except HTTPError as e:
        assert e.code==expect==404
        return None
with C["fixture"]() as (o,j):
    a=time.monotonic()
    assert fetch(o,K["CONFIG"],200)
    assert fetch(o,K["CAT"],200)==K["BODY"]
    assert j.one_completed(a,time.monotonic()) is None
    for bad in ('?ac=detail&t=layout&pg=2','?ac=detail&t=wrong&pg=1','?ac=detail&t=layout&t=wrong&pg=1','?ac=detail&t=layout&pg=1&noise=1'):
        assert fetch(o,K["CAT"]+bad,404) is None
    assert j.one_completed(a,time.monotonic()) is None
    assert fetch(o,K["CAT"]+'?pg=1&t=layout&ac=detail',200)==K["BODY"]
    proof=None
    for _ in range(6):
        if (proof:=j.one_completed(a,time.monotonic())):break
        time.sleep(.04)
    assert proof is not None and a<=proof[0]<proof[1]
    assert j.one_completed(proof[1]+.01,time.monotonic()) is None
    assert fetch(o,K["CAT"]+'?ac=detail&t=layout&pg=1',200)==K["BODY"]
    time.sleep(.05)
    assert j.one_completed(a,time.monotonic()) is None
def sequence():
    out=[]
    for i,(p,idx) in enumerate(zip(("100","100","200","300"),C["PRI"])):
        r=replace(frame(i=idx),pid=p,window=f"aaa{i}",start=10.+i*8,done=11.+i*8,sampled=12.+i*8)
        out.append((r,replace(r,sampled=r.sampled+.5)))
    return tuple(out)
assert C["assert_sequence"](sequence()) is True
for fault in ("same-pid","same-window","early-http","wrong-size","card-shift","slow-pair"):
    aa,bb,cc,dd=sequence()
    if fault=="same-pid":cc=tuple(replace(x,pid=bb[0].pid) for x in cc)
    if fault=="same-window":bb=tuple(replace(x,window=aa[0].window) for x in bb)
    if fault=="early-http":bb=tuple(replace(x,start=aa[-1].sampled-.1) for x in bb)
    if fault=="wrong-size":dd=tuple(replace(x,cards=cc[0].cards) for x in dd)
    if fault=="card-shift":dd=dd[0],replace(dd[1],cards=cc[0].cards)
    if fault=="slow-pair":bb=bb[0],replace(bb[1],sampled=bb[0].sampled+14.)
    try:C["assert_sequence"]((aa,bb,cc,dd))
    except ValueError:pass
    else:raise AssertionError(fault)
print("A06_CATEGORY_NEW_WINDOW_VISUAL_HOST: 9 layouts, 1 real HTTP controls group, 7 transition groups; no Android")

import types
HOME=("aa10",PKG,".ui.activity.HomeActivity")
VOD=("aa12",PKG,".ui.activity.VodActivity")
class Remote:
    def __init__(self,origin,index,variant):
        self.origin,self.index,self.variant=origin,index,variant
        self.pid="412";self.owner=HOME;self.focus="title";self.keys=[]
    def owns(self,pkg,cls):
        return self.owner if self.owner is not None and self.owner[1]==pkg and self.owner[2].endswith("."+cls) else None
    def screen(self,cls):
        current=self.owns(PKG,cls)
        if current is None:raise ValueError("OWNED_VIEW_UNWITNESSED")
        return current
    def home_nodes(self):
        def n(par,key,rect,**extra):
            a={"resource-id":PKG+":id/"+key,"package":PKG,"enabled":"true","bounds":"[%d,%d][%d,%d]"%rect}
            a.update(extra)
            return SubElement(par,"node",a) if par is not None else Element("node",a)
        q=n(None,"root",(0,0,1280,720))
        n(q,"title",(20,8,630,55),text=K["TITLE"],focused=str(self.focus=="title").lower(),focusable="true")
        k=n(q,"recycler",(0,58,1280,700))
        line=n(k,"row_content",(20,70,1240,145))
        for i,(role,label) in enumerate((("vod","Vod"),("search","Search"),("keep","Keep"),("connect","Connect"),("setting","Setting"))):
            left=40+i*150
            leaf=n(line,"",(left,79,left+139,140),clickable="true",focusable="true",focused=str(self.focus==role).lower())
            n(leaf,"text",(left+4,90,left+125,125),text=label)
        return list(q.iter("node"))
    def snapshot(self,pkg,cls):
        w=self.owns(pkg,cls)
        if w is None:return None
        rows=self.home_nodes() if w==HOME else shape(self.index,"card-focus" if self.variant=="focused-card" else "valid")
        return types.SimpleNamespace(owner=w,nodes=rows)
    def sh(self,*args,timeout=None,check=True):
        if args==("pidof",PKG):return self.pid
        assert args[:3]==("input","dpad","keyevent") and self.owner==HOME and check is False
        key=args[3]
        self.keys.append(key)
        if key=="KEYCODE_DPAD_DOWN":
            assert self.focus=="title"
            self.focus="search" if self.variant=="misfocus" else "vod"
        elif key=="KEYCODE_DPAD_LEFT":
            assert self.focus=="search"
            self.focus="search" if self.variant=="misfocus" else "vod"
        else:
            assert key=="KEYCODE_DPAD_CENTER" and self.focus=="vod"
            self.owner=VOD
            if self.variant=="foreign-pid":self.pid="900"
            if self.variant!="no-response":fetch(self.origin,K["CAT"]+'?ac=detail&t=layout&pg=1',200)
        return types.SimpleNamespace(returncode=0,stdout="")
    def back(self,win):
        assert self.owner==win==VOD
        self.keys.append("BACK")
        self.owner=None if self.variant=="lost-back" else HOME
    def wait(self,p,why,seconds):
        for _ in range(3):
            if (x:=p()):return x
            time.sleep(.04)
        raise ValueError(why)
    def metrics(self,*a,**b):return types.SimpleNamespace(screen=SCREEN,density=DPI)

for mode,keys in (
    ("good",["KEYCODE_DPAD_DOWN","KEYCODE_DPAD_CENTER","BACK"]),
    ("misfocus",["KEYCODE_DPAD_DOWN","KEYCODE_DPAD_LEFT"]),
    ("no-response",["KEYCODE_DPAD_DOWN","KEYCODE_DPAD_CENTER"]),
    ("foreign-pid",["KEYCODE_DPAD_DOWN","KEYCODE_DPAD_CENTER"]),
    ("focused-card",["KEYCODE_DPAD_DOWN","KEYCODE_DPAD_CENTER"]),
    ("lost-back",["KEYCODE_DPAD_DOWN","KEYCODE_DPAD_CENTER","BACK"]),
):
    with C["fixture"]() as (origin,ledger):
        d=Remote(origin,3,mode)
        try:q=C["visit"](d,{},ledger,lambda:True,3,deadline=time.monotonic()+65.,metrics=d.metrics)
        except ValueError as e:q=str(e)
        assert d.keys==keys and (type(q) is tuple)==(mode=="good"),(mode,d.keys,q)
print("A06_CATEGORY_NORMAL_REMOTE_VISIT_HOST_6_OF_6, exact Home menu and real localhost response, synthetic Android")
