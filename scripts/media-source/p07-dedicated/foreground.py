"""Read-only foreground lower bound for normal P07 controls; sends no keys."""
from dataclasses import dataclass
from xml.etree import ElementTree as E
import re
PKG="com.fongmi.android.tv"
ACT=(PKG+"/.ui.activity.VideoActivity",PKG+"/"+PKG+".ui.activity.VideoActivity")
BLOCK=frozenset("control action recycler channel scroll episode error seek progress".split())
RECT=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]")
TOKEN=re.compile("[a-f0-9]{1,16}")
COMMANDS={"DPAD_CENTER_PAUSE":"PLAYING","DEDICATED_FORWARD":"PAUSED","DEDICATED_REWIND":"PAUSED","DPAD_CENTER_RESUME":"PAUSED"}
@dataclass(frozen=True)
class Owner:
    window:str; component:str; pid:int; record:str; title:str; display:int; viewport:tuple; rotation:int=0
@dataclass(frozen=True)
class Reading:
    owner:Owner; shape:tuple; focus:tuple; stamp:int; state:str

def box(value):
    return type(value) is tuple and len(value)==4 and all(type(n) is int for n in value) and \
        0<=value[0]<value[2]<=4096 and 0<=value[1]<value[3]<=4096
def bounds(n):
    k=RECT.fullmatch(n.get("bounds",""))
    if k is None:return None
    p=tuple(map(int,k.groups()))
    return p if box(p) else None
def contains(a,b):
    return box(a) and box(b) and a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]
def fills(a,b):
    return contains(a,b) and (b[2]-b[0])*100>=(a[2]-a[0])*96 and (b[3]-b[1])*100>=(a[3]-a[1])*96
def own(o,title):
    return type(o) is Owner and type(o.window) is str and TOKEN.fullmatch(o.window) and o.component in ACT \
        and type(o.pid) is int and o.pid>0 and type(o.record) is str and 1<=len(o.record)<=128 and \
        type(title) is str and 1<=len(title)<=96 and o.title==title and type(o.display) is int and o.display==0 and \
        type(o.rotation) is int and o.rotation in (0,1,2,3) and box(o.viewport) and o.viewport[2]-o.viewport[0]>=320 and o.viewport[3]-o.viewport[1]>=180
def sample(raw,before,after,title,stamp,state):
    # Before/after must be independent WMS+PID+session reads, never inferred from XML.
    if not own(before,title) or before!=after or type(stamp) is not int or stamp<=0 or state not in ("PLAYING","PAUSED"):
        return None
    if type(raw) is not str or not 0<len(raw)<=360000 or "\0" in raw or "<!" in raw:return None
    try:r=E.fromstring(raw)
    except E.ParseError:return None
    if r.tag!="hierarchy" or r.get("rotation")!=str(before.rotation) or len(r)!=1 or r[0].tag!="node":return None
    all_nodes=tuple(r.iter("node"))
    if not 3<=len(all_nodes)<=1600:return None
    live=tuple(n for n in all_nodes if n.get("visible-to-user","true")=="true" and bounds(n))
    if any(n.get("package")!=PKG for n in live):return None
    def id(n):
        x=n.get("resource-id","")
        return x.removeprefix(PKG+":id/") if x.startswith(PKG+":id/") else ""
    if any(id(n) in BLOCK for n in live):return None
    def one(f):
        x=tuple(n for n in live if f(n))
        return x[0] if len(x)==1 else None
    root=one(lambda n:id(n)=="progressLayout")
    view=one(lambda n:id(n)=="video")
    focus=one(lambda n:n.get("focused")=="true")
    if root is None or view is None or focus is None:return None
    if view not in tuple(root.iter("node")) or focus not in tuple(view.iter("node")):return None
    if any(n.get("enabled")!="true" for n in (view,focus)) or focus.get("focusable")!="true":return None
    a,b,c=bounds(root),bounds(view),bounds(focus)
    if not (fills(before.viewport,a) and fills(before.viewport,b) and fills(a,b) and contains(b,c)):return None
    cls=focus.get("class","")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.$]{0,159}",cls):return None
    return Reading(before,(a,b,c),(id(focus),cls),stamp,state)
def eligible(a,b,confirm,action,now):
    need=COMMANDS.get(action) if isinstance(action,str) else None
    return (need is not None and type(a) is type(b) is Reading and type(now) is int and
        a.owner==b.owner==confirm and a.shape==b.shape and a.focus==b.focus and a.state==b.state==need and
        220<=b.stamp-a.stamp<=5200 and 0<=now-b.stamp<=650)
