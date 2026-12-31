"""Test-only normal D-pad selection of the two exact authored history cards.

This module only owns category navigation. An installer/run must first attest the
same stock app in a fresh loopback-emulator; independent playback evidence is not
issued here.
"""
from dataclasses import dataclass
import math
import re
import time

PKG="com.fongmi.android.tv"
FILMS=("Atlas Watched North","Atlas Watched South")

@dataclass(frozen=True)
class Cards:
    layout:tuple
    roles:tuple
    boxes:tuple
    focused:str

def read(vod,nodes):
    captures=[vod["category_card"](nodes,show=name) for name in FILMS]
    if any(status!="READY" or cap is None for status,cap in captures):return None
    a,b=pair=tuple(cap for _,cap in captures)
    if a.layout!=b.layout or a.card.owner is b.card.owner:return None
    pager=vod["resource"](nodes,"pager")
    grid=vod["resource"](pager.iter("node"),"recycler") if pager is not None else None
    if grid is None or vod["bounds"](grid)!=a.layout[3]:return None
    actual=[n for n in grid.iter("node") if vod["belongs"](n,"name") and vod["visible"](n)]
    if len(actual)!=2 or {n.get("text") for n in actual}!=set(FILMS):return None
    owners={cap.card.owner for cap in pair}
    leaves=[n for n in grid.iter("node") if n not in owners and
            n.get("focusable")=="true" and n.get("clickable")=="true" and n.get("enabled")=="true" and vod["visible"](n)]
    if leaves:return None
    boxes=tuple(vod["bounds"](cap.card.owner) for cap in pair)
    if (not all(p is not None for p in boxes) or boxes[0][2]>boxes[1][0] or
            min(p[3] for p in boxes)<=max(p[1] for p in boxes)):
        return None
    focused=tuple(i for i,cap in enumerate(pair) if cap.focus=="card")
    if len(focused)==1:where=FILMS[focused[0]]
    elif not focused and all(x.focus=="tab" for x in pair):where="tab"
    else:return None
    return Cards(a.layout,FILMS,boxes,where)

def select(vod,snapshot,press,wait,need,home_pid,film_id,gate,*,deadline,clock=time.monotonic):
    need(type(deadline) is float and math.isfinite(deadline) and deadline-clock()>=26.,
         "A04_SEED_CATEGORY_BUDGET")
    need(film_id in FILMS and type(home_pid) is str and re.fullmatch(r"[1-9][0-9]{0,9}",home_pid) is not None,
         "A04_SEED_CATEGORY_SCOPE")
    def view(owner=None):
        need(deadline-clock()>4.,"A04_SEED_CATEGORY_DEADLINE")
        shot=snapshot()
        if shot is None:return None
        now,nodes=shot
        need(deadline-clock()>4.,"A04_SEED_CATEGORY_DEADLINE")
        need(type(now) is tuple and len(now)==4 and now[0]==home_pid and type(now[1]) is str and
             re.fullmatch(r"[a-f0-9]{1,16}",now[1]) is not None and now[2]==PKG and
             now[3] in (".ui.activity.VodActivity",PKG+".ui.activity.VodActivity") and (owner is None or owner==now),
             "A04_SEED_CATEGORY_OWNER_CHANGED")
        shape=read(vod,nodes)
        return (now,shape) if shape is not None else None

    initial=wait(view,"A04_SEED_CATEGORY_CARDS_UNWITNESSED",8.)
    need(view(initial[0])==initial,"A04_SEED_CATEGORY_CARDS_CHANGED")
    owner,anchor=initial
    current=anchor
    for _ in range(3):
        need(view(owner)==(owner,current),"A04_SEED_CATEGORY_INPUT_OWNER_CHANGED")
        if current.focused==film_id:
            # The exact opener alone must arm the later body receipt.
            point=gate()
            need(deadline-clock()>4.,"A04_SEED_CATEGORY_DEADLINE")
            press(owner,"DPAD_CENTER")
            return point
        if current.focused=="tab":
            allowed=FILMS
            step="DPAD_DOWN"
        elif current.focused==FILMS[0]:
            allowed=(FILMS[1],)
            step="DPAD_RIGHT"
        elif current.focused==FILMS[1]:
            allowed=(FILMS[0],)
            step="DPAD_LEFT"
        else:raise ValueError("A04_SEED_CATEGORY_FOCUS_UNWITNESSED")
        press(owner,step)
        def move():
            got=view(owner)
            if got is None:return None
            v=got[1]
            need((v.layout,v.roles)==(anchor.layout,anchor.roles) and
                 all(abs(f-g)<=32 for old,now in zip(anchor.boxes,v.boxes,strict=True)
                     for f,g in zip(old,now,strict=True)), "A04_SEED_CATEGORY_CARDS_CHANGED")
            return v if v.focused in allowed else None
        current=wait(move,"A04_SEED_CATEGORY_DIRECTION_UNWITNESSED",6.)
        need(move()==current,"A04_SEED_CATEGORY_TARGET_UNSTABLE")
    raise ValueError("A04_SEED_CATEGORY_DIRECTION_LIMIT")
