"""Owned, ordinary Back and quiet release for synthetic adaptive stock playback.

Scope: unchanged existing synthetic-media package/ABI gate and private API 30 guest.
Keep all raw state inside the subprocess. A force-stop later in the parent is cleanup,
not evidence. There is never a second input action.
"""
from dataclasses import dataclass
from pathlib import Path
import re
import runpy
import socket
import time

D=Path(__file__).resolve().parents[1]
BG=runpy.run_path(str(D/"tv-ci-background.py"))
M=runpy.run_path(str(D/"tv-ci-media-proof.py"))
ABS=runpy.run_path(str(D/"v06-profile/session-release.py"))
SVC=runpy.run_path(str(D/"v06-profile/profile-journey.py"))
PKG="com.fongmi.android.tv"
SERVICE=PKG+"/.service.PlaybackService"
CANON=lambda short: PKG+"/"+PKG+".ui.activity."+short+"Activity"
HOME,VIDEO=CANON("Home"),CANON("Video")
PID=re.compile(r"[1-9][0-9]{0,8}")
APK=re.compile(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)")
PIN=re.compile(r"[a-f0-9]{64}")
DISPLAY_HEAD="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)"
WINDOW_HEAD="WINDOW MANAGER WINDOWS (dumpsys window windows)"
DISPLAY=re.compile(r"^  Display: mDisplayId=(0|[1-9][0-9]{0,4}) stacks=(0|[1-9][0-9]{0,3})(?: mSingleTaskInstance)?$")
FOCUSED_APP=re.compile(r"^  mFocusedApp="+BG["ACT"]+r"[ \t]*$")
RESULTS=frozenset(("OWNER_NOT_WITNESSED","PLAYING_NOT_WITNESSED","KEY_NOT_ACKNOWLEDGED",
                   "HOME_NOT_WITNESSED","RELEASE_NOT_WITNESSED","LATE_HTTP","BUDGET_NOT_RUN",
                   "READ_NOT_WITNESSED","VERIFIED"))

def bounded(raw):
    return type(raw) is str and 0<len(raw)<=1_048_576 and "\0" not in raw

def active_display(raw, windows, component):
    # Android 11's explicitly selected live dump, not a full dump containing
    # Last ANR, whose copied WindowState can have perfectly valid old tokens.
    if not bounded(raw) or not bounded(windows):return None
    entries=raw.splitlines(); w=windows.splitlines()
    if (entries[0]!=DISPLAY_HEAD or w[0]!=WINDOW_HEAD or entries.count(DISPLAY_HEAD)!=1
        or w.count(WINDOW_HEAD)!=1 or any("LAST ANR" in line for line in (*entries,*w))):
        return None
    if [line for line in w if line.strip().startswith("mTopFocusedDisplayId=")]!=["  mTopFocusedDisplayId=0"]:
        return None
    headers=[(i,DISPLAY.fullmatch(line)) for i,line in enumerate(entries) if line.startswith("  Display: mDisplayId=")]
    if not headers or any(m is None for _,m in headers):return None
    ids=[int(m[1]) for _,m in headers]
    if len(ids)!=len(set(ids)) or 0 not in ids:return None
    at=ids.index(0)
    rows=entries[headers[at][0]+1:headers[at+1][0] if at+1<len(ids) else len(entries)]
    candidate=[line for line in rows if line.startswith("  mFocusedApp=")]
    app=FOCUSED_APP.fullmatch(candidate[0]) if len(candidate)==1 else None
    win=BG["window_owner"]("\n".join(rows))
    if app is None or win is None or win[1]!=component or BG["component"](app[2])!=component:
        return None
    return win[0],app[1].lower(),int(app[3])

@dataclass(frozen=True)
class Owner:
    pid: int
    window: str
    activity: str
    task: int
    component: str

class Probe:
    def __init__(self,tv,deadline,*,now=time.monotonic,nap=time.sleep,links=socket.if_nameindex):
        self.tv,self.cut,self.now,self.nap,self.links=tv,deadline,now,nap,links
        self.home=None
        self.sent=False

    def call(self,*args,limit=None,timeout=2.5,check=True):
        left=min(self.cut,limit if limit is not None else self.cut)-self.now()
        if left<.08:raise ValueError("ADAPTIVE_EXIT_DEADLINE")
        out=self.tv["shell"](*args,timeout=min(timeout,left),check=check)
        if self.now()>=min(self.cut,limit if limit is not None else self.cut):
            raise ValueError("ADAPTIVE_EXIT_DEADLINE")
        return out

    def own(self,component,at):
        on=lambda:active_display(self.call("dumpsys","window","displays",limit=at),
                                 self.call("dumpsys","window","windows",limit=at),component)
        got=on()
        if got is None:return None
        pid=self.call("pidof",PKG,limit=at)
        if type(pid) is not str or PID.fullmatch(pid) is None or on()!=got:return None
        return Owner(int(pid),*got,component)

    def still(self,owner,at):
        return self.own(owner.component,at)==owner

    def terminal(self,at):
        return ABS["complete_stack_absent"](self.call("dumpsys","media_session",limit=at),0) and \
           SVC["service_observation"](self.call("dumpsys","activity","services",SERVICE,limit=at))=="SERVICE_NOT_LISTED"

    def admitted(self,pin):
        if (type(pin) is not str or PIN.fullmatch(pin) is None or
            self.call("getprop","ro.kernel.qemu")!="1" or self.call("getprop","ro.build.version.sdk")!="30"):
            return False
        raw=self.call("pm","path",PKG)
        apk=APK.fullmatch(raw) if type(raw) is str else None
        return apk is not None and ".." not in apk[1] and self.call("sha256sum",apk[1],timeout=4).split()==[pin,apk[1]]

    def normal_home(self,pin):
        if (self.home is not None or self.sent or self.tv.get("PKG")!=PKG
            or {name for _,name in self.links()}!={"lo"} or self.cut-self.now()<42.):
            return "BUDGET_NOT_RUN"
        try:
            if not self.admitted(pin):return "OWNER_NOT_WITNESSED"
            result=self.call("am","start","-W","-a","android.intent.action.MAIN","-c",
                "android.intent.category.LAUNCHER","-f","0x10200000","-n",PKG+"/.ui.activity.HomeActivity",
                limit=self.now()+10.0,timeout=9.5,check=False)
            if result.returncode!=0 or re.findall(r"(?m)^Status: (\w+)\r?$",result.stdout)!=["ok"]:
                return "OWNER_NOT_WITNESSED"
        except (ValueError,OSError,self.tv["Stop"]):
            return "READ_NOT_WITNESSED"
        return self.arm_home(pin)

    def arm_home(self,pin):
        if (self.home is not None or self.sent or self.tv.get("PKG")!=PKG or
            {name for _,name in self.links()}!={"lo"} or self.cut-self.now()<27.):
            return "BUDGET_NOT_RUN"
        try:
            if not self.admitted(pin):return "OWNER_NOT_WITNESSED"
            before=self.own(HOME,self.cut)
            if before is None or not self.terminal(self.cut) or not self.still(before,self.cut):
                return "OWNER_NOT_WITNESSED"
            self.home=before
            return "VERIFIED"
        except (ValueError,OSError,self.tv["Stop"]):
            return "READ_NOT_WITNESSED"

    def back(self,reader,complete,traffic,*,family,position_proved,checked_video=None):
        # The caller owns the new server, starts the normal stock VIEW and obtains
        # the two prior genuine published increments. This code does not authorize
        # another media acquisition or infer playback from HTTP alone.
        if (type(family) is not str or not (family in ("HLS","DASH") and checked_video is None
                or family=="MKV" and isinstance(checked_video,Owner) and checked_video.component==VIDEO)
            or position_proved is not True
            or self.home is None or self.sent or self.cut-self.now()<19.
            or self.tv.get("PKG")!=PKG or {name for _,name in self.links()}!={"lo"}):
            return "BUDGET_NOT_RUN"
        try:
            limit=min(self.cut,self.now()+8.0)
            video=self.own(VIDEO,limit)
            if (video is None or video.pid!=self.home.pid or video.task!=self.home.task
                    or checked_video is not None and video!=checked_video):
                return "OWNER_NOT_WITNESSED"
            sample=reader(timeout=min(2.0,max(.09,limit-self.now())))
            if (complete() is not True or not M["same_control_target"](sample)
                or sample.active is not True or not sample.record_tag or sample.updated is None
                or sample.owner is None or sample.owner[0]!=video.pid or sample.owner[2]!=0):
                return "PLAYING_NOT_WITNESSED"
            if not self.still(video,limit):return "OWNER_NOT_WITNESSED"
            self.sent=True
            result=self.call("input","dpad","keyevent","KEYCODE_BACK",limit=limit,check=False)
            if result.returncode!=0 or result.stdout.strip():return "KEY_NOT_ACKNOWLEDGED"
            settle=min(self.cut,self.now()+14.0)
            first=None
            count=None
            reached=False
            for _ in range(12):
                if self.now()>=settle-1.0:break
                out=self.own(HOME,settle)
                if out == self.home:
                    reached=True
                    if self.terminal(settle) and self.still(self.home,settle):
                        at=self.now()
                        mark=traffic()
                        if (type(mark) is not tuple or len(mark)!=2 or any(type(n) is not int or n<0 for n in mark)
                            or mark[0]!=mark[1]):
                            return "LATE_HTTP"
                        if first is None:
                            first=at
                            count=mark
                        elif mark!=count:
                            return "LATE_HTTP"
                        elif at-first>=.55:
                            return "VERIFIED"
                    elif first is not None:
                        return "RELEASE_NOT_WITNESSED"
                elif first is not None:
                    return "HOME_NOT_WITNESSED"
                self.nap(min(.55,max(0,settle-self.now())))
            return "RELEASE_NOT_WITNESSED" if reached else "HOME_NOT_WITNESSED"
        except (ValueError,OSError,self.tv["Stop"]):
            return "READ_NOT_WITNESSED"
