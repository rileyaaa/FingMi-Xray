"""Owned category fallback alongside the original direct Home card; true HTTP, no Android."""
from pathlib import Path
from runpy import run_path
from urllib.request import build_opener,ProxyHandler
from urllib.error import HTTPError
from xml.etree.ElementTree import Element,SubElement
from types import SimpleNamespace as N
from subprocess import run
import hashlib,time

P=Path(__file__).resolve().parent
S=P.parent
def pin(rel,sha):
    p=S/rel;b=p.read_bytes()
    assert hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==sha,rel
    return p
V=run_path(str(pin("tv-ci-vod.py","b19c2649afbb11804241f8d5191d5e21d24626e8")))
I=run_path(str(pin("tv-ci-live-import.py","121b610e4a35be588d940694c1d6350d1c0e3b0d")))
F=run_path(str(P/"fixture.py"))
G=run_path(str(P/"stock-journey.py"),init_globals={"DEPOT_TYPES":F})
mp4=F["movie"]()
poster=run_path(str(pin("a06-card-layout/catalogue.py","9b6ed07a18af04ef1fb656d5fd933966e7c3670c")))["still_poster"]((44,109,176))
http=build_opener(ProxyHandler({}))
PKG=G["PKG"];HOME=("aa0999",PKG,".ui.activity.HomeActivity");VOD=("bb119a",PKG,".ui.activity.VodActivity")
Q="?ac=detail&t=a&pg=1"
def txt(v):return "true" if v else "false"
def node(parent,i,box,*,name="",focus=False,active=False,click=False,pkg=PKG,kind="android.view.View"):
    prop={"resource-id":pkg+":id/"+i if i else "","text":name,"bounds":box,"package":pkg,"class":kind,
          "enabled":"true","visible-to-user":"true","focused":txt(focus),"focusable":txt(active),"clickable":txt(click)}
    return SubElement(parent,"node",prop)
def home(mode,focus):
    base=Element("hierarchy")
    node(base,"title","[12,10][500,55]",name=F["V"] if mode!="wrong_site" else "Other",
         focus=focus=="title",active=True)
    grid=node(base,"recycler","[3,60][723,510]")
    row=node(grid,"row_content","[10,65][690,170]",kind="androidx.leanback.widget.HorizontalGridView")
    roles=("vod","live","search","keep","connect","setting")
    labels=("Vod","Live","Search","Keep","Connect","Setting")
    for i,(k,name) in enumerate(zip(roles,labels)):
        x=12+105*i
        block=node(row,"",f"[{x},75][{x+96},159]",focus=focus==k,active=True,click=True)
        node(block,"text",f"[{x+5},95][{x+70},130]",name=name)
    if mode=="visible":
        click=node(grid,"","[35,193][243,402]",active=True,click=True)
        node(click,"name","[45,336][222,370]",name=F["TITLE"])
    if mode=="ambiguous":
        node(grid,"name","[45,336][222,370]",name=F["TITLE"])
    return list(base.iter("node"))
def category(mode):
    base=Element("hierarchy")
    header=node(base,"recycler","[10,40][700,99]")
    node(header,"text","[15,45][200,95]",name=F["TYPE"],focus=True,active=True)
    pager=node(base,"pager","[10,103][720,515]")
    cells=node(pager,"recycler","[12,110][718,500]")
    card=node(cells,"","[20,130][235,400]",active=True,click=True)
    node(pager if mode=="outside" else card,"name","[34,345][210,385]",name=F["TITLE"] if mode!="wrong_card" else "Other")
    return list(base.iter("node"))
def need(ok,code):
    if not ok:raise ValueError(code)
class Guest:
    next_action=None;next_long=False
    def __init__(self,l,mode):
        self.l,self.mode=l,mode;self.s="HomeActivity";self.pid="5011";self.focus="title";self.keys=[]
        self.tv={"shell":self.sh,"require":need,"Stop":ValueError}
        self.reads=0
    def fetch(self,rel):
        with http.open(self.l.origin+rel,timeout=2) as r: val=r.read()
        cut=time.monotonic()+.75
        while self.l.inflight and time.monotonic()<cut:time.sleep(.002)
        assert not self.l.inflight
        return val
    def sh(self,*a,timeout=0,check=True):
        if a==("pidof",PKG):
            return "5012" if self.s=="VodActivity" and self.mode=="pid_changed" else self.pid
        if a[:3]==("input","dpad","keyevent"):
            self.key(self.screen(self.s),a[3].removeprefix("KEYCODE_"))
            return N(returncode=0,stdout="")
        raise AssertionError(a)
    def screen(self,x):
        need(x==self.s,"FAKE_WRONG_SCREEN");return HOME if x=="HomeActivity" else VOD
    def owns(self,pkg,x):
        return self.screen(x) if pkg==PKG and self.s==x else None
    def snapshot(self,pkg,x):
        own=self.owns(pkg,x)
        if own is None:return None
        self.reads+=1
        return N(owner=(("ccffa1",PKG,own[-1]) if x=="VodActivity" and self.mode=="foreign" else own),
                 nodes=(home(self.mode,self.focus) if x=="HomeActivity" else category(self.mode)))
    def key(self,owner,key):
        need(owner==self.screen(self.s),"FAKE_KEY_OWNER")
        if self.next_action is not None:
            fn,self.next_action=self.next_action,None;fn()
        self.keys.append(key)
        if self.s=="HomeActivity" and key=="DPAD_DOWN":
            need(self.focus=="title","FAKE_FOCUS_DOWN")
            self.focus="live"
        elif self.s=="HomeActivity" and key=="DPAD_LEFT":
            need(self.focus=="live","FAKE_FOCUS_LEFT");self.focus="vod"
        elif self.s=="HomeActivity" and key=="DPAD_CENTER":
            need(self.focus=="vod","FAKE_FOCUS_OK");self.s="VodActivity"
            if self.mode!="no_response":self.fetch(self.l.paths["catalogue"]+Q)
        elif self.s=="VodActivity" and key=="BACK":
            if self.mode!="back_retained":self.s="HomeActivity"
        else:raise ValueError("FAKE_UNEXPECTED_KEY")
    def back(self,owner):self.key(owner,"BACK")
    def wait(self,fn,reason,seconds):
        assert seconds>0
        for _ in range(3):
            v=fn()
            if v:return v
        raise ValueError(reason)
def outcome(f,g,mode,epoch=1,budget=300):
    with f["serve"](mp4,poster) as l:
        for i in range(epoch+1):l.arm(i)
        guest=Guest(l,mode)
        guest.fetch(l.paths["catalogue"])
        if mode=="preexisting":guest.fetch(l.paths["catalogue"]+Q)
        s=g["Stock"](guest,{"vod":V,"import":I},l,lambda:True,cut=time.monotonic()+budget,
                     sleep=lambda _:None)
        s.site=F["V"]
        try:status=s.card(F["TITLE"])
        except ValueError as e:status=str(e)
        return status,guest.keys,l.first_by_kind if hasattr(l,"first_by_kind") else None
path=["DPAD_DOWN","DPAD_LEFT","DPAD_CENTER","BACK"]
cases=(
 ("plain",1,300,True,path),("plain",2,300,True,path),("visible",1,300,True,[]),
 ("preexisting",1,300,"DEPOT_TV_CATEGORY_PREEXISTING",[]),
 ("ambiguous",1,300,"DEPOT_TV_DEVICE_HOME_CARD_AMBIGUOUS",[]),
 ("wrong_site",1,300,"DEPOT_TV_DEVICE_HOME_OR_MENU_UNWITNESSED",[]),
 ("no_response",1,300,"DEPOT_TV_DEVICE_VOD_CARD_UNWITNESSED",path[:-1]),
 ("outside",1,300,"DEPOT_TV_DEVICE_VOD_CARD_UNWITNESSED",path[:-1]),
 ("wrong_card",1,300,"DEPOT_TV_DEVICE_VOD_CARD_UNWITNESSED",path[:-1]),
 ("foreign",1,300,"DEPOT_TV_DEVICE_VOD_CARD_OWNER",path[:-1]),
 ("pid_changed",1,300,"DEPOT_TV_STOCK_EXACT_PID",path[:-1]),
 ("back_retained",1,300,"DEPOT_TV_DEVICE_VOD_CARD_RETURN",path),
 ("plain",1,124,"DEPOT_TV_DEVICE_CARD_ADMISSION",[]),
)
for kind,ep,sec,s,k in cases:
    actual,keys,j=outcome(F,G,kind,ep,sec)
    assert (actual,keys)==(s,k),(kind,actual,keys,k)
    if kind=="plain" and len(keys)==4:assert j[(ep,"catalogue")]<j[(ep,"category")]
with F["serve"](mp4,poster) as l:
    l.arm(0);l.arm(1); x=l.paths["catalogue"]
    for bad in ("?ac=detail&t=a&pg=2","?ac=detail&t=a&t=a","?wd=no","?ac=detail&t=a&pg=1&x=0"):
        try:http.open(l.origin+x+bad,timeout=2)
        except HTTPError as e:assert e.code==404
        else:raise AssertionError(bad)
    assert (1,"category") not in l.first_by_kind
print("L04_NORMAL_VOD_CARD_HOST 13/13: exact stock XML parser, ordinary fake D-pad, true TCP nearby route, warm and cold alternatives")
print("L04_NORMAL_VOD_QUERY_SCOPE 4/4: wrong category/page/fields refused; no Android")
