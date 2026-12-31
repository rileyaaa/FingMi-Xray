"""P05 private adapter for an ordinary cold Launcher with unchanged package data."""
from pathlib import Path
from types import SimpleNamespace
from runpy import run_path
import ast,hashlib,math,re,time

D=Path(__file__).resolve().parent
A04="028150a03e9082e9da5f819453c0e0841ae034bd"
PKG="com.fongmi.android.tv";CLASS=".ui.activity.HomeActivity";LAUNCH=PKG+"/"+CLASS
E=run_path(str(D/"stock-epochs.py"))

def required(ok,why):
    if not ok:raise ValueError(why)

def pin(path):
    path=Path(path)
    required(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<20000,"P05_LAUNCHER_PIN")
    data=path.read_bytes()
    required(hashlib.sha1(b"blob "+str(len(data)).encode()+bytes(1)+data).hexdigest()==A04,"P05_LAUNCHER_PIN")
    source=data.decode()
    astobj=ast.parse(source)
    cold=[obj for obj in astobj.body if isinstance(obj,ast.FunctionDef) and obj.name=="cold"]
    required(len(cold)==1,"P05_LAUNCHER_PIN")
    compiled=compile(ast.Module(body=cold,type_ignores=[]),str(path),"exec")
    ctx={"PKG":PKG,"LAUNCH":LAUNCH,"require":required,"re":re}
    exec(compiled,ctx)
    return ctx["cold"]

def normal_cold(tv,vod,release,service,installed,pin_adapter,epoch,*,prior,sha,deadline,clock=time.monotonic):
    """Call only after the ordinary TV Back flow has already disposed playback."""
    required(type(epoch) is E["Epochs"] and epoch.pid==prior and type(prior) is int and prior>0
             and type(deadline) is float and math.isfinite(deadline) and 60<=deadline-clock()<=180
             and sha==epoch.scope[-1] and installed(tv["shell"],PKG)==sha,"P05_LAUNCHER_SCOPE")
    cold=pin(pin_adapter)
    def ready(kind):
        required(kind=="HomeActivity","P05_LAUNCHER_WRONG_ACTIVITY")
        got=vod["current_window"](tv,kind)
        required(isinstance(got,str) and bool(re.fullmatch("[0-9a-f]{1,20}",got)),"P05_LAUNCHER_HOME")
        return got, PKG, CLASS
    class Adapter:
        def left(self,n):
            required(self.cut-self.clock()>n,"P05_LAUNCHER_CUTOFF")
    frame=ready("HomeActivity")
    sh=tv["shell"]
    def positive_release():
        return (sh("pidof",PKG,timeout=3)==str(prior)
            and vod["current_window"](tv,"HomeActivity")==frame[0]
            and release["complete_stack_absent"](sh("dumpsys","media_session",timeout=4),0)
            and service(sh("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=5))
                =="SERVICE_NOT_LISTED")
    required(positive_release() and positive_release(),"P05_LAUNCHER_RELEASE_UNWITNESSED")
    a=Adapter()
    a.tv=tv
    a.cut=deadline
    a.clock=clock
    a.pid=str(prior)
    a.driver=SimpleNamespace(pid=a.pid)
    a.own=lambda owner,kind:ready(kind)==owner
    a.ready=ready
    a.release=release
    a.service=service
    next=cold(a,(str(prior),*frame))
    required(int(next[0])>0 and int(next[0])!=prior and installed(sh,PKG)==sha
             and vod["current_window"](tv,"HomeActivity")==next[1],"P05_LAUNCHER_NEW_OWNER")
    successor=int(next[0])
    return successor,epoch.advance(prior,successor,released=True,launcher=True,installed_sha=sha)
