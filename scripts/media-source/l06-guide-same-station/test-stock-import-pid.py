"""Published L06 imported stock driver at a fake ADB boundary, no APK or Android."""
from pathlib import Path
from runpy import run_path
from hashlib import sha1
from types import SimpleNamespace as N
from xml.etree.ElementTree import Element,SubElement,tostring
import time

P=Path(__file__).resolve().parent
Q=P.parent
def pin(path,sha):
    p=Q/path;b=p.read_bytes()
    assert sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==sha
    return run_path(str(p))
A=pin("tv-ci-live-import.py","121b610e4a35be588d940694c1d6350d1c0e3b0d")
S=pin("tv-ci-source-storage.py","fcbdbf4e575af0855982fe841a5784f4425327c6")
V=pin("tv-ci-vod.py","b19c2649afbb11804241f8d5191d5e21d24626e8")
PKG=S["PKG"];current="21509"
def require(ok,msg):
    if not ok:raise ValueError(msg)
def xml():
    root=Element("hierarchy")
    def n(p,name,box,**extra):
        return SubElement(p,"node",{"resource-id":PKG+":id/"+name if name else "","package":PKG,
                                   "bounds":box,"enabled":"true","class":"android.view.View",**extra})
    face=n(root,"","[0,0][900,700]")
    n(face,"title","[10,5][590,43]",text="FongMi-Xray",focusable="true")
    grid=n(face,"recycler","[0,51][880,699]")
    row=n(grid,"row_content","[6,55][820,240]",**{"class":"androidx.leanback.widget.HorizontalGridView"})
    for i,s in enumerate(("Vod","Search","Keep","Connect","Setting")):
        l=9+i*132
        c=n(row,"",f"[{l},67][{l+115},193]",clickable="true",focusable="true",focused=str(i==4).lower())
        n(c,"text",f"[{l+3},93][{l+103},146]",text=s)
    return tostring(root,encoding="unicode")
class Bound(A["Bound"]):
    def wait(self,probe,reason,secs=None):
        for _ in range(3):
            result=probe()
            if result:return result
        raise ValueError(reason)
class Device:
    def __init__(self,bad="none"):
        self.bad=bad;self.scene="HomeActivity";self.keys=[];self.dumps=0;self.out=False;self.pid_calls=0;self.file=None
    def sh(self,*a,timeout,check=True):
        assert timeout>0
        if a==("dumpsys","window"):
            return f"mCurrentFocus=Window{{abc120 u0 {PKG if self.bad!='foreign' else 'fixture.other'}/.ui.activity.{self.scene}}}"
        if a==("pidof",PKG):
            self.pid_calls+=1
            return "21510" if self.bad=="stale" or (self.bad=="switch" and self.pid_calls>=2) else current
        if a[:2] in (("test","-e"),("test","-L")):
            assert not self.file
            return N(returncode=1,stdout="")
        if a[:2]==("uiautomator","dump"):
            self.dumps+=1; assert self.file is None
            self.file=a[2];return N(returncode=0,stdout="UI hierchary dumped to: "+a[2])
        if a[0]=="cat":
            assert a[1]==self.file
            return N(returncode=0,stdout=xml())
        if a[:2]==("rm","-f"):
            assert self.file==a[2];self.file=None;return ""
        if a==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
            self.keys.append("CENTER");self.scene="SettingActivity";return N(returncode=0,stdout="")
        raise AssertionError(a)
    def bound(self):
        cut=time.monotonic()+120.
        d={"shell":self.sh,"require":require,"Stop":ValueError}
        return Bound(d,cut,time.monotonic,lambda _:None)
F=run_path(str(P/"stock_sidecar.py"))["bind_normal_import"]
def go(mode,args=None):
    d=Device(mode);b=d.bound()
    actual=A if args is None else args
    try:
        if mode=="legacy":
            driver=A["driver"](S,{},b,b,"a"*16)
            assert driver.pid==""
        else:
            driver=F(actual,S,{},b,b,"a"*16,"+"+current if mode=="bad-text" else current)
        prev=d.sh("pidof",PKG,timeout=1)
        driver.home_settings() # actual frozen normal adapter, not a mock button helper
        status=(driver.pid,prev,d.scene, bool(driver.owns(PKG,"SettingActivity")))
    except ValueError as e:
        status=str(e)
    assert d.file is None
    return status,d.keys,d.dumps
normal=go("normal")
assert normal[:2]==((current,current,"SettingActivity",True),["CENTER"]),normal
assert go("legacy")==("STORAGE_SURFACE_UNWITNESSED",[],0)
for kind,out in (("stale","NORMAL_HOME_OWNER"),("switch","NORMAL_HOME_OWNER"),("foreign","NORMAL_HOME_OWNER"),
                 ("bad-text","NORMAL_PID_SCOPE")):
    assert go(kind)==("L06_SAME_CHANNEL_"+out,[],0)
def bad_factory(*a):
    d=A["driver"](*a);d.pid="9921";return d
assert go("prebound",{"driver":bad_factory})==("L06_SAME_CHANNEL_NORMAL_DRIVER_PREBOUND",[],0)
print("L06_OWNED_IMPORT_PID_AB 7/7: old rejects Home without input, new normal Settings D-pad; stale/foreign/prebound all refuse")
