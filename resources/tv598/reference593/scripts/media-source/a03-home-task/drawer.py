"""Separate ordinary Android Launcher entry proof, never credited as Overview."""
from pathlib import Path
from dataclasses import dataclass
import re,runpy,xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
R=runpy.run_path(str(HERE/"device_adapter.py"))
P=R["P"]; G=P["G"]
PKG=R["PKG"]
CARD_LABEL="FongMi-Xray"
MODE="A03_LAUNCHER_REENTRY"
FACT="A03_RECREATED_FROM_NORMAL_LAUNCHER_ICON"
PANE="apps_view"
GRID="apps_list_view"
ICONS=frozenset(("icon","app_icon"))

@dataclass(frozen=True)
class Tile:
    box:tuple
    label:str
    focused:bool

@dataclass(frozen=True)
class Grid:
    window:tuple
    region:tuple
    tiles:tuple

def require(ok,why):
    if not ok:raise ValueError("A03_LAUNCHER_"+why)

def grid_evidence(raw,owner,launcher):
    # Exhaustive finite refusal categories. No text, token or geometry goes into a receipt.
    if type(owner) is not tuple or len(owner)!=3 or not owner[0] or launcher not in P["LAUNCHERS"] or owner[1]!=launcher:
        return None,"WINDOW"
    if raw=="":return None,"DUMP"

    if (type(raw) is not str or not 0<len(raw)<=180000 or "\x00" in raw or
        "<!DOCTYPE" in raw or "<!ENTITY" in raw):return None,"XML"
    try:
        doc=ET.fromstring(raw)
    except ET.ParseError:return None,"XML"
    if doc.tag!="hierarchy" or len(doc)!=1 or doc[0].tag!="node":return None,"XML"
    root=doc[0];nodes=tuple(root.iter("node"));ns=launcher+":id/"
    if not 5<=len(nodes)<=1000 or any(n.get("package")!=launcher for n in nodes):return None,"WINDOW"
    def exactly(one,kind):
        hits=[x for x in one.iter("node") if x.get("resource-id")==ns+kind and P["rect"](x)]
        return hits[0] if len(hits)==1 else None
    panel=exactly(root,PANE)
    if panel is None or panel is root or not P["inside"](P["rect"](panel),P["rect"](root)):return None,"PANE"
    rv=exactly(panel,GRID)
    if rv is None or rv is panel or not P["inside"](P["rect"](rv),P["rect"](panel)):return None,"GRID"
    region=P["rect"](rv)
    seen=[]
    focus=[n for n in nodes if n.get("focused")=="true"]
    if len(focus)!=1:return None,"FOCUS"
    for n in rv.iter("node"):
        if n.get("resource-id") not in {ns+x for x in ICONS}:continue
        if not all(n.get(k)=="true" for k in ("clickable","focusable","enabled")):
            if n is focus[0]:return None,"FOCUS"
            continue
        if not P["inside"](P["rect"](n),region):
            if n is focus[0] or CARD_LABEL in (n.get("text"),n.get("content-desc")):return None,"GEOMETRY"
            continue
        if n.get("class") not in {"android.widget.TextView","android.widget.Button","com.android.launcher3.BubbleTextView"}:
            return None,"CELL"
        text=n.get("text","")
        desc=n.get("content-desc","")
        names=[s for s in (text,desc) if s]
        if not names or any(not 1<=len(s)<=64 for s in names) or len(set(names))!=1:return None,"CELL"
        seen.append(Tile(P["rect"](n),names[0],n is focus[0]))
    if len([t for t in seen if t.label==CARD_LABEL])!=1:return None,"TARGET"
    if len({t.box for t in seen})!=len(seen):return None,"GEOMETRY"
    if not any(t.focused for t in seen):return None,"FOCUS"
    for a in seen:
        for b in seen:
            if a is b:continue
            if max(a.box[0],b.box[0])<min(a.box[2],b.box[2]) and max(a.box[1],b.box[1])<min(a.box[3],b.box[3]):return None,"GEOMETRY"
    return Grid(owner,region,tuple(sorted(seen,key=lambda t:(t.box[1],t.box[0])))),"OWNED"

def grid(raw,owner,launcher):
    return grid_evidence(raw,owner,launcher)[0]

def signature(g):
    return g.window,g.region,tuple((x.box,x.label) for x in g.tiles)

def direction(g):
    target=next(t for t in g.tiles if t.label==CARD_LABEL)
    current=next(t for t in g.tiles if t.focused)
    if current==target:return "DPAD_CENTER",target
    cx,cy=(current.box[0]+current.box[2] ,current.box[1]+current.box[3])
    tx,ty=(target.box[0]+target.box[2] ,target.box[1]+target.box[3])
    vw=abs(tx-cx)>=abs(ty-cy)
    toward=1 if (tx>cx if vw else ty>cy) else -1
    places=[]
    for t in g.tiles:
        if t is current:continue
        x,y=(t.box[0]+t.box[2],t.box[1]+t.box[3])
        sep=toward*(x-cx if vw else y-cy)
        if not 0<sep<=abs(tx-cx if vw else ty-cy):continue
        axis=1 if vw else 0
        if max(t.box[axis],current.box[axis])>=min(t.box[axis+2],current.box[axis+2]):continue
        if abs(tx-x)+abs(ty-y)>=abs(tx-cx)+abs(ty-cy):continue
        places.append((sep,t))
    if not places:return None
    minimum=min(v for v,t in places)
    x=[t for v,t in places if v==minimum]
    return ((("DPAD_RIGHT" if toward>0 else "DPAD_LEFT") if vw else
             ("DPAD_DOWN" if toward>0 else "DPAD_UP")),x[0]) if len(x)==1 else None

def reenter(device,match,background,dead,old,report):
    """Device contract: already attested disposable API30 ARM64, with no other App or routes."""
    require(match in P["LAUNCHERS"] and G["same"](background,dead)
            and dead.saved and dead.app_gone and not dead.foreground and
            device.pid()=="" and device.resolve_apps()==match,"INTENDED_SYSTEM_LAUNCHER")
    def retained():
        now=G["activity"](device.dump_activity())
        return (G["same"](dead,now) and now.saved and not now.foreground and now.app_gone
                and device.pid()=="" and device.clean_playback())
    require(retained() and device.launcher_owner(match) is not None,"RETAINED_TASK_CHANGED")
    device.apps_key_once(match)
    last="DUMP"
    def view():
        nonlocal last
        if not retained():raise ValueError("A03_LAUNCHER_RETAINED_TASK_CHANGED")
        owner,raw=device.read_apps(match)
        result,last=grid_evidence(raw,owner,match)
        return result
    missing="A03_LAUNCHER_GRID_UNWITNESSED"
    try:
        first=device.wait(view,missing,18)
    except ValueError as error:
        if str(error)!=missing:raise
        raise ValueError(missing+"_"+last) from None
    form=signature(first)
    seen=set()
    for _ in range(6):
        require(view()==first and retained(),"OWNER_CHANGED")
        state=next(t for t in first.tiles if t.focused)
        require(state.box not in seen,"FOCUS_CYCLE")
        seen.add(state.box)
        mv=direction(first)
        require(mv is not None,"FOCUS_MOVE_UNWITNESSED")
        key,target=mv
        require(device.launcher_owner(match)==first.window,"OWNER_CHANGED")
        device.icon_key(first.window,key)
        if key=="DPAD_CENTER":
            def restored():
                plan=G["activity"](device.dump_activity())
                pid=device.pid()
                return (plan,pid) if G["proper_recreation"](background,dead,plan,old,"",pid) and device.clean_playback() else None
            verified=device.wait(restored,"A03_LAUNCHER_ORIGINAL_TASK_NOT_RECREATED",29)
            require(restored()==verified,"FINAL_OWNER_CHANGED")
            report(FACT)
            return True
        def advanced():
            follow=view()
            if follow is None:return None
            require(signature(follow)==form,"GRID_CHANGED")
            actual=next(t for t in follow.tiles if t.focused)
            require((actual.box,actual.label) in ((state.box,state.label),(target.box,target.label)),"UNEXPECTED_FOCUS")
            return follow if (actual.box,actual.label)==(target.box,target.label) else None
        first=device.wait(advanced,"A03_LAUNCHER_FOCUS_NOT_WITNESSED",9)
    raise ValueError("A03_LAUNCHER_KEY_BUDGET")
