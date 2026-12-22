"""Read a complete, owned visible History row. A missing off-screen card is not absence."""
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path

D=Path(__file__).resolve().parent
TITLES=run_path(str(D/"fixture.py"))["TITLES"]
HOME_TITLE="FongMi-Xray"

@dataclass(frozen=True)
class Read:
    names:frozenset
    geometry:tuple

def state(vod,nodes):
    # HistoryItem and Recommendations share adapter_vod.xml. Only the real
    # HistoryPresenter card has click + *long* click; no matching title in
    # another pane or cropped at the start/end may stand in for History.
    grid=vod["resource"](nodes,"recycler")
    if grid is None or vod["bounds"](grid) is None:return None
    tops=[n for n in nodes if vod["belongs"](n,"title") and vod["visible"](n)]
    if len(tops)>1 or tops and tops[0].get("text")!=HOME_TITLE:return None
    matches=[]
    for n in grid.iter("node"):
        if not vod["visible"](n) or n.get("package")!=vod["PKG"] or not (
             vod["belongs"](n,"row_content") or n.get("class")==vod["MENU_ROW"]):continue
        kids=list(n.iter("node"))
        a=[node for node in kids if vod["belongs"](node,"name") and vod["visible"](node)
           and node.get("text") in TITLES]
        if a:matches.append((n,a))
    if len(matches)!=1:return None
    row,labels=matches[0]
    whole=vod["bounds"](grid); bounds=vod["bounds"](row)
    if not bounds or not vod["in_rect"](whole,bounds) or not 1<=len(labels)<=3:return None
    names=tuple(x.get("text") for x in labels)
    if len(set(names))!=len(names) or TITLES[1] not in names:return None # B is independent positive control
    if any(vod["belongs"](n,"delete") and vod["visible"](n) for n in row.iter("node")):return None
    boxes=[];leaves=[]
    branches=[n for n in row if n.tag=="node" and vod["visible"](n)]
    if len(branches)!=len(names):return None
    for text in names:
        p=vod["scoped_pick"](row,"name",{text},())
        if p is None or not all(p.owner.get(k)=="true" for k in ("enabled","focusable","clickable","long-clickable")):
            return None
        box=vod["bounds"](p.owner)
        br=next((n for n in branches if p.owner in tuple(n.iter("node"))),None)
        if br is None or br in leaves or not box or not vod["in_rect"](bounds,box):return None
        # An in-progress carousel scroll or an obscuring foreign card could
        # otherwise make a missing row look like a privacy success.
        if any(vod["belongs"](c,"name") and vod["visible"](c) and c.get("text") not in TITLES
               for c in br.iter("node")):return None
        leaves.append(br);boxes.append(box)
    boxes.sort()
    if (boxes[0][0]-bounds[0]>68 or
        any(a[2]>b[0] or abs(a[1]-b[1])>20 for a,b in zip(boxes,boxes[1:]))):return None
    width=max(x[2]-x[0] for x in boxes)
    # At least three known synthetic items fit in one unscrolled viewport.
    if width<32 or bounds[2]-bounds[0] < 3*width+20:return None
    # If any global duplicate exists outside the owned viewport, refuse it.
    if sorted(n.get("text") for n in nodes if vod["belongs"](n,"name") and vod["visible"](n)
              and n.get("text") in TITLES)!=sorted(names):return None
    return Read(frozenset(names),(whole,bounds,tuple(boxes)))
