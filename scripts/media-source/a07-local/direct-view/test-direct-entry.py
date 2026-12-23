from hashlib import sha256
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as N
from xml.etree.ElementTree import Element
P=Path(__file__).resolve().parent
A=run_path(str(P/"direct-entry.py")); F=A["F"];APP=A["APP"];SYS=A["SYSTEM"]
nonce="abcdef1234567890"; d,m,v,r,l=F["fixture_paths"](nonce)
loc=(d,m,v,r,((m,sha256(l).hexdigest()),(v,F["PIN"])))
args,v=A["route"](nonce,loc)
app_win=("1a",APP,".ui.activity.HomeActivity");vid_win=("2b",APP,".ui.activity.VideoActivity")
sys_win=("3a",SYS,".Settings$AppManageExternalStorageActivity")
class Fake:
    def __init__(self,bad):
        self.bad=bad;self.t=100.;self.events=[];self.current=app_win;self.pid="5503";self.grant_possible=False
        self.granted=(bad=="not-fresh")
    def now(self):return self.t
    def sh(self,*a,timeout,check=True):
        self.t+=.05
        if a[0]=="getprop":
            return dict(zip(("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"),
                         ("30","1","libndk_translation.so","0" if self.bad=="boot" else "1")))[a[1]]
        if a[:1]==("pidof",):return "5504" if self.bad=="new-pid" and self.current!=app_win else self.pid
        if a[0]=="sha256sum":
            assert a[1]==v
            return ("f"*64 if self.bad=="hash" else F["PIN"])+"  "+v
        if a[:4]==("cmd","package","resolve-activity","--brief"):
            assert a[4:]==args
            return (A["EXTERNAL"] if self.bad!="chooser" else "android/.ResolverActivity")
        if a==("cat","/proc/uptime"):return "35.10 29.10"
        if a[:3]==("am","start","-W"):
            assert a[3:]==args and not self.events
            self.events.append("VIEW")
            if self.bad!="no-permission":self.current=sys_win
            return N(returncode=1 if self.bad=="start-failed" else 0,stdout="Status: ok\n")
        raise AssertionError(a[0])
    def screen(self,cls):
        got=self.owns(APP,cls)
        if got is None:raise ValueError("SCREEN_UNWITNESSED")
        return got
    def owns(self,pkg,cls=None):
        return self.current if self.current[1]==pkg and (cls is None or self.current[2].endswith("."+cls)) else None
    def wait(self,r,label,n):
        y=r()
        if not y:raise ValueError(label)
        self.t+=.2;return y
    def permission_switch(self):
        def read():
            z=Element("node",{"class":"android.widget.Switch","checkable":"true","checked":str(self.granted).lower()})
            return N(owner=sys_win),z
        return sys_win,read
    def click(self,role,*,pkg,anchor):
        node=Element("node",{"class":"android.widget.Switch","checkable":"true","checked":"false"})
        assert pkg==SYS and anchor==sys_win and role(node) and self.grant_possible
        self.events.append("PERMIT")
        self.granted=self.bad!="did-not-grant"
    def back(self,owner):
        assert owner==sys_win and self.current==sys_win and self.granted
        self.events.append("BACK");self.current=vid_win if self.bad!="wrong-player" else app_win
def run(d,what=loc):
    return A["enter"](d,d,nonce,what,checked_package=lambda:d.bad!="wrong-apk",
                   no_player=lambda:d.bad!="busy",clock=d.now,cut=400.)
for name,moves in (("ok",["VIEW","PERMIT","BACK"]),("wrong-apk",[]),("boot",[]),("busy",[]),("hash",[]),
 ("chooser",[]),("start-failed",["VIEW"]),("no-permission",["VIEW"]),("not-fresh",["VIEW"]),
 ("new-pid",["VIEW"]),("did-not-grant",["VIEW","PERMIT"]),("wrong-player",["VIEW","PERMIT","BACK"])):
    f=Fake(name)
    try:y=run(f)
    except ValueError as e:y=str(e)
    assert f.events==moves,(name,y,f.events)
    if name=="ok":assert y==(app_win,vid_win,35100)
    else:assert isinstance(y,str),(name,y)
resolver=A["valid_resolution"];right=A["EXTERNAL"]
meta="priority=0 preferredOrder=0 match=0x608000 specificIndex=-1 isDefault=true"
for value,ok in ((right,True),(meta+"\n"+right,True),(right+"\n"+right,False),(meta+"\ncom.sample/.ExternalActivity",False),
                 (meta.replace("true","false")+"\n"+right,False),(right+"\nignored",False),("",False)):
    assert resolver(value)==ok,value
try:run(Fake("ok"),(d,m,m,r,loc[-1]))
except ValueError as e:assert str(e)=="A07_DIRECT_FILE_SCOPE"
else:raise AssertionError("a playlist was announced as direct MP4")
print("A07_STANDARD_FILE_VIEW_FAKE_ANDROID 12/12; real case requires admitted package and visible ordinary system permission; no injected grants")
print("A07_STANDARD_RESOLVE_AND_PATH_GATES 8/8; no chooser spoofing, no playlist replays")
