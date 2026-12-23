"""Ordinary Android TV adapter for the same-address fixture; no shell DB/input bypass."""
import re
from pathlib import Path
from runpy import run_path
import time

P=Path(__file__).resolve().parent
A=globals().get("DEPOT_TYPES") or run_path(str(P/"fixture.py"))
E=run_path(str(P/"stock-source.py"))
PKG=E["PACKAGE"]
def require(ok,tag):
    if not ok:raise ValueError("DEPOT_TV_DEVICE_"+tag)
def tag(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{6,24}",value) is not None

class Stock:
    def __init__(self,driver,modules,ledger,identity,*,clock=time.monotonic,sleep=time.sleep,cut):
        self.d,self.m,self.l,self.identity=driver,modules,ledger,identity
        self.clock,self.sleep,self.cut=clock,sleep,cut
        self.s=E["StockSource"](driver,modules["import"],ledger,identity,clock=clock,cut=cut)
        self.source=self.s.source
        self.site="FongMi-Xray";self.live_win=None
    def check(self):
        require(self.identity() is True and self.clock()+2.<self.cut,"OWNER_OR_DEADLINE")
        return int(self.s.pid())
    def home(self):
        pid=self.check();outer=self.d.screen("HomeActivity")
        require(tag(outer[0]),"HOME_WINDOW")
        def title():
            p=self.d.snapshot(PKG,"HomeActivity")
            if p is None:return None
            require(p.owner==outer and self.check()==pid,"HOME_OWNER_CHANGED")
            v=self.m["vod"]["resource"](p.nodes,"title")
            if v is None or v.get("enabled")!="true" or v.get("text") not in ("FongMi-Xray",A["V"]):return None
            return A["Home"](pid,outer[0],v.get("text"))
        found=self.d.wait(title,"DEPOT_TV_DEVICE_HOME_TITLE",18.)
        require(found==title(),"HOME_TITLE_CHANGED")
        self.site=found.site
        return found
    def card(self,label):
        require(label==A["TITLE"] and self.site==A["V"] and self.l.current in (1,2),"CARD_SCOPE")
        if self.clock()+130.<self.cut:
            return self.owned_vod_card(label)
        raise ValueError("DEPOT_TV_DEVICE_CARD_ADMISSION")
    def owned_vod_card(self,label):
        pid=self.check()
        owner=self.d.screen("HomeActivity")
        vod=self.m["vod"]
        def verify_home():
            require(self.d.owns(PKG,"HomeActivity")==owner and self.s.pid()==str(pid),"CARD_OWNER_CHANGED")
        def sample():
            verify_home()
            ui=self.d.snapshot(PKG,"HomeActivity")
            if ui is None:return None
            require(ui.owner==owner,"CARD_OWNER_CHANGED")
            verify_home()
            title=vod["resource"](ui.nodes,"title");grid=vod["resource"](ui.nodes,"recycler")
            if title is None or grid is None or title.get("text")!=self.site or title.get("enabled")!="true":
                return None
            pick=vod["scoped_pick"](grid,"name",{label},(vod["bounds"](title),))
            shape=pick.shape if pick is not None and pick.owner.get("focusable")=="true" else None
            count=sum(n.get("resource-id")==PKG+":id/name" and n.get("text")==label and
                      vod["visible"](n) for n in ui.nodes)
            require(count==(1 if shape is not None else 0),"HOME_CARD_AMBIGUOUS")
            menu=vod["home_state"](ui.nodes,source=self.site)
            return (shape,menu) if shape is not None or menu is not None else None
        first=self.d.wait(sample,"DEPOT_TV_DEVICE_HOME_OR_MENU_UNWITNESSED",18.)
        if first[0] is not None:
            self.sleep(.25)
            return first==sample() and self.check()==pid
        self.l.category_key_fence() # never navigate if a pre-existing result could win
        def browse_menu():
            pair=sample()
            return pair[1] if pair is not None and pair[0] is None else None
        vod["acquire_home_vod"]({**self.d.tv,"wait":self.d.wait},browse_menu,verify_home,lambda _:None)
        final=browse_menu()
        require(final is not None and final.focus=="vod" and browse_menu()==final,"VOD_CARD_MENU_FOCUS")
        require(self.clock()+32.<self.cut,"VOD_CARD_ACTION_DEADLINE")
        verify_home()
        marks=[]
        def fence():
            verify_home()
            marks.append(self.l.category_key_fence())
        require(self.d.next_action is None and not self.d.next_long,"VOD_CARD_KEY_BUSY")
        self.d.next_action=fence
        try:self.d.key(owner,"DPAD_CENTER")
        finally:self.d.next_action=None
        require(len(marks)==1,"VOD_CARD_NO_ACTION")
        category=self.d.screen("VodActivity")
        require(tag(category[0]) and category!=owner and self.s.pid()==str(pid),"VOD_CARD_WINDOW")
        def inside():
            require(self.d.owns(PKG,"VodActivity")==category and self.s.pid()==str(pid),"VOD_CARD_OWNER")
            ui=self.d.snapshot(PKG,"VodActivity")
            if ui is None:return None
            require(ui.owner==category and self.d.owns(PKG,"VodActivity")==category and self.s.pid()==str(pid),
                    "VOD_CARD_OWNER")
            if self.l.full("category",self.l.current,marks[0],self.clock()) is None:return None
            result,shape=vod["category_card"](ui.nodes,category=A["TYPE"],show=label)
            return shape if result=="READY" else None
        mounted=self.d.wait(inside,"DEPOT_TV_DEVICE_VOD_CARD_UNWITNESSED",18.)
        require(inside()==mounted and self.check()==pid and self.clock()+9.<self.cut,"VOD_CARD_CHANGED")
        self.d.back(category)
        self.d.wait(lambda:self.d.owns(PKG,"HomeActivity")==owner and self.s.pid()==str(pid),
                    "DEPOT_TV_DEVICE_VOD_CARD_RETURN",10.)
        return self.check()==pid
    def open_live(self,arm):
        pid=self.check();outer=self.d.screen("HomeActivity")
        def read():
            s=self.d.snapshot(PKG,"HomeActivity")
            if s is None:return None
            require(s.owner==outer and self.check()==pid,"LIVE_MENU_OWNER")
            return self.m["vod"]["home_state"](s.nodes,source=self.site)
        before=self.d.wait(read,"DEPOT_TV_DEVICE_LIVE_MENU",15.)
        require(before==read() and "live" in before.roles,"LIVE_MENU_STABLE")
        anchor=before
        for _ in range(len(anchor.roles)+1):
            require(self.clock()+18.<self.cut and self.check()==pid and read()==before,"LIVE_INPUT_OWNER")
            if before.focus=="live":
                require(self.d.next_action is None and not self.d.next_long,"LIVE_PRESS_BUSY")
                self.d.next_action=arm
                try:
                    self.d.key(outer,"DPAD_CENTER")
                    require(self.d.next_action is None,"LIVE_KEY_NOT_WITNESSED")
                finally:self.d.next_action=None
                return
            if before.focus=="title":
                key,allowed="DPAD_DOWN",before.roles
            else:
                require(before.focus in before.roles,"LIVE_INPUT_FOCUS")
                pos=before.roles.index(before.focus);goal=before.roles.index("live")
                off=1 if pos<goal else -1
                key,allowed=("DPAD_RIGHT" if off>0 else "DPAD_LEFT"),(before.roles[pos+off],)
            self.d.key(outer,key)
            def step():
                q=read()
                if q is None:return None
                require(q.surface==anchor.surface and q.roles==anchor.roles,"LIVE_MENU_CHANGED")
                return q if q.focus in allowed and q.focus!=before.focus else None
            before=self.d.wait(step,"DEPOT_TV_DEVICE_LIVE_FOCUS_TRANSITION",14.)
        raise ValueError("DEPOT_TV_DEVICE_LIVE_NAV_LIMIT")
    def live(self,expected):
        require(expected==A["L"] and self.live_win is None and self.l.current in (0,2),"LIVE_NAME_OR_EPOCH")
        pid=self.check();clock=self.clock;marks=[]
        def arm():
            require(not marks and self.check()==pid,"LIVE_ACTIVATION")
            marks.append(clock())
        self.open_live(arm);require(len(marks)==1,"LIVE_ACTIVATION_CLOCK")
        win=self.d.screen("LiveActivity")
        require(tag(win[0]) and self.check()==pid,"LIVE_WINDOW")
        self.live_win=win
        first=None
        def get():
            nonlocal first
            t=clock()
            require(self.d.owns(PKG,"LiveActivity")==win and self.check()==pid,"LIVE_WINDOW_CHANGED")
            raw=self.d.sh("dumpsys","media_session",timeout=4)
            require(self.d.owns(PKG,"LiveActivity")==win and self.check()==pid,"LIVE_OWNER_CHANGED")
            m=self.l.full("movie",self.l.current,marks[0],t)
            if m is None or not self.m["import"]["valid_dump"](raw):return None
            s=self.m["media"]["_parse_scoped"](raw,expected)
            if not (s.owner is not None and s.owner[0]==pid and s.owner[2]==0 and s.active is True
                    and s.title=="TITLE_MATCH" and s.status=="PLAYING" and s.speed==1.
                    and type(s.position) is int and type(s.updated) is int and s.record_tag):
                return None
            r=A["Play"](pid,win[0],"owned"+str(pid),t,expected,s.updated,s.position)
            if first is None:
                first=(s,r)
                return None
            require(s.record_tag==first[0].record_tag and s.owner==first[0].owner,"LIVE_SESSION_CHANGED")
            if self.m["media"]["publication_pair"](first[0],s,t-first[1].at)!="POSITION_ADVANCED":return None
            return first[1],r
        return marks[0], self.d.wait(get,"DEPOT_TV_DEVICE_LIVE_CLOCK",40.)
    def release(self,pid):
        require(self.live_win is not None and self.check()==pid,"EXIT_ORIGIN")
        self.d.exit_live(self.live_win) # normal Back only, never a forced substitute
        def home_win():
            now=self.d.owns(PKG,"HomeActivity")
            return now[0] if now is not None else None
        proven=self.m["release"]["read_pair"](shell=self.d.sh,home=home_win,gone=self.m["session"]["complete_stack_absent"],
             pid=pid,cut=min(self.cut,self.clock()+11.),evidence=self.m["evidence"],clock=self.clock,sleep=self.sleep)
        self.live_win=None
        return type(proven) is tuple and len(proven)==2
    def cold_home(self):
        require(self.live_win is None and self.l.current==2,"COLD_SCOPE")
        old=self.check()
        launch=self.d.reopen() # existing owned stop/normal Launcher process recreation helper
        require(self.check()!=old,"COLD_PID")
        return launch,self.home()
