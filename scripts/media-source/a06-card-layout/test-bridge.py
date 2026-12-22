"""Run exact V02 stock bootstrap and new A06 geometry in one local rehearsal."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
from xml.etree import ElementTree as E
import time

P=Path(__file__).resolve().parent
run_path(str(P/"test-default-window-metrics.py"),run_name="__main__")
run_path(str(P/"test-catalogue-poster-contract.py"),run_name="__main__")
A=run_path(str(P/"bridge.py"))
Q=run_path(str(P/"test-stock-layout-journey.py"))
run_path(str(P/"test-warm-cards-publication.py"),run_name="__main__",init_globals={"STOCK_PROJECTION":Q})
run_path(str(P/"test-integrated-extra-reveal.py"),run_name="__main__",init_globals={"STOCK_PROJECTION":Q})
D=Q["Device"];PKG=Q["PKG"]; C=A["C"]
PIN="f"*64; APK="/data/app/~~public-fixture/base.apk"
class Guest(D):
    def __init__(self,bad=None,*,retains_warm=False):
        super().__init__(None,retains_warm=retains_warm)
        self.bad=bad;self.fakebind=None;self.modal=False;self.ed="";self.user=[];self.reversed=[]
    def adb(self,*a,timeout):
        self.reversed.append(a)
        if a==("reverse","--list"):
            return "" if self.fakebind is None else "(reverse) "+self.fakebind+" "+self.fakebind
        if a[:2]==("reverse","--no-rebind"):
            assert self.fakebind is None and a[2]==a[3]
            self.fakebind=a[2];self.origin="http://127.0.0.1:"+a[2][4:];return ""
        if a[:2]==("reverse","--remove"):
            assert a[2]==self.fakebind
            self.fakebind=None;return ""
        raise AssertionError(a)
    def source_xml(self,modal):
        x=E.Element("hierarchy")
        def add(p,role,rect,**extra):
            return E.SubElement(p,"node",{"package":PKG,"enabled":"true","resource-id":PKG+":id/"+role,
                                          "bounds":rect,**extra})
        root=add(x,"root","[0,0][1280,720]")
        if modal:
            add(root,"text","[300,300][990,360]",**{"class":"android.widget.EditText",
                "clickable":"true","focusable":"true","focused":str(self.focus=="text").lower(),
                "text":"A different source" if self.bad=="nonempty" else self.ed})
            add(root,"positive","[310,390][610,443]",clickable="true",focusable="true",
                focused=str(self.focus=="positive").lower(),text="OK")
        else:
            add(root,"vod","[240,200][900,262]",clickable="true",focusable="true",focused="true")
        return E.tostring(x,encoding="unicode")
    def sh(self,*a,timeout,check=True):
        if a[0]=="getprop":
            self.user.append(a);return {"ro.build.version.sdk":"30","sys.boot_completed":"1","ro.kernel.qemu":"1",
              "ro.dalvik.vm.native.bridge":"libndk_translation.so"}[a[1]]
        if a==("pm","path",PKG):self.user.append(a);return "package:"+APK
        if a==("sha256sum",APK):self.user.append(a);return ("2"*64 if self.bad=="apk" else PIN)+"  "+APK
        if a==("dumpsys","window") and self.modal:
            return f"mCurrentFocus=Window{{{self.pid+2:x} u0 {PKG}/.ui.activity.SettingActivity}}"
        if a[:2]==("uiautomator","dump") and a[2].startswith("/data/local/tmp/atlas593-v02-"):
            assert not self.inflight
            self.inflight[a[2]]=(self.source_xml(self.modal) if self.scene=="SettingActivity" else
                  Q["cfg"](self.scene,self.focus,self.title,self.i))
            return NS(returncode=0,stdout="UI hierchary dumped to: "+a[2])
        if a[:2]==("input","text"):
            assert self.modal and self.focus=="text"
            self.user.append(("FORM_VALUE",))
            if a[2]=="h":self.ed="http://"
            else:self.ed="http://"+a[2]
            return ""
        if a==("input","dpad","keyevent","KEYCODE_DPAD_DOWN") and self.modal:
            assert self.focus=="text"
            self.focus="positive";self.user.append(("DIALOG_DOWN",));return NS(returncode=0,stdout="")
        if a==("input","dpad","keyevent","KEYCODE_DPAD_CENTER") and self.scene=="SettingActivity" and self.title!=C["TITLE"]:
            if not self.modal:
                self.modal=True;self.focus="text";self.user.append(("CONFIG_EDITOR",))
            else:
                assert self.ed==self.origin+C["CONFIG"] and self.focus=="positive"
                self.user.append(("CONFIG_SAVE",))
                self.seen(C["CONFIG"]);self.seen(C["CAT"])
                self.title=C["TITLE"];self.modal=False;self.focus="size"
            return NS(returncode=0,stdout="")
        return super().sh(*a,timeout=timeout,check=check)

for kind,expected,count in ((None,A["PHASES"][-1],3),("nonempty","V02_LOCAL_CONFIG_EDITOR_NOT_EMPTY_OR_FOCUSED",0),
  ("apk","A06_LAYOUT_PLATFORM_OR_BYTES",0),("abi","A06_LAYOUT_HOSTED_SCOPE_NOT_RUN",0),
  ("transport","A06_LAYOUT_HOSTED_SCOPE_NOT_RUN",0),("time","A06_LAYOUT_HOSTED_SCOPE_NOT_RUN",0)):
    g=Guest(kind); facts=[]
    scope=(A["CASE"],"armeabi-v7a" if kind=="abi" else A["ABI"],30,"1","a"*40,True)
    try:
        result=A["run"](P.parent,{"PKG":PKG,"shell":g.sh,"adb":g.adb,"wait":g.wait,"require":Q["PREFS"]["need"]},
            scope,pin=PIN,report=facts.append,deadline=time.monotonic()+(864. if kind=="time" else 950.),
            interfaces=lambda:((1,"lo"),(2,"eth0")) if kind=="transport" else ((1,"lo"),))
    except ValueError as e:result=str(e)
    assert result==expected,(kind,result,g.focus,g.title,g.modal,g.hot,g.i,g.user)
    assert len(facts)==count and g.fakebind is None and not g.inflight
    if kind is None:
        assert facts==list(A["PHASES"][:-1]) and g.user.count(("FORM_VALUE",))==2 and g.user.count(("CONFIG_SAVE",))==1
        assert g.hot==2 and g.i==2 and g.size_keys==4 and sum(x[:2]==("reverse","--remove") for x in g.reversed)==1
    if kind in ("apk","abi","transport","time"):assert not g.reversed and not g.commands
    if kind=="nonempty":assert ("FORM_VALUE",) not in g.user and len(g.reversed)>=3
print("A06_EXACT_STOCK_CONFIG_AND_CARD_GEOMETRY_BRIDGE 6/6; real HTTP, fake device; no Android")

# The production pin is required before any ADB, source editor or reverse.
for kind in (None,"warm_fetch","unverified"):
    with __import__("tempfile").TemporaryDirectory(prefix="tv-a06-readback-") as scratch:
        root=P.parent if kind!="unverified" else Path(scratch)/"scripts/media-source"
        assert A["warm_source"](root)==(kind!="unverified")
        g=Guest(kind,retains_warm=True);facts=[]
        approval=(A["CASE"],A["ABI"],30,"1","a"*40,True)
        try:
            got=A["run"](root,{"PKG":PKG,"shell":g.sh,"adb":g.adb,"wait":g.wait,
                "require":Q["PREFS"]["need"]},approval,pin=PIN,report=facts.append,
                deadline=time.monotonic()+950.,interfaces=lambda:((1,"lo"),),warm_offline=True)
        except ValueError as e:got=str(e)
        want={None:A["PHASES"][-1],"warm_fetch":"A06_LAYOUT_WARM_OFFLINE_REQUEST",
              "unverified":"A06_LAYOUT_WARM_REBIND_PRODUCT"}[kind]
        assert got==want and g.fakebind is None and not g.inflight,(kind,got)
        if kind is None:assert facts==list(A["PHASES"][:-1]) and g.hot==2 and g.i==2
        if kind=="warm_fetch":assert facts==[A["PHASES"][0]] and g.rejected_warm_fetch==1 and g.hot==0
        if kind=="unverified":assert not facts and not g.reversed and not g.commands and not g.user
print("A06_PINNED_REBIND_NORMAL_BRIDGE 3/3; runtime fake, stock product byte gate and real HTTP")
