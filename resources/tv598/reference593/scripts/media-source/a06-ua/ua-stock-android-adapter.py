"""Scoped disposable stock Android UI adapter; never installs or starts an emulator."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
import math,os,re,socket,time

D=Path(__file__).resolve().parent
API=run_path(str(D/"ua-settings-sidecar.py"))
PKG=API["PKG"]
SUFFIX={x:(".ui.activity."+x,PKG+".ui.activity."+x) for x in ("SettingActivity","SettingPlayerActivity","HomeActivity")}
PID=API["PID"]
REL=re.compile(r"(?m)^[ \t]*mCurrentFocus=Window\{([a-f0-9]{1,16}) u0 "+re.escape(PKG)+r"/([A-Za-z0-9_.$]+)\}[ \t]*$")

def need(ok,label):
    if not ok:raise ValueError(label)
def result(r):
    out=getattr(r,"stdout",None)
    return (out.strip() if getattr(r,"returncode",1)==0 and type(out) is str else None)
def sanity(raw):
    return (type(raw) is str and len(raw)<=700000 and "<!" not in raw and
           sum(line.lstrip().startswith("mCurrentFocus=") for line in raw.splitlines())==1)

class Adapter:
    def __init__(self,sh,stock,settings,deadline,serial,now=time.monotonic):
        need(type(deadline) is float and math.isfinite(deadline) and
             now()+610<=deadline<=now()+1120 and re.fullmatch(r"[a-f0-9]{16}",serial),
             "A06_UA_HOSTED_BUDGET")
        self.raw,self.stock,self.settings,self.deadline,self.serial,self.now=sh,stock,settings,deadline,serial,now
        self.cut=deadline-57.;self.i=0
    @property
    def pid(self):return self.settings.pid
    def sh(self,*args,timeout=6,check=True):
        left=self.cut-self.now()
        need(left>=.25,"A06_UA_HOSTED_DEADLINE")
        r=self.raw(*args,timeout=min(left,timeout),check=check)
        need(self.now()<self.cut,"A06_UA_HOSTED_DEADLINE")
        return r
    def wait(self,get,code,duration):
        cap=min(self.now()+duration,self.cut)
        while self.now()<cap:
            result_=get()
            need(self.now()<cap,code)
            if result_:return result_
            time.sleep(.2)
        raise ValueError(code)
    def window(self,which):
        raw=self.sh("dumpsys","window",timeout=4)
        if not sanity(raw):return None
        m=REL.findall(raw)
        if len(m)!=1 or m[0][1] not in SUFFIX[which] or self.sh("pidof",PKG,timeout=3)!=self.pid:
            return None
        return m[0][0],PKG,m[0][1]
    def snapshot(self):
        anchor=self.window("SettingPlayerActivity")
        if anchor is None:return None
        self.i+=1
        need(self.i<=275 and self.now()+15<self.cut,"A06_UA_SNAPSHOT_BUDGET")
        path=f"/data/local/tmp/atlas-ua593-{self.serial}-{self.i}.xml"
        need(result(self.sh("test","!","-e",path,timeout=2,check=False))=="" and
             result(self.sh("test","!","-L",path,timeout=2,check=False))=="","A06_UA_XML_ALREADY_EXISTS")
        created=False
        try:
            # Bound the duration above AOSP API30 dump's internal idle timer;
            # an expired active action does not remove cleanup responsibility.
            own=self.raw("uiautomator","dump",path,timeout=min(12,self.cut-self.now()),check=False)
            if result(own)!="UI hierchary dumped to: "+path:
                return None
            created=True
            if self.now()>=self.cut:return None
            need(result(self.sh("test","!","-L",path,timeout=2,check=False))=="" and
                 result(self.sh("test","-f",path,timeout=2,check=False))=="","A06_UA_XML_NOT_OWNED")
            size=result(self.sh("stat","-c","%s",path,timeout=2,check=False))
            need(type(size) is str and re.fullmatch(r"[1-9][0-9]{0,5}",size) and int(size)<=100000,
                 "A06_UA_XML_OVERSIZE")
            readback=result(self.sh("cat",path,timeout=3,check=False))
            if readback is None or not 0<len(readback)<=100000 or "<!" in readback:return None
            safe=self.window("SettingPlayerActivity")==anchor
            return API["Snapshot"](anchor[0],self.pid,"SettingPlayerActivity",readback) if safe else None
        finally:
            # When a dump response is lost we do not assume another run owns
            # anything: this writable filename was exclusively absent before
            # our unique attempt. Do not clean files outside this single name.
            if created or self.now()<self.deadline-3:
                need(result(self.raw("rm","-f",path,timeout=3,check=False))=="","A06_UA_XML_CLEANUP")
    def verify(self,view,*,editor=False):
        got=self.snapshot()
        need(got is not None and API["observe"](got)==view and
             (not editor or view.modal and view.focus=="text"),"A06_UA_STOCK_VIEW_CHANGED")
        hold=self.window("SettingPlayerActivity")
        need(hold is not None and hold[0]==view.window and view.pid==self.pid,"A06_UA_STOCK_WINDOW_CHANGED")
        return hold
    def key(self,view,key):
        need(key in ("DPAD_DOWN","DPAD_RIGHT","DPAD_CENTER"),"A06_UA_DPAD_SCOPE")
        hold=self.verify(view)
        need(result(self.sh("input","dpad","keyevent","KEYCODE_"+key,timeout=4,check=False))=="",
             "A06_UA_DPAD_ACK")
    def type(self,view,value):
        need(value in (API["TYPED"],API["DISCARDED"]) and view.value=="","A06_UA_INPUT_SCOPE")
        self.verify(view,editor=True)
        need(result(self.sh("input","text",value,timeout=4,check=False))=="","A06_UA_EDITOR_INPUT_ACK")
    def clear(self,view):
        need(view.value==API["TYPED"],"A06_UA_CLEAR_SCOPE")
        self.verify(view,editor=True)
        need(result(self.sh("input","keyevent","KEYCODE_MOVE_END",timeout=4,check=False))=="","A06_UA_EDITOR_CURSOR_ACK")
        self.verify(view,editor=True)
        need(result(self.sh("input","keyevent",*(["KEYCODE_DEL"]*len(API["TYPED"])),timeout=5,check=False))=="",
             "A06_UA_EDITOR_DELETE_ACK")
    def open_player(self):
        # Existing reviewed Settings entry identifies semantic Home cards.
        parent=self.settings.settings()
        need(self.window("SettingActivity")==parent,"A06_UA_SETTINGS_PARENT_CHANGED")
        self.settings.click(lambda node: self.stock["rid"](node,"player"),cls="SettingActivity",anchor=parent)
        return self.wait(lambda:self.window("SettingPlayerActivity"),"A06_UA_PLAYER_SETTINGS_NOT_READ",10)
    def cold_player(self,old):
        current=self.verify(old)
        self.settings.key(current,"BACK")
        stage=self.wait(lambda:self.window("SettingActivity"),"A06_UA_BACK_SETTINGS_NOT_READ",10)
        self.settings.key(stage,"BACK")
        self.wait(lambda:self.window("HomeActivity"),"A06_UA_BACK_HOME_NOT_READ",10)
        prior=self.pid
        need(result(self.sh("am","force-stop",PKG,timeout=5,check=False))=="","A06_UA_STOP_ACK")
        def absent():
            x=self.sh("pidof",PKG,timeout=3,check=False)
            return getattr(x,"returncode",0)==1 and x.stdout.strip()==""
        self.wait(absent,"A06_UA_OLD_PID_RETAINED",7)
        after=self.settings.launch()
        need(type(after) is str and PID.fullmatch(after) and after!=prior,"A06_UA_NEW_PID_NOT_READ")
        self.settings.pid=after
        self.wait(lambda:self.window("HomeActivity"),"A06_UA_COLD_HOME_NOT_READ",12)
        self.open_player()
        return after

def attach(sh,tv,storage,prefs,report,pin,*,deadline,confirmed,shell_id,interfaces=socket.if_nameindex):
    """Caller still owns APK SHA, install, ordinary launcher and scoped retirement."""
    # Avoid silently reserving host resources or treating Android 9 as 11.
    need(confirmed is True and callable(report) and re.fullmatch(r"[a-f0-9]{64}",pin)
         and {name for _,name in interfaces()}=={"lo"},"A06_UA_HOSTED_STOCK_SCOPE")
    boot=tuple(sh("getprop",key,timeout=4) for key in
               ("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"))
    need(boot==("30","1","libndk_translation.so","1"),"A06_UA_HOSTED_STOCK_PLATFORM")
    apk=sh("pm","path",PKG,timeout=4)
    path=re.fullmatch(r"package:(/data/app/[A-Za-z0-9_.~+=/-]{1,200}/base[.]apk)",apk) if type(apk) is str else None
    need(path is not None and not any(part in ("",".","..") for part in path[1].split("/")[1:]),
         "A06_UA_HOSTED_INSTALLED_APK_PATH")
    h=sh("sha256sum",path[1],timeout=7)
    need(type(h) is str and re.fullmatch(re.escape(pin)+r"[ \t]+\*?"+re.escape(path[1]),h),
         "A06_UA_HOSTED_INSTALLED_APK_SHA")
    given=prefs["settings_reader"](storage,tv,deadline-57.)
    pid=sh("pidof",PKG,timeout=3)
    need(type(pid) is str and PID.fullmatch(pid),"A06_UA_HOSTED_START_PID")
    given.pid=pid
    d=Adapter(sh,storage,given,deadline,shell_id)
    d.open_player()
    return API["journey"](d,pid,report)
