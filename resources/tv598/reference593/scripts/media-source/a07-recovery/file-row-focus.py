"""Only exact synthetic FileActivity names and actual stable focus can authorize ordinary keys."""
from dataclasses import dataclass
from pathlib import PurePosixPath

PKG="com.fongmi.android.tv"
NAMES=("empty.m3u","empty.mp4","recovery.m3u","recovery.mp4")
TARGET="recovery.m3u"

@dataclass(frozen=True)
class Row:
    name:str
    box:tuple

@dataclass(frozen=True)
class View:
    token:tuple
    rows:tuple
    focus:str

def need(ok,reason):
    if not ok:raise ValueError("A07_RECOVERY_FILE_"+reason)

def encloses(a,b):
    return bool(a and b and a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3])

def shape(s,S,owner):
    if s is None:return None
    need(s.owner==owner,"OWNER_CHANGED")
    if owner[1]!=PKG or not owner[2].endswith(".FileActivity"):return None
    rid,box,text,below,action=(S[k] for k in ("rid","box","name","descendant","action_node"))
    viewport=S["unique"](n for n in s.nodes if rid(n,"recycler"))
    if viewport is None or box(viewport) is None:return None
    names=[x for x in s.nodes if rid(x,"name") and below(viewport,x) and x is not viewport]
    if not names or any(text(n) not in NAMES for n in names):return None
    if len({text(n) for n in names})!=len(names):return None
    focused=S["unique"](n for n in s.nodes if n.get("focusable")=="true" and n.get("focused")=="true")
    if focused is None:return None
    visible=[];current=None
    for n in names:
        card=action(s.nodes,lambda x:x is n)
        if (card is None or card is viewport or not below(viewport,card) or not encloses(box(viewport),box(card))
                or not encloses(box(card),box(n))):
            if card is focused:return None
            continue
        if sum(below(card,x) for x in names)!=1:return None
        visible.append(Row(text(n),box(card)))
        if card is focused:current=text(n)
    rows=tuple(sorted(visible,key=lambda x:x.box[1]))
    ids=[NAMES.index(w.name) for w in rows]
    if current is None or not ids or ids!=list(range(ids[0],ids[0]+len(ids))):return None
    if any(a.box[3]>b.box[1] or min(a.box[2],b.box[2])<=max(a.box[0],b.box[0])
           for a,b in zip(rows,rows[1:])):return None
    return View(owner,rows,current)

def select(d,S,owner,listing):
    need(PurePosixPath(listing).name==TARGET,"SCOPE")
    def read():return shape(d.snapshot(PKG,"FileActivity"),S,owner)
    def settled(expected):
        prior=None
        def gate():
            nonlocal prior
            x=read()
            if x is None or (expected is not None and x.focus!=expected):
                prior=None;return None
            if x==prior:return x
            prior=x
            return None
        return d.wait(gate,"A07_RECOVERY_FILE_FOCUS_NOT_WITNESSED",16)
    expected=None
    for _ in NAMES:
        state=settled(expected)
        need(state==read() and d.owns(PKG,"FileActivity")==owner,"FOCUS_CHANGED")
        if state.focus==TARGET:
            d.key(owner,"DPAD_CENTER")
            return
        direction=1 if NAMES.index(state.focus)<NAMES.index(TARGET) else -1
        expected=NAMES[NAMES.index(state.focus)+direction]
        need(expected in {x.name for x in state.rows},"ADJACENT_ROW_NOT_VISIBLE")
        d.key(owner,"DPAD_DOWN" if direction==1 else "DPAD_UP")
    raise ValueError("A07_RECOVERY_FILE_KEY_BUDGET")
