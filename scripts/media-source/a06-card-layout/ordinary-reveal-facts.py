"""Offline two-focus proposition for stock A06 clipped cards, not wired to CI."""
from dataclasses import dataclass
from pathlib import Path
from runpy import run_path
from xml.etree import ElementTree as E

D=Path(__file__).resolve().parent
F=run_path(str(D/"card-layout-facts.py"))
PKG=F["PKG"]
LABELS=F["TITLES"]
CAPTION=(("History","Recommend","Setting"),("最近觀看","更新推薦","設定"),
         ("最近观看","更新推荐","设置"))
MENUS=(("Vod","Live","Search","Keep","Connect","Setting"),
       ("點播","直播","搜尋","收藏","連線","設定"),
       ("点播","直播","搜索","收藏","连接","设置"))

def need(ok,reason):
    if not ok:raise ValueError("A06_REVEAL_"+reason)

@dataclass(frozen=True)
class Frame:
    owner:tuple
    source_receipt:tuple
    viewport:tuple
    at:float
    xml:str

@dataclass(frozen=True)
class CardWitness:
    index:int
    dims:tuple
    sampled:tuple

@dataclass(frozen=True)
class RevealEvidence:
    owner:tuple
    source_receipt:tuple
    viewport:tuple
    armed_at:float
    returned_at:float
    cards:tuple

def parse(frame):
    need(type(frame) is Frame and type(frame.xml) is str and len(frame.xml)<=120000 and "<!" not in frame.xml,"XML")
    try:x=E.fromstring(frame.xml)
    except E.ParseError:raise ValueError("A06_REVEAL_XML") from None
    nodes=list(x.iter("node"))
    need(x.tag=="hierarchy" and len(x)==1 and 8<=len(nodes)<=1100 and
         all(n.get("package")==PKG for n in nodes),"ROOT")
    root=x[0];screen,dpi=frame.viewport
    need(F["bounds"](root)==(0,0,*screen) and frame.viewport==((1920,1080),320),"VIEWPORT")
    parent={n:k for k in nodes for n in k if n.tag=="node"}
    def role(name):
        return one((n for n in nodes if F["rid"](n,name) and F["active"](n)),"ROLE")
    grid=role("recycler")
    need(grid.get("class")=="androidx.leanback.widget.VerticalGridView","GRID")
    focus=one((n for n in nodes if n.get("focused")=="true" and F["active"](n)),"FOCUS")
    return nodes,parent,role,root,grid,focus

def one(values,reason):
    a=tuple(values);need(len(a)==1,reason)
    return a[0]

def in_leanback_row(child,grid,parent):
    # ListRowPresenter owns a ListRowView around its HorizontalGridView.
    # The API may expose their platform bases, but never follow arbitrary
    # interactive or foreign ancestors.
    v=parent.get(child)
    if v is grid:return F["inside"](F["bounds"](grid),F["bounds"](child))
    for _ in range(3):
        if (v is None or not F["active"](v) or v.get("class") not in
              ("androidx.leanback.widget.ListRowView","androidx.leanback.widget.RowContainerView",
               "android.widget.LinearLayout","android.widget.FrameLayout") or
             v.get("clickable")=="true" or v.get("focusable")=="true" or
             not F["inside"](F["bounds"](v),F["bounds"](child))):return False
        child,v=v,parent.get(v)
        if v is grid:return F["inside"](F["bounds"](grid),F["bounds"](child))
    return False

def home(frame,*,clipped,header_route=False):
    nodes,parent,role,root,grid,focus=parse(frame)
    title,toolbar=role("title"),role("toolbar")
    need(parent.get(title) is toolbar and title.get("text")=="Atlas card size","SOURCE_TITLE")
    # Test starts and finishes at the owned function row. Focus may return to
    # a different genuinely labelled function; it must never be a player.
    items=[n.get("text") for n in focus if F["rid"](n,"text") and F["active"](n)]
    menu=parent.get(focus)
    need(len(items)==1 and menu is not None and in_leanback_row(menu,grid,parent)
         and menu.get("class")=="androidx.leanback.widget.HorizontalGridView"
         and focus.get("focusable")==focus.get("clickable")=="true","HOME_FOCUS")
    names=tuple(one((n.get("text") for n in child if F["rid"](n,"text") and F["active"](n)),
                    "FUNCTION_LABEL") for child in menu)
    locale=one((i for i,z in enumerate(MENUS) if names in (z,z[:1]+z[2:])),"FUNCTION_SET")
    need(items[0] in names,"FUNCTION_FOCUS")
    if not clipped:return names,items[0]
    h,r,setting=CAPTION[locale]
    need(items[0]==setting,"START_SETTING_FOCUS")
    head=one((n for n in grid if F["rid"](n,"text") and F["active"](n) and n.get("text")==r),"RECOMMEND_HEADER")
    hist=one((n for n in grid if F["rid"](n,"text") and F["active"](n) and n.get("text")==h),"HISTORY_HEADER")
    gb=F["bounds"](grid);rb=F["bounds"](head)
    need(F["inside"](gb,rb) and F["inside"](gb,F["bounds"](hist)) and
         F["bounds"](menu)[3]<F["bounds"](hist)[1]<F["bounds"](hist)[3]<rb[1],"ROW_ORDER")
    need(not any(F["rid"](n,"name") and F["active"](n) and n.get("text") in LABELS
                 for n in nodes),"TARGET_ALREADY_VISIBLE")
    # Conservative lower bound: even with zero row spacing and no caption
    # padding, the next card image bottom would be outside the viewport.
    # Do not infer clipping merely from a missing title or an AndroidX guess.
    expected=F["design"](*frame.viewport,3)[1]
    if header_route is not True:
        need(rb[3]+expected>=gb[3],"CLIP_NOT_PROVEN")
        return names,items[0],rb
    # Separate hypothesis, not a clip witness: an exact stock Home navigation
    # anchor with empty history/recommendation shells permits one non-activating
    # Down. Unknown/incomplete controls, even invisible history labels, are
    # not allowed to masquerade as the target. Success still requires both
    # actual sizes on distinct nonfocused cards after the supplied ordinary key.
    need(rb[3]+expected<gb[3],"HEADER_ROUTE_CLIP")
    passive_classes=("android.widget.TextView","com.google.android.material.textview.MaterialTextView")
    need(all(n.get("class") in passive_classes and len(n)==0 and
             n.get("focusable")==n.get("clickable")==n.get("focused")=="false" for n in (hist,head)),
         "HEADER_ROUTE_ROLE")
    branch=menu
    while parent.get(branch) is not grid:
        branch=parent[branch]  # in_leanback_row() has already verified the bounded path.
    need(tuple(grid)==(branch,hist,head),"HEADER_ROUTE_ROWS")
    in_menu=set(menu.iter("node"))
    # The root grid may be focusable as a container, but must not own focus
    # (already independently proved to be the Settings function cell).
    need(not any(n is not grid and F["active"](n) and
        (n.get("focused")=="true" or n.get("focusable")=="true" or n.get("clickable")=="true")
        for n in nodes if n not in in_menu),"HEADER_ROUTE_OBSCURED")
    return names,items[0],(F["bounds"](menu),F["bounds"](hist),rb,gb)

def opposite_card(frame):
    nodes,parent,role,_root,grid,focus=parse(frame)
    need(not any((F["rid"](n,"title") or F["rid"](n,"toolbar")) and F["active"](n) for n in nodes),
         "TOOLBAR_NOT_RETIRED_IN_CARD_ROW")
    pair=[]
    for label in LABELS:
        text=one((n for n in nodes if F["rid"](n,"name") and F["active"](n) and n.get("text")==label),"CARD_LABEL")
        card=parent.get(text)
        need(card is not None and card.get("focusable")==card.get("clickable")=="true" and F["active"](card),"CARD_CONTROL")
        row=parent.get(card)
        need(row is not None and in_leanback_row(row,grid,parent) and row.get("class")==
             "androidx.leanback.widget.HorizontalGridView" and F["active"](row),"CARD_ROW")
        pair.append((row,card,text))
    need(pair[0][0] is pair[1][0] and pair[0][1] is not pair[1][1] and
         F["bounds"](pair[0][1])[0]<F["bounds"](pair[1][1])[0],"CARD_ORDER")
    i=one((j for j,row in enumerate(pair) if focus is row[1]),"CARD_FOCUS")
    row,card,text=pair[1-i]
    image=one((n for n in card if F["rid"](n,"image") and F["active"](n)),"IMAGE")
    c,b,t=map(F["bounds"],(card,image,text))
    dims=(b[2]-b[0],b[3]-b[1])
    w,h=F["design"](*frame.viewport,3)
    need(image.get("class") in ("android.widget.ImageView","com.google.android.material.imageview.ShapeableImageView")
        and F["inside"](F["bounds"](row),c) and F["inside"](c,b) and F["inside"](c,t)
        and b[0]==c[0] and b[2]==c[2] and b[3]<=t[1]
        and abs(dims[0]-w)<=1 and abs(dims[1]-h)<=1,"UNFOCUSED_DIMENSIONS")
    return i,(dims,c,b,t)

def contrast(driver,*,owner,source_receipt,deadline,header_route=False):
    """Driver is disposable, foreground/receipt verified; no Android wiring supplied."""
    need(driver.scope=="A06_WARM_EXTRA_SYNTHETIC" and type(owner) is tuple and
        len(owner)==2 and F["WINDOW"].fullmatch(owner[0]) and F["PID"].fullmatch(owner[1]) and
        type(source_receipt) is tuple and source_receipt and
        type(deadline) is float and 50<=deadline-driver.now()<=85,"SCOPE")
    prior=driver.now()
    def read():
        nonlocal prior
        x=driver.read(deadline=deadline)
        now=driver.now()
        need(type(x) is Frame and x.owner==owner and x.source_receipt==source_receipt
             and prior<x.at<=now<deadline and x.viewport==((1920,1080),320),"OWNER_CLOCK")
        prior=x.at
        return x
    def key(k):
        need(k in ("DPAD_DOWN","DPAD_LEFT","DPAD_RIGHT","DPAD_UP") and
             driver.now()<deadline and driver.live_owner()==owner and
             driver.live_receipt()==source_receipt,"KEY_SCOPE")
        need(driver.key(owner,k) is True,"KEY_NOT_ACKNOWLEDGED")
    def stable_opposite(expected=None):
        a=read();x=opposite_card(a)
        b=read();y=opposite_card(b)
        need(x==y and .18<=b.at-a.at<=3.4 and (expected is None or x[0]==expected),"UNFOCUSED_PAIR")
        focus,geometry=x
        return focus,CardWitness(1-focus,geometry[0],(a.at,b.at))
    first=read()
    opening=home(first,clipped=True,header_route=header_route)
    need(home(read(),clipped=True,header_route=header_route)==opening,"HOME_ANCHOR_CHANGED")
    key("DPAD_DOWN")
    i,a=stable_opposite()
    key("DPAD_RIGHT" if i==0 else "DPAD_LEFT")
    j,b=stable_opposite(1-i)
    key("DPAD_UP")
    returned=home(read(),clipped=False)
    last=read()
    need(returned[0]==opening[0] and home(last,clipped=False)==returned,"RETURN_ANCHOR")
    cards=(a,b) if i==1 else (b,a)
    return RevealEvidence(owner,source_receipt,first.viewport,first.at,last.at,cards)

def witness(result):
    need(type(result) is RevealEvidence and type(result.cards) is tuple and
         len(result.cards)==2 and result.viewport==((1920,1080),320),"EVIDENCE")
    for i,c in enumerate(result.cards):
        need(type(c) is CardWitness and c.index==i and type(c.sampled) is tuple and
             len(c.sampled)==2 and result.armed_at<c.sampled[0]<c.sampled[1]<result.returned_at and
             .18<=c.sampled[1]-c.sampled[0]<=3.4 and
             type(c.dims) is tuple and len(c.dims)==2 and
             all(type(v) is int and abs(v-e)<=1 for v,e in zip(c.dims,F["design"](*result.viewport,3))),
             "CARD_EVIDENCE")
    x,y=sorted((c.sampled for c in result.cards))
    need(x[1]<y[0],"CARD_WITNESS_OVERLAP")
    return tuple(c.dims for c in result.cards)
