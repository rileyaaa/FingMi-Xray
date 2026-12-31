"""Test-only focus witnesses for a single synthetic Home/History journey."""
from dataclasses import dataclass
import math
import time

TITLE="Atlas Home Focus 593"
SITE=TITLE
NAMES=("Atlas Watched North","Atlas Watched South")
PHASES=("SEEDED_HISTORY_AND_REAL_FOCUS","LONG_OK_ENTERED_VISIBLE_DELETE_MODE",
        "BACK_CANCELLED_WITH_BOTH_CARDS_INTACT","SCROLLED_BACK_TO_TOP_FUNCTIONS")

@dataclass(frozen=True)
class History:
    grid_id:str
    grid_kind:str
    bounds:tuple
    row:tuple
    bar:tuple|None
    cells:tuple
    focus:str|None
    remove:bool
    focus_overhang:bool=False

def bounded_overhang(vod,outer,inner):
    if not outer or not inner:return False
    # Small centered view zoom can exceed the row's accessibility rectangle.
    # Keep the allowance local to this History card and measured outer shape.
    x,y=math.ceil((inner[2]-inner[0])*.052)+1,math.ceil((inner[3]-inner[1])*.052)+1
    return vod["in_rect"]((outer[0]-x,outer[1]-y,outer[2]+x,outer[3]+y),inner)

def history_pick(vod,grid,row,name,selected):
    regular=vod["scoped_pick"](row,"name",{name},())
    if regular is not None:return regular,False
    label=vod["exact_text"](row.iter("node"),"name",{name})
    if label is None or len(selected)!=1:return None,False
    focus=selected[0]
    parents={child:outer for outer in row.iter("node") for child in outer if child.tag=="node"}
    child=label
    # Never use these bounds to activate, never substitute a different
    # text node, and never accept a non-owned card or a nonfocused overhang.
    for _ in range(5):
        if (child is None or child is row or child.get("package")!=vod["PKG"]
            or not vod["visible"](child) or child.get("enabled")!="true"):return None,False
        if child.get("clickable")=="true":
            if child is not focus or child.get("focusable")!="true":return None,False
            box=vod["bounds"](child); outer=vod["bounds"](row); lab=vod["bounds"](label)
            if (not vod["in_rect"](vod["bounds"](grid),box) or not vod["in_rect"](box,lab)
                or not bounded_overhang(vod,outer,box)):return None,False
            return vod["CatalogPick"]((name,outer,box,lab),label,child),True
        child=parents.get(child)
    return None,False

def read(vod,nodes):
    grid=vod["resource"](nodes,"recycler")
    titles=[n for n in nodes if vod["belongs"](n,"title") and vod["visible"](n)]
    bars=[n for n in nodes if vod["belongs"](n,"toolbar") and vod["visible"](n)]
    if len(titles)>1 or len(bars)>1:return None
    title=titles[0] if titles else None
    toolbar=bars[0] if bars else None
    if grid is None or not (vod["bounds"](grid) and grid.get("class") and grid.get("resource-id")):return None
    if bool(toolbar is not None)!=bool(title is not None):return None
    bar=vod["bounds"](toolbar) if toolbar is not None else None
    if title is not None and not (title.get("text")==TITLE and bar and vod["in_rect"](bar,vod["bounds"](title))):return None
    selected=[n for n in nodes if n.get("focused")=="true"]
    if len(selected)>1:return None
    rows=[]
    for n in grid.iter("node"):
        if (not vod["visible"](n) or n.get("package")!=vod["PKG"] or
                not (vod["belongs"](n,"row_content") or n.get("class")==vod["MENU_ROW"])):
            continue
        if all(vod["exact_text"](n.iter("node"),"name",{name}) is not None for name in NAMES):
            rows.append(n)
    if len(rows)!=1:return None
    row=rows[0]
    if not vod["in_rect"](vod["bounds"](grid),vod["bounds"](row)):return None
    branches=[n for n in row if n.tag=="node" and vod["visible"](n)]
    if len(branches)!=len(NAMES) or any(n.get("package")!=vod["PKG"] for n in branches):return None
    cells=[]; picked=[]; delete_markers=[]; owners=[];overhang=False
    for name in NAMES:
        found,relaxed=history_pick(vod,grid,row,name,selected)
        if found is None:return None
        owner=found.owner
        # Android 11's UI dumper reports the actual View long-click flag.
        # HistoryPresenter binds it on that same focusable card, not on a label.
        if any(owner.get(flag)!="true" for flag in ("focusable","enabled","clickable","long-clickable")):return None
        expected=vod["exact_text"](owner.iter("node"),"site",{SITE})
        if expected is None or not vod["in_rect"](vod["bounds"](owner),vod["bounds"](expected)):return None
        footprint=(*found.shape,vod["bounds"](expected))
        branch=next((n for n in branches if owner in set(n.iter("node"))),None)
        if (branch is None or branch in owners or footprint in cells or owner in picked or
                not (bounded_overhang(vod,vod["bounds"](branch),vod["bounds"](owner)) if relaxed
                     else vod["in_rect"](vod["bounds"](branch),vod["bounds"](owner)))):return None
        overhang=overhang or relaxed
        owners.append(branch);picked.append(owner);cells.append(footprint)
        marks=[n for n in owner.iter("node") if vod["belongs"](n,"delete") and vod["visible"](n)]
        if len(marks)>1 or marks and not vod["in_rect"](vod["bounds"](owner),vod["bounds"](marks[0])):return None
        delete_markers.append(len(marks))
    # Recommendations may contain other cards. The exact History row must
    # have the two seeded branches, with no duplicates or extra controls.
    observed=[n.get("text") for n in row.iter("node") if vod["belongs"](n,"name") and vod["visible"](n)]
    if sorted(observed)!=sorted(NAMES) or delete_markers not in ([0,0],[1,1]):return None
    if vod["bounds"](picked[0])[2]>vod["bounds"](picked[1])[0]:return None
    members=[n for n in grid.iter("node") if vod["belongs"](n,"delete") and vod["visible"](n)]
    if len(members)!=sum(delete_markers):return None
    if bar is None and any(n not in picked for n in selected):return None
    focus=next((name for name,card in zip(NAMES,picked,strict=True) if selected==[card]),None)
    return History(grid.get("resource-id"),grid.get("class"),vod["bounds"](grid),
                   vod["bounds"](row),bar,tuple(cells),focus,delete_markers==[1,1],overhang)

def centered_growth(before,after,a_row,b_row):
    aw,ah=before[2]-before[0],before[3]-before[1]
    bw,bh=after[2]-after[0],after[3]-after[1]
    if min(aw,ah,bw,bh)<12:return False
    if not aw-2<=bw<=aw*1.12+2 or not ah-2<=bh<=ah*1.12+2:return False
    horizontal=abs((after[0]+after[2]-2*b_row[0])-(before[0]+before[2]-2*a_row[0]))
    vertical=abs((after[1]+after[3]-2*b_row[1])-(before[1]+before[3]-2*a_row[1]))
    return horizontal<=6 and vertical<=6 and abs(bw/aw-bh/ah)<=.035

def shift(rect,dx=0,dy=0):
    return (rect[0]+dx,rect[1]+dy,rect[2]+dx,rect[3]+dy)

def clip(rect,viewport):
    a,b,c,d=max(rect[0],viewport[0]),max(rect[1],viewport[1]),min(rect[2],viewport[2]),min(rect[3],viewport[3])
    return (a,b,c,d) if a<c and b<d else None

def close(a,b,pixels):
    return a is not None and b is not None and all(abs(x-y)<=pixels for x,y in zip(a,b,strict=True))

def focus_transition(a,b):
    # For a fully visible row, require an unchanged nonfocused card relative
    # to the translated row, including title + site text bounds. The selected
    # card may use the existing centered small focus zoom.
    if b.focus not in NAMES:return False
    ix=NAMES.index(b.focus)
    ox,oy=b.row[0]-a.row[0],b.row[1]-a.row[1]
    unused=1-ix
    for old,new in zip(a.cells[unused][2:],b.cells[unused][2:],strict=True):
        if shift(old,ox,oy)!=new:return False
    return centered_growth(a.cells[ix][2],b.cells[ix][2],a.row,b.row)

def one_bottom_reveal(a,b):
    # Android 11 maps accessibility bounds through each parent's scroll,
    # matrix and clip; the dumper clips again at the display. A row partially
    # below the old recycler bottom can acquire a greater *visible* height
    # after the ordinary toolbar collapse + aligned scroll. Require a fully
    # revealed row, not an unconstrained row-height or location change.
    dy=b.row[1]-a.row[1]
    if not (dy<0 and a.row[3]==a.bounds[3] and
            a.bounds[1]<a.row[1] and b.bounds[1]<b.row[1]<b.row[3]<b.bounds[3] and
            b.row[3]-b.row[1]>a.row[3]-a.row[1] and
            clip(shift(b.row,dy=-dy),a.bounds)==a.row):
        return False
    ix=NAMES.index(b.focus)
    un=1-ix
    body=b.cells[un][2:]
    old_un=a.cells[un][2]
    old_f=a.cells[ix][2]
    dx=old_f[0]-old_un[0]
    # HistoryPresenter's two cards have the same dimensions; adapter_vod's
    # name is aligned to the image and the site string is the same exact fixture.
    # Derive the entire unscaled focused card from the unchanged sibling;
    # both old cards and both text anchors must match the actual old clip.
    sibling=tuple(clip(shift(r,dy=-dy),a.row) for r in body)
    if sibling!=a.cells[un][2:]:return False
    estimated=tuple(shift(r,dx=dx) for r in body)
    before=tuple(clip(shift(r,dy=-dy),a.row) for r in estimated)
    if before!=a.cells[ix][2:]:return False
    base=estimated[0]
    cx,cy=(base[0]+base[2])/2,(base[1]+base[3])/2
    def scaled(rect,scale):
        return tuple(math.floor(c+(x-c)*scale+.5)
                     for c,x in zip((cx,cy,cx,cy),rect,strict=True))
    # Exact upstream SMALL is 110%; accept also unscaled geometry, not a
    # guessed enlargement. Android rounds each accessibility edge independently.
    return any(all(close(clip(scaled(r,scale),b.row),actual,2)
                       for r,actual in zip(estimated,b.cells[ix][2:],strict=True))
               for scale in (1.,1.10))

def down_layout(a,b):
    if (a is None or b is None or (a.grid_id,a.grid_kind)!=(b.grid_id,b.grid_kind)
            or tuple(c[0] for c in a.cells)!=tuple(c[0] for c in b.cells)):
        return "ROW_IDENTITY"
    if b.focus not in NAMES or a.bar is None or b.bar is not None:
        return "TOOLBAR_TRANSITION"
    if a.bounds==b.bounds:
        if a.row!=b.row:return "ROW_MOVED_WITHOUT_VIEWPORT"
        return None if a.cells==b.cells or focus_transition(a,b) else "CARD_TRANSFORM"
    # The exact product layout places the toolbar directly before this
    # recycler. Its GONE state opens only the previous toolbar rectangle.
    horizontal=lambda box:(box[0],box[2])
    if not (horizontal(a.bounds)==horizontal(b.bounds)==horizontal(a.bar)
            and a.bounds[3]==b.bounds[3] and a.bar[3]==a.bounds[1]
            and a.bar[1]==b.bounds[1]<a.bounds[1]):
        return "VIEWPORT_EDGE"
    if horizontal(a.row)!=horizontal(b.row):return "ROW_HORIZONTAL"
    if a.row[3]-a.row[1]==b.row[3]-b.row[1]:
        return None if focus_transition(a,b) else "CARD_TRANSFORM"
    return None if one_bottom_reveal(a,b) else "BOTTOM_REVEAL"

def view_eq(a,b,*,cross_toolbar=False):
    if cross_toolbar:return down_layout(a,b) is None
    return (a is not None and b is not None and
            (a.grid_id,a.grid_kind,a.bounds,a.row,a.cells)==(b.grid_id,b.grid_kind,b.bounds,b.row,b.cells))

SNAPSHOT_STAGES=frozenset(("VERIFY_TOP","AFTER_DOWN","AFTER_HOLD","AFTER_CANCEL","AFTER_BACK"))
READ_REFUSALS=frozenset(("OWNER_BEFORE_UNWITNESSED","OWNER_CAPTURE_REPLACED","OWNER_AFTER_UNWITNESSED",
    "OWNER_DRIVER_BEFORE_UNWITNESSED","OWNER_DRIVER_AFTER_UNWITNESSED",
    "DUMP_NO_ACK","XML_READ","XML_MALFORMED","XML_FOCUS_SCOPE","XML_EMPTY","READ_UNCLASSIFIED"))
KEY_ACKS=frozenset(("DOWN_ACK","OK_DISPATCH_ACK","CANCEL_BACK_ACK","TOP_BACK_ACK"))

def run(vod,snapshot,key,press_hold,report,*,deadline,wait,need,clock=time.monotonic,
        observe=lambda *a:None,read_failure=lambda:"READ_UNCLASSIFIED"):
    if type(deadline) is not float or not math.isfinite(deadline) or deadline-clock()<43:return False

    def same(owner,stage):
        need(clock()+4<deadline,"A04_HOME_SCROLL_DEADLINE")
        shot=snapshot()
        need(clock()<deadline,"A04_HOME_SCROLL_DEADLINE")
        if shot is None or shot[0]!=owner:
            reason=read_failure() if shot is None else "OWNER_CAPTURE_REPLACED"
            code=reason if type(reason) is str and reason in READ_REFUSALS else "READ_UNCLASSIFIED"
            if stage in SNAPSHOT_STAGES:observe(stage,code)
            need(False,"A04_HOME_WINDOW_CHANGED")
        return shot[1]
    def first():
        need(clock()+4<deadline,"A04_HOME_SCROLL_DEADLINE")
        shot=snapshot()
        need(clock()<deadline,"A04_HOME_SCROLL_DEADLINE")
        if shot is None:return None
        owner,nodes=shot; menu=vod["home_state"](nodes,source=TITLE); history=read(vod,nodes)
        return ((owner,menu,history) if menu is not None and menu.focus=="vod" and history is not None and
                not history.remove and history.focus is None else None)
    def stable(fn,label):
        old=None
        def pair():
            nonlocal old
            result=fn()
            if result is None:old=None;return None
            if result==old:return result
            old=result;return None
        return wait(pair,label,6)
    owner,initial,stock=stable(first,"A04_HOME_HISTORY_SEEDED")
    initial_nodes=same(owner,"VERIFY_TOP")
    need(vod["home_state"](initial_nodes,source=TITLE)==initial and read(vod,initial_nodes)==stock,
         "A04_HOME_INITIAL_MOVED")
    key("DPAD_DOWN")
    observe("KEY","DOWN_ACK")
    recent=[]
    def focused():
        nodes=same(owner,"AFTER_DOWN")
        h=read(vod,nodes)
        if h is None:
            raw=tuple(n.get("text") for n in nodes
                      if vod["belongs"](n,"name") and vod["visible"](n) and n.get("text") in NAMES)
            fault="CARD_STRUCTURE" if sorted(raw)==sorted(NAMES) else "HISTORY_ROW_UNWITNESSED"
        elif h.bar is not None:
            menu=vod["home_state"](nodes,source=TITLE)
            fault="FUNCTION_RAIL_RETAINED" if menu is not None and menu.focus in menu.roles else "TOOLBAR_RETAINED"
        elif h.focus not in NAMES:fault="FOCUS_NOT_OWNED"
        elif h.remove:fault="UNEXPECTED_EDIT_MODE"
        else:
            layout=down_layout(stock,h)
            if layout is None:
                recent.clear()
                return h
            fault="LAYOUT_"+layout
        recent.append(fault);del recent[:-2]
        return None
    try:
        selected=stable(focused,"A04_HOME_HIST_CARD_FOCUS")
    except Exception as err:
        if str(err)!="A04_HOME_HIST_CARD_FOCUS":raise
        code=recent[0] if len(recent)==2 and recent[0]==recent[1] else "FOCUS_TRANSITION_UNSTABLE"
        need(False,"A04_HOME_HIST_"+code)
        raise
    need(focused()==selected,"A04_HOME_CARD_FOCUS_CHANGED")
    report(PHASES[0])
    # Exactly one deliberate physically held OK. A first gesture must never
    # clear a history list, and the second gesture in the case is normal Back.
    need(press_hold(),"A04_HOME_LONG_OK_NOT_ACKNOWLEDGED")
    observe("KEY","OK_DISPATCH_ACK")  # Dispatch alone never proves that a hold occurred.
    def deleting():
        h=read(vod,same(owner,"AFTER_HOLD"))
        return h if view_eq(selected,h) and h.focus==selected.focus and h.remove else None
    pending=stable(deleting,"A04_HOME_DELETE_MODE_NOT_OWNED")
    need(deleting()==pending,"A04_HOME_DELETE_CHANGED_BEFORE_BACK")
    report(PHASES[1]);key("BACK")
    observe("KEY","CANCEL_BACK_ACK")

    def cancelled():
        h=read(vod,same(owner,"AFTER_CANCEL"))
        return h if h==selected and not h.remove else None
    recovered=stable(cancelled,"A04_HOME_BACK_DID_NOT_CANCEL_ON_SAME_CARD")
    need(cancelled()==recovered,"A04_HOME_CARD_CHANGED_AFTER_CANCEL")
    report(PHASES[2]);key("BACK")
    observe("KEY","TOP_BACK_ACK")

    def top():
        nodes=same(owner,"AFTER_BACK"); menu=vod["home_state"](nodes,source=TITLE)
        h=read(vod,nodes)
        stale_delete=any(vod["belongs"](n,"delete") and vod["visible"](n) for n in nodes)
        seen_history=any(vod["belongs"](n,"name") and vod["visible"](n) and n.get("text") in NAMES for n in nodes)
        history_clear=((h is None and not seen_history) or
                       (h is not None and not h.remove and h.focus is None and h.bar==stock.bar and view_eq(stock,h)))
        return (menu,h) if (menu is not None and menu.focus in menu.roles and menu.roles==initial.roles and
                menu.surface==initial.surface and not stale_delete and history_clear) else None
    restored=stable(top,"A04_HOME_TOP_FUNCTION_FOCUS_UNWITNESSED")
    need(top()==restored,"A04_HOME_TOP_CHANGED")
    report(PHASES[3]);return True
