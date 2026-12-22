"""Real local HTTP, exact stock navigation and Python observer with a fake ADB boundary."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
from urllib.request import build_opener,ProxyHandler
from xml.etree import ElementTree as E
import time
P=Path(__file__).resolve().parent
J=run_path(str(P/"stock-layout-journey.py"))
C=J["C"];F=J["F"];A=J["S"]
# The existing facts and Android DisplayInfo fixtures remain reusable.
Q=run_path(str(P/"test-default-window-metrics.py"))
PREFS=J["modules"](P.parent)["a06-settings/settings-persistence.py"]
PKG=PREFS["PKG"]
names=("Small","Medium","Large","Extra")

def cfg(kind,focused,home_title,index):
    r=E.Element("hierarchy")
    def elem(parent,cls,box,role="",**extra):
        props={"package":PKG,"enabled":"true","class":cls,"bounds":f"[{box[0]},{box[1]}][{box[2]},{box[3]}]",**extra}
        if role:props["resource-id"]=PKG+":id/"+role
        return E.SubElement(parent,"node",props)
    root=elem(r,"android.widget.FrameLayout",(0,0,1280,720))
    if kind=="SettingActivity":
        for i,(role,val) in enumerate((("incognito","Off"),("size",names[index]))):
            x=42+320*i
            row=elem(root,"android.widget.FrameLayout",(x,170,x+285,229),role,
                clickable="true",focusable="true",focused=str(role==focused).lower())
            elem(row,"android.widget.TextView",(x+4,183,x+272,223),role+"Text",text=val)
    else:
        elem(root,"android.widget.TextView",(40,20,800,55),"title",text=home_title,focusable="true")
        grid=elem(root,"androidx.leanback.widget.VerticalGridView",(20,60,1260,700),"recycler")
        menu=elem(grid,"androidx.leanback.widget.HorizontalGridView",(20,60,1260,180),"row_content")
        for i,n in enumerate(("Vod","Search","Keep","Connect","Setting")):
            x=35+195*i
            item=elem(menu,"android.widget.FrameLayout",(x,75,x+180,165),
                clickable="true",focusable="true",focused=str(i==4 and focused=="settings").lower())
            elem(item,"android.widget.TextView",(x+4,125,x+120,154),"text",text=n)
        row=elem(grid,"androidx.leanback.widget.HorizontalGridView",(20,195,1260,697),"row_content")
        w,h=F["design"]((1280,720),320,index)
        for i,label in enumerate(C["ITEMS"]):
            x=42+i*(w+32)
            item=elem(row,"android.widget.FrameLayout",(x,202,x+w,202+h+26),
                clickable="true",focusable="true",focused="false")
            elem(item,"com.google.android.material.imageview.ShapeableImageView",(x,202,x+w,202+h),"image")
            elem(item,"android.widget.TextView",(x,202+h,x+w,202+h+26),"name",text=label)
    return E.tostring(r,encoding="unicode")

open_url=build_opener(ProxyHandler({}))
class Device:
    def __init__(self,origin,bad=None):
        self.t0=time.monotonic();self.origin=origin;self.bad=bad
        self.pid=201010;self.scene="HomeActivity";self.title="FongMi-Xray"
        self.i=2;self.hot=0;self.warm=0;self.commands=[];self.cleanup=[]
        self.focus="settings";self.inflight={};self.arm=-1;self.size_keys=0
        self.identity_n=0
    def owns_bytes(self):
        self.identity_n+=1
        return not(self.bad=="identity" and self.identity_n>=3)
    def seen(self,path):
        with open_url.open(self.origin+path,timeout=3) as s:
            data=s.read()
        if path==C["CAT"]:assert data==C["BODY"]
    def seed(self,url,title,pid,cut):
        assert cut>time.monotonic()+300 and self.scene=="HomeActivity" and self.pid==int(pid)
        assert url==self.origin+C["CONFIG"] and title==C["TITLE"]
        if self.bad=="seed":return False
        self.seen(C["CONFIG"]);self.seen(C["CAT"]);self.title=title
        return True
    def sh(self,*a,timeout,check=True):
        assert timeout>0
        self.commands.append(a)
        if a==("pidof",PKG):
            assert self.pid>0 or not check
            return (NS(returncode=0 if self.pid>0 else 1,stdout=str(self.pid) if self.pid>0 else "")
                    if not check else str(self.pid))
        if a==("dumpsys","window"):
            w=hex(self.pid+int(self.scene=="SettingActivity"))[2:]
            return f"mCurrentFocus=Window{{{w} u0 {PKG}/.ui.activity.{self.scene}}}"
        if a==("sh","-c",A["W"]["COMMAND"]):
            w=hex(self.pid+int(self.scene=="SettingActivity"))[2:]
            w="ccffee" if self.bad=="focus" and self.i==3 else w
            aw=1260 if self.bad=="display" and self.i==3 else 1280
            ah=696 if self.bad=="vertical" and self.i==3 else 720
            return Q["packet"](app=(aw,ah),focus=(w,PKG,".ui.activity."+self.scene))
        if a==("dumpsys","activity","activities"):
            return "    mResumedActivity: a "+PKG+"/.ui.activity.HomeActivity"
        if a[:2]==("uiautomator","dump"):
            assert a[2].startswith("/data/local/tmp/atlas593-a06-") and not self.inflight
            index=2 if self.bad=="size" and self.i==3 and self.scene=="HomeActivity" else self.i
            self.inflight[a[2]]=cfg(self.scene,self.focus,self.title,index)
            return NS(returncode=0,stdout="UI hierchary dumped to: "+a[2])
        if a[0]=="cat":return NS(returncode=0,stdout=self.inflight[a[1]])
        if a[:2]==("rm","-f"):
            self.cleanup.append(a[2]);assert a[2] in self.inflight
            self.inflight.pop(a[2]);return NS(returncode=0,stdout="")
        if a==("am","force-stop",PKG):
            assert self.scene=="HomeActivity"
            if self.bad!="old_pid":self.pid=-1
            return NS(returncode=0,stdout="")
        if a[:3]==("am","start","-W"):
            assert a[-2:]==("-n",PREFS["HOME"]) and self.pid<0
            self.hot+=1;self.pid=201010+self.hot;self.scene="HomeActivity";self.focus="settings"
            self.seen(C["CAT"]);return "Status: ok"
        if a==("input","dpad","keyevent","KEYCODE_DPAD_CENTER"):
            if self.scene=="HomeActivity":
                assert self.focus=="settings"
                self.scene="SettingActivity";self.focus="size"
            else:
                assert self.focus=="size";self.i=(self.i+1)%4;self.size_keys+=1
                if self.bad!="no_fresh" or self.i!=3:self.seen(C["CAT"])
            return NS(returncode=0,stdout="")
        if a==("input","dpad","keyevent","KEYCODE_BACK"):
            assert self.scene=="SettingActivity"
            self.scene="HomeActivity";self.focus="settings";return NS(returncode=0,stdout="")
        raise AssertionError(a)
    def wait(self,f,name,secs=None):
        for _ in range(30):
            if v:=f():return v
            time.sleep(.015)
        raise ValueError(name)
    def run(self,ledger,secs=900.):
        return J["run"](P.parent,
               {"PKG":PKG,"shell":self.sh,"wait":self.wait,"require":PREFS["need"]},
               self.origin,ledger,self.seed,self.owns_bytes,deadline=time.monotonic()+secs)
for bad,expected in ((None,J["PHASES"]),("low","A06_LAYOUT_JOURNEY_NOT_RUN"),
  ("seed","A06_LAYOUT_NORMAL_SEED_UNWITNESSED"),("size","A06_CARD_GEOMETRY"),
  ("display","A06_LAYOUT_WMS_INCOMPATIBLE_APP_VIEWPORT"),("vertical",J["PHASES"]),
  ("focus","A06_LAYOUT_WMS_FOCUS_CHANGED"),("no_fresh","A06_LAYOUT_FRESH_CATALOGUE"),
  ("old_pid","A06_OLD_PID_STILL_PRESENT"),("identity","A06_LAYOUT_NEW_PID_NOT_VERIFIED")):
    with C["fixture"]() as (origin,ledger):
        d=Device(origin,bad)
        try:out=d.run(ledger,810. if bad=="low" else 900.)
        except ValueError as e:out=str(e)
        assert out==expected,(bad,out,d.i,d.hot)
        assert not d.inflight
        if bad in ("low","seed"):
            assert not any(c[0]=="input" for c in d.commands)
        if bad in (None,"vertical"):
            assert d.i==2 and d.hot==2 and d.size_keys==4 and d.scene=="HomeActivity" and len(d.cleanup)>20
print("A06_STOCK_LAYOUT_JOURNEY 10/10; real local catalogue, exact Settings parser and owned D-pad lifecycle, no Android")
