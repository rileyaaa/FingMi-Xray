"""Geometry acceptance only for two synthetic same-source, non-focused TV cards."""
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree
import math,re
PKG="com.fongmi.android.tv"
BOX=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]\Z")
PID=re.compile(r"[1-9][0-9]{0,8}\Z")
WINDOW=re.compile(r"[a-f0-9]{1,20}\Z")
TITLES=("Atlas size one","Atlas size two")
SOURCE_TOKEN="A06_TWO_CARD_READBACK_V1"
DISPLAY=run_path(str(Path(__file__).resolve().with_name("display-readback.py")))

def need(ok,code):
    if not ok:raise ValueError("A06_CARD_"+code)
def rid(n,name):return n.get("resource-id")==PKG+":id/"+name
def active(n):return n.get("enabled")=="true" and n.get("visible-to-user")!="false"
def bounds(n):
    b=BOX.fullmatch(n.get("bounds",""));need(b is not None,"SHAPE")
    rect=tuple(map(int,b.groups()));need(rect[0]<rect[2] and rect[1]<rect[3],"SHAPE")
    return rect
def inside(a,b):return a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]
def only(data,code):
    q=tuple(data);need(len(q)==1,code)
    return q[0]
def design(screen,dpi,index):
    # A measured display configuration is supplied by the owned snapshot.
    # Its system DPI is just an identity field, never a substitute for
    # AndroidAutoSize's public stock application pixel calculation.
    need(type(dpi) is int and 120<=dpi<=480 and type(index) is int and 0<=index<=3 and
         type(screen) is tuple and len(screen)==2 and all(type(v) is int for v in screen) and
         640<=screen[0]<=1920 and 360<=screen[1]<screen[0],"DISPLAY")
    return DISPLAY["stock_dimensions"](DISPLAY["Display"](screen,dpi,0),index)

@dataclass(frozen=True)
class Sample:
    pid:str
    window:str
    screen:tuple
    density:int
    source:str
    index:int
    proof:tuple
    time:float

@dataclass(frozen=True)
class Loading:
    pid:str
    window:str
    screen:tuple
    density:int
    source:str
    index:int
    time:float

def owned_loading(root,nodes,parents,screen):
    grid=tuple(n for n in nodes if rid(n,"recycler") and active(n) and
               n.get("class")=="androidx.leanback.widget.VerticalGridView")
    if len(grid)!=1:return False
    showing=tuple(n for n in nodes if active(n) and
                  n.get("class") in ("android.widget.ProgressBar",
                                     "com.google.android.material.progressindicator.CircularProgressIndicator"))
    if len(showing)!=1:return False
    indicator,=showing
    if (indicator.get("clickable")!="false" or indicator.get("focusable")!="false" or
        not inside((0,0,*screen),bounds(indicator)) or not inside(bounds(grid[0]),bounds(indicator))):
        return False
    for _ in range(12):
        indicator=parents.get(indicator)
        if indicator is grid[0]:return True
        if indicator is None or indicator is root:return False
    return False

def inspect(payload,*,pid,window,screen,density,source,index,time,verified_header,allow_loading=False):
    need(type(pid) is str and PID.fullmatch(pid) and type(window) is str and WINDOW.fullmatch(window)
         and source=="ATLAS_CARD_LAYOUT" and verified_header is True
         and type(time) is float and math.isfinite(time) and time>=0.
         and type(screen) is tuple and len(screen)==2 and all(type(k) is int for k in screen),"OWNER")
    need(type(payload) is str and 50<=len(payload)<=120000 and "<!" not in payload,"SHAPE")
    try:x=ElementTree.fromstring(payload)
    except ElementTree.ParseError:raise ValueError("A06_CARD_SHAPE") from None
    need(x.tag=="hierarchy" and len(x)==1 and x[0].tag=="node" and bounds(x[0])==(0,0,*screen),"VIEWPORT")
    nodes=tuple(x.iter("node"));parents={v:n for n in nodes for v in n}
    need(len(nodes)<=1100 and all(n.get("package")==PKG for n in nodes),"PACKAGE")
    focus=only((n for n in nodes if n.get("focused")=="true"),"FOCUS")
    targets=[]
    expected=design(screen,density,index)
    cards=tuple(tuple(v for v in nodes if rid(v,"name") and active(v) and v.get("text")==title)
                for title in TITLES)
    # A named card, an ambiguous duplicate or an unidentified empty view is
    # never a loading witness. Only the actual owned recommendation spinner
    # can justify one passive retry before the two original measurements.
    if (allow_loading is True and not any(cards) and
        not any(rid(n,"name") and active(n) for n in nodes) and owned_loading(x[0],nodes,parents,screen)):
        return Loading(pid,window,screen,density,source,index,time)
    for card_labels in cards:
        leaf=only(card_labels,"LABEL")
        card=parents.get(leaf)
        need(card is not None and active(card) and card.get("clickable")==card.get("focusable")=="true"
             and all(v is not focus for v in card.iter("node")),"FOCUSED_CARD")
        container=parents.get(card)
        image=only((v for v in card if rid(v,"image") and active(v)),"IMAGE_ROLE")
        need(image.get("class") in ("android.widget.ImageView","com.google.android.material.imageview.ShapeableImageView")
             and container is not None and active(container),"IMAGE_ROLE")
        c,i,n=(bounds(v) for v in (card,image,leaf))
        need(inside(bounds(container),c) and inside(c,i) and inside(c,n)
             and i[0]==c[0] and i[2]==c[2] and i[3]<=n[1],"CLIPPED_OR_AMBIGUOUS")
        geom=(i[2]-i[0],i[3]-i[1])
        need(all(abs(d-e)<=1 for d,e in zip(geom,expected)),"GEOMETRY")
        targets.append((container,c,i))
    a,b=targets
    need(a[0] is b[0] and a[1][2]<=b[1][0] and abs(a[2][1]-b[2][1])<=1,"ADJACENCY")
    return Sample(pid,window,screen,density,source,index,tuple((c,i) for _,c,i in targets),time)
def stable(a,b):
    return (type(a) is Sample and type(b) is Sample and .18<=b.time-a.time<=3.4
       and (a.pid,a.window,a.screen,a.density,a.source,a.index,a.proof)==
           (b.pid,b.window,b.screen,b.density,b.source,b.index,b.proof))
def journey(epochs):
    need(type(epochs) is tuple and len(epochs)==4 and
         all(type(q) is tuple and len(q)==2 and stable(*q) for q in epochs),"STABILITY")
    x,y,z,w=(q[0] for q in epochs)
    need((x.index,y.index,z.index,w.index)==(2,3,3,2)
         and x.pid==y.pid and x.window==y.window and len({x.pid,z.pid,w.pid})==3
         and len({x.window,z.window,w.window})==3 and
         all(epochs[k][1].time<epochs[k+1][0].time for k in range(3))
         and len({(q.screen,q.density,q.source) for q in (x,y,z,w)})==1,"TRANSITION")
    def dims(q):
        return tuple((r[2]-r[0],r[3]-r[1]) for _c,r in q.proof)
    d0,d1,d2,d3=map(dims,(x,y,z,w))
    need(d0==d3 and d1==d2 and all(b[0]-a[0]>=23 and b[1]-a[1]>=22
         for a,b in zip(d0,d1)),"DELTA")
    return "A06_TWO_CARD_GEOMETRIES_UPDATED_RETAINED_AND_RESTORED"
