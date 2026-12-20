"""One opt-in TV P10 journey. Does not launch a VM or change the product/host runner."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import runpy
import socket
import time
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent
TV="com.fongmi.android.tv"
HELPER="org.fingmi593.p10atlas"
CHOOSER="android/com.android.internal.app.ChooserActivity"
TARGET="Atlas P10 fixture player"
DECOY="Atlas P10 unused choice"
BACK_MARKS=("P10 Keep position","P10 Return marker","P10 Return zero")
MODE=("CANCEL","NO_TIME","NONZERO","ZERO")
FILM=(131732,"e4783962a38e48275973b3826806e97cb4ecfab0b20802cbbe41bc28053e0f3f")
CATALOG_CONTROL=(1356, 'fd1edccdfba346b0dba5cb5e4c1266367ec95867f14e5fd198b84c293a74e84e')
PHASES=("STOCK_AND_FIXTURE_READY","OWNED_EPISODE_PLAYING","CHOOSER_CANCEL_CONTINUED",
        "ABSENT_TIME_CONTINUED","EXPLICIT_NONZERO_CONTINUED","EXPLICIT_ZERO_CONTINUED","NORMAL_BACK_RELEASED")
LIMIT=280
CLEANUP_RESERVE=25
# Android 11's DumpCommand waits for a 1 s idle period for up to 10 s.
# Allow that documented operation to finish, inside the existing case cut.
DUMP_SECONDS=12
READ_KINDS=frozenset(("STRIP","ENGINE","CHOOSER","HELPER"))
RECT=re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
WINDOW=re.compile(r"^\s*mCurrentFocus=Window\{([0-9a-fA-F]{1,16}) u0 ([a-zA-Z0-9_.$/]+)\}\s*$")
MEDIA="/atlas-ep01.mp4"
WMS_FOCUS=re.compile(r"^\s*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 ([^{}\r\n]{1,200})\}\s*$")
WMS_WINDOW=re.compile(r"^\s*Window #\d{1,4} Window\{([a-fA-F0-9]{1,16}) u0 ([^{}\r\n]{1,200})\}:\s*$")
WMS_OWNER=re.compile(r"^\s*mOwnerUid=([0-9]{1,10}) showForAllUsers=(?:true|false) package=([a-zA-Z0-9_.]+) appop=[^\r\n]{1,120}\s*$")
WMS_ACTIVITY=re.compile(r"^    mActivityRecord=ActivityRecord\{([a-fA-F0-9]{1,16}) u0 ([A-Za-z0-9_.$/]+) t([0-9]{1,10})\}\s*$")
WMS_DISPLAY=re.compile(r"^    mDisplayId=([0-9]{1,5}) .+$")
WMS_TOP=re.compile(r"^  mTopFocusedDisplayId=([0-9]{1,5})$")
WMS_WINDOWS="WINDOW MANAGER WINDOWS (dumpsys window windows)"
WMS_DISPLAYS="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)"
WMS_TOKENS="WINDOW MANAGER TOKENS (dumpsys window tokens)"
CHOOSER_APP="Atlas P10 fixture"
CH_FOCUS_UNSEEN="P10_CHOOSER_FOCUSED_WINDOW_UNWITNESSED"
CH_OWNER_UNSEEN="P10_CHOOSER_WINDOW_OWNER_UNWITNESSED"
CH_NO_TRANSITION="P10_CHOOSER_STOCK_VIDEO_STILL_FOCUSED"
CH_COMPANION_DIRECT="P10_CHOOSER_COMPANION_DIRECT"
CH_RESOLVER="P10_CHOOSER_SYSTEM_RESOLVER_INSTEAD"
CH_TARGET_LABELS="P10_CHOOSER_TARGET_LABELS_UNWITNESSED"
CH_XML="P10_CHOOSER_HIERARCHY_UNWITNESSED"
CH_DECOR="P10_CHOOSER_DECOR_UNWITNESSED"
CH_ROLE="P10_CHOOSER_LABEL_ROLE_UNWITNESSED"
CH_CELL="P10_CHOOSER_CELL_PARENT_UNWITNESSED"
CH_ACTION="P10_CHOOSER_CELL_ACTION_UNWITNESSED"
CH_CELL_BOX="P10_CHOOSER_CELL_BOX_UNWITNESSED"
CH_PRIMARY_BOX="P10_CHOOSER_PRIMARY_TEXT_BOX_UNWITNESSED"
CH_SECONDARY_BOX="P10_CHOOSER_SECONDARY_TEXT_BOX_UNWITNESSED"
CH_CELL_OVERLAP="P10_CHOOSER_CELL_SEPARATION_UNWITNESSED"
CH_HEADER_BOX="P10_CHOOSER_HEADER_BOX_UNWITNESSED"
CH_HEADER_ORDER="P10_CHOOSER_HEADER_ORDER_UNWITNESSED"
CH_HEADER_RAIL="P10_CHOOSER_HEADER_RAIL_UNWITNESSED"
CH_HEADER_COMPETITION="P10_CHOOSER_HEADER_EXCLUSIVITY_UNWITNESSED"
CH_INPUT_FOCUS="P10_CHOOSER_INPUT_FOCUS_UNWITNESSED"
CH_INPUT_MULTI="P10_CHOOSER_MULTIPLE_INPUT_FOCUS"
CH_INPUT_OUTSIDE="P10_CHOOSER_OUTSIDE_INPUT_FOCUS"
CH_INPUT_NO_ANCHOR="P10_CHOOSER_NO_INPUT_ANCHOR"
CH_INPUT_NONCANONICAL="P10_CHOOSER_NONCANONICAL_INPUT_FOCUS"
CH_INPUT_RECOVERY="P10_CHOOSER_TAB_TO_OWNED_CELL_UNWITNESSED"
FOCUS_GAP="@system-chooser-unfocused"
GRID_FOCUS="@system-chooser-recycler"
CH_WINDOW_CHANGED="P10_CHOOSER_WINDOW_CHANGED_DURING_READ"
CH_TITLE_MOVE="P10_CHOOSER_TITLE_TO_TARGET_UNWITNESSED"
HEADER_FOCUS="@system-chooser-header"
CH_CHANGED="P10_CHOOSER_STABLE_TARGET_UNWITNESSED"

class Rejected(ValueError):
    pass

def require(ok,code):
    if not ok: raise Rejected(code)

def text(x):
    return x if isinstance(x,str) else x.stdout

def pos(sample):
    return getattr(sample,"position",None)

def owned(sample,pid,*,include_pause=False):
    status=getattr(sample,"status",None)
    rate=getattr(sample,"speed",None)
    # The shared MediaSession parser intentionally omits zero speed. The
    # actual PAUSED state and ownership are required; do not extrapolate it.
    return (sample is not None and ((status=="PLAYING" and rate==1) or
                                    (include_pause and status=="PAUSED")) and
            getattr(sample,"title",None)=="TITLE_MATCH" and
            isinstance(getattr(sample,"owner",None),tuple) and len(sample.owner)==3 and
            sample.owner[0]==pid and sample.owner[2]==0 and
            getattr(sample,"active",None) is True
            and type(pos(sample)) is int and 0<=pos(sample)<86000 and
            type(getattr(sample,"updated",None)) is int and 0<=sample.updated and
            isinstance(getattr(sample,"record_tag",None),str) and bool(sample.record_tag))

def same(x,y,pid,*,pause_before=False,pause_after=False):
    return (owned(x,pid,include_pause=pause_before) and owned(y,pid,include_pause=pause_after) and
            x.owner==y.owner and x.record_tag==y.record_tag and x.updated<=y.updated)

def continuity_anchor(before, sample, pid, key_tick):
    # A fresh pause is expected after launching the chooser. A still-playing
    # publication may also be witnessed; its device clock must be recent.
    if not same(before,sample,pid,pause_after=True) or not 12300<=sample.position<=74500:
        return False
    time_advanced=sample.updated-before.updated
    position_advanced=sample.position-before.position
    age=key_tick-sample.updated
    return (-20<=age and -800 <= position_advanced <= time_advanced+1000 and
            (sample.updated>before.updated if sample.status=="PAUSED" else age<=3800))

def return_band(mode,baseline,first,key_tick,*,key_anchor=False):
    if mode in ("CANCEL","NO_TIME") and key_anchor:
        # Time in the chooser must not be mistaken for time advancing while
        # paused. Compare against the last publication before Back or the
        # companion's keep-position action, not the older engine-panel sample.
        if baseline.status=="PAUSED":
            return -800<=first.position-baseline.position<=max(0,first.updated-key_tick)+950
        return abs((first.position-baseline.position)-(first.updated-baseline.updated))<=950
    if mode in ("CANCEL","NO_TIME"):
        return baseline.position-1500<=first.position<=baseline.position+12000
    desired=0 if mode=="ZERO" else 6200
    # The first publication must be near the requested number, before the second clock progresses.
    # Hard ceiling keeps the zero and 6200ms bands disjoint.
    return max(0,desired-350)<=first.position<=desired+min(3200,first.updated-key_tick+500)

def resumed(mode, baseline, first, second, pid, elapsed_ms, key_tick, first_tick, second_tick, *,key_anchor=False):
    """Prove a returned clock, not an old MediaSession or missing-position default."""
    if (mode not in MODE or not same(baseline,first,pid,pause_before=mode in ("CANCEL","NO_TIME") and key_anchor) or not same(first,second,pid) or
            not 12300<=pos(baseline)<=74500 or first.updated<=baseline.updated or
            not 0<=elapsed_ms<=3800 or not 250<=pos(second)-pos(first)<=2600 or
            not key_tick-20<=first.updated<=first_tick+20 or not first.updated<second.updated<=second_tick+20 or
            abs((pos(second)-pos(first))-(second.updated-first.updated))>650):
        return False
    return return_band(mode,baseline,first,key_tick,key_anchor=key_anchor)

@dataclass(frozen=True)
class Button:
    name: str
    box: tuple
    focus: bool

@dataclass(frozen=True)
class Panel:
    kind: str
    win: tuple
    buttons: tuple
    focus: str
    header: tuple=()
    rail: tuple=()
    back_only: bool=False
    focus_only: bool=False
    exclusive_cells: bool=False

def box(node):
    m=RECT.fullmatch(node.get("bounds",""))
    if not m:return None
    a,b,c,d=map(int,m.groups())
    if not 0<=a<c<=4096 or not 0<=b<d<=4096:return None
    return a,b,c,d

def one(rows):
    rows=tuple(rows)
    return rows[0] if len(rows)==1 else None

def contain(a,b):
    return a and b and a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]

def panel(xml,win,kind,*,stock_chooser=False):
    if stock_chooser:
        return chooser_panel(xml,win)[0] if kind=="CHOOSER" else None
    if len(xml)>380000 or "<!" in xml or not xml.startswith("<"):
        return None
    try:root=ET.fromstring(xml)
    except ET.ParseError:return None
    if root.tag!="hierarchy":return None
    nodes=tuple(root.iter("node"))
    if not 1<=len(nodes)<=1200:return None
    pkg=TV if kind in ("STRIP","ENGINE") else "android" if kind=="CHOOSER" else HELPER
    nodes=tuple(n for n in nodes if n.get("package")==pkg and n.get("enabled")=="true" and box(n) is not None)
    active=one(n for n in nodes if n.get("focused")=="true")
    all_focus=sum(n.get("focused")=="true" for n in nodes)
    if all_focus>1:return None
    byid=lambda n,name:n.get("resource-id")==pkg+":id/"+name
    content=None
    if kind=="STRIP":
        controls=one(n for n in nodes if byid(n,"control"))
        content=one(n for n in nodes if byid(n,"action") and controls is not None and contain(box(controls),box(n)))
        if content is None:return None
        names=("next","prev","parse","player")
    elif kind=="ENGINE":
        t=one(n for n in nodes if byid(n,"title") and n.get("text") in ("Engine","播放引擎"))
        if t is None:return None
        names=("exo","mpv","other")
    elif kind=="CHOOSER":
        names=(TARGET,DECOY)
    elif kind=="HELPER":
        status=one(n for n in nodes if n.get("text")=="P10 Fixture playing")
        if status is None:return None
        names=BACK_MARKS
    else:return None
    parents={child:p for p in root.iter() for child in p}
    picked=[]
    for name in names:
        matches=[n for n in nodes if (byid(n,name) if kind in ("STRIP","ENGINE") else n.get("text")==name) and
                 (content is None or n in content.iter("node"))]
        if not matches and name in ("parse","mpv"):continue
        item=one(matches)
        if item is None:return None
        if name in ("exo","mpv") and item.get("text")!=name.upper():return None
        if name=="other" and item.get("text") not in ("Other","其它","其他"):return None
        if kind=="CHOOSER":
            # Legacy control retains its original ancestor test.
            for _ in range(4):
                if item in nodes and item.get("focusable")=="true" and item.get("clickable")=="true":break
                item=parents.get(item)
            else:return None
        if item not in nodes or item.get("focusable")!="true" or item.get("clickable")!="true":return None
        focus=active is item
        picked.append(Button(name,box(item),focus))
    if len(set(x.box for x in picked))!=len(picked):return None
    focus=next((x.name for x in picked if x.focus),"")
    if active is not None and not focus:return None # don't navigate on an unrelated focused row
    return Panel(kind,win,tuple(picked),focus)

def chooser_owner(raw):
    # Android 11 WindowState.toString reports a window tag, not the
    # ActivityRecord identity. Never authenticate a chooser by its title.
    if not isinstance(raw,str) or not 0<len(raw)<=700000 or "\x00" in raw:
        return None,CH_FOCUS_UNSEEN
    lines=raw.splitlines()
    # -a emits a last-ANR snapshot *before* the live state. In API30 that
    # snapshot can itself contain Window # blocks and DisplayContent focus.
    header=one(i for i,line in enumerate(lines) if line==WMS_WINDOWS)
    if header is None:return None,CH_FOCUS_UNSEEN
    displays=max((i for i,line in enumerate(lines[:header]) if line==WMS_DISPLAYS),default=-1)
    tokens=max((i for i,line in enumerate(lines[:header]) if line==WMS_TOKENS),default=-1)
    if not 0<=displays<tokens<header:return None,CH_FOCUS_UNSEEN
    focus=one(m for line in lines[displays+1:tokens] if (m:=WMS_FOCUS.fullmatch(line)))
    if focus is None or focus[2].endswith(" EXITING"):return None,CH_FOCUS_UNSEEN
    live=[]
    for line in lines[header+1:]:
        if line.startswith("WINDOW MANAGER "):break
        live.append(line)
    top=one(m for line in live if (m:=WMS_TOP.fullmatch(line)))
    if top is None or top[1]!="0":return None,CH_FOCUS_UNSEEN
    matches=[(i,w) for i,line in enumerate(live) if (w:=WMS_WINDOW.fullmatch(line))]
    where=one((i,w) for i,w in matches if w[1]==focus[1])
    if where is None or where[1][2]!=focus[2]:return None,CH_OWNER_UNSEEN
    i=where[0]
    first_end=next((j for j in range(i+1,len(live)) if live[j] and
                    not live[j].startswith("    ")),len(live))
    if first_end-i>240:return None,CH_OWNER_UNSEEN
    read=live[i+1:first_end]
    owner=one(v for row in read if (v:=WMS_OWNER.fullmatch(row)))
    activity=one(v for row in read if (v:=WMS_ACTIVITY.fullmatch(row)))
    display=one(v for row in read if (v:=WMS_DISPLAY.fullmatch(row)))
    if owner is None or activity is None or display is None or display[1]!="0":
        return None,CH_OWNER_UNSEEN
    component=activity[2]
    if component.startswith(TV+"/") and owner[2]==TV and component.endswith(".VideoActivity"):
        return None,CH_NO_TRANSITION
    if component.startswith(HELPER+"/") and owner[2]==HELPER:
        return None,CH_COMPANION_DIRECT
    if owner.groups()!=("1000","android"):
        return None,CH_OWNER_UNSEEN
    if component=="android/com.android.internal.app.ResolverActivity":
        return None,CH_RESOLVER
    if component!=CHOOSER:return None,CH_OWNER_UNSEEN
    return (focus[1],CHOOSER,activity[1],activity[3]),CH_CHANGED


def together(a,b,axis):
    return min(a[axis+2],b[axis+2])>max(a[axis],b[axis])


def chooser_rail(nodes,decor,owned,parents,cells,*,require_solo=True):
    """Strict read-only witness for an off-beam move in API30's two-target drawer."""
    def by_id(name):
        return one(n for n in nodes if n.get("package")=="android" and
                   n.get("resource-id")=="android:id/"+name)
    drawer,grid,header=(by_id(k) for k in ("contentPanel","resolver_list","chooser_header"))
    if (any(n not in owned for n in (drawer,grid,header)) or parents.get(header) is not drawer or
            drawer not in decor.iter("node") or grid not in drawer.iter("node") or
            not contain(box(decor),box(drawer)) or not contain(box(drawer),box(grid)) or
            not contain(box(drawer),box(header)) or box(header)[3]>box(grid)[1]):
        return ()
    heading=one(n for n in header if n.get("package")=="android" and
                n.get("resource-id")=="android:id/title")
    if (heading not in owned or heading.get("class")!="android.widget.TextView" or
            heading.get("focusable")!="true" or heading.get("clickable")!="false" or
            not contain(box(header),box(heading))):
        return ()
    row=parents.get(cells[0])
    if (row is None or row not in owned or parents.get(cells[1]) is not row or
            row not in grid.iter("node") or not contain(box(grid),box(row)) or
            any(not contain(box(row),box(n)) for n in cells) or
            not together(box(cells[0]),box(cells[1]),1)):
        return ()
    if require_solo and not isolated_chooser_actions(nodes,parents,heading,cells):return ()
    return (box(drawer),box(grid),box(row),box(header),box(heading))


def isolated_chooser_actions(nodes,parents,heading,cells):
    # Structural wrappers may be focusable but not clickable. Do not arm
    # a DOWN key from the header with an unaccounted actionable branch.
    structure={heading,*cells}
    for node in (heading,*cells):
        ancestor=parents.get(node)
        while ancestor is not None and ancestor.tag=="node":
            if ancestor.get("package")!="android" or ancestor.get("clickable")=="true":
                return False
            structure.add(ancestor)
            ancestor=parents.get(ancestor)
    return not any(n not in structure and n.get("enabled")=="true" and
                   (n.get("focusable")=="true" or n.get("clickable")=="true") for n in nodes)


def chooser_panel(xml,win,*,back_only=False,focus_probe=False,recover_missing_focus=False):
    """Read one API30 stock chooser tree; only return a bounded reason on refusal."""
    if not isinstance(xml,str) or not 0<len(xml)<=380000 or "<!" in xml or not xml.startswith("<"):
        return None,CH_XML
    try:root=ET.fromstring(xml)
    except ET.ParseError:return None,CH_XML
    if root.tag!="hierarchy":return None,CH_XML
    nodes=tuple(root.iter("node"))
    if not 1<=len(nodes)<=1200:return None,CH_XML
    decor=one(root)
    if decor is None or decor.tag!="node" or decor.get("package")!="android" or box(decor) is None:
        return None,CH_DECOR
    owned=tuple(n for n in nodes if n.get("package")=="android" and
                n.get("enabled")=="true" and box(n) is not None)
    names=(TARGET,DECOY)
    labels=tuple(one(n for n in owned if n.get("text")==name) for name in names)
    if any(n is None for n in labels):return None,CH_TARGET_LABELS
    parents={child:p for p in root.iter() for child in p}
    focus=tuple(n for n in nodes if n.get("focused")=="true")
    if len(focus)>1:
        return None,CH_INPUT_MULTI if recover_missing_focus else CH_INPUT_FOCUS
    if focus and (focus[0] not in owned or not contain(box(decor),box(focus[0]))):
        return None,CH_INPUT_OUTSIDE if recover_missing_focus else CH_INPUT_FOCUS
    active=focus[0] if focus else None
    actions=[]
    cells=[]
    for name,label in zip(names,labels):
        # API30 resolve_grid_item: text1 app name and text2 Activity label
        # are distinct immediate children of a focusable/clickable cell.
        if label.get("resource-id")!="android:id/text2" or label.get("class")!="android.widget.TextView":
            return None,CH_ROLE
        cell=parents.get(label)
        if cell is None or cell.get("package")!="android" or cell.get("class")!="android.widget.LinearLayout":
            return None,CH_CELL
        primary=one(n for n in cell if n.get("resource-id")=="android:id/text1")
        if (primary is None or primary.get("package")!="android" or primary.get("enabled")!="true" or
                primary.get("class")!="android.widget.TextView" or primary.get("text")!=CHOOSER_APP):
            return None,CH_ROLE
        if cell.get("enabled")!="true" or cell.get("focusable")!="true" or cell.get("clickable")!="true":
            return None,CH_ACTION
        bounds=box(cell)
        if not contain(box(decor),bounds):return None,CH_CELL_BOX
        if not contain(bounds,box(primary)):return None,CH_PRIMARY_BOX
        if not contain(bounds,box(label)):return None,CH_SECONDARY_BOX
        cells.append(cell)
        actions.append(Button(name,bounds,active is cell))
    if cells[0] is cells[1] or all(together(actions[0].box,actions[1].box,i) for i in (0,1)):
        return None,CH_CELL_OVERLAP
    if focus_probe and any(n.get("package")!="android" for n in nodes):
        return None,CH_HEADER_COMPETITION
    rail=chooser_rail(nodes,decor,owned,parents,cells,require_solo=not focus_probe)
    picked=next((x.name for x in actions if x.focus),"")
    if picked:
        strict=bool(rail and chooser_rail(nodes,decor,owned,parents,cells,require_solo=True))
        return Panel("CHOOSER",win,tuple(actions),picked,rail=rail,exclusive_cells=strict),CH_CHANGED
    if active is None:
        if not (recover_missing_focus and focus_probe and not back_only):
            return None,CH_INPUT_FOCUS
        # Android 11 ViewRootImpl treats an unmodified Tab as normal
        # forward focus navigation and may first restore default focus.
        # Permit only navigation on the exact same two-cell stock drawer,
        # with *no* other actionable item observed. This is not a focus
        # witness and never authorizes sending Center or guessing a cell.
        stable=chooser_rail(nodes,decor,owned,parents,cells,require_solo=True)
        if not stable:return None,CH_INPUT_NO_ANCHOR
        return Panel("CHOOSER",win,tuple(actions),FOCUS_GAP,rail=stable,focus_only=True),CH_CHANGED

    # API30's resolver_list is an actual focusable-in-touch-mode
    # RecyclerView. If it owns the only input focus, an exact two-target
    # drawer permits navigation only, never selecting the list/container.
    if recover_missing_focus and focus_probe and not back_only and active.get("resource-id")=="android:id/resolver_list":
        canonical=(active.get("class")=="com.android.internal.widget.RecyclerView"
                   and active.get("focusable")=="true" and active.get("clickable")=="false"
                   and one(n for n in owned if n.get("resource-id")=="android:id/resolver_list") is active
                   and all(c in active.iter("node") for c in cells))
        if not canonical:return None,CH_INPUT_NONCANONICAL
        stable=chooser_rail(nodes,decor,owned,parents,cells,require_solo=True)
        if not stable:return None,CH_INPUT_NO_ANCHOR
        return Panel("CHOOSER",win,tuple(actions),GRID_FOCUS,rail=stable,focus_only=True),CH_CHANGED

    # API30 ChooserActivity deliberately gives input focus to R.id.title in
    # the no-tabs layout. Only that exact, non-clickable header may enter the
    # normal one-key focus transfer; it is never a selectable result.
    headers=[n for n in nodes if n.get("resource-id")=="android:id/title" and n.get("package")=="android"]
    parent=parents.get(active)
    if (one(headers) is not active or active.get("class")!="android.widget.TextView" or
            active.get("focusable")!="true" or active.get("clickable")!="false" or parent not in owned or
            parent.get("resource-id")!="android:id/chooser_header" or
            parent.get("class")!="android.widget.RelativeLayout"):
        return None,CH_INPUT_NONCANONICAL if recover_missing_focus else CH_INPUT_FOCUS
    bounds,container=box(active),box(parent)
    if not contain(box(decor),container) or not contain(container,bounds):return None,CH_HEADER_BOX
    if container[3]>min(x.box[1] for x in actions):return None,CH_HEADER_ORDER
    if not isolated_chooser_actions(nodes,parents,active,cells):
        # BACK dismisses the verified system window without moving focus or
        # activating a cell. Require the canonical two-cell rail even here,
        # and do not authorize directional or activation actions on this sample.
        shape=chooser_rail(nodes,decor,owned,parents,cells,require_solo=False) if back_only or focus_probe else ()
        if not shape or any(n.get("package")!="android" for n in nodes):
            return None,CH_HEADER_COMPETITION
        # A verified non-clickable system header can make one strictly
        # navigation-only probe. We do not guess the resulting focus.
        return Panel("CHOOSER",win,tuple(actions),HEADER_FOCUS,(container,bounds),shape,back_only,focus_probe),CH_CHANGED
    # FocusFinder's FOCUS_DOWN allows candidates below the header even
    # without a beam intersection. Only the authenticated canonical
    # drawer with both fixture targets on its sole actionable row can
    # supply this alternative witness; never guess which cell it lands on.
    if not any(together(x.box,bounds,0) for x in actions) and not rail:return None,CH_HEADER_RAIL
    return Panel("CHOOSER",win,tuple(actions),HEADER_FOCUS,(container,bounds),rail),CH_CHANGED


def direction(row,want):
    a=one(x for x in row.buttons if x.name==row.focus)
    b=one(x for x in row.buttons if x.name==want)
    if a is None or b is None or a==b:return None
    x,y=a.box,b.box
    if row.kind!="HELPER" and min(x[3],y[3])>max(x[1],y[1]) and (x[2]<=y[0] or y[2]<=x[0]):
        forward=y[0]>=x[2]; axis=0; key="DPAD_RIGHT" if forward else "DPAD_LEFT"
    elif row.kind in ("CHOOSER","HELPER") and min(x[2],y[2])>max(x[0],y[0]) and (x[3]<=y[1] or y[3]<=x[1]):
        forward=y[1]>=x[3]; axis=1; key="DPAD_DOWN" if forward else "DPAD_UP"
    else:return None
    compatible=[i for i in row.buttons if
                (axis==0 and min(i.box[3],x[3])>max(i.box[1],x[1])) or
                (axis==1 and min(i.box[2],x[2])>max(i.box[0],x[0]))]
    ordered=sorted(compatible,key=lambda c:c.box[axis])
    here=ordered.index(a); expected=here+(1 if forward else -1)
    return (key,ordered[expected].name) if 0<=expected<len(ordered) else None

class Remote:
    def __init__(self,tv,deadline):
        self.tv=tv;self.deadline=deadline;self.owned_chooser=False;self.chooser_reason=CH_FOCUS_UNSEEN
        self.chooser_window=None
        self.focus_probe=False
        self.recover_missing_focus=False
    def within(self,needed=0):
        require(time.monotonic()+needed<self.deadline,"P10_DEADLINE")
    def shell(self,*a,timeout=3,check=True):
        self.within(timeout)
        out=text(self.tv["shell"](*a,timeout=timeout,check=check))
        self.within()
        return out
    def read_win(self):
        rows=tuple(m.groups() for s in self.shell("dumpsys","window").splitlines() if (m:=WINDOW.fullmatch(s)))
        return rows[0] if len(rows)==1 else None
    def read_step(self,kind,step,operation):
        try:return operation()
        except self.tv.get("Stop",Rejected) as error:
            if str(error)=="ADB_SHELL_TIMEOUT":
                raise Rejected("P10_"+kind+"_"+step+"_ADB_TIMEOUT") from None
            raise
    def read_owner(self,kind):
        if kind!="CHOOSER" or not self.owned_chooser:
            return self.read_win()
        result,reason=chooser_owner(self.shell("dumpsys","window","-a",timeout=4))
        self.chooser_reason=reason
        return result

    def read(self,kind,*,back_only=False):
        require(kind in READ_KINDS,"P10_READ_SCOPE")
        if kind=="CHOOSER":self.chooser_window=None
        win=self.read_step(kind,"BEFORE",lambda:self.read_owner(kind))
        if win is None:return None
        package=win[1].split("/")[0]
        expected=TV if kind in ("STRIP","ENGINE") else "android" if kind=="CHOOSER" else HELPER
        if package!=expected or (kind=="CHOOSER" and win[1]!=CHOOSER) or (
                kind=="HELPER" and win[1] not in (HELPER+"/.PlayerActivity",HELPER+"/"+HELPER+".PlayerActivity")):
            return None
        # Check before assigning any pathname or touching the guest. No
        # extending the case/cleanup budget for a busy accessibility window.
        self.within(DUMP_SECONDS+3)
        p="/data/local/tmp/p10-fixture-view-"+str(time.monotonic_ns())+".xml"
        try:
            dump=self.read_step(kind,"DUMP",lambda:self.tv["shell"](
                "uiautomator","dump",p,timeout=DUMP_SECONDS,check=False))
            self.within()
            result=dump.stdout.strip()
            require(dump.returncode==0,"P10_"+kind+"_DUMP_EXIT")
            require(result!="ERROR: could not get idle state.","P10_"+kind+"_DUMP_IDLE_UNWITNESSED")
            require(result=="UI hierchary dumped to: "+p,"P10_"+kind+"_DUMP_UNWITNESSED")
            raw=self.read_step(kind,"XML",lambda:self.shell("cat",p,timeout=2,check=False))
        finally:
            # Exact synthetic filename only, even when the action cut has passed.
            self.tv["shell"]("rm","-f",p,timeout=2,check=False)
        after=self.read_step(kind,"AFTER",lambda:self.read_owner(kind))
        if after!=win:
            if kind=="CHOOSER" and self.owned_chooser and after is not None:
                self.chooser_reason=CH_WINDOW_CHANGED
            return None
        if kind=="CHOOSER" and self.owned_chooser:
            self.chooser_window=win
            parsed,self.chooser_reason=chooser_panel(raw,win,back_only=back_only,focus_probe=self.focus_probe and not back_only,
                                                    recover_missing_focus=self.recover_missing_focus and not back_only)
            return parsed
        return panel(raw,win,kind)
    def stable(self,kind,condition=lambda _:True,*,attempts=3,locked_chooser=None,back_only=False):
        last=None
        seen=set()
        for _ in range(attempts):
            now=self.read(kind,back_only=back_only)
            if locked_chooser is not None:
                require(self.chooser_window==locked_chooser,
                        CH_WINDOW_CHANGED if self.chooser_window is not None else self.chooser_reason)
            if kind=="CHOOSER" and self.owned_chooser:
                seen.add(CH_CHANGED if now is not None else self.chooser_reason)
            if now is not None and condition(now):
                if now==last:return now
                last=now
            else:last=None
        if kind=="CHOOSER" and self.owned_chooser:
            raise Rejected(one(seen) or CH_CHANGED)
        raise Rejected("P10_"+kind+"_UI_UNWITNESSED")
    def tick(self):
        s=self.shell("cat","/proc/uptime")
        v=re.fullmatch(r"([0-9]{1,10})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}\s*",s)
        require(v is not None,"P10_GUEST_CLOCK")
        return int(v[1])*1000+int(v[2])*10
    def key(self,kind,before,key,*,timed=False,before_return=None):
        allow_back=kind=="CHOOSER" and key=="BACK" and self.owned_chooser
        allow_keep=kind=="HELPER" and key=="DPAD_CENTER" and self.owned_chooser and before.focus==BACK_MARKS[0]
        require(not before.back_only or allow_back,"P10_CHOOSER_BACK_ONLY")
        allow_tab=(self.recover_missing_focus and self.focus_probe and self.owned_chooser and kind=="CHOOSER"
                   and before.focus_only and before.focus in (FOCUS_GAP,GRID_FOCUS) and key=="TAB" and not timed and before_return is None)
        require(key!="TAB" or allow_tab,"P10_CHOOSER_TAB_SCOPE")
        require(not before.focus_only or allow_tab or
                (self.focus_probe and kind=="CHOOSER" and before.focus==HEADER_FOCUS and key=="DPAD_DOWN" and not timed),
                "P10_CHOOSER_FOCUS_ONLY")
        require(before_return is None or ((allow_back or allow_keep) and timed and callable(before_return)),
                "P10_RETURN_CAPTURE_SCOPE")
        require(self.read(kind,back_only=allow_back)==before,"P10_UI_CHANGED_BEFORE_KEY")
        if before_return is not None:before_return()
        tick=self.tick() if timed else None
        if allow_back or before.focus_only:require(self.read_owner(kind)==before.win,CH_WINDOW_CHANGED)
        if allow_keep and before_return is not None:
            require(self.read_owner(kind)==before.win,"P10_KEEP_WINDOW_CHANGED_BEFORE_KEY")
        if allow_tab:
            self.shell("input","keyboard","keyevent","KEYCODE_TAB")
        else:
            self.press(key)
        return (tick,time.monotonic()) if timed else None
    def press(self,key):
        require(key in ("MENU","BACK","DPAD_LEFT","DPAD_RIGHT","DPAD_UP","DPAD_DOWN","DPAD_CENTER"),
                "P10_REMOTE_SCOPE")
        self.shell("input","keyevent","KEYCODE_"+key)
    def target(self,kind,row,want):
        base=tuple((i.name,i.box) for i in row.buttons)
        for _ in range(3):
            if row.focus==want:return row
            guide=direction(row,want)
            require(guide is not None,"P10_"+kind+"_DIRECTION_UNWITNESSED")
            self.key(kind,row,guide[0]); old=row
            row=self.stable(kind,lambda x:x.win==old.win and x.focus==guide[1] and
                            x.rail==old.rail and tuple((i.name,i.box) for i in x.buttons)==base)
        require(row.focus==want,"P10_"+kind+"_FOCUS_UNWITNESSED")
        return row
    def choose(self,full,mode,pause_guard,playback_guard=None,*,open_engine=None,before_return=None,probe_focus=False,recover_missing_focus=False):
        self.owned_chooser=open_engine is not None
        require(type(probe_focus) is bool and
                (not probe_focus or (self.owned_chooser and mode!="CANCEL")),"P10_CHOOSER_FOCUS_SCOPE")
        require(type(recover_missing_focus) is bool and (not recover_missing_focus or probe_focus),
                "P10_CHOOSER_TAB_SCOPE")
        self.focus_probe=probe_focus
        self.recover_missing_focus=recover_missing_focus
        require(self.read_win()==full,"P10_ORIGINAL_FULLSCREEN_CHANGED")
        if open_engine is None:
            # Retained for explicit legacy controls, never a fallback from a
            # refused active-tree observation.
            self.legacy_engine_open(full,pause_guard,playback_guard)
        else:
            self.within(16)
            require(callable(open_engine) and callable(playback_guard) and playback_guard()
                    and self.read_win()==full,"P10_ACTIVE_ENGINE_OWNER")
            self.within(13)
            ready=open_engine()
            self.within()
            if not ready:
                reason=getattr(ready,"reason","")
                require(False,reason if reason in {
                    "P10_ENGINE_OWNER_UNWITNESSED","P10_ENGINE_MENU_UNWITNESSED","P10_ENGINE_STRIP_UNWITNESSED",
                    "P10_ENGINE_FOCUS_UNWITNESSED","P10_ENGINE_OPEN_UNWITNESSED","P10_ENGINE_PICKER_UNWITNESSED",
                    "P10_ENGINE_HELPER_UNAVAILABLE"} else "P10_ACTIVE_ENGINE_UNWITNESSED")
            picker=self.read_win()
            require(picker is not None and picker!=full and picker[1]==full[1] and
                    playback_guard() and self.read_win()==picker,"P10_ACTIVE_PICKER_OWNER")
        eng=self.stable("ENGINE",lambda x:x.win!=full and x.win[1]==full[1] and
                        (open_engine is None or x.win==picker))
        self.key("ENGINE",self.target("ENGINE",eng,"other"),"DPAD_CENTER")
        chooser=self.stable("CHOOSER",lambda x:x.win!=full and x.win!=eng.win,back_only=mode=="CANCEL")
        if mode=="CANCEL":
            return self.key("CHOOSER",chooser,"BACK",timed=True,before_return=before_return)
        if chooser.focus in (HEADER_FOCUS,FOCUS_GAP,GRID_FOCUS):
            # Exactly one normal navigation event, never activation of a
            # header or of a drawer with no input focus. No second recovery
            # if the focus lands on a header, leaves the window, or stays null.
            before=chooser
            cells=tuple((x.name,x.box) for x in before.buttons)
            grid=before.focus==GRID_FOCUS
            tab=before.focus in (FOCUS_GAP,GRID_FOCUS)
            self.key("CHOOSER",before,"TAB" if tab else "DPAD_DOWN")
            if grid:print("P10_CHOOSER_RESOLVER_LIST_ONE_TAB",flush=True)
            try:
                chooser=self.stable("CHOOSER",lambda x:x.focus in (TARGET,DECOY) and
                                    x.rail==before.rail and (not grid or x.exclusive_cells) and
                                    tuple((b.name,b.box) for b in x.buttons)==cells,
                                    locked_chooser=before.win)
            except Rejected as fail:
                if str(fail)==CH_CHANGED:raise Rejected(CH_INPUT_RECOVERY if tab else CH_TITLE_MOVE) from None
                raise
        elif not chooser.focus:
            # Explicit legacy adapter only; verified system chooser
            # readings never accept an absent/ambiguous input focus.
            self.key("CHOOSER",chooser,"DPAD_DOWN")
            chooser=self.stable("CHOOSER",lambda x:x.win==chooser.win and x.focus in (TARGET,DECOY))
        self.key("CHOOSER",self.target("CHOOSER",chooser,TARGET),"DPAD_CENTER")
        helper=self.stable("HELPER",lambda x:x.win!=chooser.win)
        btn=BACK_MARKS[MODE.index(mode)-1]
        return self.key("HELPER",self.target("HELPER",helper,btn),"DPAD_CENTER",timed=True,before_return=before_return)

    def legacy_engine_open(self,full,pause_guard,playback_guard):
        visible=self.read("STRIP")
        if visible is not None:
            require(visible.win==full and callable(playback_guard) and playback_guard() and
                    self.read("STRIP")==visible and self.read_win()==full,"P10_VISIBLE_STRIP_OWNER")
            strip=visible
        else:
            require(pause_guard() and self.read_win()==full and self.read("STRIP") is None and
                    pause_guard() and self.read_win()==full,"P10_ORIGINAL_FULLSCREEN_CHANGED")
            self.press("MENU")
            strip=self.stable("STRIP",lambda x:x.win==full)
        self.key("STRIP",self.target("STRIP",strip,"player"),"DPAD_CENTER")

def film():
    b=(ROOT/"res/raw/p10_control.mp4").read_bytes()
    require((len(b),hashlib.sha256(b).hexdigest())==FILM and b[4:8]==b"ftyp","P10_FILM_PIN")
    return b

def catalog_control():
    data=(ROOT/"fixtures/p10_catalog_control.mkv").read_bytes()
    require((len(data),hashlib.sha256(data).hexdigest())==CATALOG_CONTROL and
            data.startswith(bytes.fromhex("1a45dfa3")),"P10_CATALOG_CONTROL_PIN")
    return data

@dataclass(frozen=True)
class Scope:
    # Facts supplied by existing isolated job verification, not command-line preferences.
    tv_sha: str
    helper_sha: str
    abi: str
    expected_sdk: int
    stock_verified: bool
    helper_verified: bool
    disposable_guest: bool
    case: str

def valid_scope(scope):
    return (isinstance(scope,Scope) and type(scope.expected_sdk) is int and scope.expected_sdk==30 and
            scope.abi=="arm64-v8a" and scope.case=="P10_EXTERNAL" and
            scope.stock_verified is True and scope.helper_verified is True and scope.disposable_guest is True and
            all(isinstance(x,str) and re.fullmatch("[0-9a-f]{64}",x) for x in (scope.tv_sha,scope.helper_sha)))

@contextmanager
def install_helper(tv,io,scope,helper):
    apk=Path(helper)
    require(apk.is_file() and not apk.is_symlink() and 1<=apk.stat().st_size<=250000 and
            hashlib.sha256(apk.read_bytes()).hexdigest()==scope.helper_sha,"P10_HELPER_APK_PIN")
    def mapped(pkg):
        return io.shell("pm","path",pkg,check=False)
    for pkg,pin in ((TV,scope.tv_sha),(HELPER,None)):
        out=mapped(pkg).strip()
        if pin is None:
            require(out=="","P10_HELPER_ALREADY_PRESENT")
        else:
            attest_installed(io,out,pin)
    made=False
    try:
        # Fresh exact pkg checked above. Also clean if timed out after its install committed.
        io.within(20)
        made=True
        got=text(tv["adb"]("install","-t","--no-streaming",str(apk),timeout=20))
        io.within()
        require(got.strip().endswith("Success"),"P10_HELPER_INSTALL_NOT_WITNESSED")
        attest_installed(io,mapped(HELPER).strip(),scope.helper_sha)
        yield
    finally:
        if made:
            if text(tv["shell"]("pm","path",HELPER,timeout=3,check=False)).strip():
                gone=text(tv["adb"]("uninstall",HELPER,timeout=10,check=False))
                require(gone.strip()=="Success","P10_HELPER_CLEANUP_FAILED")
            require(not text(tv["shell"]("pm","path",HELPER,timeout=3,check=False)).strip(),"P10_HELPER_CLEANUP_FAILED")

def attest_installed(io,mapped,pin):
    m=re.fullmatch(r"package:(/data/app/[A-Za-z0-9_.~=/+\-]+/base[.]apk)",mapped)
    require(m is not None and ".." not in m[1],"P10_INSTALLED_LOCATION")
    answer=io.shell("sha256sum",m[1],timeout=4).split()
    require(answer==[pin,m[1]],"P10_INSTALLED_HASH")

def first_full_delivery(wait,proof,owner_pid,journal,play_sample,key,*,navigation_started,clock):
    try:
        gate=journal.untouched_media_gate(MEDIA)
    except ValueError as denied:
        if (str(denied)!="VOD_MEDIA_ALREADY_REQUESTED" or type(navigation_started) is not float or
                not 0<navigation_started<=clock()):
            raise Rejected("P10_E01_DELIVERY_SCOPE") from None
        # Actual app catalogue entry can autostart the first episode before
        # the planned key. Don't send an extra press that toggles fullscreen.
        def natural():
            return play_sample() if journal.full_file_after(MEDIA,navigation_started) else None
        first=wait(natural,"P10_NATURAL_FIRST_MEDIA_UNWITNESSED",16)
        seen=clock()
        return wait(lambda:hit if (hit:=natural()) is not None and same(first,hit,owner_pid) and
                    proof["publication_pair"](first,hit,clock()-seen)=="POSITION_ADVANCED" else None,
                    "P10_NATURAL_FIRST_CLOCK_UNWITNESSED",8)
    key("DPAD_CENTER")
    return wait(lambda:play_sample() if journal.full_file_after(MEDIA,gate) else None,
                "P10_MEDIA_UNWITNESSED",22)


def run(tv,vod,proof,controls,scope,helper,emit,*,deadline,progress=None,fast_picker=False,optical_progress=False,recover_missing_focus=False,returns_only=False):
    require(type(returns_only) is bool and (not returns_only or recover_missing_focus is True)
            and type(recover_missing_focus) is bool and (not recover_missing_focus or optical_progress is True)
            and type(optical_progress) is bool and (not optical_progress or fast_picker is True) and
            type(fast_picker) is bool and valid_scope(scope) and callable(emit) and (progress is None or callable(progress)) and type(deadline) is float and
            deadline-time.monotonic()>=205 and {n for _,n in socket.if_nameindex()}=={"lo"},"P10_LANE_SCOPE")
    io=Remote(tv,min(deadline,time.monotonic()+LIMIT)-CLEANUP_RESERVE)
    optical=runpy.run_path(str(ROOT/"p10-frame-clock.py"))["edge"] if optical_progress else None
    require(io.shell("getprop","ro.build.version.sdk").strip()=="30" and
            io.shell("getprop","ro.kernel.qemu").strip()=="1" and
            io.shell("getprop","ro.product.cpu.abi").strip()=="x86_64","P10_ENVIRONMENT")
    events=[]
    plan=PHASES[:2]+PHASES[3:] if returns_only else PHASES
    def add(code):
        require(len(events)<len(plan) and plan[len(events)]==code,"P10_BAD_PHASE")
        # The normal runner can atomically checkpoint this fixed enumerated
        # phase. A prefix is only partial evidence, never the final result.
        events.append(code)
        if progress is not None:progress(code)
    wait=tv["wait"]; episode=vod["EPISODES"][0]
    no=lambda *_:None
    reverse=text(tv["adb"]("reverse","--list",timeout=4)).splitlines()
    with install_helper(tv,io,scope,helper):
        add(PHASES[0])
        try:
            with vod["catalog_server"](tv,film(),catalog_control()) as (origin,journal):
                require(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) is not None,"P10_CATALOG_SCOPE")
                navigation=None
                def before_catalog():
                    nonlocal navigation
                    navigation=time.monotonic()
                owner=vod["show_catalog"](tv,origin,journal,no,before_catalog=before_catalog)
                inspect,key=vod["direct_detail"](tv,owner,controls,no)
                first=wait(inspect,"P10_DETAIL_UNWITNESSED",12)
                vod["prime_detail"](tv,first,inspect,key,no)
                vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{episode})
                def raw():return io.shell("dumpsys","media_session")
                pid=int(owner.pid)
                def get():
                    s=vod["observed_episode"](raw(),episode,proof)
                    return s if owned(s,pid) else None
                baseline=first_full_delivery(wait,proof,pid,journal,get,key,
                                             navigation_started=navigation,clock=time.monotonic)
                vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{episode})
                key("DPAD_CENTER")
                require(bool(controls("OWNED_FULLSCREEN",timeout=5)),"P10_FULLSCREEN_UNWITNESSED")
                full=io.read_win()
                require(full is not None and io.shell("pidof",TV).strip()==owner.pid,"P10_ACTIVITY_UNWITNESSED")
                add(PHASES[1])
                resume=baseline
                for n,mode in enumerate(MODE):
                    if returns_only and mode=="CANCEL":continue
                    # A verified nonzero return at 6200 precedes ZERO. It is
                    # already safely outside ZERO's disjoint target band.
                    # Do not demand another raw update just to reach 12300.
                    floor=5500 if optical is not None and mode=="ZERO" else 12300
                    def anchor():
                        if io.read_win()!=full:return None
                        s=get()
                        return s if same(resume,s,pid) and floor<=pos(s)<=74500 else None
                    before=wait(anchor,"P10_PROGRESS_BEFORE_CHOOSER",17)
                    cancel=mode=="CANCEL"
                    armed=mode in ("CANCEL","NO_TIME") and fast_picker
                    if cancel:
                        require(not io.shell("pidof",HELPER,check=False).strip(),"P10_CANCEL_HELPER_ALREADY_ACTIVE")
                    handoff=None
                    def capture_handoff():
                        nonlocal handoff
                        wire=raw()
                        s=vod["observed_episode"](wire,episode,proof,paused=True)
                        if s is None:s=vod["observed_episode"](wire,episode,proof)
                        if io.shell("pidof",TV).strip()==owner.pid:handoff=s
                    key_tick,end=io.choose(full,mode,lambda:bool(controls("OWNED_FULLSCREEN",timeout=5)),
                        playback_guard=lambda:io.shell("pidof",TV).strip()==owner.pid and same(before,get(),pid),
                        open_engine=(lambda:controls("P10_OPEN_ENGINE",timeout=12)) if fast_picker else None,
                        before_return=capture_handoff if armed else None,
                        probe_focus=optical is not None and not cancel,
                        recover_missing_focus=recover_missing_focus and not cancel)
                    if cancel:
                        require(not io.shell("pidof",HELPER,check=False).strip(),"P10_CANCEL_INCORRECTLY_OPENED_HELPER")
                    if armed:
                        # Complete the ordinary action in its verified window even
                        # if the sample is missing; never certify its continuation.
                        require(continuity_anchor(before,handoff,pid,key_tick),"P10_"+mode+"_ANCHOR_UNWITNESSED")
                        before=handoff
                    observed=None
                    witnessed=0
                    def diverge():
                        nonlocal observed,witnessed
                        if io.read_win()!=full or io.shell("pidof",TV).strip()!=owner.pid:return None
                        witnessed=max(witnessed,1)
                        cur=get()
                        dt=int(1000*(time.monotonic()-end))
                        sampled=io.tick()
                        if armed and (io.read_win()!=full or io.shell("pidof",TV).strip()!=owner.pid):return None
                        if not same(before,cur,pid,pause_before=armed):return None
                        witnessed=max(witnessed,2)
                        if cur.updated<=before.updated or not key_tick-20<=cur.updated<=sampled+20:return None
                        if observed is None:
                            witnessed=max(witnessed,3)
                            if return_band(mode,before,cur,key_tick,key_anchor=armed) and dt<=3800:
                                observed=(cur,dt,sampled)
                                witnessed=max(witnessed,4)
                                if optical is not None:return cur
                            return None
                        return cur if resumed(mode,before,observed[0],cur,pid,observed[1],key_tick,observed[2],sampled,
                                              key_anchor=armed) else None
                    end_code="P10_"+mode+"_CONTINUATION_UNWITNESSED"
                    try:
                        resume=wait(diverge,end_code,6)
                    except tv.get("Stop",Rejected) as failure:
                        if not armed or str(failure)!=end_code:raise
                        raise Rejected("P10_"+mode+("_RETURN_WINDOW_UNWITNESSED","_PLAYING_OWNER_UNWITNESSED",
                                       "_NEW_PUBLICATION_UNWITNESSED","_RETURN_POSITION_UNWITNESSED",
                                       "_FORWARD_PROGRESS_UNWITNESSED")[witnessed]) from None
                    if optical is not None:
                        # The published PLAYING/position is still a required
                        # entrance condition, not a time extrapolation. Only
                        # the independent decoded frames can establish motion.
                        io.within(11)
                        require(io.read_win()==full and io.shell("pidof",TV).strip()==owner.pid and
                                same(resume,get(),pid),"P10_"+mode+"_CLOCK_BEFORE_OWNER")
                        before_clock=io.tick()
                        ticks=controls("P10_CLOCK",timeout=7)
                        after_clock=io.tick()
                        latest=get()
                        require(io.read_win()==full and io.shell("pidof",TV).strip()==owner.pid and
                                same(resume,latest,pid),"P10_"+mode+"_CLOCK_AFTER_OWNER")
                        require(ticks is not None,"P10_"+mode+"_CLOCK_PICTURE_UNWITNESSED")
                        require(optical(ticks,first_updated=resume.updated,first_pos=resume.position,back_tick=key_tick,
                                        calibrated_before=before_clock,calibrated_after=after_clock),
                                "P10_"+mode+"_CLOCK_FORWARD_UNWITNESSED")
                        resume=latest
                    add(PHASES[n+2])
                require(io.read_win()==full and bool(controls("OWNED_FULLSCREEN",timeout=5)),"P10_FINAL_BACK_SCOPE")
                key("BACK");wait(inspect,"P10_BACK_NOT_AT_DETAIL",7);key("BACK")
                def released():
                    at=io.read_win()
                    if at is None or not at[1].startswith(TV+"/") or not at[1].endswith(("HomeActivity","VodActivity")) or \
                            io.shell("pidof",TV).strip()!=owner.pid:return False
                    data=raw()
                    if not data.startswith("MEDIA SESSION SERVICE (dumpsys media_session)\n") or data.splitlines().count("User Records:")!=1:return False
                    v=proof["parse"](data,vod["SHOW"])
                    return v.status=="SESSION_MISSING" or (v.active is False and v.status in ("NONE","STOPPED"))
                wait(released,"P10_SESSION_RELEASE_UNWITNESSED",9)
                add(PHASES[-1])
        finally:
            require(text(tv["adb"]("reverse","--list",timeout=4)).splitlines()==reverse,"P10_REVERSE_NOT_RESTORED")
    require(tuple(events)==plan,"P10_TRIAL_INCOMPLETE")
    # One finite payload; raw window/session XML, timestamps, paths and URIs never leave the process.
    diagnostic="P10_OWNED_EXTERNAL_RESULTS_VERIFIED" if returns_only else "P10_OWNED_CHOOSER_RETURN_VERIFIED"
    emit({"case":"P10_EXTERNAL","diagnostic":diagnostic,"phases":events})
