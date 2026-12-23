"""Private device-side gate candidate for existing stock API30 renderer.
Normal dumpsys + temporary owned uiautomator XML, no foreign display or output.
"""
from pathlib import Path
from runpy import run_path
import math,re,secrets,time
D=Path(__file__).parent
if "T" not in globals():
    T=run_path(str(D/"focus-bounded-logo-pair.py"))
PKG="com.fongmi.android.tv"
W=re.escape(PKG)
# The same seven ordinary dumpsys/pidof calls with the same owner brackets,
# but one fixed read-only ADB transport round trip at each sample.
QUICK_PARTS=("pidof "+PKG,"dumpsys window","dumpsys activity activities",
             "dumpsys media_session","pidof "+PKG,"dumpsys window",
             "dumpsys activity activities")
QUICK_MARK="\n@@L06_OWNED_READ@@\n"
QUICK_COMMAND="set -e; "+"; printf '\\n@@L06_OWNED_READ@@\\n'; ".join(QUICK_PARTS)
RESUMED=re.compile(r"(?m)^[ \t]*mResumedActivity: ActivityRecord\{([0-9a-f]{1,20}) u0 "
                      +W+r"/(?:(?:"+W+r")?\.)ui\.activity\.LiveActivity t[1-9][0-9]{0,7}\}$")
FOCUSED=re.compile(r"(?m)^[ \t]*mCurrentFocus=Window\{([0-9a-f]{1,20}) u0 "
                       +W+r"/(?:(?:"+W+r")?\.)ui\.activity\.LiveActivity\}[ \t]*$")

def need(ok,why):
    if not ok:raise ValueError(why)

class Observer:
    def __init__(self,tv,proof,pid,uid,display,capture,cut,cleanup,*,clock=time.monotonic,bundled=False):
        need(type(pid) is type(uid) is int and 0<pid<100_000_000 and 10_000<=uid<=19_999 and
             type(cut) is type(cleanup) is float and math.isfinite(cut) and math.isfinite(cleanup)
             and 15<=cut-clock()<=1120 and 3<=cleanup-cut<=25 and callable(display) and callable(capture)
             and type(bundled) is bool,
             "L06_OBSERVER_ADMISSION")
        self.tv,self.proof,self.pid,self.uid,self.clock=tv,proof,pid,uid,clock
        self.display,self.capture,self.cut,self.cleanup=display,capture,cut,cleanup
        self.bundled=bundled
        self.folder=secrets.token_hex(8)
        self.count=0
        self.last_focus=None
    def shell(self,*arg,phase=None,timeout=3,check=True):
        cutoff=self.cut if phase is None else phase
        left=cutoff-self.clock()
        need(left>.13,"L06_OBSERVER_DEADLINE")
        reply=self.tv["shell"](*arg,timeout=min(timeout,left-.06),check=check)
        need(self.clock()<cutoff,"L06_OBSERVER_DEADLINE")
        return reply
    def parse_window(self,pid,got,activity):
        # Window tokens are scoped to the full same-package read, never from XML.
        if pid!=str(self.pid) or type(got) is not str or not 25<len(got)<280000:return None
        all_focus=[l for l in got.splitlines() if l.lstrip().startswith("mCurrentFocus=")]
        one=FOCUSED.fullmatch(all_focus[0]) if len(all_focus)==1 else None
        if one is None:return None
        if type(activity) is not str or not 25<len(activity)<180000:return None
        a=RESUMED.findall(activity)
        return (one[1],a[0]) if len(a)==1 else None
    def window(self,cut=None):
        pid=self.shell("pidof",PKG,phase=cut,timeout=2)
        if pid!=str(self.pid):return None
        got=self.shell("dumpsys","window",phase=cut,timeout=3)
        if type(got) is not str or not 25<len(got)<280000:return None
        activity=self.shell("dumpsys","activity","activities",phase=cut,timeout=3)
        return self.parse_window(pid,got,activity)
    def quick(self,cut=None):
        if self.bundled:
            got=self.shell("sh","-c",QUICK_COMMAND,phase=cut,timeout=3)
            if type(got) is not str or not 100<len(got)<1100200:return None
            parts=got.split(QUICK_MARK)
            if len(parts)!=len(QUICK_PARTS):return None
            pid,w1,a1,raw,pid2,w2,a2=parts
            f=self.parse_window(pid.strip(),w1,a1)
            if f is None or self.parse_window(pid2.strip(),w2,a2)!=f:return None
        else:
            f=self.window(cut)
            if f is None:return None
            raw=self.shell("dumpsys","media_session",phase=cut,timeout=3)
        if type(raw) is not str or not 40<len(raw)<180000:return None
        app=self.proof["parse"](raw,"Fixture0")
        if (app is None or app.owner!=(self.pid,self.uid,0) or app.status!="PLAYING" or
            app.title!="TITLE_MATCH" or app.active is not True or app.speed!=1.
            or type(app.position) is not int or app.position<0 or
            type(app.updated) is not int or app.updated<=0 or not app.record_tag):
            return None
        if not self.bundled and self.window(cut)!=f:return None
        ident=T["Identity"](self.pid,*f,app.record_tag,"Fixture0")
        return ident if T["known"](ident) else None
    def geometry(self,until=None):
        edge=self.cut if until is None else min(until,self.cut)
        need(self.clock()+.12<edge,"L06_OBSERVER_DEADLINE")
        val=self.display(edge)
        need(T["display_shape"](val) and self.clock()<edge,"L06_OBSERVER_DISPLAY")
        return val
    def frame(self,g,until):
        need(self.geometry(until)==g and type(until) is float and self.clock()<until<=self.cut,
             "L06_OBSERVER_FRAME")
        return self.capture(g,until)
    def screen(self,until):
        need(type(until) is float and .45<=until-self.clock()<=4.7 and until<=self.cut
             and self.count<10,"L06_OBSERVER_DRAWER_BUDGET")
        self.last_focus=None
        w=self.quick(until)
        need(T["known"](w),"L06_OBSERVER_SCREEN_OWNER")
        self.count+=1
        path="/data/local/tmp/atlas593-l06-"+self.folder+"-"+str(self.count)+".xml"
        before=self.clock()
        attempted=False
        if self.bundled:
            # Exact same two presence checks as the scoped legacy reader,
            # combined in one ordinary read-only shell transport. symlinks
            # that point nowhere still count as an occupied path.
            p=self.shell("sh","-c", 'test ! -e "$1" && test ! -L "$1"', "l06-no-existing",path,
                         phase=until,timeout=1.5,check=False)
            need(p.returncode==0 and p.stdout.strip()=="","L06_OBSERVER_EXISTS")
        else:
            for spec in ("-e","-L"):
                p=self.shell("test",spec,path,phase=until,timeout=1.5,check=False)
                need(p.returncode==1 and p.stdout.strip()=="","L06_OBSERVER_EXISTS")
        try:
            # The command's documented long idle deadline is NOT the test window.
            # A late or unavailable snapshot is only a finite observation refusal.
            left=until-self.clock()
            need(left>.25,"L06_OBSERVER_DRAWER_BUDGET")
            attempted=True
            try:
                r=self.tv["shell"]("uiautomator","dump",path,timeout=min(3.2,left-.08),check=False)
            except self.tv.get("Stop",OSError) as refused:
                if str(refused)=="ADB_SHELL_TIMEOUT":
                    raise ValueError("L06_OBSERVER_STOCK_TREE_TIMEOUT") from None
                raise
            raw=getattr(r,"stdout","")
            ack=getattr(r,"returncode",None)==0 and raw.strip()=="UI hierchary dumped to: "+path
            need(ack and self.clock()<until,"L06_OBSERVER_TREE_UNWITNESSED")
            data=self.shell("cat",path,phase=until,check=False)
            need(data.returncode==0 and type(data.stdout) is str and 33<=len(data.stdout)<=160000
                 and self.quick(until)==w,"L06_OBSERVER_STOCK_SCOPE")
            after=self.clock()
            need(before<after<until,"L06_OBSERVER_TREE_DEADLINE")
            return T["OwnedTree"](w,data.stdout,before,after)
        finally:
            # Both absence checks ran for a new private name. A successful
            # write can race a late/failed ACK; remove only this new leaf.
            if attempted:
                cleaned=self.shell("rm","-f",path,phase=self.cleanup,timeout=2,check=False)
                need(cleaned.returncode==0 and cleaned.stdout.strip()=="","L06_OBSERVER_REMOVE_UNWITNESSED")
    def read_focus(self,state,until):
        # Accept only the actual final successful snapshot from this evidence
        # window. Its caller will still re-check one actual WMS/media owner at
        # the key boundary; don't spend a third UiAutomator idle window.
        need(type(state) is T["State"] and self.clock()<until,"L06_OBSERVER_DEADLINE")
        self.last_focus=(state,self.clock())
    def own_focus(self,state,until):
        recent=self.last_focus
        self.last_focus=None  # one observation, at most one ordinary key
        return (recent is not None and recent[0]==state and
                0<=self.clock()-recent[1]<=.65 and self.clock()<until)
