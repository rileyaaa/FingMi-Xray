"""Stock TV category/filter navigation; a separately owned device adapter drives it."""
from dataclasses import dataclass
from pathlib import Path
import runpy
import time

W=runpy.run_path(str(Path(__file__).with_name("v02-filter-wire.py")))
PKG="com.fongmi.android.tv"
OPTION="V02 Blue"

def need(ok,reason):
    if not ok:raise ValueError(reason)

def uniq(items):
    items=tuple(items)
    return items[0] if len(items)==1 else None

def bounds(node):
    from re import fullmatch
    m=fullmatch(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]",node.get("bounds",""))
    if m is None:return None
    x,y,a,b=map(int,m.groups())
    return (x,y,a,b) if 0<=x<a<=4096 and 0<=y<b<=4096 else None

def inside(outer,inner):
    return outer and inner and outer[0]<=inner[0]<inner[2]<=outer[2] and outer[1]<=inner[1]<inner[3]<=outer[3]

def rid(node,key):
    return node.get("package")==PKG and node.get("enabled")=="true" and node.get("resource-id")==PKG+":id/"+key

def label(node,key,value):
    return rid(node,key) and node.get("text")==value

def text(node):
    return node.get("text","")

@dataclass(frozen=True)
class Panel:
    owner:tuple
    site:str
    pid:str
    identity:tuple
    card:str|None
    empty:bool
    option:bool|None
    focus:tuple|None

def pane(surface,pid,site,*,poster_labels):
    if surface is None or site not in (W["NORTH"],W["SOUTH"]):
        return None
    owner=surface.owner
    if (not isinstance(owner,tuple) or len(owner)!=3 or owner[1]!=PKG or
            owner[2].rsplit(".",1)[-1]!="VodActivity"):
        return None
    nodes=tuple(surface.nodes)
    pager=uniq(n for n in nodes if rid(n,"pager"))
    if pager is None:return None
    inside_pager=set(pager.iter("node"))
    header=uniq(n for n in nodes if n not in inside_pager and rid(n,"recycler"))
    if header is None:return None
    tab=uniq(n for n in header.iter("node") if label(n,"text",W["CAT"]))
    if tab is None or tab.get("focusable")!="true" or not inside(bounds(header),bounds(tab)):
        return None
    pane=uniq(n for n in inside_pager if n in nodes and rid(n,"progressLayout"))
    if pane is None or not inside(bounds(pager),bounds(pane)):return None
    inside_pane=set(pane.iter("node"))
    grid=uniq(n for n in inside_pane if n in nodes and rid(n,"recycler"))
    empty=uniq(n for n in inside_pane if n in nodes and rid(n,"text") and text(n) in poster_labels)
    if grid is not None:
        if empty is not None or not inside(bounds(pane),bounds(grid)):return None
        children=tuple(n for n in grid.iter("node") if n in nodes and n is not grid)
    else:
        if empty is None or not inside(bounds(pane),bounds(empty)):return None
        children=()
    cards=tuple(n for n in children if rid(n,"name"))
    if len(cards)>1 or cards and (
            text(cards[0]) not in {x[2] for x in W["CASES"].values() if x[2] is not None} or
            not inside(bounds(grid),bounds(cards[0]))):
        return None
    options=tuple(n for n in children if label(n,"text",OPTION))
    if len(options)>1:return None
    option=None
    if options:
        pick=options[0]
        if (site!=W["NORTH"] or not inside(bounds(grid),bounds(pick)) or
                pick.get("focusable")!="true" or pick.get("clickable")!="true" or
                pick.get("selected") not in ("true","false")):return None
        option=pick.get("selected")=="true"
    focused=[n for n in nodes if n.get("focused")=="true"]
    if len(focused)>1 or focused and (focused[0].get("package")!=PKG or bounds(focused[0]) is None):
        return None
    role=None if not focused else ("TAB",bounds(tab)) if focused[0] is tab else (
      ("OPTION",bounds(options[0])) if options and focused[0] is options[0] else ("OTHER",bounds(focused[0])))
    return Panel(owner,site,pid,(bounds(header),bounds(tab),bounds(pager),bounds(pane)),
                 text(cards[0]) if cards else None,empty is not None,option,role)


def focus_home_setting(d,vod):
    """Initial stock Home can lack a configured source. Pin the actual title,
    then identify focused items by the exact known FuncPresenter row roles."""
    owner=d.screen("HomeActivity")
    first=d.snapshot(PKG,"HomeActivity")
    title=vod["resource"](first.nodes,"title") if first and first.owner==owner else None
    need(title is not None and isinstance(title.get("text"),str),"V02_LOCAL_SETUP_HOME_TITLE")
    anchor=title.get("text")
    def read():
        now=d.snapshot(PKG,"HomeActivity")
        if not now or now.owner!=owner or d.owns(PKG,"HomeActivity")!=owner:return None
        return vod["home_state"](now.nodes,source=anchor)
    prior=d.wait(read,"V02_LOCAL_SETUP_HOME_MENU",12)
    need(prior==read() and "setting" in prior.roles,"V02_LOCAL_SETUP_HOME_MENU")
    original=(prior.surface,prior.roles)
    for _ in range(7):
        need(prior.focus in prior.roles or prior.focus=="title","V02_LOCAL_SETUP_HOME_FOCUS")
        if prior.focus=="setting":
            need(prior==read(),"V02_LOCAL_SETUP_HOME_CHANGED")
            return owner
        if prior.focus=="title":
            key,want="DPAD_DOWN",None
        else:
            i=prior.roles.index(prior.focus); j=prior.roles.index("setting")
            delta=1 if j>i else -1
            key,want=("DPAD_RIGHT" if delta>0 else "DPAD_LEFT"),prior.roles[i+delta]
        need(prior==read(),"V02_LOCAL_SETUP_HOME_CHANGED")
        d.key(owner,key)
        def landed():
            next=read()
            if next is None:return None
            # FocusHighlight can resize the named card on a real Leanback focus move.
            # Keep the outer row, ordered roles, and exact adjacent role; compare
            # card geometry across settled samples of the *same* focus, not two roles.
            need((next.surface,next.roles)==original,"V02_LOCAL_SETUP_HOME_CHANGED")
            return next if (next.focus in next.roles if want is None else next.focus==want) else None
        prior=d.wait(landed,"V02_LOCAL_SETUP_HOME_NO_PROGRESSION",7)
    raise ValueError("V02_LOCAL_SETUP_HOME_FOCUS_BOUND")

def site_choices(surface,old_owner):
    if (surface is None or surface.owner==old_owner or
            surface.owner[1:]!=old_owner[1:] or surface.owner[1]!=PKG or
            surface.owner[2].rsplit(".",1)[-1]!="HomeActivity"):
        return None
    nodes=tuple(surface.nodes)
    wanted=("V02 North","V02 South")
    # Home's normal MENU opens SiteDialog.create(), not its settings/action
    # variant. The action column is GONE, and grid mode cannot be enabled
    # for this two-site list. Use the unique, ordinary pair of list rows.
    grid=uniq(n for n in nodes if rid(n,"recycler"))
    if grid is None or any(rid(n,k) for n in nodes for k in
            ("action","mode","search","change","select","cancel")):return None
    parents={n:p for p in grid.iter("node") for n in p}
    actions=[]
    for name in wanted:
        title=uniq(k for k in grid.iter("node") if label(k,"text",name))
        if title not in nodes or not inside(bounds(grid),bounds(title)):return None
        cell=parents.get(title)
        if (cell not in nodes or parents.get(cell) is not grid or not inside(bounds(grid),bounds(cell)) or
                not inside(bounds(cell),bounds(title)) or cell.get("package")!=PKG or
                cell.get("enabled")!="true" or cell.get("focusable")!="true" or cell.get("clickable")!="true"):
            return None
        actions.append((name,cell))
    if {n for n in grid if n in nodes} != {cell for _,cell in actions}:return None
    if actions[0][1] is actions[1][1]:return None
    focus=uniq(n for n in nodes if n.get("focused")=="true")
    current=next((label for label,n in actions if n is focus),None)
    if current is None:return None
    first,second=(bounds(n) for _,n in actions)
    if min(first[2],second[2])<=max(first[0],second[0]) or first[3]>second[1]:return None
    # The two fixture sources are appended in order; this is one column.
    return surface.owner,tuple((name,bounds(cell)) for name,cell in actions),current

def exact_neighbor(s,want):
    positions=dict(s[1]);a=positions[s[2]];b=positions[want]
    if max(a[0],b[0])<min(a[2],b[2]):
        return "DPAD_DOWN" if b[1]>=a[3] else "DPAD_UP" if a[1]>=b[3] else None
    return None

class Normal:
    """Use an already-attested stock package. No adb install, app ops, or direct state edits."""
    def __init__(self,driver,vod,journal,deadline):
        self.d,self.v,self.j,self.deadline=driver,vod,journal,deadline
        self.site=None
        self.catalog=None
    def within(self,needed=0):
        need(time.monotonic()+needed<self.deadline,"V02_LOCAL_ACTIVE_DEADLINE")
    def observed(self):
        self.within()
        a=self.d.snapshot(PKG,"VodActivity")
        self.within()
        if a is None or a.owner!=self.catalog or self.d.owns(PKG,"VodActivity")!=self.catalog:
            return None
        return pane(a,self.d.pid,self.site,poster_labels=self.v["EMPTY_CATEGORY"])
    def read(self,pred,reason):
        def ready():
            actual=self.observed()
            return actual if actual is not None and pred(actual) else None
        a=self.d.wait(ready,reason,9)
        b=ready()
        need(a is not None and b==a,reason)
        return a
    def candidate(self,p,role):
        if role=="TAB":
            return lambda n:label(n,"text",W["CAT"]) and bounds(n)==p.identity[1]
        need(role=="OPTION" and p.option is not None,"V02_LOCAL_OPTION_UNKNOWN")
        return lambda n: label(n,"text",OPTION)
    def select(self,p,role):
        self.within(25)
        need(self.observed()==p,"V02_LOCAL_PANEL_CHANGED")
        self.d.click(self.candidate(p,role),cls="VodActivity",anchor=self.catalog)
    def focus_tab(self):
        p=self.read(lambda x:x.option is not None,"V02_LOCAL_FILTER_WITHOUT_TAB")
        if p.focus is not None and p.focus[0]=="TAB":return p
        need(p.focus is not None and p.focus[0]=="OPTION","V02_LOCAL_UP_ANCHOR")
        self.within(25)
        need(self.observed()==p,"V02_LOCAL_PANEL_CHANGED")
        self.d.key(self.catalog,"DPAD_UP")
        return self.read(lambda x:x.option==p.option and x.focus is not None and x.focus[0]=="TAB",
                         "V02_LOCAL_TAB_FOCUS_UNWITNESSED")
    def receipt(self,token,option,reason):
        site,_,card=W["CASES"][token[1]]
        def right(p):return p.site==site and p.card==card and p.empty==(card is None) and p.option is option
        # Finish the owned response before either observation starts, not just before taking its timestamp.
        self.d.wait(lambda:self.j.ready(token),reason,7)
        early=time.monotonic_ns()
        a=self.read(right,reason)
        x=self.j.view(a.pid,a.owner[0],"VodActivity",a.site,W["CAT"],a.card,a.empty,early)
        later=time.monotonic_ns()
        b=self.read(right,reason)
        y=self.j.view(b.pid,b.owner[0],"VodActivity",b.site,W["CAT"],b.card,b.empty,later)
        need(a==b and self.j.verify(token,x,y),reason)
    def _site_name(self,site):return "V02 North" if site==W["NORTH"] else "V02 South"
    def home(self,site):
        own=self.d.screen("HomeActivity")
        def verify():
            self.within()
            need(self.d.owns(PKG,"HomeActivity")==own,"V02_LOCAL_HOME_OWNER")
        def home_frame():
            verify()
            snap=self.d.snapshot(PKG,"HomeActivity")
            val=self.v["home_state"](snap.nodes,source=self._site_name(site)) if snap and snap.owner==own else None
            verify()
            return val
        return own,verify,home_frame
    def enter(self,site,step):
        _,verify,home_frame=self.home(site)
        self.v["acquire_home_vod"](self.d.tv,home_frame,verify,lambda _step:None)
        verify()
        self.site=site
        mark=self.j.arm(step)
        self.v["dpad_key"](self.d.tv,"DPAD_CENTER","V02_LOCAL_CATALOG_KEY")
        self.catalog=self.d.screen("VodActivity")
        return mark
    def change_site(self,site):
        self.within(35)
        self.d.back(self.catalog)
        home=self.d.screen("HomeActivity")
        need(self.d.owns(PKG,"HomeActivity")==home,"V02_LOCAL_HOME_OWNER")
        self.v["dpad_key"](self.d.tv,"MENU","V02_LOCAL_SITE_MENU_KEY")
        def choices():
            self.within()
            sample=self.d.snapshot(PKG,None)
            picked=site_choices(sample,home)
            return picked if picked and self.d.owns(PKG)==picked[0] else None
        first=self.d.wait(choices,"V02_LOCAL_SITE_DIALOG_UNWITNESSED",10)
        need(choices()==first,"V02_LOCAL_SITE_DIALOG_CHANGED")
        target=self._site_name(site)
        if first[2]!=target:
            key=exact_neighbor(first,target)
            need(key is not None,"V02_LOCAL_SITE_DIALOG_DIRECTION")
            self.d.key(first[0],key)
            def moved():
                after=choices()
                if after is None:return None
                need(after[:2]==first[:2],"V02_LOCAL_SITE_DIALOG_CHANGED")
                return after if after[2]==target else None
            selected=self.d.wait(moved,"V02_LOCAL_SITE_DIALOG_NO_PROGRESSION",7)
            need(choices()==selected,"V02_LOCAL_SITE_DIALOG_CHANGED")
        self.d.key(first[0],"DPAD_CENTER")
        to,_,check=self.home(site)
        need(to==home and self.d.wait(check,"V02_LOCAL_NEW_SOURCE_UNWITNESSED",12),
             "V02_LOCAL_NEW_SOURCE_UNWITNESSED")
    def test(self,report):
        self.within(300)
        north,south=W["NORTH"],W["SOUTH"]
        a=self.enter(north,"INITIAL_EMPTY")
        self.receipt(a,None,"V02_LOCAL_INITIAL_EMPTY_UNWITNESSED");report(a[1])
        panel=self.read(lambda p:p.empty and p.option is None,"V02_LOCAL_INITIAL_CATEGORY_OWNER")
        self.select(panel,"TAB")
        panel=self.read(lambda p:p.option is False and p.card is None,"V02_LOCAL_EMPTY_FILTER_UNREACHABLE")
        b=self.j.arm("FILTER_BLUE")
        self.select(panel,"OPTION")
        self.receipt(b,True,"V02_LOCAL_FILTER_RESULT_UNWITNESSED");report(b[1])
        up=self.focus_tab()
        time.sleep(.57)  # production CustomTypeView's normal first 500 ms focus settle
        need(self.observed()==up,"V02_LOCAL_BEFORE_REFRESH_FOCUS_CHANGED")
        c=self.j.arm("REFRESH_BLUE")
        self.d.key(self.catalog,"DPAD_UP")
        self.receipt(c,True,"V02_LOCAL_REFRESH_UNWITNESSED");report(c[1])
        panel=self.read(lambda p:p.option is True,"V02_LOCAL_FILTER_SELECTION_LOST")
        d=self.j.arm("CLEAR_FILTER")
        self.select(panel,"OPTION")
        self.read(lambda p:p.option is False and p.card is None,"V02_LOCAL_CLEAR_UNWITNESSED")
        self.d.back(self.catalog)
        self.receipt(d,None,"V02_LOCAL_RESET_EMPTY_UNWITNESSED");report(d[1])
        self.change_site(south)
        e=self.enter(south,"CHANGE_SITE")
        self.receipt(e,None,"V02_LOCAL_NEW_SOURCE_CATEGORY_UNWITNESSED");report(e[1])
        self.d.back(self.catalog)
        home,_,inspect=self.home(south)
        need(self.d.wait(inspect,"V02_LOCAL_NORMAL_EXIT_UNWITNESSED",8) and
             self.d.owns(PKG,"HomeActivity")==home,"V02_LOCAL_NORMAL_EXIT_UNWITNESSED")
        report("NORMAL_EXIT")
        return True
