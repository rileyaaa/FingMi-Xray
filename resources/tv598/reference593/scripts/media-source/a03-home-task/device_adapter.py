"""A03 Android 11 adapter for the existing isolated TV runner. New scratch only."""
from pathlib import Path
import re
import secrets
import socket
import time
import runpy

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/"overview_restore.py"))
PKG=P["PKG"]
SERVICE=PKG+"/.service.PlaybackService"
WIN=re.compile(r"(?m)^  mCurrentFocus=Window\{([0-9a-fA-F]+) u0 ([A-Za-z0-9_.$]+)/(\.?[A-Za-z0-9_.$]+)\}[ \t]*\r?$")
DISPLAY_HEADER="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)"
DISPLAY_ROW=re.compile(r" {2}Display: mDisplayId=([0-9]{1,3}) stacks=([0-9]{1,4})(?: mSingleTaskInstance)?")
HOME_ACTION="android.intent.action.MAIN"
HOME_CATEGORY="android.intent.category.HOME"
FILE=re.compile(r"/data/local/tmp/atlas-a03-[0-9a-f]{16}-[1-9][0-9]{0,4}[.]xml\Z")
RESOLVED=re.compile(r"([A-Za-z0-9_.]+)/([A-Za-z0-9_.$]+)\Z")


def need(ok,code):
    if not ok:raise ValueError("A03_"+code)


def focused_display(raw):
    """Only API30's default display data, never stale windows or tokens."""
    if type(raw) is not str or not 0<len(raw)<=500000 or "\x00" in raw:return None
    lines=raw.splitlines()
    if lines[0]!=DISPLAY_HEADER or lines.count(DISPLAY_HEADER)!=1:return None
    heads=[(n,x) for n,x in enumerate(lines) if x.lstrip().startswith("Display:")]
    if len(heads)!=1:return None
    index,row=heads[0]; display=DISPLAY_ROW.fullmatch(row)
    if display is None or display[1]!="0":return None
    reads=[n for n,s in enumerate(lines) if s.lstrip().startswith("mCurrentFocus=")]
    if len(reads)!=1 or reads[0]<=index:return None
    match=WIN.fullmatch(lines[reads[0]])
    return match.groups() if match else None


class Device:
    def __init__(self,run,release,active,clean,*,abi,clock=time.monotonic,sleep=time.sleep,interfaces=None):
        self.run=run
        self.release=release
        self.active,self.clean,self.clock,self.sleep=active,clean,clock,sleep
        self.abi=abi
        self.interfaces={x for _,x in socket.if_nameindex()} if interfaces is None else interfaces
        self.serial=0
        self.nonce=secrets.token_hex(8)
        self.scoped_launcher=None
        self.owned_pid=None
        self.retention=None
        self.flags=set()
        need(type(active) is float and type(clean) is float and .5<active-clock()<clean-clock()<=1120
             and abi=="arm64-v8a" and self.interfaces=={"lo"},"ISOLATED_RUNNER_SCOPE")

    def shell(self,*a,timeout=5,check=True,cleanup=False):
        cut=self.clean if cleanup else self.active
        left=cut-self.clock()
        need(left>.25,"CLOCK_BUDGET")
        y=self.run("shell",*a,timeout=min(left-.1,timeout),check=check)
        need(self.clock()<cut,"CLOCK_BUDGET")
        return y

    def wait(self,pred,reason,secs):
        end=min(self.active,self.clock()+secs)
        while self.clock()<end:
            yes=pred()
            if yes and self.clock()<end:return yes
            self.sleep(.30)
        raise ValueError(reason)

    def environment(self):
        return tuple(self.shell("getprop",x,timeout=4) for x in
                     ("ro.build.version.sdk","ro.kernel.qemu","sys.boot_completed"))+(self.abi,)

    def home_launcher(self):
        raw=self.shell("cmd","package","resolve-activity","--brief","--user","0","-a",HOME_ACTION,"-c",HOME_CATEGORY,timeout=5)
        if not isinstance(raw,str) or len(raw)>1024:return None
        info=[x for x in raw.splitlines() if RESOLVED.fullmatch(x)]
        if len(info)!=1:return None
        pkg=RESOLVED.fullmatch(info[0])[1]
        if pkg not in P["LAUNCHERS"]:return None
        self.scoped_launcher=pkg
        return pkg

    def pid(self):
        raw=self.shell("pidof",PKG,timeout=4,check=False)
        if raw.returncode==1 and not raw.stdout.strip():return ""
        if raw.returncode==0 and P["G"]["PID"].fullmatch(raw.stdout.strip()):return raw.stdout.strip()
        raise ValueError("A03_PID_SCOPE_UNWITNESSED")

    def dump_activity(self):
        return self.shell("dumpsys","activity","-a","activities",timeout=6)

    def owner(self):
        # WINDOW MANAGER WINDOWS lists windows, not per-display input
        # focus. API30 supplies that field via the displays subcommand.
        return focused_display(self.shell("dumpsys","window","displays",timeout=5))

    def launcher_owner(self,pkg):
        need(pkg==self.scoped_launcher and pkg in P["LAUNCHERS"],"LAUNCHER_SCOPE")
        w=self.owner()
        return w if w is not None and w[1]==pkg else None

    def clean_playback(self):
        return (self.release[0](self.shell("dumpsys","media_session",timeout=5),0)
                and self.release[1](self.shell("dumpsys","activity","services",SERVICE,timeout=5))=="RELEASED")

    def raw_key(self,kind):
        need(kind in {"HOME","APP_SWITCH","TAB","DPAD_CENTER"},"KEY_SCOPE")
        x=self.shell("input","keyevent","KEYCODE_"+kind,timeout=5,check=False)
        need(x.returncode==0 and not x.stdout.strip(),"KEY_ACK_UNWITNESSED")

    def home_key(self):
        need("HOME" not in self.flags and self.scoped_launcher is not None,"HOME_SCOPE")
        owner=self.owner()
        saved=P["G"]["activity"](self.dump_activity())
        self.owned_pid=self.pid()
        need(owner is not None and owner[1]==PKG and owner[2] in (".ui.activity.HomeActivity",
             PKG+".ui.activity.HomeActivity"),"HOME_DISPLAY_OWNER_UNWITNESSED")
        need(saved is not None and saved.foreground and saved.state=="RESUMED" and not saved.app_gone,
             "HOME_TASK_CHANGED_BEFORE_KEY")
        need(bool(self.owned_pid),"HOME_PID_UNWITNESSED_BEFORE_KEY")
        need(self.clean_playback(),"HOME_PLAYBACK_NOT_RELEASED_BEFORE_KEY")
        need(self.owner()==owner,"HOME_DISPLAY_OWNER_CHANGED_BEFORE_KEY")
        self.retention=saved
        self.flags.add("HOME")
        self.raw_key("HOME")

    def kill_owned_background(self):
        need(self.flags=={"HOME"} and self.owned_pid,"KILL_SCOPE")
        current=P["G"]["activity"](self.dump_activity())
        owner=self.launcher_owner(self.scoped_launcher)
        need(owner is not None and P["G"]["same"](current,self.retention) and current.saved and
             not current.foreground and current.state=="STOPPED" and not current.app_gone and
             self.pid()==self.owned_pid and self.clean_playback() and self.owner()==owner,"KILL_NOT_OWNED_BACKGROUND")
        self.flags.add("KILL")
        result=self.shell("am","kill","--user","0",PKG,timeout=6,check=False)
        need(result.returncode==0 and not result.stdout.strip(),"KILL_ACK_UNWITNESSED")

    def overview_key(self):
        need(self.flags=={"HOME","KILL"},"OVERVIEW_SCOPE")
        now=P["G"]["activity"](self.dump_activity())
        owner=self.launcher_owner(self.scoped_launcher)
        need(owner is not None and P["G"]["same"](now,self.retention) and now.saved and now.app_gone and
             not now.foreground and now.state in ("STOPPED","DESTROYED") and self.pid()=="" and
             self.owner()==owner,"OVERVIEW_NOT_RETAINED_TASK")
        self.flags.add("OVERVIEW")
        self.raw_key("APP_SWITCH")

    def read_overview(self,pkg):
        need(self.flags.issuperset({"HOME","KILL","OVERVIEW"}) and "CENTER" not in self.flags,"OVERVIEW_READ_SCOPE")
        owner=self.launcher_owner(pkg)
        if owner is None:return None,""
        self.serial+=1
        loc=f"/data/local/tmp/atlas-a03-{self.nonce}-{self.serial}.xml"
        need(FILE.fullmatch(loc),"OVERVIEW_PATH")
        for mode in ("-e","-L"):
            x=self.shell("test",mode,loc,timeout=3,check=False)
            need(x.returncode==1 and not x.stdout.strip(),"OVERVIEW_PATH_NOT_FRESH")
        try:
            out=self.shell("uiautomator","dump",loc,timeout=12,check=False)
            if out.returncode or out.stdout.lstrip().startswith("ERROR"):return None,""
            raw=self.shell("cat",loc,timeout=4,check=False)
            if raw.returncode:return None,""
            return (owner,raw.stdout) if self.owner()==owner and len(raw.stdout)<=180000 else (None,"")
        finally:
            self.shell("rm","-f",loc,timeout=4,cleanup=True)

    def key_overview(self,owner,key):
        need(self.flags.issuperset({"HOME","KILL","OVERVIEW"}) and
             "CENTER" not in self.flags and key in {"TAB","DPAD_CENTER"} and
             (key!="TAB" or "TAB" not in self.flags),"OVERVIEW_KEY_SCOPE")
        fresh,raw=self.read_overview(self.scoped_launcher)
        current=P["card"](raw,fresh,self.scoped_launcher,expected_label="FongMi-Xray")
        need(fresh==owner and current is not None and
             ((key=="DPAD_CENTER")==current.owns_focus),"OVERVIEW_KEY_NOT_OWNED")
        now=P["G"]["activity"](self.dump_activity())
        need(P["G"]["same"](now,self.retention) and now.saved and now.app_gone and
             not now.foreground and self.pid()=="" and self.owner()==owner,"OVERVIEW_TASK_CHANGED")
        self.flags.add("CENTER" if key=="DPAD_CENTER" else "TAB")
        self.raw_key(key)
