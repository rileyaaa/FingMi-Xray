"""Ordinary one-film TV path to the isolated audio-focus sequence."""
from dataclasses import dataclass
from pathlib import Path
import re
import runpy
import secrets
import shlex
import subprocess
import time
from contextlib import contextmanager

ROOT=Path(__file__).resolve().parent
FX=runpy.run_path(str(ROOT/"fixture.py"))
D=runpy.run_path(str(ROOT/"pulse_drive.py"))
V=FX["V"]
S=runpy.run_path(str(ROOT.parent/"tv-ci-source-storage.py"))
F=D["F"]
R=runpy.run_path(str(ROOT.parent/"v06-profile/session-release.py"))
APP,PULSE=F["PKG"],F["PULSE"]
TARGET=PULSE+"/.FocusPulse"
EXO="EXO"
PID=re.compile(r"[1-9][0-9]{0,8}")
UI_RE=re.compile(r"INSTRUMENTATION_RESULT: focusUi593=(FULL|PREVIEW|LINE|EPISODE|RAIL_EXO|RAIL_OTHER)\nINSTRUMENTATION_CODE: -1")
ACK="INSTRUMENTATION_RESULT: focus593=REQUEST_GRANTED_AND_ABANDONED\nINSTRUMENTATION_CODE: -1"
ENTRY_PHASE="EXO_SELECTED_AND_FRESH_COMPLETE_VOD"
RETURN_PHASE="TRANSIENT_PAUSE_RESUME_NORMAL_RELEASE"
PHASES=(ENTRY_PHASE,RETURN_PHASE)

def need(ok,why):
    if not ok:raise ValueError(why)

def limited(f,end,clock):
    def wrap(*args,timeout=16,**kw):
        left=end-clock()
        need(left>=.6,"P06_SAFETY_DEADLINE")
        return f(*args,timeout=min(left,timeout),**kw)
    return wrap

def owned_pid(sh):
    s=sh("pidof",APP,timeout=3)
    return s if type(s) is str and PID.fullmatch(s) else None

def no_media(raw):
    return R["complete_stack_absent"](raw,0)

def no_service(raw):
    return (type(raw) is str and 20<len(raw)<=1024*1024
            and len(re.findall(r"(?m)^ACTIVITY MANAGER SERVICES \(dumpsys activity services\)\s*$",raw))==1
            and ("(nothing)" in raw or "No services match:" in raw)
            and re.search(r"ServiceRecord\{",raw) is None)

class Static(S["Driver"]):
    """Only static owned Home/Settings/Vod screens; never reads player idle XML."""
    def __init__(self,tv,until,clock,cleanup):
        super().__init__(tv,until)
        self.clock,self.cleanup=clock,cleanup
    def check(self):need(self.clock()<self.until,"P06_STATIC_DEADLINE")
    def snapshot(self,pkg=APP,cls=None):
        self.check()
        need(pkg==APP and cls in ("HomeActivity","SettingActivity","SettingPlayerActivity","VodActivity"),"P06_STATIC_SCREEN_SCOPE")
        a=self.owns(pkg,cls)
        if a is None:return None
        path="/data/local/tmp/p06-static-"+secrets.token_hex(12)+".xml"
        if self.sh("test","-e",path,timeout=3,check=False).returncode!=1:return None
        try:
            out=self.sh("uiautomator","dump",path,timeout=8,check=False)
            if out.returncode!=0:return None
            raw=self.sh("cat",path,timeout=3,check=False)
            nodes=S["clean_nodes"](raw.stdout,pkg) if raw.returncode==0 else []
            return S["Surface"](a,nodes) if nodes and self.owns(pkg,cls)==a else None
        finally:
            result=self.cleanup("rm","-f",path,timeout=3,check=False)
            need(result.returncode==0,"P06_STATIC_SNAPSHOT_NOT_RETIRED")

@dataclass(frozen=True)
class Selected:
    home:tuple
    catalog:tuple
    video:tuple
    pid:int
    since:float

class TV:
    def __init__(self,runner,deadline,pulse_deadline,cleanup,*,clock=time.monotonic):
        self.clock=clock
        self.deadline,self.pulse_deadline=deadline,pulse_deadline
        self.base=runner
        self.sh=limited(runner["shell"],deadline,clock)
        self.cleanup=cleanup
        self.dev=Static({**runner,"shell":self.sh,"require":need},deadline,clock,cleanup)
        self.dev.pid=owned_pid(self.sh)
        need(self.dev.pid is not None,"P06_STOCK_PID")
        self.read_count=0

    def stable(self,reader,why,seconds=13.):
        end=min(self.deadline,self.clock()+seconds)
        last=None
        def sample():
            nonlocal last
            if self.clock()>=end:return None
            got=reader()
            if got is not None and last==got and self.clock()<end:return got
            last=got
            return None
        need(end-self.clock()>=2.,"P06_STATIC_BUDGET")
        return self.base["wait"](sample,why,end-self.clock())

    def window(self,kind):
        return self.stable(lambda:self.dev.owns(APP,kind),"P06_WINDOW_NOT_WITNESSED",14.)

    def menu(self,home,source,want,*,activate):
        def read():
            sample=self.dev.snapshot(APP,"HomeActivity")
            return V["home_state"](sample.nodes,source=source) if sample is not None and sample.owner==home else None
        st=self.stable(read,"P06_HOME_MENU_NOT_WITNESSED")
        need(want in st.roles,"P06_HOME_MENU_ROLE")
        for _ in range(7):
            need(read()==st,"P06_HOME_MENU_CHANGED")
            if st.focus==want:
                if activate:self.dev.key(home,"DPAD_CENTER")
                return
            prior=st
            if st.focus=="title":key="DPAD_DOWN";targets=st.roles
            else:
                need(st.focus in st.roles,"P06_HOME_MENU_FOCUS")
                a,b=st.roles.index(st.focus),st.roles.index(want)
                sign=1 if b>a else -1
                key="DPAD_RIGHT" if sign==1 else "DPAD_LEFT";targets=(st.roles[a+sign],)
            self.dev.key(home,key)
            def moved():
                hit=read()
                if hit is None:return None
                need((hit.surface,hit.roles)==(prior.surface,prior.roles),"P06_HOME_MENU_CHANGED")
                return hit if hit.focus in targets else None
            st=self.stable(moved,"P06_HOME_DPAD_NOT_WITNESSED")
        raise ValueError("P06_HOME_KEY_LIMIT")

    def setup(self,origin,book):
        home=self.window("HomeActivity")
        self.menu(home,"FongMi-Xray","setting",activate=True)
        settings=self.window("SettingActivity")
        self.dev.click(lambda x:V["belongs"](x,"player"),cls="SettingActivity",anchor=settings)
        player=self.window("SettingPlayerActivity")
        def engine():
            s=self.dev.snapshot(APP,"SettingPlayerActivity")
            if s is None or s.owner!=player:return None
            parent=V["resource"](s.nodes,"engine")
            label=V["resource"](s.nodes,"engineText")
            return label.get("text","") if parent is not None and label is not None and S["descendant"](parent,label) else None
        need(self.stable(engine,"P06_SETTINGS_ENGINE_NOT_WITNESSED")==EXO,"P06_ONLY_EXO_DEFAULT")
        self.dev.key(player,"BACK")
        need(self.window("SettingActivity")==settings,"P06_SETTINGS_OWNER_CHANGED")
        self.dev.click(lambda x:V["belongs"](x,"vod"),cls="SettingActivity",anchor=settings)
        address=origin+FX["CONFIG"]
        def editor(value):
            s=self.dev.snapshot(APP,"SettingActivity")
            if s is None or s.owner==settings:return None
            line=V["one"](x for x in s.nodes if V["belongs"](x,"text") and
                 x.get("class")=="android.widget.EditText" and x.get("focused")=="true")
            save=V["resource"](s.nodes,"positive")
            if line is None or save is None or line.get("text","") not in value:return None
            return s.owner,V["bounds"](line)
        clean=self.stable(lambda:editor({"","Please enter the config…","請輸入配置…","请输入配置…"}),
                          "P06_SOURCE_PRISTINE_EDITOR")
        need(clean[1] is not None,"P06_SOURCE_EDITOR_BOUNDS")
        self.sh("input","text","h",timeout=4)
        need(self.stable(lambda:editor({"http://"}),"P06_SOURCE_PREFIX")==clean,"P06_SOURCE_EDITOR_OWNER")
        self.sh("input","text",address[7:],timeout=4)
        need(self.stable(lambda:editor({address}),"P06_SOURCE_URL")==clean and editor({address})==clean,
             "P06_SOURCE_EDITOR_OWNER")
        start=book.gate("config")
        self.dev.click(lambda x:V["belongs"](x,"positive"),cls="SettingActivity",anchor=clean[0])
        def configured():
            s=self.dev.snapshot(APP,"SettingActivity")
            if s is None or s.owner!=settings:return None
            label=V["resource"](s.nodes,"vodUrl")
            return settings if label is not None and label.get("text") in (FX["SOURCE"],address) and book.follows("config",start) else None
        self.stable(configured,"P06_SOURCE_SETTING_READBACK")
        self.dev.key(settings,"BACK")
        need(self.window("HomeActivity")==home and book.has("home"),"P06_OWNED_HOME_NOT_READY")
        return home

    def inspect_video(self,video):
        if self.dev.owns(APP,"VideoActivity")!=video:return None
        self.read_count+=1
        need(self.read_count<=48,"P06_VIDEO_READ_BOUND")
        res=self.sh("am","instrument","-w","-r","-e","mode","P06_STOCK_TV_READ",TARGET,timeout=7,check=False)
        match=UI_RE.fullmatch(res.stdout.strip()) if res.returncode==0 and type(res.stdout) is str and len(res.stdout)<=1024 else None
        if self.dev.owns(APP,"VideoActivity")!=video:return None
        return match[1] if match else None

    def play(self,home,book,clip):
        self.menu(home,FX["SOURCE"],"vod",activate=False)
        gate=book.gate("category")
        self.menu(home,FX["SOURCE"],"vod",activate=True)
        cat=self.window("VodActivity")
        self.stable(lambda:cat if self.dev.owns(APP,"VodActivity")==cat and book.follows("category",gate) else None,
                    "P06_CATEGORY_HTTP")
        def card():
            s=self.dev.snapshot(APP,"VodActivity")
            return V["category_card"](s.nodes,category=V["CATEGORY"],show=FX["TITLE"])[1] if s is not None and s.owner==cat else None
        initial=self.stable(card,"P06_EXACT_CATEGORY_CARD")
        if initial.focus=="tab":
            need(card()==initial,"P06_CATEGORY_CHANGED")
            self.dev.key(cat,"DPAD_DOWN")
            def moved():
                s=card()
                return s if s is not None and s.layout==initial.layout and s.focus=="card" else None
            initial=self.stable(moved,"P06_CATEGORY_CARD_FOCUS")
        need(initial.focus=="card" and card()==initial,"P06_EXACT_CATEGORY_FOCUS")
        details=book.gate("detail")
        since=book.media_gate()
        self.dev.key(cat,"DPAD_CENTER")
        video=self.window("VideoActivity")
        self.stable(lambda:video if self.dev.owns(APP,"VideoActivity")==video and book.follows("detail",details) else None,
                    "P06_FRESH_DETAIL_HTTP")
        def surface():
            return self.stable(lambda:self.inspect_video(video),"P06_VIDEO_SHAPE",15.)
        view=surface()
        if view=="PREVIEW":
            need(self.inspect_video(video)==view,"P06_VIDEO_CHANGED")
            self.dev.key(video,"DPAD_DOWN")
            view=surface()
            need(view=="LINE","P06_LINE_NOT_FOCUSED")
        if view=="LINE":
            need(self.inspect_video(video)==view,"P06_VIDEO_CHANGED")
            self.dev.key(video,"DPAD_DOWN")
            view=surface()
            need(view=="EPISODE","P06_EPISODE_NOT_FOCUSED")
        def media():
            if self.dev.owns(APP,"VideoActivity")!=video:return False,None
            raw=self.sh("dumpsys","media_session",timeout=4)
            sample=F["MEDIA"]["parse"](raw,FX["TITLE"])
            if self.dev.owns(APP,"VideoActivity")!=video:return False,None
            if no_media(raw):return True,None
            good=(F["episode_match"](raw) and sample.owner is not None and sample.owner[0]==int(self.dev.pid)
                  and sample.active is True and sample.title=="TITLE_MATCH")
            return good,sample if good else None
        def playing():
            good,sample=media()
            return good and sample is not None and sample.status=="PLAYING" and book.full_since(since,len(clip))

        from_idle=False
        if view=="EPISODE":
            pre,entry=media()
            from_idle=pre and (entry is None or entry.status in ("PAUSED","STOPPED"))
            need(self.inspect_video(video)==view,"P06_EPISODE_CHANGED")
            self.dev.key(video,"DPAD_CENTER")
            # The first key may start from idle or enter fullscreen on the
            # already-playing selected episode. Only the former authorizes
            # a second ordinary key after real newly playing readback.
            view=surface()
        self.base["wait"](playing,"P06_FRESH_MEDIA_AND_OWN_PLAY_UNPROVEN",20.)
        if view=="EPISODE":
            need(from_idle and self.inspect_video(video)=="EPISODE" and playing(),"P06_PREVIEW_START_NOT_WITNESSED")
            self.dev.key(video,"DPAD_CENTER")
            view=surface()
        need(view=="FULL" and self.inspect_video(video)=="FULL","P06_FULL_PLAYER_NOT_WITNESSED")
        # Independently read the actual playback engine chip, not merely the
        # default setting. Scope is already a clear live fullscreen owner.
        menu=self.sh("input","dpad","keyevent","KEYCODE_MENU",timeout=4,check=False)
        need(menu.returncode==0 and not menu.stdout.strip(),"P06_PLAYER_MENU_UNACKNOWLEDGED")
        def rail():
            exact=self.inspect_video(video)
            return exact if exact in ("RAIL_EXO","RAIL_OTHER") else None
        active=self.base["wait"](rail,"P06_ACTIVE_ENGINE_CHIP_UNWITNESSED",7.)
        need(active=="RAIL_EXO","P06_ACTIVE_ENGINE_NOT_EXO")
        # Normal controller auto-hide, no second Menu (a racing hide must
        # not re-open it just before the focus/Back assertions).
        self.stable(lambda:video if self.inspect_video(video)=="FULL" else None,
                    "P06_CONTROL_AUTO_HIDE_UNWITNESSED",14.)
        return Selected(home,cat,video,int(self.dev.pid),since)

    def snapshot(self,chosen,timeout):
        end=min(self.pulse_deadline,self.clock()+timeout)
        sh=limited(self.base["shell"],end,self.clock)
        def window():
            current=S["WIN"].findall(sh("dumpsys","window",timeout=1.3))
            return tuple(current[0]) if len(current)==1 else None
        try:
            if window()!=chosen.video or owned_pid(sh)!=str(chosen.pid):return None
            audio=sh("dumpsys","audio",timeout=1.6)
            media=sh("dumpsys","media_session",timeout=1.3)
            if window()!=chosen.video or owned_pid(sh)!=str(chosen.pid) or self.clock()>=end:return None
            return chosen.video[0],chosen.pid,audio,media
        except (ValueError,self.base["Stop"]):
            return None

    def exit(self,chosen,expect,timeout):
        if expect!=(chosen.video[0],chosen.pid):return False
        end=min(self.pulse_deadline,self.clock()+timeout)
        sh=limited(self.base["shell"],end,self.clock)
        original_sh=self.sh
        before=self.deadline
        ur=self.dev.sh
        self.sh=self.dev.sh=sh
        self.deadline=self.dev.until=end
        try:
            if self.inspect_video(chosen.video)!="FULL":return False
            self.dev.key(chosen.video,"BACK")
            if self.stable(lambda:(p if (p:=self.inspect_video(chosen.video)) in ("PREVIEW","LINE","EPISODE") else None),
                           "P06_RETURN_DETAIL",5.) is None:return False
            self.dev.key(chosen.video,"BACK")
            if self.base["wait"](lambda:self.dev.owns(APP,"VodActivity"),"P06_BACK_CATALOG",4.)!=chosen.catalog:return False
            self.dev.key(chosen.catalog,"BACK")
            if self.base["wait"](lambda:self.dev.owns(APP,"HomeActivity"),"P06_BACK_HOME",4.)!=chosen.home:return False
            for _ in range(2):
                if not (self.dev.owns(APP,"HomeActivity")==chosen.home and
                    no_media(sh("dumpsys","media_session",timeout=2)) and
                    no_service(sh("dumpsys","activity","services",APP+"/.service.PlaybackService",timeout=2)) and
                    self.dev.owns(APP,"HomeActivity")==chosen.home):return False
            return self.clock()<end
        finally:
            self.sh,self.dev.sh,self.deadline,self.dev.until=original_sh,ur,before,before

class Ticket:
    def __init__(self,process,deadline,clock):
        self.process,self.deadline,self.clock=process,deadline,clock
        self.closed=False
    def done(self,timeout):
        need(not self.closed,"P06_DUPLICATE_HELPER_ACK")
        cap=min(self.deadline-self.clock(),timeout)
        if cap<=.2:return False
        try:
            raw,_=self.process.communicate(timeout=cap)
        except subprocess.TimeoutExpired:
            return False
        self.closed=True
        return (self.process.returncode==0 and type(raw) is str and len(raw)<=1024 and raw.strip()==ACK
                and self.clock()<=self.deadline)

def pulse_start(runner):
    # No extra daemon, no arbitrary component/interface, no guest media
    # commands. Existing runner has pinned executable, serial and private net.
    import os
    sdk=Path(os.environ["ANDROID_HOME"])
    adb=sdk/"platform-tools/adb"
    need(runner["SERIAL"]=="emulator-5554" and sdk.is_absolute() and adb.is_file()
         and adb.resolve()==adb and os.environ.get("ADB_SERVER_SOCKET")=="tcp:localhost:5037",
         "P06_HELPER_ADB_IDENTITY")
    return subprocess.Popen([str(adb),"-s","emulator-5554","shell",
        shlex.join(("am","instrument","-w","-r","-e","mode","API30_MEDIA_TRANSIENT",TARGET))],
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace")

def pulse_adapter(runner,clock,*,spawn=pulse_start):
    used=False
    @contextmanager
    def pulse(timeout):
        nonlocal used
        need(not used and type(timeout) in (int,float) and 10<=timeout<=16,"P06_HELPER_ONE_FIXED_PULSE")
        used=True
        end=clock()+timeout
        p=spawn(runner)
        try:
            yield Ticket(p,end,clock)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=2)
            if p.stdout is not None:p.stdout.close()
    return pulse

def run(runner,clip,scope,deadline,cleanup,emit,*,clock=time.monotonic,spawn=pulse_start):
    setup=min(deadline-65.,clock()+255.)
    need(setup-clock()>=175. and deadline-setup>=65.,"P06_PROBE_RESERVATION")
    tv=TV(runner,setup,deadline,cleanup["shell"],clock=clock)
    with FX["serve"](limited(runner["adb"],deadline,clock),cleanup["adb"],clip,clock) as (origin,book):
        home=tv.setup(origin,book)
        chosen=tv.play(home,book,clip)
        emit(ENTRY_PHASE)
        from dataclasses import replace
        scope=replace(scope,exact_media_fetched=book.full_since(chosen.since,len(clip)))
        done=D["run"](scope,deadline=deadline,clock=clock,wait=runner["wait"],
            snapshot=lambda timeout:tv.snapshot(chosen,timeout),
            pulse=pulse_adapter(runner,clock,spawn=spawn),
            exit_normally=lambda expected,timeout:tv.exit(chosen,expected,timeout),
            audio=lambda timeout:limited(runner["shell"],deadline,clock)("dumpsys","audio",timeout=timeout),
            emit=lambda phase:emit(RETURN_PHASE) if phase==D["PHASE"] else need(False,"P06_RESULT_CODE"))
        need(done is True,"P06_AUDIO_PROBE_INCOMPLETE")
    return True
