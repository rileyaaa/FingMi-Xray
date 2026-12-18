"""Fixed two-site favorite evidence, without reading or changing the app DB."""
from contextlib import contextmanager
from dataclasses import dataclass
import http.server
import socket
import threading
import time


SITES={"north": ("atlas-north","Atlas North TV"),"south": ("atlas-south","Atlas South TV")}
RAW_ID="atlas-series"
CONFIG="/atlas-pair-source.json"
KINDS=("home","category","category_poster","detail","search")


def encode(spelling, kind):
    if spelling not in SITES or kind not in KINDS:
        raise ValueError("KEEP_SITE_ROUTE_KIND")
    return spelling+":"+kind


class SiteJournal:
    def __init__(self,vod,clock=time.monotonic):
        self.clock=clock
        self.vod=vod
        self.sites={key:vod["Journal"](clock=clock) for key in SITES}
        self.lock=threading.Lock()
        self.started={}
        self.completed={}
        self.sequence=0

    def start_catalog(self,kind,begin):
        site,_,event=kind.partition(":")
        if site in self.sites:
            self.sites[site].start_catalog(event,begin)
            if event in ("detail","home"):
                with self.lock:
                    self.sequence+=1
                    self.started[kind]=self.sequence

    def start_media(self,kind,begin):
        site,_,event=kind.partition(":")
        if site in self.sites:self.sites[site].start_media(event,begin)

    def complete(self,kind,begin):
        site,_,event=kind.partition(":")
        if site in self.sites:
            self.sites[site].complete(event,begin)
        if event in ("detail","home") or kind=="config":
            with self.lock:
                self.sequence+=1
                self.completed[kind]=(begin,self.sequence)

    def complete_media_file(self,kind,begin):
        site,_,event=kind.partition(":")
        if site in self.sites:self.sites[site].complete_media_file(event,begin)

    def config_received(self):
        with self.lock:return "config" in self.completed

    def mark(self):
        with self.lock:
            return self.clock(),self.sequence

    def exact_after(self,site,what,gate):
        """One new completed target with no competing start (even incomplete)."""
        key=encode(site,what)
        other=next(iter(SITES.keys()-{site}))
        competing=encode(other,what)
        instant,sequence=gate
        with self.lock:
            actual=self.completed.get(key)
            if actual is None:return False
            begin,finish=actual
            return (begin>instant and self.started.get(key,-1)>sequence and finish>sequence
                    and self.started.get(competing,-1)<=sequence)


class Pair:
    def __init__(self,vod,origin,mp4,mkv):
        standard=vod["Fixture"](origin,mp4,mkv,vod["synthetic_poster"]())
        self.origin=origin
        self.standard=standard
        self.config=vod["wire"]({"sites":[{"key":key,"name":name,"type":1,
            "api":origin+"/"+spelling+vod["API"],"searchable":1,"quickSearch":1}
            for spelling,(key,name) in SITES.items()]})
        if standard.entry["vod_id"]!=RAW_ID:
            raise ValueError("KEEP_SITE_BASE_ID")

    def route(self,path):
        if path==CONFIG:return "config","application/json",self.config,False
        if not isinstance(path,str) or not path.startswith("/") or len(path)>512:return None
        prefix,separator,remainder=path[1:].partition("/")
        if not separator or prefix not in SITES:return None
        result=self.standard.route("/"+remainder)
        if result is None or result[0]=="config":return None
        kind,mime,data,bounded=result
        if mime=="application/json":
            # Only provenance of this generated fixture varies; the display
            # title and raw content id are intentionally identical.
            before=(self.origin+"/").encode("ascii")
            after=(self.origin+"/"+prefix+"/").encode("ascii")
            data=data.replace(before,after)
        return prefix+":"+kind,mime,data,bounded


@contextmanager
def server(vod,tv,mp4,mkv):
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as s:
        origin=f"http://127.0.0.1:{s.server_port}"
        s.fixture=Pair(vod,origin,mp4,mkv)
        s.journal=SiteJournal(vod)
        port=f"tcp:{s.server_port}"
        adb=tv["adb"]
        req=tv["require"]
        def mappings():
            got=adb("reverse","--list",timeout=5)
            return [row[-1] for line in got.splitlines() if len(row:=line.split())>=2 and row[-2]==port]
        req(mappings()==[],"TV_KEEP_SITE_PORT_PREEXISTING")
        try:
            adb("reverse","--no-rebind",port,port,timeout=5)
            req(mappings()==[port],"TV_KEEP_SITE_PORT_UNWITNESSED")
            worker=threading.Thread(target=s.serve_forever,kwargs={"poll_interval":0.1},daemon=True)
            worker.start()
            try:
                yield origin,s.journal
            finally:
                s.shutdown()
                worker.join(timeout=2)
        finally:
            live=mappings()
            if live==[port]:
                adb("reverse","--remove",port,timeout=5,check=False)
                req(mappings()==[],"TV_KEEP_SITE_PORT_NOT_CLEARED")
            else:
                req(live==[],"TV_KEEP_SITE_PORT_OWNER_CHANGED")


@dataclass(frozen=True)
class Rows:
    shape: tuple
    focus: str|None


def rows(vod,nodes,want,*,mode):
    """No single title, click, selected flag or synthetic body alone is proof."""
    if mode not in ("sites","keep") or not want or set(want)-SITES.keys():return None
    if mode=="sites" and set(want)!=SITES.keys():return None
    grid=vod["resource"](nodes,"recycler")
    if grid is None:return None
    ids="text" if mode=="sites" else "site"
    values=[n for n in grid.iter("node") if vod["belongs"](n,ids) and vod["visible"](n)]
    if sorted(n.get("text") or "" for n in values)!=sorted(SITES[key][1] for key in want):return None
    if mode=="keep":
        names=[n for n in grid.iter("node") if vod["belongs"](n,"name") and vod["visible"](n)]
        if len(names)!=len(want) or any(n.get("text")!=vod["SHOW"] for n in names):return None
    found=[]
    unique=[]
    focus=[]
    for key in sorted(want):
        got=vod["scoped_pick"](grid,ids,{SITES[key][1]},(key,))
        if got is None or got.owner.get("focusable")!="true" or any(got.owner is old for old in unique):
            return None
        if mode=="keep":
            inside=list(got.owner.iter("node"))
            title=vod["exact_text"](inside,"name",{vod["SHOW"]})
            if (title is None or not vod["in_rect"](vod["bounds"](got.owner),vod["bounds"](title))
                    or any(vod["belongs"](n,"delete") and vod["visible"](n) for n in inside)):return None
        if got.owner.get("focused")=="true":focus.append(key)
        unique.append(got.owner)
        found.append(got.shape)
    if len(focus)>1:return None
    return Rows(tuple(found),focus[0] if focus else None)


def same_keep_layout(before,after):
    """Allow the real focused card's scale animation, never a reordered grid."""
    if not before or not after or len(before.shape)!=len(after.shape):return False
    for old,new in zip(before.shape,after.shape):
        key,label,grid,box,_=old
        other,text,viewport,replacement,_=new
        if (key,label,grid)!=(other,text,viewport):return False
        for axis in (0,1):
            shorter=min(box[axis+2]-box[axis],replacement[axis+2]-replacement[axis])
            shifted=abs(box[axis]+box[axis+2]-replacement[axis]-replacement[axis+2])
            if shorter<=0 or shifted*6>shorter:return False
    return True


def keep_direction(state,target):
    # Fixture has at most two cards. Only choose an axis with clear alignment.
    boxes={key:box for key,_,_,box,_ in state.shape}
    if len(boxes)!=2 or state.focus not in boxes or target not in boxes:return None
    start,want=boxes[state.focus],boxes[target]
    x,y=(want[i]+want[i+2]-start[i]-start[i+2] for i in (0,1))
    widths=[box[2]-box[0] for box in (start,want)]
    heights=[box[3]-box[1] for box in (start,want)]
    widths,heights=min(widths),min(heights)
    if min(widths,heights)<=0:return None
    if abs(y)*3<=heights and abs(x)>=widths:
        return "DPAD_RIGHT" if x>0 else "DPAD_LEFT"
    if abs(x)*3<=widths and abs(y)>=heights:
        return "DPAD_DOWN" if y>0 else "DPAD_UP"
    return None


def next_move(before,after,want):
    if before is None or after is None or before.shape!=after.shape or after.focus!=want:
        return False
    return before.focus!=want


def confirm_move(tv,vod,pid,menu,read,want,before_activate):
    """One normal arrow if needed; one normal select only after two samples."""
    stop,req,wait=tv["Stop"],tv["require"],tv["wait"]
    readback=lambda:read(pid,menu)
    before=wait(lambda: (current if (current:=readback()) is not None and current.focus in SITES else None),
                "TV_KEEP_SITE_PICKER_UNWITNESSED",9)
    req(before==readback(),"TV_KEEP_SITE_PICKER_CHANGED")
    if before.focus!=want:
        vod["dpad_key"](tv,"DPAD_DOWN" if want=="south" else "DPAD_UP","TV_KEEP_SITE_ARROW_UNACKNOWLEDGED")
        match=lambda: (current if next_move(before,(current:=readback()),want) else None)
        final=wait(match,"TV_KEEP_SITE_FOCUS_DID_NOT_MOVE",8)
        if match()!=final:raise stop("TV_KEEP_SITE_FOCUS_CHANGED")
    else:
        final=before
    req(readback()==final,"TV_KEEP_SITE_OWNER_CHANGED")
    gate=before_activate()
    vod["dpad_key"](tv,"DPAD_CENTER","TV_KEEP_SITE_CONFIRM_UNACKNOWLEDGED")
    return gate


class CollectionRun:
    def __init__(self,tv,vod,keep,journal,controls):
        import re
        self.tv,self.vod,self.keep,self.journal,self.controls=tv,vod,keep,journal,controls
        self.req,self.wait,self.shell=tv["require"],tv["wait"],tv["shell"]
        self.pkg=vod["PKG"]
        self.pat=re.compile(r"^[ \t]*mCurrentFocus=Window\{([0-9a-fA-F]{1,16}) u0 "+
            re.escape(self.pkg)+r"/(?:(?:"+re.escape(self.pkg)+r")?\.ui\.activity\.)KeepActivity\}[ \t]*$")
        self.valid_pid=lambda pid: isinstance(pid,str) and re.fullmatch(r"[1-9][0-9]{0,9}",pid) is not None

    def window(self,activity):
        if activity!="KeepActivity":return self.vod["current_window"](self.tv,activity)
        lines=[s for s in self.shell("dumpsys","window").splitlines() if s.lstrip().startswith("mCurrentFocus=")]
        hit=self.pat.fullmatch(lines[0]) if len(lines)==1 else None
        return hit[1] if hit is not None else None

    def screen(self,pid,activity,window,observe):
        self.require_owner(pid,activity,window)
        evidence=observe(self.tv["ui"]())
        self.require_owner(pid,activity,window)
        return evidence

    def read_twice(self,func,reason):
        target=self.wait(func,reason,12)
        self.req(func()==target,"TV_KEEP_SITE_READ_CHANGED")
        return target

    def require_owner(self,pid,activity,window):
        self.req(window and self.window(activity)==window and self.shell("pidof",self.pkg)==pid,
                 "TV_KEEP_SITE_OWNER_CHANGED")

    def wait_window(self,pid,activity,*,not_window=None,reason="TV_KEEP_SITE_WINDOW_NOT_OPEN"):
        return self.wait(lambda:(window if (window:=self.window(activity)) and window!=not_window
                                  and self.shell("pidof",self.pkg)==pid else None),reason,12)

    def dispatch(self,pid,activity,window,key):
        self.require_owner(pid,activity,window)
        self.vod["dpad_key"](self.tv,key,"TV_KEEP_SITE_KEY_UNACKNOWLEDGED")

    def home(self,pid,window,site):
        return self.screen(pid,"HomeActivity",window,lambda nodes:self.vod["home_state"](nodes,source=SITES[site][1]))

    def enter_config(self,origin):
        self.tv["settings"]()
        self.tv["open_option"]("vod")
        entry=self.tv["playlist_entry"]("KEEP_SITE_BEFORE_INPUT")
        addr=origin+CONFIG
        empty={"","Please enter the config…","請輸入配置…","请输入配置…"}
        self.req(entry.get("text","") in empty,"TV_KEEP_SITE_APP_NOT_FRESH")
        self.tv["tap"](entry)
        self.shell("input","text","h")
        self.shell("input","text",addr[7:])
        self.req(self.tv["playlist_entry"]("KEEP_SITE_AFTER_INPUT").get("text")==addr,
                 "TV_KEEP_SITE_CONFIG_NOT_ENTERED")
        self.tv["open_option"]("positive")
        self.wait(self.journal.config_received,"TV_KEEP_SITE_CONFIG_NOT_SERVED",12)
        self.tv["key"]("BACK")
        self.wait(lambda:self.tv["focus"]("HomeActivity") and self.journal.sites["north"].has("home"),
                  "TV_KEEP_SITE_INITIAL_HOME_NOT_READY",15)
        pid=self.shell("pidof",self.pkg)
        self.req(self.valid_pid(pid),"TV_KEEP_SITE_PID_UNWITNESSED")
        window=self.wait_window(pid,"HomeActivity")
        self.read_twice(lambda:self.home(pid,window,"north"),"TV_KEEP_SITE_NORTH_TITLE_UNWITNESSED")
        return pid,window

    def change_site(self,pid,home,old,new):
        self.read_twice(lambda:self.home(pid,home,old),"TV_KEEP_SITE_OLD_TITLE_UNWITNESSED")
        self.dispatch(pid,"HomeActivity",home,"MENU")
        menu=self.wait_window(pid,"HomeActivity",not_window=home)
        read=lambda p,w:self.screen(p,"HomeActivity",w,lambda nodes: rows(self.vod,nodes,SITES,mode="sites"))
        def before_activate():
            self.require_owner(pid,"HomeActivity",menu)
            return self.journal.mark()
        gate=confirm_move(self.tv,self.vod,pid,menu,read,new,before_activate)
        self.wait(lambda:self.window("HomeActivity")==home and self.shell("pidof",self.pkg)==pid,
                  "TV_KEEP_SITE_DID_NOT_RETURN_HOME",12)
        self.wait(lambda:self.journal.exact_after(new,"home",gate),"TV_KEEP_SITE_NO_FRESH_HOME_BODY",14)
        self.read_twice(lambda:self.home(pid,home,new),"TV_KEEP_SITE_NEW_TITLE_UNWITNESSED")
        self.req(self.journal.exact_after(new,"home",gate),"TV_KEEP_SITE_COMPETING_HOME")
        return home

    def normal_back(self,pid,start,window,target):
        self.dispatch(pid,start,window,"BACK")
        return self.wait_window(pid,target)

    def favorite(self,pid,detail,was_saved):
        # This exact existing helper has already been proven in the stock
        # single-site case. It observes the state before and after its one
        # normal UI click; do not depend on a legacy dump of a running preview.
        self.require_owner(pid,"VideoActivity",detail)
        mode="KP_REMOVE" if was_saved else "KP_ADD"
        self.req(self.controls(mode,timeout=8),"TV_KEEP_SITE_TOGGLE_NOT_COMMITTED")
        self.require_owner(pid,"VideoActivity",detail)

    def add(self,pid,window,which):
        self.read_twice(lambda:self.home(pid,window,which),"TV_KEEP_SITE_ADD_SOURCE_UNWITNESSED")
        gate=self.journal.mark()
        result=self.vod["catalog_navigation"](self.tv,self.journal.sites[which],lambda _:None,source=SITES[which][1])
        self.req(pid==result.pid and self.journal.exact_after(which,"detail",gate),"TV_KEEP_SITE_ADD_DETAIL_WRONG_ROUTE")
        self.favorite(pid,result.window,False)
        gallery=self.normal_back(pid,"VideoActivity",result.window,"VodActivity")
        return self.normal_back(pid,"VodActivity",gallery,"HomeActivity")

    def open_keep(self,pid,window,site):
        read=lambda:self.home(pid,window,site)
        state=self.read_twice(read,"TV_KEEP_SITE_HOME_CONTROLS_UNWITNESSED")
        menu_id=self.keep["home_menu_identity"](state)
        self.req(menu_id and "keep" in state.roles,"TV_KEEP_SITE_HOME_HAS_NO_KEEP")
        for _ in range(7):
            self.req(self.keep["home_menu_identity"](state)==menu_id,"TV_KEEP_SITE_HOME_MENU_CHANGED")
            if state.focus=="keep":
                self.req(read()==state,"TV_KEEP_SITE_HOME_FOCUS_CHANGED")
                self.dispatch(pid,"HomeActivity",window,"DPAD_CENTER")
                return self.wait_window(pid,"KeepActivity")
            if state.focus=="title":
                want,key=frozenset(state.roles),"DPAD_DOWN"
            else:
                self.req(state.focus in state.roles,"TV_KEEP_SITE_HOME_FOCUS_UNKNOWN")
                i,j=state.roles.index(state.focus),state.roles.index("keep")
                want,key={state.roles[i+(1 if i<j else -1)]},"DPAD_RIGHT" if i<j else "DPAD_LEFT"
            self.dispatch(pid,"HomeActivity",window,key)
            state=self.wait(self.keep["observe_home_move"](read,menu_id,want),"TV_KEEP_SITE_HOME_FOCUS_DID_NOT_MOVE",10)
        raise self.tv["Stop"]("TV_KEEP_SITE_HOME_MOVEMENT_LIMIT")

    def restart(self,previous,site):
        status=self.shell("am","force-stop",self.pkg,timeout=8,check=False)
        self.req(status.returncode==0 and not status.stdout.strip(),"TV_KEEP_SITE_STOP_UNACKNOWLEDGED")
        self.wait(lambda:not self.shell("pidof",self.pkg,timeout=5,check=False).stdout.strip(),
                  "TV_KEEP_SITE_PROCESS_NOT_GONE",8)
        pid=self.tv["start"]()
        self.req(self.valid_pid(pid) and previous!=pid,"TV_KEEP_SITE_NEW_PROCESS_UNWITNESSED")
        token=self.wait_window(pid,"HomeActivity")
        self.read_twice(lambda:self.home(pid,token,site),"TV_KEEP_SITE_RESTART_TITLE_UNWITNESSED")
        return pid,token

    def cards(self,pid,window,want):
        read=lambda nodes:rows(self.vod,nodes,want,mode="keep")
        return self.read_twice(lambda:self.screen(pid,"KeepActivity",window,read),"TV_KEEP_SITE_CARDS_UNWITNESSED")

    def open_exact(self,pid,window,want,target):
        read=lambda:self.screen(pid,"KeepActivity",window,lambda nodes:rows(self.vod,nodes,want,mode="keep"))
        initial=self.read_twice(read,"TV_KEEP_SITE_EXACT_CARD_UNWITNESSED")
        self.req(target in want,"TV_KEEP_SITE_TARGET_UNAVAILABLE")

        def focused(expected):
            sample=read()
            return (sample if same_keep_layout(initial,sample) and sample.focus in want and
                    (expected is None or sample.focus==expected) else None)

        selected=initial
        if selected.focus is None:
            # The source editor uses touch. The first ordinary key can leave
            # touch mode; it must never activate or guess a card.
            self.dispatch(pid,"KeepActivity",window,"TAB")
            selected=self.read_twice(lambda:focused(None),"TV_KEEP_SITE_GRID_FOCUS_UNWITNESSED")

        if selected.focus!=target:
            arrow=keep_direction(selected,target)
            self.req(arrow is not None,"TV_KEEP_SITE_GRID_DIRECTION_UNWITNESSED")
            self.req(read()==selected,"TV_KEEP_SITE_GRID_FOCUS_CHANGED")
            self.dispatch(pid,"KeepActivity",window,arrow)
            selected=self.read_twice(lambda:focused(target),"TV_KEEP_SITE_GRID_MOVE_UNWITNESSED")

        self.req(selected.focus==target and read()==selected,"TV_KEEP_SITE_GRID_FOCUS_CHANGED")
        gate=self.journal.mark()
        self.dispatch(pid,"KeepActivity",window,"DPAD_CENTER")
        detail=self.wait_window(pid,"VideoActivity",not_window=window,reason="TV_KEEP_SITE_CARD_WINDOW_DID_NOT_CHANGE")
        self.wait(lambda:self.journal.exact_after(target,"detail",gate),"TV_KEEP_SITE_CARD_WRONG_DETAIL_BODY",15)
        self.req(self.journal.exact_after(target,"detail",gate),"TV_KEEP_SITE_COMPETING_DETAIL")
        self.require_owner(pid,"VideoActivity",detail)
        return detail


def exercise(tv,vod,keep,mp4,mkv,report,controls):
    with server(vod,tv,mp4,mkv) as (origin,journal):
        flow=CollectionRun(tv,vod,keep,journal,controls)
        pid,home=flow.enter_config(origin)
        home=flow.add(pid,home,"north")
        home=flow.change_site(pid,home,"north","south")
        home=flow.add(pid,home,"south")
        pane=flow.open_keep(pid,home,"south")
        flow.cards(pid,pane,SITES)
        report("TWO_SAME_NAME_CARDS_SEPARATE_SITES")
        pid,home=flow.restart(pid,"south")
        pane=flow.open_keep(pid,home,"south")
        flow.cards(pid,pane,SITES)
        report("TWO_SITE_CARDS_AFTER_RESTART")
        detail=flow.open_exact(pid,pane,SITES,"north")
        report("NORTH_CARD_OPENED_ONLY_NORTH")
        flow.favorite(pid,detail,True)
        pane=flow.normal_back(pid,"VideoActivity",detail,"KeepActivity")
        flow.cards(pid,pane,{"south"})
        pid,home=flow.restart(pid,"south")
        pane=flow.open_keep(pid,home,"south")
        flow.cards(pid,pane,{"south"})
        detail=flow.open_exact(pid,pane,{"south"},"south")
        pane=flow.normal_back(pid,"VideoActivity",detail,"KeepActivity")
        flow.normal_back(pid,"KeepActivity",pane,"HomeActivity")
        report("NORTH_REMOVAL_DID_NOT_DELETE_SOUTH")
    return True


def run(tv,vod,keep,mp4,mkv,report,*,controls,finish_at,version):
    req=tv["require"]
    req(type(finish_at) is float and 200<=finish_at-time.monotonic()<=295,"TV_KEEP_SITE_BUDGET")
    req({name for _,name in socket.if_nameindex()}=={"lo"},"TV_KEEP_SITE_WRONG_NAMESPACE")
    receipt=tv.get("REPORT")
    req(receipt is not None and callable(controls) and type(version) is int,"TV_KEEP_SITE_WRONG_SCOPE")
    state=receipt.load()
    row=state["tests"].get("arm64-v8a",{})
    req(state["identity"]==receipt.who and receipt.who["attempt"]=="1" and
        state["v"]==version and state["phase"]=="ANDROID_READY" and row.get("install")=="VERIFIED" and
        row["cases"].get("V06_SITE")=="STARTED","TV_KEEP_SITE_WRONG_SCOPE")

    def left():
        n=finish_at-time.monotonic()
        req(n>=.5,"TV_KEEP_SITE_BUDGET")
        return n
    raw=tv
    def shell(*args,timeout=20,**kwargs):
        value=raw["shell"](*args,timeout=min(timeout,left()),**kwargs)
        left()
        return value
    def wait(fn,label,seconds=20):
        cutoff=min(time.monotonic()+seconds,finish_at)
        def guarded():
            value=fn()
            req(time.monotonic()<=cutoff,label)
            return value
        return raw["wait"](guarded,label,min(seconds,left()))
    return exercise({**raw,"shell":shell,"wait":wait},vod,keep,mp4,mkv,report,controls)
