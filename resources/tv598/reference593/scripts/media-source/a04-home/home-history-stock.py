"""Ordinary TV source, first-play and release adapter for the A04 fixtures only.

No Android startup, source export, history mutation or coordinate activation.
The outer approved lane still has to attest the installed APK and private helper,
bind the one synthetic server, and cap all shell/control invocations.
"""
from dataclasses import dataclass
import math
import re
import time

PKG="com.fongmi.android.tv"
CONFIG="/atlas-source.json"
SITE="Atlas Home Focus 593"
MOVIES=("Atlas Watched North","Atlas Watched South")
MODE={MOVIES[0]:"A04_DETAIL_NORTH",MOVIES[1]:"A04_DETAIL_SOUTH"}
FIRST="Atlas Episode One"
PRISTINE={"","Please enter the config…","請輸入配置…","请输入配置…"}

def must(ok,code):
    if not ok:raise ValueError(code)

def check(ok,name):
    must(ok,"A04_SEED_"+name)

@dataclass(frozen=True)
class Ready:
    home:tuple
    owned_pid:str

class Normal:
    def __init__(self,tv,vod,category,progress,history,proof,release,service,driver,controls,*,cut,clock=time.monotonic):
        self.tv,self.v,self.cat,self.prog,self.hist,self.p,self.release,self.service=tv,vod,category,progress,history,proof,release,service
        self.driver,self.controls,self.cut,self.clock=driver,controls,cut,clock
        self.snapshot_note="READ_UNCLASSIFIED"
        check(type(cut) is float and math.isfinite(cut) and 360.<=cut-clock()<=1120.,"DEADLINE")
        self.pid=tv["shell"]("pidof",PKG,timeout=3)
        check(type(self.pid) is str and re.fullmatch(r"[1-9][0-9]{0,9}",self.pid) is not None
              and driver.pid==self.pid,"STOCK_OWNER")

    def left(self,seconds):
        check(type(seconds) in (int,float) and 0<seconds and self.cut-self.clock()>seconds,"ACTIVE_CUTOFF")

    def own(self,owner,kind):
        return (type(owner) is tuple and len(owner)==3 and owner[1]==PKG and
                owner[2] in (".ui.activity."+kind,PKG+".ui.activity."+kind) and
                self.driver.owns(PKG,kind)==owner)

    def ready(self,kind):
        self.left(10.)
        w=self.driver.screen(kind)
        check(self.own(w,kind),"WINDOW_OWNER")
        return w

    def snap(self,owner,kind):
        self.left(12.)
        self.snapshot_note="OWNER_BEFORE_UNWITNESSED"
        if not self.own(owner,kind):return None
        shot=self.driver.snapshot(PKG,kind)
        if shot is None:
            self.snapshot_note=getattr(self.driver,"latest_observation","READ_UNCLASSIFIED")
            return None
        self.snapshot_note="OWNER_CAPTURE_REPLACED"
        if shot.owner!=owner:return None
        self.snapshot_note="OWNER_AFTER_UNWITNESSED"
        if not self.own(owner,kind):return None
        self.snapshot_note="CURRENT"
        return shot

    def stable(self,reader,code,seconds=12.):
        self.left(seconds)
        seen=None
        def pair():
            nonlocal seen
            a=reader()
            if a is not None and a==seen and self.clock()<self.cut:return a
            seen=a
            return None
        return self.tv["wait"](pair,"A04_SEED_"+code,seconds)

    def key(self,owner,key,kind):
        self.left(4.)
        check(self.own(owner,kind) and key in ("DPAD_LEFT","DPAD_RIGHT","DPAD_UP","DPAD_DOWN","DPAD_CENTER","BACK"),
              "INPUT_OWNER")
        self.driver.key(owner,key)

    def menu(self,home,source,role,*,activate):
        check(role in ("setting","vod") and type(activate) is bool,"MENU_ROLE")
        def read():
            s=self.snap(home,"HomeActivity")
            return self.v["home_state"](s.nodes,source=source) if s is not None else None
        current=self.stable(read,"HOME_FUNCTIONS")
        check(role in current.roles,"HOME_REQUIRED_FUNCTION")
        version=(current.surface,current.roles)
        for _ in range(7):
            check(read()==current,"HOME_FUNCTIONS_CHANGED")
            if current.focus==role:
                if activate:self.key(home,"DPAD_CENTER","HomeActivity")
                return
            if current.focus=="title":
                next_key="DPAD_DOWN";choices=current.roles
            else:
                check(current.focus in current.roles,"HOME_FOCUS")
                old,want=map(current.roles.index,(current.focus,role))
                sign=1 if want>old else -1
                next_key="DPAD_RIGHT" if sign==1 else "DPAD_LEFT"
                choices=(current.roles[old+sign],)
            self.key(home,next_key,"HomeActivity")
            def moved():
                state=read()
                if state is None:return None
                check((state.surface,state.roles)==version,"HOME_FUNCTIONS_CHANGED")
                return state if state.focus in choices else None
            current=self.stable(moved,"HOME_FOCUS_NOT_MOVED")
        raise ValueError("A04_SEED_HOME_NAVIGATION_LIMIT")

    def setup(self,origin,journal):
        match=re.fullmatch(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})",origin) if type(origin) is str else None
        check(match is not None and int(match[1])<=65535,"CONFIG_SCOPE")
        address=origin+CONFIG
        initial=self.ready("HomeActivity")
        self.menu(initial,"FongMi-Xray","setting",activate=True)
        settings=self.ready("SettingActivity")
        self.driver.click(lambda n:self.v["belongs"](n,"vod"),cls="SettingActivity",anchor=settings)
        def editor(expect):
            now=self.driver.owns(PKG,"SettingActivity")
            if now is None or now==settings:return None
            s=self.snap(now,"SettingActivity")
            if s is None:return None
            n=self.v["one"](x for x in s.nodes if self.v["belongs"](x,"text") and x.get("class")=="android.widget.EditText")
            if n is None or n.get("text","") not in expect or n.get("focused")!="true" or self.v["resource"](s.nodes,"positive") is None:
                return None
            return now,self.v["bounds"](n),n.get("text","")
        shell=self.tv["shell"]
        start=self.stable(lambda:editor(PRISTINE),"SOURCE_PRISTINE_EDITOR")
        check(self.own(start[0],"SettingActivity") and start[1] is not None,"SOURCE_EDITOR_OWNER")
        self.left(5.)
        shell("input","text","h",timeout=4)
        prefix=self.stable(lambda:editor({"http://"}),"SOURCE_SCHEME")
        check(prefix[:2]==start[:2] and self.own(prefix[0],"SettingActivity"),"SOURCE_EDITOR_OWNER")
        self.left(5.)
        shell("input","text",address[7:],timeout=4)
        typed=self.stable(lambda:editor({address}),"SOURCE_EXACT_URL")
        check(typed[:2]==start[:2] and editor({address})==typed,"SOURCE_EDITOR_OWNER")
        g=journal.gate("config")
        self.driver.click(lambda n:self.v["belongs"](n,"positive"),cls="SettingActivity",anchor=start[0])
        def configured():
            s=self.snap(settings,"SettingActivity")
            n=self.v["resource"](s.nodes,"vodUrl") if s else None
            return settings if n is not None and n.get("text") in (SITE,address) and journal.follows("config",g) else None
        self.stable(configured,"SOURCE_SETTINGS_SELECTED")
        self.key(settings,"BACK","SettingActivity")
        home=self.ready("HomeActivity")
        check(home==initial,"HOME_WAS_REPLACED")
        self.menu(home,SITE,"vod",activate=False)
        return Ready(home,self.pid)

    def detail(self,owner,title,kind):
        check(title in MODE and kind=="VideoActivity" and self.own(owner,kind),"DETAIL_SCOPE")
        def control(request,*,timeout):
            check(request=="VOD_DETAIL","DETAIL_CONTROL")
            self.left(timeout+1.)
            return self.controls(MODE[title],timeout=timeout)
        d=self.v["DetailOwner"](self.pid,owner[0])
        return self.v["direct_detail"](self.tv,d,control)

    def play(self,ready,journal,title,*,first):
        check(isinstance(ready,Ready) and ready.owned_pid==self.pid and title in MOVIES and type(first) is bool,
              "PLAY_SCOPE")
        catalog_start=journal.gate("category") if first else None
        self.menu(ready.home,SITE,"vod",activate=True)
        catalog=self.ready("VodActivity")
        if first:
            self.tv["wait"](lambda:catalog if self.own(catalog,"VodActivity") and journal.follows("category",catalog_start) else None,
                            "A04_SEED_CATEGORY_FRESH_BODY",15)
        def category():
            shot=self.snap(catalog,"VodActivity")
            return ((self.pid,*catalog),shot.nodes) if shot is not None else None
        media_gate=self.cat["select"](self.v,category,
                lambda owner,key:self.key(owner[1:],key,"VodActivity"),
                self.tv["wait"],must,
                self.pid,title,lambda:journal.gate("detail-atlas-"+("north" if title==MOVIES[0] else "south")),
                deadline=self.cut,clock=self.clock)
        video=self.ready("VideoActivity")
        inspect,detail_key=self.detail(video,title,"VideoActivity")
        if not self.stable(lambda:True if self.fullscreen(video) else inspect(),"PLAY_ENTRY_SURFACE"):
            raise ValueError("A04_SEED_PLAY_ENTRY_SURFACE")
        if not self.fullscreen(video):
            view=self.stable(inspect,"OWNED_DETAIL")
            self.v["prime_detail"](self.tv,view,inspect,detail_key,lambda _:None)
            self.v["choose_dpad"]({**self.tv,"key":detail_key},inspect,"episode",{FIRST})
            detail_key("DPAD_CENTER")
        self.stable(lambda:video if self.fullscreen(video) else None,"OWNED_FULL_PLAYER")
        owner=(self.pid,*video)
        result=self.prog["advance"](self.p,journal,owner,title,media_gate,media_gate,
                    lambda:owner if self.own(video,"VideoActivity") else None,
                    lambda:self.tv["shell"]("dumpsys","media_session",timeout=4),
                    self.tv["wait"],must,
                    deadline=self.cut,clock=self.clock)
        check(result is not None and result.active is True,"PLAY_PROGRESS")
        return catalog,video,inspect

    def fullscreen(self,video):
        if not self.own(video,"VideoActivity"):return False
        self.left(7.)
        ok=self.controls("OWNED_FULLSCREEN",timeout=5)
        check(self.own(video,"VideoActivity"),"PLAY_OWNER_CHANGED")
        return bool(ok)

    def exit(self,ready,catalog,video,inspect):
        self.stable(lambda:video if self.fullscreen(video) else None,"EXIT_FULL_PLAYER")
        self.key(video,"BACK","VideoActivity")
        self.stable(inspect,"EXIT_NORMAL_DETAIL")
        self.key(video,"BACK","VideoActivity")
        check(self.ready("VodActivity")==catalog,"EXIT_CATALOG_OWNER")
        self.key(catalog,"BACK","VodActivity")
        check(self.ready("HomeActivity")==ready.home,"EXIT_HOME_OWNER")
        first_absence=None
        def absence():
            nonlocal first_absence
            check(self.own(ready.home,"HomeActivity"),"EXIT_HOME_OWNER")
            self.left(7.)
            media=self.tv["shell"]("dumpsys","media_session",timeout=3)
            check(self.own(ready.home,"HomeActivity"),"EXIT_HOME_OWNER")
            if not self.release["complete_stack_absent"](media,0):
                first_absence=None
                return None
            srv=self.tv["shell"]("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=3)
            check(self.own(ready.home,"HomeActivity"),"EXIT_HOME_OWNER")
            if self.service(srv)!="SERVICE_NOT_LISTED":
                first_absence=None
                return None
            now=self.clock()
            if first_absence is None or now-first_absence>9.:
                first_absence=now
                return None
            return ("COMPLETE_ABSENT",) if now-first_absence>=.5 else None
        self.left(14.)
        self.tv["wait"](absence,"A04_SEED_EXIT_SESSION_AND_SERVICE_RELEASE",14.)

    def run(self,origin,journal,report):
        check(callable(report),"REPORT_SCOPE")
        ready=self.setup(origin,journal)
        for i,title in enumerate(reversed(MOVIES)):
            catalog,video,inspect=self.play(ready,journal,title,first=i==0)
            self.exit(ready,catalog,video,inspect)
        check(self.own(ready.home,"HomeActivity"),"HOME_SEEDED_OWNER")
        print("A04_HOME_SEEDS_PLAY_AND_RELEASE_WITNESSED")
        self.menu(ready.home,SITE,"vod",activate=False)
        def home():
            s=self.snap(ready.home,"HomeActivity")
            return ((self.pid,*ready.home),s.nodes) if s else None
        def long_ok():
            self.left(6.)
            check(self.own(ready.home,"HomeActivity"),"LONG_OK_OWNER")
            sent=self.controls("A04_HISTORY_HELD_OK",timeout=5)
            check(self.own(ready.home,"HomeActivity"),"HOLD_RETURN_OWNER")
            return sent is True
        def observation(stage,code):
            if stage=="KEY" and code in self.hist["KEY_ACKS"]:
                print("A04_HOME_DISPATCH_ONLY",code,flush=True)
            elif stage in self.hist["SNAPSHOT_STAGES"] and code in self.hist["READ_REFUSALS"]:
                print("A04_HOME_READ_REFUSAL",stage,code,flush=True)
        return self.hist["run"](self.v,home,lambda key:self.key(ready.home,key,"HomeActivity"),long_ok,report,
                  deadline=self.cut,wait=self.tv["wait"],need=must,clock=self.clock,
                  observe=observation,read_failure=lambda:self.snapshot_note)
