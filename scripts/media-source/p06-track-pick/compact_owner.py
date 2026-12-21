"""Stock TV external-video exit: evidence for leaving fullscreen then closing."""
from dataclasses import dataclass
import re
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
TITLE="Atlas593"
IDS=PKG+":id/"
RECT=re.compile(r"\[([0-9]{1,5}),([0-9]{1,5})\]\[([0-9]{1,5}),([0-9]{1,5})\]\Z")
ABSENT=("control","action","seek_preview","error","center","loading")

@dataclass(frozen=True)
class Compact:
    viewport:tuple
    video:tuple
    title:tuple
    focus:tuple
    focus_name:str

def box(node):
    b=RECT.fullmatch(node.get("bounds",""))
    if b is None:return None
    x,y,z,w=map(int,b.groups())
    return (x,y,z,w) if x<z and y<w else None

def contains(a,b):
    return a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]

def name(n,id):
    return n.get("package")==PKG and n.get("resource-id")==IDS+id

def inspect(xml):
    if type(xml) is not str or not 0<len(xml)<180000 or "<!" in xml or "\0" in xml:return None
    try:root=ET.fromstring(xml)
    except ET.ParseError:return None
    top=list(root)
    if root.tag!="hierarchy" or len(top)!=1 or top[0].get("package")!=PKG:return None
    nodes=list(top[0].iter("node"))
    def one(id):
        a=[n for n in nodes if name(n,id) and box(n)]
        return a[0] if len(a)==1 else None
    f=[n for n in nodes if n.get("focused")=="true"]
    if len(f)!=1 or f[0].get("package")!=PKG or f[0].get("enabled")!="true":return None
    if any(n.get("package")!=PKG for n in nodes if box(n)):return None
    a,v,t=one("progressLayout"),one("video"),one("name")
    if a is None or v is None or t is None or t.get("text")!=TITLE:return None
    children=list(a.iter("node"))
    if not all(n in children for n in (v,t,f[0])):return None
    if any(name(n,k) and box(n) for n in nodes for k in ABSENT):return None
    area,vid,title,focus=map(box,(a,v,t,f[0]))
    if not area or not vid or not title or not focus or not all(contains(area,b) for b in (vid,title,focus)):return None
    if (area[2]-area[0]<320 or area[3]-area[1]<180 or
        (vid[2]-vid[0])*100>=(area[2]-area[0])*96 and (vid[3]-vid[1])*100>=(area[3]-area[1])*96):
        return None
    # TV stock activity_video.xml places the detail title to the end of
    # the compact 400dp video. No accessibility focus alone proves exit.
    if title[0]<vid[2] or not (vid[1]<=title[1]<vid[3]):return None
    return Compact(area,vid,title,focus,f[0].get("resource-id",""))

def layered(g,anchor,deadline,*,origin="fullscreen"):
    """The caller may send exactly two normal Back actions, but never blindly."""
    if (origin!="fullscreen" or g.clock()+44>=deadline or
            not g.same_player(anchor) or not g.owned_fullscreen() or not g.same_player(anchor)):
        return "NOT_ARMED"
    if not g.back(anchor):return "FIRST_ACK_UNWITNESSED"
    first_edge=min(deadline-14,g.clock()+29)
    before=None
    while g.clock()<first_edge:
        if g.stopped_on_same_home(anchor):return "HOME_RELEASED"  # separately fixed two-read check
        if not g.same_player(anchor):
            before=None;g.sleep(.35);continue
        shot=inspect(g.private_xml(first_edge))
        if shot is None or not g.same_player(anchor):
            before=None;g.sleep(.35);continue
        if before is not None and shot==before:
            if g.clock()>=first_edge or inspect(g.private_xml(first_edge))!=shot or not g.same_player(anchor) or g.clock()>=first_edge:
                return "DETAIL_CHANGED"
            if not g.back(anchor):return "SECOND_ACK_UNWITNESSED"
            return "HOME_RELEASED" if g.wait_exact_home_release(anchor,deadline) else "SECOND_RELEASE_UNWITNESSED"
        before=shot
        g.sleep(.35)
    return "DETAIL_UNWITNESSED"
