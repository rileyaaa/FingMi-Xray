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

def cfg(kind,focused,home_title,index,screen=(1280,720)):
    r=E.Element("hierarchy")
    hd=screen==(1920,1080)
    assert screen in ((1280,720),(1920,1080))
    def elem(parent,cls,box,role="",*,exact=False,**extra):
        if hd and not exact:box=tuple((v*3)//2 for v in box)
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
        # 1080p physical samples use the independently run exact Java
        # Product/AutoSize projection, not the evidence parser's predictor.
        w,h=((233,310),(277,369),(339,452),(432,576))[index] if hd else F["design"](screen,320,index)
        anchor,y,gap,caption=(63,408,48,42) if hd else (42,202,32,26)
        for i,label in enumerate(C["ITEMS"]):
            x=anchor+i*(w+gap)
            item=elem(row,"android.widget.FrameLayout",(x,y,x+w,y+h+caption),exact=True,
                clickable="true",focusable="true",focused="false")
            elem(item,"com.google.android.material.imageview.ShapeableImageView",(x,y,x+w,y+h),"image",exact=True)
            elem(item,"android.widget.TextView",(x,y+h,x+w,y+h+caption),"name",exact=True,text=label)
    return E.tostring(r,encoding="unicode")

open_url=build_opener(ProxyHandler({}))
class Device:
    def __init__(self,origin,bad=None,screen=(1280,720),*,retains_warm=False):
        self.t0=time.monotonic();self.origin=origin;self.bad=bad;self.screen=screen
        self.retains_warm=retains_warm;self.rejected_warm_fetch=0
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
            width,height=self.screen
            aw=width-20 if self.bad=="display" and self.i==3 else width
            ah=height-24 if self.bad=="vertical" and self.i==3 else height
            return Q["packet"](physical=(height,width),current=self.screen,app=(aw,ah),
                               focus=(w,PKG,".ui.activity."+self.scene))
        if a==("dumpsys","activity","activities"):
            return "    mResumedActivity: a "+PKG+"/.ui.activity.HomeActivity"
        if a[:2]==("uiautomator","dump"):
            assert a[2].startswith("/data/local/tmp/atlas593-a06-") and not self.inflight
            index=2 if self.bad=="size" and self.i==3 and self.scene=="HomeActivity" else self.i
            self.inflight[a[2]]=cfg(self.scene,self.focus,self.title,index,self.screen)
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
                if self.bad=="warm_fetch":
                    from urllib.error import HTTPError
                    try:self.seen(C["CAT"])
                    except HTTPError as exc:
                        with exc:
                            assert exc.code==503 and exc.read()==b""
                        self.rejected_warm_fetch+=1
                    else:raise AssertionError("old-style warm reload was not refused")
                elif not self.retains_warm and (self.bad!="no_fresh" or self.i!=3):
                    self.seen(C["CAT"])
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

for bad,expected in ((None,J["PHASES"]),("size","A06_CARD_GEOMETRY"),("display","A06_LAYOUT_WMS_INCOMPATIBLE_APP_VIEWPORT")):
    with C["fixture"]() as (origin,ledger):
        dev=Device(origin,bad,(1920,1080))
        try:result=dev.run(ledger)
        except ValueError as err:result=str(err)
        assert result==expected,(bad,result,expected)
        assert not dev.inflight
        if bad is None:assert dev.size_keys==4 and dev.hot==2 and dev.i==2
print("A06_STOCK_1080P_CARD_JOURNEY_HOST 3/3; exact Product dimensions, local HTTP and fake Android")

# The exact shipped stock journey still performs normal remote actions. Only
# the disposable catalogue evidence changes: retained warm result, genuine
# fresh cold loads, and a hard 503+non-pass for the prior warm network fetch.
for bad,expected in ((None,J["PHASES"]),("warm_fetch","A06_LAYOUT_WARM_OFFLINE_REQUEST"),
                     ("size","A06_CARD_GEOMETRY"),("old_pid","A06_OLD_PID_STILL_PRESENT")):
    with C["fixture"](warm_offline=True) as (origin,ledger):
        d=Device(origin,bad,retains_warm=True)
        try:out=d.run(ledger)
        except ValueError as e:out=str(e)
        assert out==expected,(bad,out)
        assert not d.inflight
        if bad is None:
            assert d.hot==2 and d.i==2 and d.size_keys==4 and not ledger.warm_attempt
            assert len([e for e in ledger.entries if e.kind=="CARDS"])==3
        if bad=="warm_fetch":
            assert d.rejected_warm_fetch==1 and d.hot==0
print("A06_WARM_RETAINED_STOCK_JOURNEY 4/4; exact current fixture and normal stock movement with fake device")
