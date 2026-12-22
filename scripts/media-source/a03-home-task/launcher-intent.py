"""Separate Android11 launcher-intent checkpoint; never counts Overview or launcher UI."""
from pathlib import Path
from runpy import run_path
import re
D=Path(__file__).resolve().parent
V=run_path(str(D/"device_adapter.py"))
G=run_path(str(D/"task_gate.py"))
PKG=V["PKG"];ACT=PKG+"/.ui.activity.HomeActivity";FULL=PKG+"/"+PKG+".ui.activity.HomeActivity"
MAIN="android.intent.action.MAIN"
CATEGORY="android.intent.category.LAUNCHER"
LEANBACK="android.intent.category.LEANBACK_LAUNCHER"
FLAGS="0x10200000"
PHASES=("A03_LAUNCH_INTENT_ELIGIBLE_SAVED_TASK",
        "A03_LAUNCH_INTENT_SAME_TASK_ON_NEW_PID",
        "A03_LAUNCH_INTENT_FOCUSED_AND_IDLE")

class LauncherIntent(V["Device"]):
    def candidates(self):
        names=[]
        for cat in (CATEGORY,LEANBACK):
            out=self.shell("cmd","package","resolve-activity","--brief","--user","0",
                "-a",MAIN,"-c",cat,"-p",PKG,timeout=5,check=False)
            if out.returncode!=0 or type(out.stdout) is not str or not 0<len(out.stdout)<=1024:return None
            lines=[x for x in out.stdout.strip().splitlines() if V["RESOLVED"].fullmatch(x)]
            if len(lines)!=1 or lines[0] not in (ACT,FULL):return None
            names.append(lines[0])
        return ACT if len(names)==2 else None

    def retained(self,anchor,launcher):
        cur=G["activity"](self.dump_activity())
        return (G["same"](anchor,cur) and cur.saved and cur.app_gone and not cur.foreground and
            cur.state in ("STOPPED","DESTROYED") and self.pid()=="" and self.launcher_owner(launcher) is not None)

    def launch(self,anchor,launcher):
        if (self.flags!={"HOME","KILL"} or not self.retained(anchor,launcher) or
            self.candidates()!=ACT or not self.clean_playback() or not self.retained(anchor,launcher)):
            return False
        self.flags.add("LAUNCH")
        p=self.shell("am","start","-W","--user","0","-a",MAIN,"-c",CATEGORY,"-f",FLAGS,
             "-n",ACT,timeout=14,check=False)
        if p.returncode!=0 or type(p.stdout) is not str or not 0<len(p.stdout)<=4096:return False
        # Cold recreation must come from PID/task evidence; Android's warning
        # that it reused the task is not itself an error or a proof.
        v=p.stdout.splitlines()
        return (v.count("Status: ok")==1 and v.count("Complete")==1 and
            [l.split(": ",1)[1] for l in v if l.startswith("Activity: ")] in ([ACT],[FULL]) and
            not any(re.match(r"^\s*(?:Error(?: type \d+)?|Exception|SecurityException)[: ]",l,re.I) for l in v))

def practice(device,report,*,isolated,clock,deadline):
    def require(ok,reason):
        if not ok:raise ValueError("A03_LAUNCH_INTENT_"+reason)
    require(isolated is True and type(deadline) is float and 170<=deadline-clock()<=1120,"TIME_OR_SCOPE")
    require(device.environment()==("30","1","1","arm64-v8a"),"PLATFORM")
    launcher=device.home_launcher()
    require(launcher in V["P"]["LAUNCHERS"] and device.candidates()==ACT,"LAUNCHER_RESOLUTION")
    initial=G["activity"](device.dump_activity())
    oldpid=device.pid()
    first_window=device.owner()
    require(initial and initial.state=="RESUMED" and initial.foreground and not initial.app_gone and
         G["PID"].fullmatch(oldpid) and first_window and first_window[1]==PKG and
         first_window[2] in (".ui.activity.HomeActivity",PKG+".ui.activity.HomeActivity") and device.clean_playback(),"INITIAL_OWNER")
    device.home_key()
    def save():
        t=G["activity"](device.dump_activity())
        return t if (G["same"](initial,t) and t.state=="STOPPED" and t.saved and not t.app_gone and not t.foreground
            and device.pid()==oldpid and device.launcher_owner(launcher) is not None) else None
    saved=device.wait(save,"A03_LAUNCH_INTENT_SAVED_TASK_UNWITNESSED",25)
    require(saved==save() and device.clean_playback(),"BACKGROUND_CHANGED")
    device.kill_owned_background()
    def absent():
        t=G["activity"](device.dump_activity())
        return t if t is not None and G["same"](saved,t) and device.retained(t,launcher) else None
    dead=device.wait(absent,"A03_LAUNCH_INTENT_PROCESS_STILL_PRESENT",24)
    require(dead==absent(),"RETAINED_TASK_CHANGED")
    report(PHASES[0])  # setup is not a separately scored A03 row.
    require(device.launch(dead,launcher),"START_NOT_WITNESSED")
    def opened():
        t=G["activity"](device.dump_activity())
        pin=device.pid();win=device.owner()
        return (t,pin,win) if (G["proper_recreation"](saved,dead,t,oldpid,"",pin) and win is not None and win!=first_window and
          win[1]==PKG and win[2] in (".ui.activity.HomeActivity",PKG+".ui.activity.HomeActivity") and device.clean_playback()) else None
    first=device.wait(opened,"A03_LAUNCH_INTENT_REENTERED_TASK_UNWITNESSED",28)
    require(first==opened(),"NEW_PROCESS_OR_TASK_CHANGED")
    report(PHASES[1])
    device.sleep(.5)
    require(first==opened() and clock()<deadline-8.,"FINAL_FOREGROUND_UNSTABLE")
    report(PHASES[2])
    return True
