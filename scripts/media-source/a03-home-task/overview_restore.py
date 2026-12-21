"""Normal Overview re-entry contract for a future disposable Android 11 TV QA lane."""
from pathlib import Path
from dataclasses import dataclass
import re
import runpy
import xml.etree.ElementTree as ET

G=runpy.run_path(str(Path(__file__).with_name("task_gate.py")))
PKG=G["PKG"]
LAUNCHERS=frozenset(("com.android.launcher3","com.google.android.apps.nexuslauncher"))
LABELS=frozenset(("FongMi-Xray","FingMi-Xray"))
BOUNDS=re.compile(r"\[([0-9]{1,4}),([0-9]{1,4})\]\[([0-9]{1,4}),([0-9]{1,4})\]")
SCOPED_LABELS={"A03_OVERVIEW_UNWITNESSED","A03_OVERVIEW_FOCUS_UNWITNESSED",
               "A03_OVERVIEW_CHANGED","A03_TASK_NO_SAVED_STATE"}


@dataclass(frozen=True)
class Card:
    surface:tuple
    package:str
    root_bounds:tuple
    card_bounds:tuple
    role:str
    owns_focus:bool


def rect(e):
    found=BOUNDS.fullmatch(e.get("bounds",""))
    if not found:return None
    x,y,a,b=map(int,found.groups())
    return (x,y,a,b) if 0<=x<a<=4096 and 0<=y<b<=4096 else None


def inside(i,o):
    return i and o and o[0]<=i[0]<i[2]<=o[2] and o[1]<=i[1]<i[3]<=o[3]


def card(raw, owner, pkg, *, expected_label):
    # Narrow recognizer only. A different launcher, widget hierarchy, mixed
    # package, duplicate names or not-actually-focused card emits no Center.
    if (type(raw) is not str or len(raw)>180000 or type(owner) is not tuple or len(owner)!=3
            or not isinstance(owner[0],str) or not owner[0] or owner[1]!=pkg or pkg not in LAUNCHERS
            or expected_label not in LABELS):
        return None
    try:e=ET.fromstring(raw)
    except ET.ParseError:return None
    if e.tag!="hierarchy" or len(e)!=1:return None
    root=e[0];rows=list(root.iter("node"))
    if not 8<=len(rows)<=1000 or any(n.get("package")!=pkg for n in rows):return None
    ns=pkg+":id/"
    pane_role={"overview_panel","recents_view"}
    panes=[n for n in rows if n.get("resource-id","").removeprefix(ns) in pane_role and rect(n)]
    # The framework may expose both aliases with identical viewport geometry;
    # no fallback or inference when multiple enabled surfaces are exposed.
    if len(panes)!=1 or not inside(rect(panes[0]),rect(root)):return None
    pane=panes[0]
    clickable=[n for n in pane.iter("node") if n.get("resource-id") in (ns+"task_view",ns+"task")
               and n.get("clickable")=="true" and n.get("focusable")=="true"
               and n.get("enabled")=="true" and inside(rect(n),rect(pane))]
    known=[]
    for n in clickable:
        title=n.get("content-desc","")
        if title==expected_label:
            known.append(n)
    focuses=[n for n in rows if n.get("focused")=="true"]
    if len(known)!=1 or len(focuses)!=1:return None
    f=focuses[0]
    one=known[0]
    if f is not one:
        # Never traverse over a different app card. At most one observed
        # standard Tab from the Overview container itself may be proposed.
        if f is not pane or f.get("focusable")!="true":return None
    return Card(owner,pkg,rect(pane),rect(one),one.get("resource-id",""),f is one)


def same_card(a,b):
    return (type(a) is Card and type(b) is Card and a.surface==b.surface and
            (a.package,a.root_bounds,a.card_bounds,a.role)==(b.package,b.root_bounds,b.card_bounds,b.role))


def enter_owned_overview(read,send,task_still_owned,wait):
    first=wait(read,"A03_OVERVIEW_UNWITNESSED",17)
    again=read()
    if first!=again or not task_still_owned():raise ValueError("A03_OVERVIEW_CHANGED")
    if not first.owns_focus:
        send(first.surface,"TAB")
        def moved():
            after=read()
            if after is None:return None
            if not same_card(first,after):raise ValueError("A03_OVERVIEW_CHANGED")
            return after if after.owns_focus else None
        first=wait(moved,"A03_OVERVIEW_FOCUS_UNWITNESSED",10)
    if first!=read() or not task_still_owned():raise ValueError("A03_OVERVIEW_CHANGED")
    send(first.surface,"DPAD_CENTER")


def restore(device,report,*,confirmed_isolated,deadline,clock,app_label="FongMi-Xray"):
    """Do not call from a physical/user device. Only attested scoped guest.

    Adapter call surface is narrow: ordinary Home/Overview keys, own background
    Android kill command, read-only Activity/launcher UI, no AppOps/PM grants.
    All phases are checked; app label/body never emitted.
    """
    def require(ok,code):
        if not ok:raise ValueError("A03_"+code)
    require(confirmed_isolated is True and type(deadline) is float and
            170<=deadline-clock()<=1120 and app_label in LABELS,"SCOPE_OR_TIME")
    require(device.environment()==("30","1","1","arm64-v8a"),"GUEST_UNVERIFIED")
    launcher=device.home_launcher()
    require(launcher in LAUNCHERS,"LAUNCHER_UNWITNESSED")
    old=device.pid()
    require(isinstance(old,str) and G["PID"].fullmatch(old) is not None and device.clean_playback(),"PRIOR_HOME_UNVERIFIED")
    original=G["activity"](device.dump_activity())
    require(original is not None and original.state=="RESUMED" and original.foreground,"PRIOR_HOME_TASK_UNVERIFIED")
    device.home_key()  # System remote Home; authorized and bounded.
    def background():
        now=G["activity"](device.dump_activity())
        return now if (G["same"](original,now) and now.saved and not now.foreground and
                      now.state=="STOPPED" and device.pid()==old and device.launcher_owner(launcher)) else None
    saved=device.wait(background,"A03_TASK_NO_SAVED_STATE",28)
    require(background()==saved and device.clean_playback(),"BACKGROUND_OWNER_CHANGED")
    report("A03_HOME_BACKGROUND_SAVED")
    device.kill_owned_background()  # exactly am kill --user 0 com.fongmi.android.tv; no force-stop
    def absent():
        now=G["activity"](device.dump_activity())
        return now if (G["same"](saved,now) and now.saved and now.app_gone and
                      not now.foreground and now.state in ("DESTROYED","STOPPED") and
                      device.pid()=="" and device.launcher_owner(launcher)) else None
    dead=device.wait(absent,"A03_BACKGROUND_PROCESS_NOT_GONE",20)
    require(absent()==dead,"RETAINED_TASK_CHANGED")
    report("A03_HOME_PROCESS_RECLAIMED_TASK_RETAINED")
    device.overview_key() # Android system Overview; no launch activity or task-id shortcuts.
    def read():
        owner,ui=device.read_overview(launcher)
        return card(ui,owner,launcher,expected_label=app_label)
    def owns_task():
        current=G["activity"](device.dump_activity())
        return (G["same"](dead,current) and current.saved and not current.foreground and
                current.app_gone and device.pid()=="")
    enter_owned_overview(read,device.key_overview,owns_task,device.wait)
    def foreground():
        later=G["activity"](device.dump_activity())
        newer=device.pid()
        return (later,newer) if G["proper_recreation"](saved,dead,later,old,"",newer) and device.clean_playback() else None
    first=device.wait(foreground,"A03_REENTERED_TASK_UNWITNESSED",28)
    require(first==foreground() and clock()<deadline,"REENTERED_TASK_CHANGED")
    report("A03_HOME_RECREATED_FROM_REAL_OVERVIEW")
    return True
