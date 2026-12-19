"""Normal stock TV history selection for the already-attested synthetic V09 tail."""
from dataclasses import dataclass
from pathlib import Path
import runpy

N=runpy.run_path(str(Path(__file__).resolve().with_name("normal.py")))
F=N["F"]; need=F["need"]
KEYBOARD=frozenset("ICON"+str(i) for i in range(7))

@dataclass(frozen=True)
class Recent:
    window:str
    focus:str
    boxes:tuple

def frame(read):
    if not read:return None
    window,nodes=read
    if not N["locally_scoped"](nodes):return None
    kw=N["resource"](nodes,"keyword")
    outer=N["resource"](nodes,"recordLayout")
    rows=N["resource"](nodes,"recordRecycler")
    if (kw is None or N["named"](kw)!="B" or outer is None or rows is None
            or rows not in N["children"](outer)):return None
    children=N["children"](rows)
    labels=[]
    anchors={}
    container=N["bounds"](rows)
    for item in children:
        if N["ident"](item)!="text" or N["named"](item) not in ("B","C"):
            if N["focusable"](item):return None
            continue
        label=N["named"](item);b=N["bounds"](item)
        if (label in anchors or item.get("package")!=N["PKG"] or not N["focusable"](item)
                or item.get("clickable")!="true" or b is None or container is None
                or not(container[0]<=b[0]<b[2]<=container[2] and container[1]<=b[1]<b[3]<=container[3])):
            return None
        anchors[label]=item
        labels.append((label,b))
    if set(anchors)!={"B","C"}:return None
    labels.sort(key=lambda x:x[1][0])
    left,right=(x[1] for x in labels)
    if left[2]>right[0] or min(left[3],right[3])<=max(left[1],right[1]):return None
    marked=[k for k,n in anchors.items() if n.get("focused")=="true"]
    if marked:
        # The editor subclass may publish itself as focused too, but never
        # accept a second actual interactive target. The owner must be unique.
        if len(marked)!=1 or any(n.get("focused")=="true" and n not in (kw,anchors[marked[0]])
                                 for n in nodes):return None
        focus=marked[0]
    else:
        key=N["shapes"](nodes)
        if key is None or key[0]!="B" or key[1] not in (KEYBOARD|{"EDIT"}):return None
        focus=key[1]
    return Recent(window,focus,tuple(labels))

def select(d,j):
    def visible():
        return frame(d.snap("SearchActivity"))
    observed=d.until(visible,"V09_RECENT_RECORDS_UNWITNESSED",4)
    first=observed
    def switch(target,keys,code):
        nonlocal observed
        j.require_held("query_old")
        need(visible()==observed,"V09_RECENT_FOCUS_CHANGED")
        j.require_held("query_old")
        d.key("SearchActivity",first.window,keys)
        def moved():
            r=visible()
            return r if r and r.window==first.window and r.boxes==first.boxes and r.focus in target else None
        observed=d.until(moved,code,3)
    if observed.focus in KEYBOARD:
        switch({"EDIT"},"DPAD_UP","V09_RECENT_EDITOR_UNWITNESSED")
    if observed.focus=="EDIT":
        switch({"B","C"},"DPAD_RIGHT","V09_RECENT_ROW_FOCUS_UNWITNESSED")
    if observed.focus=="B":
        boxes=dict(observed.boxes)
        switch({"C"},"DPAD_RIGHT" if boxes["B"][0]<boxes["C"][0] else "DPAD_LEFT",
               "V09_RECENT_TARGET_FOCUS_UNWITNESSED")
    need(observed.focus=="C" and visible()==observed,"V09_RECENT_TARGET_FOCUS_CHANGED")
    j.require_held("query_old")
    d.key("SearchActivity",first.window,"DPAD_CENTER")
    result=d.until(lambda:(t[1] if (t:=d.token()) and t[0]=="CollectActivity" else None),
                   "V09_RECENT_COLLECT_NOT_FOCUSED",5)
    j.require_held("query_old")
    return result

def trial(d,j,report,*,choose_recent=select,note=lambda *_:None):
    # Seed C normally before an old request is outstanding. Seed and later C
    # have different cards and independent complete-body identities.
    seed=d.query("","C")
    d.until(lambda:j.sent("north_seed") and j.sent("south_seed"),"V09_RECENT_SEED_BODY_UNWITNESSED",7)
    data=tuple((s,F["SEED_CARD"]) for s in F["SITES"])
    d.pair(lambda:d.collect("C",F["SEED_CARD"]),win=seed,stage="COLLECT",data=data)
    note("V09_RECENT_C_SEEDED")
    d.key("CollectActivity",seed,"BACK")
    def selected(driver,journal):
        result=choose_recent(driver,journal)
        note("V09_RECENT_C_WINDOW_ENTERED")
        return result
    N["late_search"](d,j,report,initial="C",previous=seed,select_new=selected)

def run(tv,vod,scope,report,*,deadline,note=lambda *_:None):
    return N["_run"](tv,vod,scope,report,deadline=deadline,tail=True,
                     recent=lambda d,j,steps:trial(d,j,steps,note=note))
