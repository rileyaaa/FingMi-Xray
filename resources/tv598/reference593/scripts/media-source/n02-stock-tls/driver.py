"""Same-job stock Android TV actor for the private negative TLS test."""
from pathlib import Path
import re
import runpy
import time

HERE=Path(__file__).resolve().parent
J=runpy.run_path(str(HERE/"journey.py"))
R=runpy.run_path(str(HERE/"tls_canary.py"))
S=runpy.run_path(str(HERE/"private_snapshot.py"))
PKG=J["PKG"];TITLE=J["TITLE"]
EXTERNAL=PKG+"/.ui.activity.ExternalActivity"
SERVICE=PKG+"/.service.PlaybackService"
SERVICE_ABSENT=("ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)")
HEADER="MEDIA SESSION SERVICE (dumpsys media_session)"
WINDOW={}
for role in ("HomeActivity","VideoActivity"):
    WINDOW[role]=re.compile(r"^[ \t]*mCurrentFocus=Window\{([a-fA-F0-9]{1,16}) u0 "+
        re.escape(PKG)+r"/(?:"+re.escape(PKG)+r")?\.ui\.activity\."+role+r"\}[ \t]*$")
URI=re.compile(r"https://127[.]0[.]0[.]1:([1-9][0-9]{3,4})"+re.escape(R["ASSET"])+r"\Z")
PID=re.compile(r"[1-9][0-9]{0,9}\Z")

def need(ok,why):
    if not ok:raise ValueError(why)

class Actor:
    def __init__(self,sh,origin,session,proof,deadline,hard_cleanup,*,now=time.monotonic,sleep=time.sleep):
        m=URI.fullmatch(origin) if type(origin) is str else None
        need(m and 1024<=int(m[1])<=65535 and type(deadline) is float and type(hard_cleanup) is float
             and 90<=deadline-now()<=1120 and 14<=hard_cleanup-deadline<=90,"N02_STOCK_ACTOR_SCOPE")
        self.sh,self.origin,self.session,self.proof=sh,origin,session,proof
        self.deadline,self.hard_cleanup,self.now,self.sleep=deadline,hard_cleanup,now,sleep
        self.view_sent=self.back_sent=False
    def cmd(self,*args,timeout=3,check=True):
        left=self.deadline-self.now()
        need(left>.15,"N02_ACTIVE_DEADLINE")
        result=self.sh(*args,timeout=min(left,timeout),check=check)
        need(self.now()<self.deadline,"N02_ACTIVE_DEADLINE")
        return result
    def owner(self,kind):
        def win():
            raw=self.cmd("dumpsys","window")
            if type(raw) is not str or not 0<len(raw)<=300000:return None
            rows=[x for x in raw.splitlines() if x.lstrip().startswith("mCurrentFocus=")]
            match=WINDOW[kind].fullmatch(rows[0]) if len(rows)==1 else None
            return match[1] if match else None
        first=win()
        if first is None:return None
        p=self.cmd("pidof",PKG,timeout=2)
        if type(p) is not str or not PID.fullmatch(p) or int(p)>=2**31 or win()!=first:return None
        return J["Home" if kind=="HomeActivity" else "Player"](int(p),first)
    def home(self):
        return self.owner("HomeActivity")
    def video(self):
        return self.owner("VideoActivity")
    def state(self):
        raw=self.cmd("dumpsys","media_session",timeout=4)
        if (type(raw) is str and 0<len(raw)<=700000 and "\0" not in raw
                and raw.splitlines()[0].strip()==HEADER and raw.splitlines().count("User Records:")==1):
            return raw
        return None
    def strictly_idle(self):
        s=self.state()
        if s is None or self.session["complete_stack_absent"](s,0) is not True:return False
        raw=self.cmd("dumpsys","activity","services",SERVICE)
        return type(raw) is str and tuple(x.strip() for x in raw.splitlines() if x.strip())==SERVICE_ABSENT
    def double_idle_home(self,h):
        if self.home()!=h or not self.strictly_idle() or self.home()!=h:return False
        first=self.now()
        self.sleep(.36)
        return self.home()==h and self.strictly_idle() and self.home()==h and .30<=self.now()-first<=7
    def normal_view_only_once(self,h):
        if self.view_sent or self.back_sent or self.home()!=h:return False
        self.view_sent=True
        r=self.cmd("am","start","-W","-a","android.intent.action.VIEW","-d",self.origin,
                   "-t","video/mp4","--es","title",TITLE,"-n",EXTERNAL,timeout=12,check=False)
        return (r.returncode==0 and type(r.stdout) is str and len(r.stdout)<=4096 and
                re.findall(r"(?m)^Status: (\w+)\r?$",r.stdout)==["ok"] and
                not re.search(r"(?im)^\s*(?:error|exception)\s*[: ]",r.stdout))
    def private_xml(self,a,until):
        if not self.view_sent or self.back_sent or self.video()!=a:return None
        cut=min(until,self.deadline,self.now()+14)
        reserve=min(self.hard_cleanup,cut+12)
        return S["sample"](self.sh,self.video,cut,cleanup_deadline=reserve,now=self.now)
    def proved_no_playing(self,a):
        if self.video()!=a:return False
        raw=self.state()
        if raw is None:return False
        if self.session["complete_stack_absent"](raw,0) is True:
            return self.video()==a
        p=self.proof["parse"](raw,TITLE)
        return (p.owner is not None and p.owner[0]==a.pid and p.owner[2]==0 and p.title=="TITLE_MATCH" and
                bool(p.record_tag) and p.status in ("ERROR","STOPPED","NONE") and self.video()==a)
    def normal_back_once(self,a):
        if not self.view_sent or self.back_sent or self.video()!=a:return False
        self.back_sent=True
        r=self.cmd("input","dpad","keyevent","KEYCODE_BACK",timeout=4,check=False)
        return r.returncode==0 and r.stdout==""
    def wait_exact_home_release(self,h,until):
        if not self.back_sent:return False
        end=min(until,self.deadline,self.now()+12)
        while self.now()<end:
            if self.double_idle_home(h):return self.now()<end
            self.sleep(.4)
        return False
