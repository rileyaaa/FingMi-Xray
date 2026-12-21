"""Android 11 stock task ownership evidence; never echoes the full Activity dump."""
from dataclasses import dataclass
import re
PKG="com.fongmi.android.tv"
ACT=PKG+"/.ui.activity.HomeActivity"
HEADER="ACTIVITY MANAGER ACTIVITIES (dumpsys activity activities)"
DISPLAY=re.compile(r"Display #([0-9]{1,3}) \(activities from top to bottom\):")
R=re.compile(r"ActivityRecord\{([a-f0-9]{1,12}) u0 "+re.escape(ACT)+r" t([1-9][0-9]{0,7})}")
H=re.compile(r" {6}\* Hist #([0-9]{1,4}): (ActivityRecord\{[^{}\r\n]{1,165}\})")
T=re.compile(r" {4}\* Task\{([a-f0-9]{1,12}) #([1-9][0-9]{0,7}) [^\r\n]{1,230}}")
STATE=re.compile(r"state=(RESUMED|STOPPED|DESTROYED) stopped=(true|false) delayedResume=false finishing=false")
BUNDLE=re.compile(r"mHaveState=true mIcicle=Bundle\[mParcelledData.dataSize=([1-9][0-9]{0,5})\]")
ROOT=re.compile(r"rootOfTask=true task=Task\{([a-f0-9]{1,12}) #([1-9][0-9]{0,7}) [^\r\n]{1,230}}")
PID=re.compile(r"[1-9][0-9]{0,9}\Z")
MAX=200000

@dataclass(frozen=True)
class Task:
    token:str
    tree:str
    task:int
    state:str
    saved:bool
    app_gone:bool
    foreground:bool


def activity(raw):
    if type(raw) is not str or not 0<len(raw)<=MAX or "\x00" in raw:return None
    lines=raw.splitlines()
    if lines[0]!=HEADER or lines.count(HEADER)!=1:return None
    current_display=None;parent=None;owners=[];focused=None
    for n,s in enumerate(lines):
        display=DISPLAY.fullmatch(s)
        if display:
            current_display=int(display[1]);parent=None
        if re.match(r"^(?:  Resumed activities in task display areas|  Activities waiting to)",s):
            current_display=None;parent=None
        if s.startswith("  ResumedActivity: "):
            if focused is not None:return None
            focused=s.removeprefix("  ResumedActivity: ")
        t=T.fullmatch(s)
        if t:parent=t.groups()
        h=H.fullmatch(s)
        if not h:continue
        if PKG not in h[2]:continue
        m=R.fullmatch(h[2])
        if m is None or current_display!=0 or parent is None or parent[1]!=m[2] or h[1]!="0":
            return None
        # Full ActivityRecord.dump body starts at exactly prefix + six spaces.
        # Read only selected proof fields, never Intent or Bundle values.
        cut=n+1
        while cut<len(lines) and (lines[cut].startswith("          ") or not lines[cut]):
            cut+=1
        block=[one.strip() for one in lines[n+1:cut]]
        st=[STATE.fullmatch(x) for x in block if x.startswith("state=")]
        sr=[ROOT.fullmatch(x) for x in block if x.startswith("rootOfTask=")]
        sv=[BUNDLE.fullmatch(x) for x in block if x.startswith("mHaveState=")]
        app=[x for x in block if x.startswith("app=")]
        if len(st)!=1 or not st[0] or len(sr)!=1 or not sr[0] or sr[0].groups()!=parent or len(sv)!=1 or len(app)!=1:
            return None
        if ((st[0][1]=="RESUMED")== (st[0][2]=="true") or
                sum(x=="packageName="+PKG+" processName="+PKG for x in block)!=1 or
                sum(x=="mActivityComponent="+ACT for x in block)!=1):
            return None
        owners.append((m[1],parent[0],int(m[2]),st[0][1],bool(sv[0]),app[0]=="app=null",h[2]))
    if len(owners)!=1 or focused is None:return None
    h=owners[0]
    return Task(*h[:6],h[6]==focused)


def same(l,r):
    return (type(l) is Task and type(r) is Task and (l.token,l.tree,l.task)==(r.token,r.tree,r.task))


def proper_recreation(background,evicted,reentered,old_pid,evicted_pids,new_pid):
    return (same(background,evicted) and same(evicted,reentered)
            and type(old_pid) is str and PID.fullmatch(old_pid) is not None
            and type(new_pid) is str and PID.fullmatch(new_pid) is not None and new_pid!=old_pid
            and evicted_pids==""
            and background.state=="STOPPED" and background.saved and not background.app_gone and not background.foreground
            and evicted.state in ("STOPPED","DESTROYED") and evicted.saved and evicted.app_gone and not evicted.foreground
            and reentered.state=="RESUMED" and not reentered.app_gone and reentered.foreground)
