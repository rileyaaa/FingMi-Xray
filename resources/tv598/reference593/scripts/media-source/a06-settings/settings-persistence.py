"""Ordinary TV-only settings persistence. No files, history, media or permission scopes."""
from dataclasses import dataclass
from pathlib import Path
import re
import runpy
import socket
import time
import xml.etree.ElementTree as ET

PKG="com.fongmi.android.tv"
HOME=PKG+"/.ui.activity.HomeActivity"
CLEAN_HOME_TITLE="FongMi-Xray"
CARD_SIZE_HOME_TITLE="Atlas card size"
HOME_ROLES=(("vod","search","keep","connect","setting"),
            ("vod","live","search","keep","connect","setting"))
SETTINGS_CLICK_FAILURES=frozenset(("STORAGE_FOCUS_UNWITNESSED","STORAGE_FOCUS_CYCLE",
    "STORAGE_FOCUS_CHANGED","STORAGE_FOCUS_NO_PROGRESSION","STORAGE_FOCUS_OWNER_CHANGED",
    "STORAGE_FOCUS_BUDGET","STORAGE_UI_NOT_WITNESSED","STORAGE_PERMISSION_TARGET_CHANGED",
    "STORAGE_KEY_NOT_ACKNOWLEDGED"))
SETTINGS_ACTIVITIES=frozenset(("HomeActivity","SettingActivity"))
PID=re.compile(r"[1-9][0-9]{0,9}\Z")
BOX=re.compile(r"\[(\d{1,4}),(\d{1,4})\]\[(\d{1,4}),(\d{1,4})\]\Z")
LOCALES=(
    (("Off","On"),("Small","Medium","Large","Extra")),
    (("關","開"),("小","中","大","特大")),
    (("关","开"),("小","中","大","特大")),
)
PHASES=("A06_CLEAN_STOCK_SETTINGS","A06_WARM_PREFERENCES_READBACK",
        "A06_COLD_PREFERENCES_READBACK","A06_NORMAL_CONTROLS_RESTORED_AFTER_COLD")
DEFAULT=(False,2)
CHANGED=(True,3)

def need(ok,reason):
    if not ok:raise ValueError(reason)

def rid(n,id):
    return n.get("package")==PKG and n.get("resource-id")==PKG+":id/"+id

def area(node):
    m=BOX.fullmatch(node.get("bounds",""))
    if m is None:return None
    x,y,a,b=map(int,m.groups())
    return (x,y,a,b) if 0<=x<a<=4096 and 0<=y<b<=4096 else None

@dataclass(frozen=True)
class Owned:
    window:tuple
    pid:str
    locale:int
    values:tuple
    bounds:tuple

def owned(surface,pid):
    if (surface is None or not isinstance(pid,str) or PID.fullmatch(pid) is None
            or not isinstance(surface.owner,tuple) or len(surface.owner)!=3
            or surface.owner[1]!=PKG or not surface.owner[2].endswith(".SettingActivity")):
        return None
    result=[]
    for key,text in (("incognito","incognitoText"),("size","sizeText")):
        rows=[n for n in surface.nodes if rid(n,key)]
        values=[n for n in surface.nodes if rid(n,text)]
        if len(rows)!=1 or len(values)!=1:return None
        row,val=rows[0],values[0]
        loc,value_area=area(row),area(val)
        if (loc is None or value_area is None or not any(n is val for n in row.iter("node"))
                or row.get("enabled")!="true" or row.get("focusable")!="true" or row.get("clickable")!="true"
                or not(loc[0]<=value_area[0]<value_area[2]<=loc[2] and
                       loc[1]<=value_area[1]<value_area[3]<=loc[3])):
            return None
        result.append((val.get("text",""),loc))
    (inc,ib),(size,sb)=result
    if min(ib[2],sb[2])>max(ib[0],sb[0]) and min(ib[3],sb[3])>max(ib[1],sb[1]):return None
    options=[(i,(bool(tog.index(inc)),cards.index(size))) for i,(tog,cards) in enumerate(LOCALES)
             if inc in tog and size in cards]
    if len(options)!=1:return None
    locale,vals=options[0]
    return Owned(surface.owner,pid,locale,vals,(ib,sb))

def stable(d,expected):
    def listed():
        s=owned(d.snapshot(PKG,"SettingActivity"),d.pid)
        return s if s and s.values==expected and d.owns(PKG,"SettingActivity")==s.window else None
    s=d.wait(listed,"A06_PREFERENCE_READBACK_UNWITNESSED",12)
    need(listed()==s,"A06_PREFERENCE_OWNER_CHANGED")
    return s

def change(d,before,kind):
    need(kind in ("incognito","size"),"A06_PREFERENCE_SCOPE")
    need(stable(d,before.values)==before,"A06_PREFERENCE_OWNER_CHANGED")
    d.click(lambda n:rid(n,kind),cls="SettingActivity",anchor=before.window)
    flags,idx=before.values
    after=stable(d,((not flags,idx) if kind=="incognito" else (flags,(idx+1)%4)))
    need((after.window,after.pid,after.locale,after.bounds)==(before.window,before.pid,before.locale,before.bounds),
         "A06_PREFERENCE_OWNER_CHANGED")
    return after

def home(d,prior):
    need(d.pid==prior.pid and d.owns(PKG,"SettingActivity")==prior.window,"A06_EXIT_OWNER")
    d.back(prior.window)
    return d.screen("HomeActivity")

def cold(d,prior):
    number=d.pid
    back=home(d,prior)
    need(d.owns(PKG,"HomeActivity")==back and d.pid==number,"A06_RESTART_OWNER")
    stop=d.sh("am","force-stop",PKG,timeout=5,check=False)
    need(stop.returncode==0 and not stop.stdout.strip(),"A06_RESTART_ACK")
    def gone():
        got=d.sh("pidof",PKG,timeout=3,check=False)
        return got.returncode==1 and not got.stdout.strip()
    d.wait(gone,"A06_OLD_PID_STILL_PRESENT",10)
    current=d.launch()
    need(isinstance(current,str) and PID.fullmatch(current) is not None and current!=number,"A06_NEW_PID_UNWITNESSED")
    d.pid=current
    d.screen("HomeActivity")
    d.settings()

def trial(d,report):
    d.settings()
    fresh=stable(d,DEFAULT)
    report(PHASES[0])
    applied=change(d,change(d,fresh,"incognito"),"size")
    home(d,applied);d.settings()
    warm=stable(d,CHANGED)
    need((warm.pid,warm.locale)==(fresh.pid,fresh.locale),"A06_WARM_OWNER")
    report(PHASES[1])
    cold(d,warm)
    current=stable(d,CHANGED)
    need(current.locale==fresh.locale,"A06_LOCALE_CHANGED")
    report(PHASES[2])
    restored=change(d,current,"incognito")
    # Stock cycles Extra -> Small -> Medium -> Large; verify each normal edge.
    for _ in range(3):restored=change(d,restored,"size")
    need(restored.values==DEFAULT,"A06_RESTORE_MISMATCH")
    cold(d,restored)
    readback=stable(d,DEFAULT)
    need(readback.locale==fresh.locale,"A06_LOCALE_CHANGED")
    home(d,readback)
    report(PHASES[3])
    return True

def settings_reader(storage,tv,until,*,source=CLEAN_HOME_TITLE):
    need(type(source) is str and source in (CLEAN_HOME_TITLE,CARD_SIZE_HOME_TITLE),"A06_HOME_TITLE_SCOPE")
    raw_shell=tv["shell"]
    # Reuse the existing witnessed TV func-row parser; no VOD, network,
    # catalog setup or other side effects are invoked by loading the file.
    home_state=runpy.run_path(str(Path(__file__).resolve().parents[1]/"tv-ci-vod.py"))["home_state"]
    rejected=tv.get("Stop",ValueError)

    def bounded_shell(*args,timeout=20,check=True):
        left=until-time.monotonic()
        need(left>=0.1,"A06_ACTIVE_DEADLINE")
        result=raw_shell(*args,timeout=min(timeout,left),check=check)
        need(time.monotonic()<until,"A06_ACTIVE_DEADLINE")
        return result

    class Reader(storage["Driver"]):
        def settings(self):
            def exact_window(activity):
                win=self.owns(PKG,activity)
                short=".ui.activity."+activity
                return win if win is not None and win[2] in (short,PKG+short) else None

            home=self.wait(lambda:exact_window("HomeActivity"),"A06_HOME_SCREEN_UNWITNESSED",10)
            owner_pid=self.pid

            def inspect():
                need(self.pid==owner_pid,"A06_HOME_OWNER_CHANGED")
                # snapshot already double-checks the actual focused window
                # and PID. Only probe again on a refused observation.
                surface=self.snapshot(PKG,"HomeActivity")
                window=surface.owner if surface is not None else exact_window("HomeActivity")
                need(self.pid==owner_pid and window==home,"A06_HOME_OWNER_CHANGED")
                if surface is None:return None
                menu=home_state(surface.nodes,source=source)
                return menu if menu is not None and menu.roles in HOME_ROLES else None

            anchor=self.wait(inspect,"A06_HOME_FUNCTION_ROW_UNWITNESSED",12)

            def settle(focuses,reason):
                previous=None
                def settled():
                    nonlocal previous
                    item=inspect()
                    if (item is None or item.surface!=anchor.surface or item.roles!=anchor.roles or
                            item.focus not in focuses):
                        previous=None
                        return None
                    if item==previous:return item
                    previous=item
                    return None
                return self.wait(settled,reason,12)

            prior=settle((*anchor.roles,"title"),"A06_HOME_FUNCTION_FOCUS_UNWITNESSED")
            # One title-to-row move and up to five actual right neighbours.
            # The card roots share an ID (or have none); identify each by the
            # exact visible child function label, never by changed coordinates.
            for _ in range(len(anchor.roles)+1):
                if prior.focus=="setting":
                    self.key(home,"DPAD_CENTER")
                    return self.wait(lambda:exact_window("SettingActivity"),
                                     "A06_SETTINGS_SCREEN_UNWITNESSED",10)
                if prior.focus=="title":
                    key="DPAD_DOWN"
                    expected=anchor.roles
                else:
                    i=anchor.roles.index(prior.focus)
                    key="DPAD_RIGHT"
                    expected=(anchor.roles[i+1],)
                self.key(home,key)
                prior=settle(expected,"A06_HOME_FOCUS_MOVE_UNWITNESSED")
            raise ValueError("A06_HOME_NAVIGATION_BOUND")

        def click(self,select,*,cls,anchor):
            need(cls=="SettingActivity","A06_PREFERENCE_SCOPE")
            try:
                return super().click(select,cls=cls,anchor=anchor)
            except (rejected,ValueError) as error:
                code=str(error)
                if code in SETTINGS_CLICK_FAILURES:
                    raise ValueError("A06_SETTINGS_"+code.removeprefix("STORAGE_")) from None
                raise

        def launch(self):
            # Same stock launcher intent as the host runner, but with every
            # operation bounded by this case's own active cutoff.
            out=self.sh("am","start","-W","-a","android.intent.action.MAIN","-c",
                        "android.intent.category.LAUNCHER","-f","0x10200000","-n",HOME,timeout=50)
            need("Status: ok" in out.splitlines(),"A06_RESTART_ACK")
            def resumed():
                state=self.sh("dumpsys","activity","activities",timeout=4)
                return any("ResumedActivity" in line and (HOME in line or
                    PKG+"/"+PKG+".ui.activity.HomeActivity" in line) for line in state.splitlines())
            self.wait(resumed,"A06_COLD_HOME_NOT_RESUMED",12)
            return self.sh("pidof",PKG,timeout=3)

        def snapshot(self,pkg=PKG,cls=None):
            # Only the two explicit app activities may be inspected here.
            need(pkg==PKG and cls in SETTINGS_ACTIVITIES,"A06_SETTINGS_WINDOW_SCOPE")
            self.check()
            owner=self.owns(pkg,cls)
            if owner is None:return None
            need(until-time.monotonic()>=23,"A06_SETTINGS_READ_BUDGET")
            leaf=f"/data/local/tmp/atlas593-a06-{time.monotonic_ns()}.xml"
            try:
                dumped=self.sh("uiautomator","dump",leaf,timeout=12,check=False)
                code=outcome(dumped)
                if code=="ERROR: could not get idle state.":raise ValueError("A06_SYSTEM_IDLE_UNWITNESSED")
                if code!="UI hierchary dumped to: "+leaf:return None
                text=outcome(self.sh("cat",leaf,timeout=2,check=False))
                if text is None or len(text)>180000 or "<!" in text:return None
                try:root=ET.fromstring(text)
                except ET.ParseError:return None
                if (root.tag!="hierarchy" or len(root)!=1 or root[0].tag!="node" or root[0].get("package")!=pkg
                        or any(n.get("focused")=="true" and n.get("package")!=pkg for n in root.iter("node"))):
                    return None
                nodes=storage["clean_nodes"](text,pkg)
            finally:
                # The active clock cannot erase responsibility for this exact
                # scratch file. Use only the existing cleanup reserve.
                gone=raw_shell("rm","-f",leaf,timeout=2,check=False)
                need(getattr(gone,"returncode",1)==0,"A06_OWN_XML_CLEANUP")
            return storage["Surface"](owner,nodes) if nodes and self.owns(pkg,cls)==owner else None
    return Reader(dict(tv,shell=bounded_shell),until)


def outcome(result):
    return result.stdout.strip() if getattr(result,"returncode",1)==0 and type(getattr(result,"stdout",None)) is str else None


def run(tv,storage,scope,report,*,deadline):
    # This sidecar has not been wired to a hosted test job. A caller must provide
    # an already SHA-attested fresh stock test app and preserve its uninstall.
    need(scope==("A06_PREFS","arm64-v8a",30,"1",True,True)
         and type(scope) is tuple and type(scope[2]) is int
         and type(scope[4]) is bool and type(scope[5]) is bool
         and type(deadline) is float and 420<=deadline-time.monotonic()<=1120
         and {name for _,name in socket.if_nameindex()}=={"lo"}
         and callable(report),"A06_PREFERENCE_SCOPE_NOT_RUN")
    sh=tv["shell"]
    need(sh("getprop","ro.kernel.qemu",timeout=3)=="1" and sh("getprop","ro.build.version.sdk",timeout=3)=="30",
         "A06_PREFERENCE_DEVICE_NOT_RUN")
    driver=settings_reader(storage,tv,deadline-45)
    pid=sh("pidof",PKG,timeout=3)
    need(isinstance(pid,str) and PID.fullmatch(pid),"A06_PREFERENCE_FOREGROUND_PID")
    driver.pid=pid
    def guarded_report(value):
        driver.check()
        report(value)
    return trial(driver,guarded_report)
