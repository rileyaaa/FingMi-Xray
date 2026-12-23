"""Independent L06 normal two-logo browse proof, no shell/device/harness wiring."""
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path
import re
from xml.etree import ElementTree as E

D=Path(__file__).parent
R=run_path(str(D/"raw-logo.py"))
PKG="com.fongmi.android.tv"
LABELS=("Fixture0","Fixture1")
TOKEN=re.compile(r"[0-9a-f]{1,20}\Z")
RECT=re.compile(r"\[([0-9]{1,4}),([0-9]{1,4})\]\[([0-9]{1,4}),([0-9]{1,4})\]\Z")
DRAWER_MAX=4.7 # verified stock Constant.INTERVAL_HIDE is 5 seconds; conservative host cut
LIMIT="L06_DUAL_LOGO_DRAWER_TIME_UNWITNESSED"
OWNER="L06_DUAL_LOGO_OWNER_CHANGED"
SHAPE="L06_DUAL_LOGO_SHAPE_UNWITNESSED"

@dataclass(frozen=True)
class Identity:
    pid:int
    window:str
    record:str
    media:str
    playing_title:str

@dataclass(frozen=True)
class OwnedTree:
    key:Identity
    xml:str
    before:float
    after:float

@dataclass(frozen=True)
class State:
    key:Identity
    focus:str
    drawer:tuple
    channel:tuple
    rows:tuple
    icons:tuple

def need(ok,why):
    if not ok:raise ValueError(why)

def known(x):
    return (type(x) is Identity and type(x.pid) is int and x.pid>0
            and type(x.window) is type(x.record) is str and TOKEN.fullmatch(x.window) and TOKEN.fullmatch(x.record)
            and type(x.media) is str and 1<=len(x.media)<=128 and x.playing_title==LABELS[0])

def b(n):
    got=RECT.fullmatch(n.get("bounds",""))
    need(got is not None,SHAPE)
    x,y,u,v=map(int,got.groups())
    need(x<u and y<v,SHAPE)
    return x,y,u,v

def inside(o,n):
    return o[0]<=n[0]<n[2]<=o[2] and o[1]<=n[1]<n[3]<=o[3]

def only(seq):
    x=tuple(seq)
    need(len(x)==1,SHAPE)
    return x[0]

def is_id(n,role):return n.get("resource-id")==PKG+":id/"+role
def active(n):return n.get("enabled")=="true" and n.get("visible-to-user")!="false"

def display_shape(g):
    return (type(g) is tuple and len(g)==2 and all(type(n) is int and 240<=n<=1920 for n in g)
            and g[0]!=g[1] and g[0]*g[1]<=2_500_000)

def inspect(key,xml,dim):
    need(known(key) and type(xml) is str and 33<=len(xml)<=160000 and "<!" not in xml
         and display_shape(dim),SHAPE)
    try:tree=E.fromstring(xml)
    except E.ParseError:raise ValueError(SHAPE) from None
    need(tree.tag=="hierarchy" and len(tree)==1 and tree[0].tag=="node",SHAPE)
    nodes=tuple(tree.iter("node"))
    need(1<=len(nodes)<=1100 and all(n.get("package")==PKG for n in nodes),SHAPE)
    lower=lambda n,name:is_id(n,name) and active(n)
    parent=only(n for n in nodes if lower(n,"recycler"))
    pane=only(n for n in parent.iter("node") if lower(n,"channel"))
    need(not any(lower(n,"epgData") for n in parent.iter("node")),SHAPE)
    names={}
    for row in pane:
        if row.tag!="node" or not active(row) or not(
                row.get("focusable")==row.get("clickable")=="true"):continue
        name=only(n for n in row if lower(n,"name"))
        icon=only(n for n in row if lower(n,"logo"))
        x=name.get("text","")
        need(x in LABELS and x not in names and icon.get("class") in
             ("android.widget.ImageView","androidx.appcompat.widget.AppCompatImageView"),SHAPE)
        g,i,t=b(row),b(icon),b(name)
        need(inside(b(pane),g) and inside(g,i) and inside(g,t) and i[2]<=t[0],SHAPE)
        names[x]=(row,g,i)
    need(set(names)==set(LABELS),SHAPE)
    a,d=(names[s] for s in LABELS)
    need(a[1][3]<=d[1][1] and inside((0,0,*dim),b(parent)) and inside(b(parent),b(pane)),SHAPE)
    f=only(n for n in nodes if n.get("focused")=="true")
    focus=only(k for k,(r,*rest) in names.items() if r is f)
    return State(key,focus,b(parent),b(pane),(a[1],d[1]),(a[2],d[2]))

def valid_frame(raw,scope,idx,geom):
    return R["classify"](raw,scope.icons[idx],idx,geom)

def browse(io,key,opened,cut,*,clock,sleep,raster_check=valid_frame):
    """Never confirms the other channel, and never changes App hide behavior.

    opened = time *before* stock normal button that made drawer visible.
    A legitimate subsequent accepted focused movement resets the 5s timer.
    """
    need(known(key) and type(opened) is type(cut) is float and 0<=clock()-opened<=2.3
         and 5.8<=cut-clock()<=37.0, LIMIT)
    def still(until):
        need(clock()+.1<until,LIMIT)
        seen=io.quick(until)
        need(clock()<until,LIMIT)
        need(seen==key,OWNER)
        return seen
    display=io.geometry(min(cut,opened+DRAWER_MAX))
    need(display_shape(display),SHAPE)
    def read(deadline,which):
        need(clock()+.16<deadline,LIMIT)
        began=clock()
        tree=io.screen(deadline)
        # Stock Observer performs the exact seven-command check twice,
        # before and after the actual UI dump/readback. A third identical
        # shell call here only consumes the ordinary unextended hide clock.
        # The exact adapter now carries those two timestamps with the tree.
        if type(tree) is OwnedTree:
            done=clock()
            need(tree.key==key and type(tree.before) is type(tree.after) is float
                 and began<=tree.before<tree.after<=done<deadline and done-tree.after<=.25,OWNER)
            k,xml=tree.key,tree.xml
        else:
            # Standalone model keeps the former independent final read;
            # never let an untyped or foreign witness take the fast path.
            need(type(tree) is tuple and len(tree)==2,OWNER)
            k,xml=tree
            need(k==key and still(deadline)==key,OWNER)
        need(io.geometry(deadline)==display,OWNER)
        a=inspect(k,xml,display)
        need(clock()<deadline and a.focus==LABELS[which],LIMIT)
        pass_observation=getattr(io,"read_focus",None)
        if pass_observation is not None:
            pass_observation(a,deadline)
        return a
    def visible(start,which):
        until=min(cut,start+DRAWER_MAX)
        initial=read(until,which)
        need(io.complete(LABELS[which]) is True,"L06_DUAL_LOGO_HTTP_UNWITNESSED")
        for i in range(2):
            need(clock()+.24<until and still(until)==key,LIMIT)
            # frame itself must independently read the logical geometry inside
            # the actual capture window, before it touches the compositor.
            raw=io.frame(display,min(until-.14,clock()+.95))
            need(clock()<until,LIMIT)
            need(still(until)==key,OWNER)
            need(raster_check(raw,initial,which,display),"L06_DUAL_LOGO_PIXELS_UNWITNESSED")
            if i==0:sleep(.2)
        final=read(until,which)
        need(final==initial and io.complete(LABELS[which]) is True,SHAPE)
        return final,until
    def send(known_state,k,until):
        need(clock()+.30<until and still(until)==known_state.key
             and io.geometry(until)==display and io.own_focus(known_state,until) is True
             and clock()+.15<until,LIMIT)
        now=clock()
        need(io.key(k,until) is True and clock()<until,"L06_DUAL_LOGO_KEY_UNWITNESSED")
        return now
    first,tail=visible(opened,0)
    moved=send(first,"DPAD_DOWN",tail)
    second,tail=visible(moved,1)
    back=send(second,"DPAD_UP",tail)
    resumed=read(min(cut,back+DRAWER_MAX),0)
    need(resumed.rows==first.rows and resumed.icons==first.icons and still(min(cut,back+DRAWER_MAX))==key
         and io.no_alternate_media() is True,"L06_DUAL_LOGO_WRONG_PLAYING_CHANNEL")
    return "L06_OWNED_TWO_FOCUSED_ROW_LOGOS_VISIBLE"
