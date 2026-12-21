"""P09 ordinary keys only; round-trip finite Android shape with verified window owner."""
from dataclasses import dataclass
import re
import time

UI="P09_MGMT_UI"
PIXEL="P09_MGMT_PIXEL"
PIXEL_PAIR="P09_MGMT_PIXEL_PAIR"
NAME="com.fongmi.android.tv"
RAIL=("next","prev","parse","player","fingmiXray","decoder","reset","replay","repeat","speed","scale","text","audio",
      "video","danmaku","edition","chapter","disc_menu","opening","ending")
TABS=("tabAppearance","tabTiming","tabDensity","tabDisplay")
DENS=("maxOnScreenSlider","scrollAreaSlider","scrollGapSlider","lineSpacingSlider","maxScrollLinesSlider","maxTopLinesSlider","maxBottomLinesSlider")
SHOW=("showScrollSwitch","showTopSwitch","showBottomSwitch","showReverseSwitch","showPositionedSwitch","showSubtitleSwitch","showSpecialSwitch")
IDS=frozenset((*RAIL,*TABS,*DENS,*SHOW,"progressLayout","control","action","episode","error","title","content","setting",
               "search","choose","recycler","tabGroup","heading","appearance","timing","density","display","maxTopLinesValue",
               "item","otherFocus"))
NUM=re.compile(r"(?:0|[1-9][0-9]{0,3})")
PID=re.compile(r"[1-9][0-9]{0,9}")
WIN=re.compile(r"[a-fA-F0-9]{1,16}")

class Stop(ValueError): pass
def need(x,code):
    if not x:raise Stop(code)
def inside(a,b):return a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]
def width(box):return box[2]-box[0]

@dataclass(frozen=True)
class Node:
    id:str
    at:tuple
    flag:int
    parent:int
    value:str
    def has(self,k):return self.flag&k==k

@dataclass(frozen=True)
class View:
    owner:tuple # same verified PID and WMS token, supplied by existing stock adapter
    kind:str
    focus:str
    visible:tuple
    active:str=""
    value:int|None=None
    toggle:bool|None=None
    @property
    def controls(self):return dict(self.visible)

def expect_packet(raw):
    if type(raw) is not str or not raw.startswith(UI+";") or len(raw)>5200 or "\n" in raw or "\r" in raw:
        return ()
    ls=raw.split(";")[1:]
    if not 1<=len(ls)<=96:return ()
    out=[]
    for i,line in enumerate(ls):
        p=line.split(",")
        if len(p)!=8:return ()
        parent,id,l,t,r,b,k,extra=p
        allowed={"title":{"_","SELECT"},"heading":{"SETTINGS"},"setting":{"_","GEAR"},
                 "maxTopLinesValue":{"_","AUTO","ONE"}}.get(id,{"_"})
        if id not in IDS or extra not in allowed or any(NUM.fullmatch(v) is None for v in (parent,l,t,r,b,k)):return ()
        parent,l,t,r,b,k=map(int,(parent,l,t,r,b,k))
        if not (0<=parent<=i and 0<=l<r<=4096 and 0<=t<b<=4096 and 0<=k<=63 and (not k&32 or k&16)):
            return ()
        out.append(Node(id,(l,t,r,b),k,parent,extra))
    return tuple(out)

def read(raw,owner):
    nodes=expect_packet(raw)
    if not nodes or type(owner) is not tuple or len(owner)!=2 or not all(type(v) is str for v in owner) or not (
        PID.fullmatch(owner[0]) and WIN.fullmatch(owner[1])):return None
    by={}
    for i,n in enumerate(nodes,1):by.setdefault(n.id,[]).append((i,n))
    def one(id):
        a=by.get(id,[]);return a[0] if len(a)==1 else (0,None)
    def below(child,parent):
        while child:
            if child==parent:return True
            child=nodes[child-1].parent
        return False
    def all_ids(order):
        return tuple((n,one(n)[1].at) for n in order if one(n)[1] is not None and one(n)[1].has(3))
    fs=tuple(n for n in nodes if n.has(8))
    if len(fs)>1 or fs and not fs[0].has(3):return None
    focus=fs[0].id if fs else ""
    if any(len(v)>1 for k,v in by.items() if k not in {"title","recycler","video"}):return None
    player,pnode=one("progressLayout")
    if pnode is not None:
        # 'video' can also be the track button inside 'action'.
        vids=[(i,n) for i,n in by.get("video",[]) if below(i,player) and width(n.at)>=240]
        if len(vids)!=1 or any(k in by for k in ("heading","tabGroup","episode","error")):return None
        vi,v=vids[0]
        if not inside(pnode.at,v.at) or v.at[3]-v.at[1]<135:return None
        c,control=one("control");a,action=one("action")
        full_focus=not fs or any(n is fs[0] and below(i,vi) for i,n in enumerate(nodes,1))
        if control is None and action is None and full_focus and not any(k in by for k in ("recycler","title","item")):
            return View(owner,"FULL","",(("frame",v.at),))
        if control is None or action is None or not below(c,vi) or not below(a,c) or not inside(control.at,action.at):return None
        row=[]
        for id in RAIL:
            block=[n for i,n in by.get(id,[]) if below(i,a)]
            if block and (len(block)!=1 or not block[0].has(7) or not inside(action.at,block[0].at)):return None
            if block:row.append((id,block[0].at))
        if focus not in dict(row) or "danmaku" not in dict(row) or any(
                a[2]>b[0] for (_,a),(_,b) in zip(row,row[1:])):return None
        return View(owner,"RAIL",focus,tuple(row))
    _,title=one("title");_,gear=one("setting")
    if title is not None and title.value=="SELECT" and gear is not None and gear.value=="GEAR" and gear.has(7):
        if any(k in by for k in ("tabGroup","heading","control")):return None
        headers=sorted(all_ids(("content","search","choose","setting")),key=lambda p:p[1][0])
        if any(a[2]>b[0] or min(a[3],b[3])<=max(a[1],b[1]) for (_,a),(_,b) in zip(headers,headers[1:])):return None
        item=one("item")[1];ri,rv=one("recycler")
        if item is not None:
            if not rv or not below(one("item")[0],ri) or not inside(rv.at,item.at) or item.at[1]<gear.at[3]:return None
            headers.append(("item",item.at))
        if focus not in dict(headers):return None
        return View(owner,"SELECT",focus,tuple(headers))
    gi,group=one("tabGroup")
    if group is None or one("heading")[1] is None or any(k in by for k in ("control","action","setting")):return None
    tab=all_ids(TABS)
    eligible=[one(k)[1] for k in TABS]
    if len(tab)!=4 or any(not below(one(k)[0],gi) or not inside(group.at,v.at) or not v.has(23) for k,v in zip(TABS,eligible,strict=True)):return None
    active=[v.id for v in eligible if v.has(32)]
    if len(active)!=1:return None
    pairs=[p[1] for p in tab]
    if any(width(b)<24 or (b[1],b[3])!=(pairs[0][1],pairs[0][3]) for b in pairs) or any(
            not (a[0]<b[0] and a[2]<b[2] and a[2]-b[0]<=6 and max(0,a[2]-b[0])*4<min(width(a),width(b)))
            for a,b in zip(pairs,pairs[1:])):return None
    reset=one("reset")[1]
    if reset is not None and (not reset.has(7) or reset.at[3]>group.at[1]):return None
    active=active[0]
    focusable=tab+((("reset",reset.at),) if reset is not None else ())
    target=one("maxTopLinesValue")[1];toggle=one("showTopSwitch")[1]
    if active=="tabDensity":
        controls=all_ids(DENS)
        if any(k in by for k in SHOW):return None
        if any(a[3]>b[1] for (_,a),(_,b) in zip(controls,controls[1:])):return None
        return View(owner,"SET",focus,focusable+controls,active,
                    {"AUTO":0,"ONE":1}.get(target.value) if target is not None else None)
    if active=="tabDisplay":
        controls=all_ids(SHOW)
        if any(k in by for k in DENS) or any(a[3]>b[1] for (_,a),(_,b) in zip(controls,controls[1:])):return None
        return View(owner,"SET",focus,focusable+controls,active,None,
                    toggle.has(32) if toggle is not None and toggle.has(23) else None)
    if any(k in by for k in (*DENS,*SHOW)):return None
    return View(owner,"SET",focus,focusable,active)

def step(view,want):
    role=view.focus
    if role==want:return None
    if view.kind=="RAIL" and role in RAIL and want=="danmaku":
        ids=[k for k,_ in view.visible]
        return linear(ids,role,want)
    if view.kind=="SELECT" and want=="setting":
        if role=="item":
            return ("DPAD_UP",frozenset(k for k,_ in view.visible if k!="item"))
        return linear([k for k,_ in view.visible if k!="item"],role,want)
    if view.kind!="SET":return None
    if want in TABS:
        if role=="reset":return "DPAD_DOWN",frozenset((view.active,))
        if role in TABS:return linear(TABS,role,want)
    chain=DENS if want=="maxTopLinesSlider" else SHOW if want=="showTopSwitch" else ()
    tab="tabDensity" if chain==DENS else "tabDisplay" if chain==SHOW else ""
    if not chain or view.active!=tab:return None
    if role==tab and chain[0] in view.controls:return "DPAD_DOWN",frozenset((chain[0],))
    if role in chain and 0<=chain.index(role)<chain.index(want) and role in view.controls:
        # In a NestedScrollView the next slider can initially be just out
        # of view. This navigation never mutates; exact new focus is required.
        return "DPAD_DOWN",frozenset((chain[chain.index(role)+1],))
    return None

def linear(ids,old,want):
    if old not in ids or want not in ids or old==want:return None
    i,j=ids.index(old),ids.index(want);d=1 if j>i else -1
    return ("DPAD_RIGHT" if d==1 else "DPAD_LEFT"),frozenset((ids[i+d],))

class Remote:
    def __init__(self,owner,ui,key,fullscreen,wait,*,deadline,clock=time.monotonic):
        self.owner,self.ui,self.key,self.fullscreen,self.wait=owner,ui,key,fullscreen,wait
        self.end,self.clock=deadline,clock
    def sample(self):
        need(self.end-self.clock()>4,"P09_MGMT_UI_DEADLINE")
        one=self.owner()
        if one is None:return None
        result=read(self.ui(),one)
        need(self.clock()<self.end,"P09_MGMT_UI_DEADLINE")
        return result if self.owner()==one else None
    def pair(self,p,reason):
        previous=None
        def poll():
            nonlocal previous
            v=self.sample()
            ready=v is not None and p(v)
            twice=ready and v==previous
            previous=v if ready else None
            return v if twice else None
        return self.wait(poll,reason,min(9.,max(.01,self.end-self.clock()-3)))
    def dispatch(self,v,key):
        need(self.sample()==v and self.owner()==v.owner and self.end-self.clock()>4,"P09_MGMT_UI_MOVED")
        need(key in ("MENU","DPAD_DOWN","DPAD_UP","DPAD_LEFT","DPAD_RIGHT","DPAD_CENTER","BACK"),"P09_MGMT_KEY_SCOPE")
        self.key(key)
    def go(self,start,want):
        v=start
        for _ in range(20):
            if v.focus==want and want in v.controls:return v
            planned=step(v,want)
            need(planned,"P09_MGMT_UI_NO_ROUTE")
            key,w=planned
            self.dispatch(v,key)
            v=self.pair(lambda x:x.owner==start.owner and x.kind==start.kind and x.focus in w,
                        "P09_MGMT_UI_FOCUS_NOT_MOVED")
        raise Stop("P09_MGMT_UI_STEP_CAP")
    def enter(self,owner,tab):
        v=self.pair(lambda x:x.owner==owner and x.kind in ("FULL","RAIL"),"P09_MGMT_VIDEO_SURFACE")
        if v.kind=="FULL":
            need(self.fullscreen() and self.owner()==owner,"P09_MGMT_VIDEO_NOT_FULLSCREEN")
            self.dispatch(v,"MENU")
            v=self.pair(lambda x:x.owner==owner and x.kind=="RAIL","P09_MGMT_RAIL_NOT_WITNESSED")
        self.dispatch(self.go(v,"danmaku"),"DPAD_CENTER")
        d=self.pair(lambda x:x.kind=="SELECT" and x.owner[0]==owner[0] and x.owner!=owner,"P09_MGMT_DOC_DIALOG")
        self.dispatch(self.go(d,"setting"),"DPAD_CENTER")
        s=self.pair(lambda x:x.kind=="SET" and x.owner[0]==owner[0] and x.owner not in (d.owner,owner),
                    "P09_MGMT_SETTING_DIALOG")
        # Simply focusing a tab switches the real Leanback panel. No additional click.
        s=self.go(s,tab)
        need(s.active==tab,"P09_MGMT_TAB_NOT_ACTIVE")
        return s
    def density(self,owner,before,want):
        v=self.go(self.enter(owner,"tabDensity"),"maxTopLinesSlider")
        need(v.value==before and before in (0,1) and want in (0,1),"P09_MGMT_DENSITY_BEFORE")
        if before!=want:
            self.dispatch(v,"DPAD_RIGHT" if want>before else "DPAD_LEFT")
            v=self.pair(lambda s:s.owner==v.owner and s.kind=="SET" and s.active==v.active and s.focus==v.focus
                        and dict(s.visible).get(v.focus)==dict(v.visible).get(v.focus) and s.value==want,
                        "P09_MGMT_DENSITY_AFTER")
        self.leave(owner,v)
    def top(self,owner,before,want):
        v=self.go(self.enter(owner,"tabDisplay"),"showTopSwitch")
        need(v.toggle is before and type(before) is bool and type(want) is bool,"P09_MGMT_SHOW_BEFORE")
        if before is not want:
            self.dispatch(v,"DPAD_CENTER")
            v=self.pair(lambda s:s.owner==v.owner and s.kind=="SET" and s.active==v.active and s.focus==v.focus
                        and dict(s.visible).get(v.focus)==dict(v.visible).get(v.focus) and s.toggle is want,
                        "P09_MGMT_SHOW_AFTER")
        self.leave(owner,v)
    def leave(self,owner,v):
        self.dispatch(v,"BACK")
        self.pair(lambda s:s.owner==owner and s.kind=="FULL","P09_MGMT_RETURN_TO_SAME_VIDEO")
        need(self.owner()==owner and self.fullscreen(),"P09_MGMT_RETURN_TO_SAME_VIDEO")
