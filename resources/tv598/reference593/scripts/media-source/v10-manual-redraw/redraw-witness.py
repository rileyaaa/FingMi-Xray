"""TV detail episode redraw proof: exact synthetic rows, no Android mutations."""
from dataclasses import dataclass
from xml.etree import ElementTree as ET
import re

PKG="com.fongmi.android.tv"
PREFIX=PKG+":id/"
EP=("Atlas Episode One","Atlas Episode Two","Atlas Episode Three")
LIMIT=180000
RE_BOX=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]")

class Refused(ValueError):pass
def require(ok,why):
    if not ok:raise Refused("V10_REDRAW_"+why)

def area(element):
    m=RE_BOX.fullmatch(element.get("bounds",""))
    if not m:return None
    x,y,X,Y=map(int,m.groups())
    if not 0<=x<X<=4096 or not 0<=y<Y<=4096:return None
    return x,y,X,Y

def within(outer,inner):
    return bool(outer and inner and outer[0]<=inner[0]<inner[2]<=outer[2] and outer[1]<=inner[1]<inner[3]<=outer[3])

def rid(n,label):return n.get("resource-id","")==PREFIX+label
def visible(n):return n.get("package")==PKG and n.get("visible-to-user","true")=="true" and area(n) is not None
def enabled(n):return visible(n) and n.get("enabled")=="true"
def truth(n,k):return n.get(k)=="true"

@dataclass(frozen=True)
class Row:
    owner:tuple
    frame:tuple
    rail:tuple
    boxes:tuple
    names:tuple
    selected:str
    focus:tuple

def read(owner,raw,names):
    """Only the visible stock TV episode row of the current single app window."""
    require(type(owner) is tuple and len(owner)==2 and re.fullmatch("[1-9][0-9]{0,9}",owner[0]) and
            re.fullmatch("[0-9a-fA-F]{1,16}",owner[1]) and names in (EP[:1],EP),"SCOPE")
    require(type(raw) is str and 0<len(raw)<=LIMIT and "<!" not in raw,"XML")
    try:h=ET.fromstring(raw)
    except ET.ParseError:raise Refused("V10_REDRAW_XML") from None
    require(h.tag=="hierarchy" and len(h)==1 and h[0].tag=="node","XML_ROOT")
    root=h[0]
    nodes=tuple(root.iter("node"))
    require(1<=len(nodes)<=720 and enabled(root) and not any(truth(n,"focused") and not enabled(n) for n in nodes),"ROOT_OR_FOCUS")
    rails=[n for n in nodes if rid(n,"episode") and enabled(n)]
    players=[n for n in nodes if rid(n,"video") and enabled(n) and truth(n,"focusable")]
    flags=[n for n in nodes if rid(n,"flag") and enabled(n)]
    require(len(rails)==len(players)==len(flags)==1,"DETAIL_STRUCTURE")
    rail,video,flag=rails[0],players[0],flags[0]
    contain=area(root); rail_area=area(rail); video_area=area(video); flag_area=area(flag)
    require(all(within(contain,x) for x in (rail_area,video_area,flag_area)) and
            flag_area[3]<=rail_area[1] and video_area[2]-video_area[0]<contain[2]-contain[0],"DETAIL_GEOMETRY")
    cards=[n for n in rail.iter("node") if rid(n,"text") and enabled(n)]
    require(len(cards)==len(names) and all(truth(n,"focusable") and truth(n,"clickable") and within(rail_area,area(n)) for n in cards),"CARD_STRUCTURE")
    ordered=tuple(sorted(cards,key=lambda n:area(n)[0])); rects=tuple(area(n) for n in ordered)
    require(tuple(n.get("text") for n in ordered)==names and all(a[2]<=b[0] and max(a[1],b[1])<min(a[3],b[3]) for a,b in zip(rects,rects[1:])),"CARD_IDENTITY_ORDER")
    active=[n.get("text") for n in ordered if truth(n,"selected")]
    require(len(active)==1,"SELECTION_NOT_WITNESSED")
    focused=[n for n in nodes if truth(n,"focused")]
    require(len(focused)==1 and truth(focused[0],"focusable"),"FOCUS_NOT_WITNESSED")
    f=focused[0]
    if f is video:which=("video","")
    elif any(n is f for n in flag.iter("node")):
        require(rid(f,"text") and f.get("text")=="AtlasFixture" and truth(f,"clickable") and within(flag_area,area(f)),"FLAG_NOT_WITNESSED")
        which=("flag","AtlasFixture")
    else:
        require(f in ordered,"UNRELATED_FOCUS")
        which=("episode",f.get("text"))
    return Row(owner,contain,rail_area,rects,names,active[0],which)

def redraw(before,first,second):
    """Confirm the same episode after provider expansion, not merely a new title."""
    require(before.names==EP[:1] and first.names==EP and first==second and
            before.owner==first.owner and before.frame==first.frame and
            before.selected==first.selected==EP[0],"RENDER_CHANGED_OWNER_OR_SELECTION")
    return "ACTIVE_SOURCE_REDREW_OWN_NEW_ROWS"

def next_key(frame,target):
    require(target in EP and frame.names==EP and frame.selected==EP[0],"TARGET_NOT_FRESH")
    level,value=frame.focus
    if level=="video":return "DPAD_DOWN",("flag","AtlasFixture")
    if level=="flag":return "DPAD_DOWN",("episode",EP[0])
    last=EP.index(value)
    want=EP.index(target)
    if want==last:return "DPAD_CENTER",frame.focus
    delta=1 if want>last else -1
    return ("DPAD_RIGHT" if delta>0 else "DPAD_LEFT"),("episode",EP[last+delta])

def progress(before,after,expected):
    require(before.owner==after.owner and before.names==after.names and before.frame==after.frame and
        before.selected==after.selected and after.focus==expected and before.focus!=after.focus,"FOCUS_MOVE_NOT_WITNESSED")
    return after
