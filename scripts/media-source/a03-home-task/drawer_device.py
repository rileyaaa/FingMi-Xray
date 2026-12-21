"""Read-only normal Launcher adapter proposal; only for an attested private disposable AVD."""
from pathlib import Path
import runpy,re

HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE/"drawer.py"))
ROOT=A["R"]; G=A["G"]; P=A["P"]
PKG=A["PKG"]
FILE=re.compile(r"/data/local/tmp/atlas-a03-drawer-[0-9a-f]{16}-[1-9][0-9]{0,4}[.]xml\Z")
APPS_ACTION="android.intent.action.ALL_APPS"
# Android 11 PhoneWindowManager resolves a system HOME package first on
# Leanback. Only a successful, explicit no-result follows the platform
# global ALL_APPS fallback. A shell error or foreign launcher never does.
LEANBACK_FEATURE="android.software.leanback"
MATCH_SYSTEM_ONLY="0x00100000"
MATCH_DEFAULT_ONLY="0x00010000"
RESOLVED=ROOT["RESOLVED"]
ICON_CATEGORY="android.intent.category.LAUNCHER"
ICON_ACTIVITIES=frozenset((".ui.activity.HomeActivity",PKG+".ui.activity.HomeActivity"))
APPS_MODES=frozenset(("SCOPED_TV","GLOBAL_TV_NO_SYSTEM_HOME","GLOBAL_OTHER"))
RESOLVE_REASONS=frozenset(("FEATURE_UNWITNESSED","SYSTEM_HOME_NOT_RESOLVED","SYSTEM_HOME_CHANGED",
    "SYSTEM_HOME_COMMAND_REFUSED","SYSTEM_HOME_OUTPUT_UNWITNESSED","APPS_COMMAND_REFUSED",
    "APPS_NOT_RESOLVED","APPS_OWNER_CHANGED","APPS_OUTPUT_UNWITNESSED"))
def check(ok,code):A["require"](ok,code)

class Drawer(ROOT["Device"]):
    def resolve_app_icon(self):
        # PackageManager resolution is read-only. Actual launch must still
        # come from the one focused visible Launcher card under our owner gate.
        raw=self.shell("cmd","package","resolve-activity","--brief","--user","0",
                       "-a","android.intent.action.MAIN","-c",ICON_CATEGORY,"-p",PKG,timeout=5)
        if type(raw) is not str or not 0<len(raw)<=1024:return False
        rows=raw.splitlines()
        if not 1<=len(rows)<=2:return False
        if len(rows)==2 and not rows[0].startswith("priority="):return False
        result=RESOLVED.fullmatch(rows[-1])
        return bool(result and result[1]==PKG and result[2] in ICON_ACTIVITIES)

    def system_resolve_known(self, flags, *intent):
        result=self.shell("cmd","package","resolve-activity","--brief","--user","0",
                          "--query-flags",flags,*intent,timeout=5,check=False)
        raw=result.stdout
        if result.returncode!=0:return ("COMMAND_REFUSED",None)
        if type(raw) is not str or not 0<len(raw)<=1024:return ("OUTPUT_UNWITNESSED",None)
        rows=raw.splitlines()
        if rows==["No activity found"]:return ("NOT_RESOLVED",None)
        if len(rows) not in (1,2) or len(rows)==2 and not rows[0].startswith("priority="):
            return ("OUTPUT_UNWITNESSED",None)
        hit=RESOLVED.fullmatch(rows[-1])
        return ("FOUND",hit[1]) if hit is not None else ("OUTPUT_UNWITNESSED",None)

    def resolve_apps(self):
        permitted=self.scoped_launcher
        check(permitted in P["LAUNCHERS"],"HOST_SCOPE")
        self.apps_reason="FEATURE_UNWITNESSED"
        self.apps_mode=None
        feature=self.shell("cmd","package","has-feature",LEANBACK_FEATURE,timeout=5,check=False)
        if type(feature.stdout) is not str:return None
        known=(feature.returncode,feature.stdout.strip())
        if known==(0,"true"):
            event,system_home=self.system_resolve_known(MATCH_SYSTEM_ONLY,"-a",ROOT["HOME_ACTION"],"-c",ROOT["HOME_CATEGORY"])
            if event=="NOT_RESOLVED":
                package=()
                mode="GLOBAL_TV_NO_SYSTEM_HOME"
            elif event!="FOUND":
                self.apps_reason="SYSTEM_HOME_"+event
                return None
            elif permitted!=system_home:
                self.apps_reason="SYSTEM_HOME_CHANGED"
                return None
            else:
                package=("-p",system_home)
                mode="SCOPED_TV"
        elif known==(1,"false"):
            package=()
            mode="GLOBAL_OTHER"
        else:
            return None
        event,target=self.system_resolve_known(MATCH_DEFAULT_ONLY,"-a",APPS_ACTION,*package)
        if event!="FOUND":
            self.apps_reason="APPS_"+event
            return None
        if permitted!=target:
            self.apps_reason="APPS_OWNER_CHANGED"
            return None
        self.apps_reason="OWNED"
        self.apps_mode=mode
        return permitted

    def apps_key_once(self,target):
        check(self.flags=={"HOME","KILL"} and target==self.scoped_launcher and
              self.resolve_apps()==target and self.apps_mode in APPS_MODES and
              self.apps_mode==getattr(self,"initial_apps_mode",None) and
              self.pid()=="" and self.clean_playback(),"DRAWER_PREARM")
        now=G["activity"](self.dump_activity())
        check(now is not None and G["same"](now,self.retention) and now.saved and now.app_gone
              and not now.foreground and self.launcher_owner(target) is not None,"DRAWER_PREARM")
        self.flags.add("ALL_APPS")
        r=self.shell("input","keyevent","KEYCODE_ALL_APPS",timeout=5,check=False)
        check(r.returncode==0 and not r.stdout.strip(),"DRAWER_INPUT_UNACKNOWLEDGED")

    def read_apps(self,target):
        check({"HOME","KILL","ALL_APPS"}<=self.flags and
              "APP_ICON_CENTER" not in self.flags and target==self.scoped_launcher,"DRAWER_READ_SCOPE")
        first=self.launcher_owner(target)
        if first is None:return None,""
        self.serial+=1
        name=f"/data/local/tmp/atlas-a03-drawer-{self.nonce}-{self.serial}.xml"
        check(FILE.fullmatch(name) is not None,"DRAWER_PATH_SCOPE")
        def absence(mode,*,cleanup=False):
            r=self.shell("test",mode,name,timeout=3,check=False,cleanup=cleanup)
            return r.returncode==1 and not r.stdout.strip()
        check(absence("-e") and absence("-L"),"DRAWER_PATH_PREEXISTING")
        try:
            r=self.shell("uiautomator","dump",name,timeout=12,check=False)
            if r.returncode or r.stdout.lstrip().startswith("ERROR:"):return None,""
            check(absence("-L"),"DRAWER_PATH_NOT_REGULAR")
            r=self.shell("cat",name,timeout=4,check=False)
            if r.returncode or len(r.stdout)>180000 or first!=self.launcher_owner(target):return None,""
            return first,r.stdout
        finally:
            check(absence("-L",cleanup=True),"DRAWER_PATH_CHANGED_BEFORE_DELETE")
            self.shell("rm","-f",name,timeout=4,cleanup=True)
            check(absence("-e",cleanup=True) and absence("-L",cleanup=True),"DRAWER_XML_REMAINS")

    def icon_key(self,owner,key):
        check({"HOME","KILL","ALL_APPS"}<=self.flags and "APP_ICON_CENTER" not in self.flags
              and key in {"DPAD_LEFT","DPAD_RIGHT","DPAD_UP","DPAD_DOWN","DPAD_CENTER"},"DRAWER_KEY_SCOPE")
        if key=="DPAD_CENTER":
            check(self.resolve_app_icon(),"DRAWER_APP_COMPONENT_CHANGED")
        latest,raw=self.read_apps(self.scoped_launcher)
        observed=A["grid"](raw,latest,self.scoped_launcher)
        plan=A["direction"](observed) if observed is not None else None
        check(owner==latest and plan is not None and plan[0]==key,"DRAWER_INPUT_NOT_OWNED")
        now=G["activity"](self.dump_activity())
        check(now is not None and G["same"](now,self.retention) and now.saved and now.app_gone
              and not now.foreground and self.pid()=="" and self.clean_playback()
              and self.launcher_owner(self.scoped_launcher)==owner,"DRAWER_PRE_INPUT_OWNER_CHANGED")
        if key=="DPAD_CENTER":
            check(plan[1].label==A["CARD_LABEL"] and plan[1].focused,"DRAWER_CENTER_NOT_TARGET")
            self.flags.add("APP_ICON_CENTER")
        r=self.shell("input","dpad","keyevent","KEYCODE_"+key,timeout=5,check=False)
        check(r.returncode==0 and not r.stdout.strip(),"DRAWER_INPUT_UNACKNOWLEDGED")

def seed_and_reenter(device,report,*,confirmed_isolated,deadline,clock):
    # Two previously verified ordinary steps only create this scenario; they
    # are not eligible for a new proof or duplicate score.
    check(confirmed_isolated is True and type(deadline) is float and
          185<=deadline-clock()<=1120 and device.environment()==("30","1","1","arm64-v8a"),"DISPOSABLE_SCOPE")
    launcher=device.home_launcher()
    old=device.pid()
    first=G["activity"](device.dump_activity())
    check(launcher in P["LAUNCHERS"] and bool(G["PID"].fullmatch(old))
          and first is not None and first.foreground and first.state=="RESUMED"
          and device.clean_playback(),"INITIAL_OWNER")
    selected=device.resolve_apps()
    mode=getattr(device,"apps_mode",None)
    reason=getattr(device,"apps_reason",None)
    check(selected==launcher and mode in APPS_MODES,
          "APPS_KEY_TARGET_"+reason if reason in RESOLVE_REASONS else "APPS_KEY_TARGET_UNWITNESSED")
    device.initial_apps_mode=mode
    check(device.resolve_app_icon(),"DRAWER_APP_COMPONENT_UNWITNESSED")
    device.home_key()
    def retained(alive):
        t=G["activity"](device.dump_activity())
        return t if (G["same"](first,t) and not t.foreground and t.saved and
              device.launcher_owner(launcher) is not None and device.clean_playback() and
              ((alive and t.state=="STOPPED" and not t.app_gone and device.pid()==old) or
               (not alive and t.state in ("STOPPED","DESTROYED") and t.app_gone and device.pid()==""))) else None
    saved=device.wait(lambda:retained(True),"A03_LAUNCHER_BACKGROUND_NOT_SAVED",28)
    check(retained(True)==saved,"BACKGROUND_CHANGED")
    device.kill_owned_background()
    dead=device.wait(lambda:retained(False),"A03_LAUNCHER_BACKGROUND_PID_NOT_GONE",20)
    check(retained(False)==dead,"RETAINED_TASK_CHANGED")
    return A["reenter"](device,launcher,saved,dead,old,report)
