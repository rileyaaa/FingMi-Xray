"""Stock-only Android 11 actor based on the already-device-verified VIEW and settings paths."""
from pathlib import Path
from runpy import run_path
import re,time

D=Path(__file__).resolve().parent
ROOT=D.parent
W=run_path(str(ROOT/"a06-ua-outbound/ordinary-view-headers.py"))
F=run_path(str(D/"fixture.py"))
H=run_path(str(D/"history.py"))
NEED=F["need"];PKG=W["PKG"];TITLE=F["TITLES"]

def build_view(r,tv,clip,address,deadline,index,*,clock,sleep):
    original=r.runtime["Adapter"];tag=TITLE[F["PLAN"][index]]
    NEED(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",address) is not None and
         1024<=int(address.rsplit(":",1)[1])<=65535,"VIEW_ORIGIN")
    raw_parser=r.proof["parse"]
    ns=raw_parser.__globals__
    # The proof module is a fresh private runpy instance. Only the exact three
    # synthetic labels are added; unknown or stale titles still fail parse.
    ns["LABELS"]=ns["LABELS"]|frozenset(TITLE)
    class View(original):
        def raw_media(self):
            raw=self.cmd("dumpsys","media_session")
            if (not isinstance(raw,str) or not 0<len(raw)<=1_048_576 or "\0" in raw or
                raw.splitlines()[0].strip()!=r.runtime["MEDIA_HEAD"] or raw.splitlines().count("User Records:")!=1):
                return None
            return raw_parser(raw,tag)

        def open_once(self,path):
            if (path!=F["PATHS"][F["PLAN"][index]] or self.sent_view or self.path!=path or
                    self.home()!=self.target or not self.clip.permit(path)):return False
            self.sent_view=True
            out=self.cmd("am","start","-W","-a","android.intent.action.VIEW","-d",self.address+path,
                         "-t","video/mp4","--es","title",tag,"-n",r.runtime["EXTERNAL"],timeout=12,check=False)
            return (out.returncode==0 and isinstance(out.stdout,str) and len(out.stdout)<=4096 and
                    r.runtime["START"].findall(out.stdout)==["ok"] and
                    not re.search(r"(?im)^\s*(?:error|exception)\s*[: ]",out.stdout))
    return View(tv,clip,r.resource,None,r.proof,r.bg["window_owner"],address,deadline,now=clock,sleep=sleep)

def idle(io,r,home):
    if io.home()!=home or not io.stopped():return None
    media=io.cmd("dumpsys","media_session",timeout=4)
    service=io.cmd("dumpsys","activity","services",W["SERVICE"],timeout=4)
    if not r.release["complete_stack_absent"](media,0) or not W["service_absent"](service):return None
    t=io.guest_clock()
    return t if t is not None and io.home()==home and io.clip.quiet() else None

def ordinary(io,r,i):
    NEED(io.deadline-io.now()>51,"VIEW_TIME")
    h=io.home()
    NEED(h is not None and idle(io,r,h) is not None and io.home()==h,"VIEW_HOME")
    io.target=h
    path=io.fresh_fixture(i)
    NEED(path==F["PATHS"][F["PLAN"][i]] and io.open_once(path),"VIEW_ACK")
    def current():
        return io.playing(path) if io.new_complete_body(path) else None
    a=io.wait(current,25)
    NEED(a is not None,"VIEW_BODY_OR_FIRST_PUBLICATION")
    # Position >= 5s gives ordinary history scheduling a fair opportunity.
    # It's not enough alone: the second, distinct independent publication
    # and complete body stay mandatory in every mode.
    b=io.wait(lambda:x if (x:=current()) and x[1].position>=5000 and W["same"](a,x) else None,9)
    NEED(b is not None and io.clip.witnessed(path),"VIEW_SECOND_PUBLICATION")
    NEED(io.normal_back(a[0]),"VIEW_NORMAL_BACK")
    a=io.wait(lambda:idle(io,r,h),12)
    NEED(a is not None,"VIEW_RELEASE_ONE")
    io.pause_for_sample(.49)
    b=io.wait(lambda:idle(io,r,h),6)
    NEED(b is not None and 300<=b-a<=7000,"VIEW_RELEASE_TWO")
    return True

class Guest:
    def __init__(self,tv,prefs,storage,vod,clip,address,deadline,pid,*,clock=time.monotonic,sleep=time.sleep):
        self.tv,self.pref,self.vod,self.clip,self.address=tv,prefs,vod,clip,address
        self.cut=deadline-38.;self.clock,self.sleep=clock,sleep
        self.driver=prefs["settings_reader"](storage,tv,self.cut)
        self.driver.pid=pid
        self.r=W["deps"]();self.last=None

    def home(self):
        return self.driver.owns(PKG,"HomeActivity")

    def current_pid(self):
        return self.driver.pid if self.home() is not None else None

    def preference(self,pid,from_mode,to_mode=None):
        start=self.home()
        NEED(pid==self.current_pid() and start is not None and self.clip.quiet(),"PREF_OWNER")
        used=self.driver.settings()
        cur=self.pref["stable"](self.driver,(from_mode,2))
        NEED(cur.window==used and cur.pid==pid,"PREF_FIRST_VALUE")
        if to_mode is not None:
            NEED(type(to_mode) is bool and from_mode!=to_mode,"PREF_TRANSITION")
            cur=self.pref["change"](self.driver,cur,"incognito")
            NEED(cur.values==(to_mode,2) and cur.window==used,"PREF_RESOLVED")
        after=self.pref["home"](self.driver,cur)
        NEED(after==start and self.current_pid()==pid,"PREF_RETURN_HOME")
        return True

    def preferences(self,mode,pid):return self.preference(pid,mode)
    def set_incognito(self,old,new,pid):return self.preference(pid,old,new)

    def view(self,index):
        actor=build_view(self.r,self.tv,self.clip,self.address,self.cut,index,clock=self.clock,sleep=self.sleep)
        ok=ordinary(actor,self.r,index)
        NEED(self.current_pid() is not None and self.clip.quiet(),"VIEW_HOME_RECHECK")
        self.last=actor
        return ok

    def history(self,names,pid):
        NEED(type(names) is frozenset and set(names)<=set(TITLE) and TITLE[1] in names and
             self.current_pid()==pid and self.clip.quiet(),"HISTORY_SCOPE")
        first=self.home()
        def read():
            snap=self.driver.snapshot(PKG,"HomeActivity")
            if snap is None:return None
            NEED(snap.owner==first and self.home()==first and self.current_pid()==pid,"HISTORY_OWNER_CHANGED")
            return H["state"](self.vod,snap.nodes)
        known=read()
        if known is None:
            # Optional single normal D-pad transition from the exact top
            # function row, never a blind retry or horizontal carousel scroll.
            data=self.driver.snapshot(PKG,"HomeActivity")
            NEED(data is not None and data.owner==first and self.home()==first,"HISTORY_ENTRY_SNAPSHOT")
            top=self.vod["home_state"](data.nodes,source=H["HOME_TITLE"])
            NEED(top is not None and top.roles in self.pref["HOME_ROLES"] and top.focus in top.roles,"HISTORY_ENTRY_FOCUS")
            self.driver.key(first,"DPAD_DOWN")
        before=None
        def paired():
            nonlocal before
            x=read()
            if x is None or x.names!=names:
                before=None;return None
            if x==before:return x.names
            before=x;return None
        return self.driver.wait(paired,"A06_INCOGNITO_HISTORY_VISIBLE_SET",24)

    def cold_reopen(self,old):
        NEED(self.last is not None and self.current_pid()==old and self.clip.quiet(),"COLD_HOME")
        h=self.last.home()
        NEED(h is not None and h.pid==old and idle(self.last,self.r,h) is not None and
             self.current_pid()==old,"COLD_AFTER_RELEASE")
        out=self.driver.sh("am","force-stop",PKG,timeout=6,check=False)
        NEED(out.returncode==0 and not out.stdout.strip(),"COLD_STOP_ACK")
        def absent():
            p=self.driver.sh("pidof",PKG,timeout=3,check=False)
            return p.returncode==1 and not p.stdout.strip()
        self.driver.wait(absent,"A06_INCOGNITO_OLD_PID_STAYS",8)
        p=self.driver.launch()
        NEED(isinstance(p,str) and re.fullmatch(r"[1-9][0-9]{0,9}",p) and p!=old,"COLD_NEW_PID")
        self.driver.pid=p
        self.driver.wait(lambda:self.current_pid()==p,"A06_INCOGNITO_NEW_HOME_NOT_RESUMED",12)
        return p

    def finish(self,pid):
        if self.current_pid()!=pid or self.last is None or not self.clip.quiet():return False
        h=self.last.home()
        return h is not None and h.pid==pid and idle(self.last,self.r,h) is not None
