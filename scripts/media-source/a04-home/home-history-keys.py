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

def read(vod,nodes):
    grid=vod["resource"](nodes,"recycler")
    title=vod["resource"](nodes,"title")
    toolbar=vod["resource"](nodes,"toolbar")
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
    if len(branches)!=len(NAMES):return None
    cells=[]; picked=[]; delete_markers=[]; owners=[]
    for name in NAMES:
        found=vod["scoped_pick"](row,"name",{name},())
        if found is None:return None
        owner=found.owner
        if owner.get("focusable")!="true" or owner.get("enabled")!="true" or owner.get("clickable")!="true":return None
        expected=vod["exact_text"](owner.iter("node"),"site",{SITE})
        if expected is None or not vod["in_rect"](vod["bounds"](owner),vod["bounds"](expected)):return None
        footprint=found.shape
        branch=next((n for n in branches if owner in set(n.iter("node"))),None)
        if (branch is None or branch in owners or footprint in cells or owner in picked or
                not vod["in_rect"](vod["bounds"](branch),vod["bounds"](owner))):return None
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
                   vod["bounds"](row),bar,tuple(cells),focus,delete_markers==[1,1])

def view_eq(a,b,*,cross_toolbar=False):
    if (a is None or b is None or (a.grid_id,a.grid_kind)!=(b.grid_id,b.grid_kind) or
        tuple(c[0] for c in a.cells)!=tuple(c[0] for c in b.cells)):return False
    if a.bounds==b.bounds:
        return a.row==b.row and a.cells==b.cells
    # The exact existing V06 HomeActivity toolbar collapse may expand
    # the same recycler when a history row is selected. No arbitrary XY shift
    # may fake that (or a move to another history card).
    return (cross_toolbar and a.bar is not None and b.bar is None and b.focus in NAMES and
            (a.bounds[0],a.bounds[2],a.bounds[3])==(b.bounds[0],b.bounds[2],b.bounds[3]) and
            (a.row[0],a.row[2],a.row[3]-a.row[1])==(b.row[0],b.row[2],b.row[3]-b.row[1]) and
            (a.bar[0],a.bar[2],a.bar[3])==(a.bounds[0],a.bounds[2],a.bounds[1]) and
            a.bar[1]==b.bounds[1]<a.bounds[1])

def run(vod,snapshot,key,press_hold,report,*,deadline,wait,need,clock=time.monotonic):
    if type(deadline) is not float or not math.isfinite(deadline) or deadline-clock()<43:return False

    def same(owner):
        need(clock()+4<deadline,"A04_HOME_SCROLL_DEADLINE")
        shot=snapshot()
        need(clock()<deadline,"A04_HOME_SCROLL_DEADLINE")
        need(shot is not None and shot[0]==owner,"A04_HOME_WINDOW_CHANGED")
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
    need(vod["home_state"](same(owner),source=TITLE)==initial,"A04_HOME_INITIAL_MOVED")
    key("DPAD_DOWN")
    def focused():
        h=read(vod,same(owner))
        return h if view_eq(stock,h,cross_toolbar=True) and h.focus==NAMES[0] and h.bar is None and not h.remove else None
    selected=stable(focused,"A04_HOME_HIST_CARD_FOCUS")
    need(focused()==selected,"A04_HOME_CARD_FOCUS_CHANGED")
    report(PHASES[0])
    # Exactly one deliberate physically held OK. A first gesture must never
    # clear a history list, and the second gesture in the case is normal Back.
    need(press_hold(),"A04_HOME_LONG_OK_NOT_ACKNOWLEDGED")
    def deleting():
        h=read(vod,same(owner))
        return h if view_eq(selected,h) and h.focus==NAMES[0] and h.remove else None
    pending=stable(deleting,"A04_HOME_DELETE_MODE_NOT_OWNED")
    need(deleting()==pending,"A04_HOME_DELETE_CHANGED_BEFORE_BACK")
    report(PHASES[1]);key("BACK")

    def cancelled():
        h=read(vod,same(owner))
        return h if h==selected and not h.remove else None
    recovered=stable(cancelled,"A04_HOME_BACK_DID_NOT_CANCEL_ON_SAME_CARD")
    need(cancelled()==recovered,"A04_HOME_CARD_CHANGED_AFTER_CANCEL")
    report(PHASES[2]);key("BACK")

    def top():
        nodes=same(owner); menu=vod["home_state"](nodes,source=TITLE)
        h=read(vod,nodes)
        stale_delete=any(vod["belongs"](n,"delete") and vod["visible"](n) for n in nodes)
        history_clear=(h is None or (not h.remove and h.focus is None and h.bar==stock.bar and view_eq(stock,h)))
        return (menu,h) if (menu is not None and menu.focus in menu.roles and menu.roles==initial.roles and
                menu.surface==initial.surface and not stale_delete and history_clear) else None
    restored=stable(top,"A04_HOME_TOP_FUNCTION_FOCUS_UNWITNESSED")
    need(top()==restored,"A04_HOME_TOP_CHANGED")
    report(PHASES[3]);return True
