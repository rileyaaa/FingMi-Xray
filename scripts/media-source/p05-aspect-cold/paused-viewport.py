"""Read a paused, already-attested fullscreen stock synthetic player's true bounds."""
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree as E
import math,re

D=Path(__file__).resolve().parent
P=run_path(str(D/"normal-scale-picker.py"))
PKG=P["PREFIX"];FOB={"control","action","recycler","channel","scroll","episode","error"}
@dataclass(frozen=True)
class Bounds:
    owner:object
    geometry:tuple
    viewport:tuple
    player:tuple

def need(ok,tag):
    if not ok:raise ValueError(tag)

def read(owner,xml,geometry):
    need(type(owner) is P["Owner"] and owner.state=="PAUSED" and type(xml) is str and 25<=len(xml)<=130000
         and "<!" not in xml and type(geometry) is tuple and len(geometry)==2
         and all(type(x) is int and 240<=x<=1920 for x in geometry),"P05_PIXEL_SCOPE")
    try:tree=E.fromstring(xml)
    except E.ParseError:raise ValueError("P05_PIXEL_SCOPE") from None
    need(tree.tag=="hierarchy" and len(tree)==1 and tree[0].tag=="node","P05_PIXEL_SCOPE")
    nodes=list(tree.iter("node"))
    need(1<=len(nodes)<=1100 and all(n.get("package")==PKG for n in nodes),"P05_PIXEL_OWNER")
    w,h=geometry
    viewport=P["rect"](tree[0])
    need(viewport is not None and viewport[0]<=w and viewport[1]<=h and viewport[2]<=w and viewport[3]<=h,
         "P05_PIXEL_VIEWPORT")
    def visible(n):return P["rect"](n) is not None and n.get("visible-to-user")!="false"
    def rid(n):return n.get("resource-id","").removeprefix(PKG+":id/")
    def single(nodes,key):
        objects=[n for n in nodes if rid(n)==key and visible(n)]
        need(len(objects)==1,"P05_PIXEL_GEOMETRY_ROLE")
        return objects[0]
    need(not any(visible(n) and rid(n) in FOB for n in nodes),"P05_PIXEL_OVERLAY")
    layout=single(nodes,"progressLayout")
    v=single(nodes,"video")
    need(v in set(layout.iter("node")) and v.get("enabled")=="true","P05_PIXEL_GEOMETRY_ROLE")
    focus=[n for n in nodes if n.get("focused")=="true"]
    need(len(focus)==1 and focus[0] in set(v.iter("node")) and visible(focus[0])
         and focus[0].get("enabled")=="true","P05_PIXEL_INPUT_ROLE")
    box=P["rect"](v);region=P["rect"](layout)
    def fills(a,b):
        return (a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]
             and 100*(b[2]-b[0])>=96*(a[2]-a[0]) and 100*(b[3]-b[1])>=96*(a[3]-a[1]))
    need(fills(viewport,region) and fills(viewport,box) and fills(region,box)
         and box[2]-box[0]>=640 and box[3]-box[1]>=360,"P05_PIXEL_GEOMETRY")
    return Bounds(owner,geometry,viewport,box)

def two(a,b,g,verified,limit,clock):
    need(type(verified) is bool and verified is True and type(limit) is float and math.isfinite(limit)
         and clock()<limit and len(a)==len(b)==2,"P05_PIXEL_CUSTODY")
    x=read(*a,g);y=read(*b,g)
    need(x==y and clock()<limit,"P05_PIXEL_GEOMETRY_CHANGED")
    return x
