"""Exercise the original stock Settings/Config drivers and real HTTP together; fake ADB only."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import build_opener,ProxyHandler
from xml.etree.ElementTree import Element,SubElement,tostring
import time

D=Path(__file__).resolve().parent
H=run_path(str(D/"category-hosted.py"))
R=run_path(str(D/"test-category-card-size.py"))
M=run_path(str(D/"test-default-window-metrics.py"))
V,K=H["V"],R["K"]; PKG=H["PKG"]
PIN="f"*64; APK="/data/app/~~fixture/base.apk"
PORT_OPEN=build_opener(ProxyHandler({}))
Q="?ac=detail&t=layout&pg=1"
MENUS=("vod","search","keep","connect","setting")
SIZES=("Small","Medium","Large","Extra")

def node(p,role,b,cls="android.widget.FrameLayout",**extra):
    tag={"package":PKG,"enabled":"true","class":cls,"bounds":"[%d,%d][%d,%d]"%b,**extra}
    if role:tag["resource-id"]=PKG+":id/"+role
    return SubElement(p,"node",tag)
def focus(active):
    return {"focusable":"true","clickable":"true","focused":str(active).lower()}
def result(text="",rc=0):
    return SimpleNamespace(returncode=rc,stdout=text)
def require(ok,why):
    if not ok:raise ValueError(why)

class Guest:
    def __init__(self,bad):
        self.bad=bad;self.scene="HomeActivity";self.focus="setting";self.name="FongMi-Xray"
        self.ed="";self.modal=False;self.pid=101001;self.restart=0;self.idx=2;self.visits=0
        self.route=None;self.xml={};self.actions=[];self.route_calls=[];self.keys=[];self.foreign=False;self.wms_reads=0
        self.submit_done=None;self.return_reads=0
    def window(self):
        a={"HomeActivity":1,"SettingActivity":9 if self.modal else 4,
           "VodActivity":16+self.visits}[self.scene]
        if self.bad=="route-screen" and self.scene=="VodActivity":a+=11
        return (hex(self.pid+a)[2:],PKG,".ui.activity."+self.scene)
    def screen(self):
        tree=Element("hierarchy")
        if self.scene=="VodActivity":
            idx=2 if self.bad=="warm-size" and self.visits==2 else self.idx
            tree.append(R["shape"](idx,"card-focus" if self.bad=="wrong-focus" else "valid")[0])
            return tostring(tree,encoding="unicode")
        root=node(tree,"root",(0,0,1280,720))
        if self.scene=="HomeActivity":
            node(root,"title",(20,20,620,55),"android.widget.TextView",text=self.name,**focus(self.focus=="title"))
            grid=node(root,"recycler",(0,60,1280,702))
            row=node(grid,"row_content",(10,68,1270,158))
            for i,item in enumerate(MENUS):
                x=24+155*i
                c=node(row,"",(x,82,x+140,146),**focus(self.focus==item))
                node(c,"text",(x+4,98,x+125,128),"android.widget.TextView",text=item.capitalize())
        elif self.modal:
            node(root,"text",(240,180,900,240),"android.widget.EditText",
                 text="unknown live input" if self.bad=="form-not-clean" else self.ed,**focus(self.focus=="text"))
            node(root,"positive",(240,255,900,310),"android.widget.Button",text="OK",**focus(self.focus=="positive"))
        elif self.name=="FongMi-Xray":
            node(root,"vod",(30,170,320,220),**focus(self.focus=="vod"))
        else:
            left=46
            for role,val in (("incognito","Off"),("size",SIZES[self.idx])):
                r=node(root,role,(left,170,left+288,225),**focus(self.focus==role))
                node(r,role+"Text",(left+4,177,left+280,220),"android.widget.TextView",text=val)
                left+=310
        return tostring(tree,encoding="unicode")
    def fetch(self,path,expected=200):
        port=self.route.split(":")[1]
        try:
            with PORT_OPEN.open("http://127.0.0.1:"+port+path,timeout=3.) as response:
                b=response.read();assert response.status==expected and len(b)==int(response.headers["Content-Length"])
        except HTTPError as e:
            assert e.code==expected==404;return
        if path.startswith(K["CAT"]):assert b==K["BODY"]
    def key(self,a):
        k=a.removeprefix("KEYCODE_");self.keys.append((self.scene,self.focus,k))
        if k=="BACK":
            assert self.scene in ("VodActivity","SettingActivity") and not self.modal
            self.focus="vod" if self.scene=="VodActivity" else "setting"
            self.scene="HomeActivity";return result()
        if self.scene=="HomeActivity" and k in ("DPAD_LEFT","DPAD_RIGHT"):
            idx=MENUS.index(self.focus)+(1 if k=="DPAD_RIGHT" else -1)
            assert 0<=idx<len(MENUS)
            self.focus=MENUS[idx];return result()
        if self.scene=="HomeActivity" and k=="DPAD_CENTER":
            if self.focus=="setting":
                self.scene="SettingActivity";self.focus="vod" if self.name=="FongMi-Xray" else "size";return result()
            assert self.focus=="vod" and self.name==K["TITLE"]
            self.scene="VodActivity";self.visits+=1
            if self.bad=="no-body":self.fetch(K["CAT"]+Q.replace("pg=1","pg=2"),404)
            else: self.fetch(K["CAT"]+Q)
            if self.bad=="duplicate":self.fetch(K["CAT"]+Q)
            return result()
        assert self.scene=="SettingActivity"
        if self.modal:
            if k=="DPAD_DOWN":
                assert self.focus=="text";self.focus="positive";return result()
            assert k=="DPAD_CENTER" and self.focus=="positive" and self.ed.endswith(K["CONFIG"])
            self.fetch(K["CONFIG"]);self.fetch(K["CAT"]);self.modal=False
            self.submit_done=len(self.keys)
            self.name=K["TITLE"];self.focus="size";return result()
        assert k=="DPAD_CENTER"
        if self.focus=="vod" and self.name=="FongMi-Xray":
            self.modal=True;self.focus="text";return result()
        assert self.focus=="size"
        self.idx=(self.idx+1)%4
        return result()
    def sh(self,*a,timeout=4.,check=True):
        assert .05<timeout<=50
        self.actions.append(tuple(a[:2]))
        if a[0]=="getprop":
            return {"ro.build.version.sdk":"28" if self.bad=="api" else "30",
                    "sys.boot_completed":"1","ro.kernel.qemu":"1",
                    "ro.dalvik.vm.native.bridge":"libndk_translation.so"}[a[1]]
        if a==("pm","path",PKG):return "package:"+APK
        if a==("sha256sum",APK):return ("4"*64 if self.bad=="apk" else PIN)+"  "+APK
        if a==("pidof",PKG):
            n=str(self.pid) if self.pid>0 else ""
            return n if check else result(n,0 if n else 1)
        if a==("dumpsys","window"):
            t,p,c=self.window()
            if self.submit_done is not None and self.scene=="SettingActivity":
                self.return_reads+=1
                if self.bad=="original-lingers" and self.return_reads<=5 or self.bad=="original-never":
                    t=hex(self.pid+9)[2:]
                elif self.bad=="same-class-peer":
                    t=hex(self.pid+37)[2:]
                elif self.bad=="foreign-before-original" and self.return_reads==1:
                    t,p,c="ace1","com.android.settings",".Settings"
            return "mCurrentFocus=Window{%s u0 %s/%s}"%(t,p,c)
        if a==("sh","-c",M["G"]["COMMAND"]):
            assert self.scene=="VodActivity"
            self.wms_reads+=1
            pkt=M["packet"](focus=self.window() if self.bad!="route-screen" else ("ff31",PKG,".ui.activity.VodActivity"))
            if self.visits==1 and self.bad in ("wait-kind","unadapted","late-render-transition"):
                pending=(2,3) if self.bad=="late-render-transition" else (1,2)
                if self.wms_reads in pending:
                    return pkt.replace("mLayoutNeeded=false","mLayoutNeeded=true")
                if self.wms_reads>max(pending):
                    # API30 performs the pending layout before this new epoch.
                    return pkt.replace("mLayoutSeq=57","mLayoutSeq=58")
            if self.bad=="invalid-layout" and self.visits==1:
                return pkt.replace("mLayoutNeeded=false","mMissingFlag=false")
            return pkt
        if a==("dumpsys","activity","activities"):return f"mResumedActivity: ActivityRecord{{f0aa u0 {PKG}/.ui.activity.HomeActivity}}"
        if a[:2]==("uiautomator","dump"):
            assert not self.xml and a[2].startswith(("/data/local/tmp/atlas593-v02-","/data/local/tmp/atlas593-a06-"))
            self.xml[a[2]]=self.screen();return result("UI hierchary dumped to: "+a[2])
        if a[0]=="cat":
            assert len(self.xml)==1;return result(self.xml[a[1]])
        if a[:2]==("rm","-f"):
            assert len(self.xml)==1;self.xml.pop(a[2]);return result()
        if a[:2]==("input","text"):
            assert self.modal and self.focus=="text" and a[2]
            self.ed=("http://" if a[2]=="h" else self.ed+a[2])
            return ""
        if a[:3]==("input","dpad","keyevent"):return self.key(a[3])
        if a==("am","force-stop",PKG):
            assert self.scene=="HomeActivity"
            self.pid=-1;return result()
        if a[:3]==("am","start","-W"):
            assert self.pid==-1 and a[-1]==PKG+"/.ui.activity.HomeActivity"
            self.restart+=1;self.pid=101001 if self.bad=="same-pid" else 101001+200*self.restart
            self.scene="HomeActivity";self.focus="setting"
            return "Status: ok"
        raise AssertionError(a)
    def adb(self,*a,timeout):
        self.route_calls.append(a[:2])
        if a==("reverse","--list"):
            return "(reverse) "+self.route+" "+self.route if self.route else ""
        if a[:2]==("reverse","--no-rebind"):
            assert a[2]==a[3] and self.route is None
            self.route=a[2];return ""
        if a[:2]==("reverse","--remove"):
            assert a[2]==self.route and not self.foreign
            self.route=None;return ""
        raise AssertionError(a)
    def wait(self,read,code,limit):
        assert 0<limit<=50
        for _ in range(9):
            if fact:=read(): return fact
            time.sleep(.02)
        raise ValueError(code)

OK=("A06_NORMAL_CATEGORY_CARD_SIZE","arm64-v8a",30,"1","a"*40,True)
for bad,n,tail in (
    ("ok",3,H["PHASES"][-1]),("scope",0,"A06_CATEGORY_SIZE_HOSTED_SCOPE_NOT_RUN"),
    ("transport",0,"A06_CATEGORY_SIZE_HOSTED_SCOPE_NOT_RUN"),("time",0,"A06_CATEGORY_SIZE_HOSTED_SCOPE_NOT_RUN"),
    ("api",0,"A06_CATEGORY_SIZE_HOSTED_PLATFORM_OR_BYTES"),("apk",0,"A06_CATEGORY_SIZE_HOSTED_PLATFORM_OR_BYTES"),
    ("form-not-clean",0,"V02_LOCAL_CONFIG_EDITOR_NOT_EMPTY_OR_FOCUSED"),
    ("no-body",0,"A06_CATEGORY_SIZE_FRESH_EXACT_BODY"),
    ("duplicate",0,"A06_CATEGORY_SIZE_FRESH_EXACT_BODY"),("route-screen",0,"A06_LAYOUT_WMS_FOCUS_CHANGED"),
    ("wrong-focus",0,"A06_CATEGORY_SIZE_TAB_OR_CARD_UNWITNESSED"),("warm-size",1,"A06_CATEGORY_SIZE_POSTER_SIZE"),
    ("same-pid",2,"A06_NEW_PID_UNWITNESSED"),
    ("unadapted",0,"A06_LAYOUT_WMS_LAYOUT_NOT_SETTLED"),
    ("wait-kind",3,H["PHASES"][-1]),
    ("late-render-transition",3,H["PHASES"][-1]),
    ("invalid-layout",0,"A06_LAYOUT_WMS_LAYOUT_FIELDS_UNWITNESSED"),
):
    d=Guest(bad);facts=[]
    tv={"PKG":PKG,"shell":d.sh,"adb":d.adb,"wait":d.wait,"require":require,"Stop":ValueError}
    app=OK if bad!="scope" else (OK[0],"armeabi-v7a",*OK[2:])
    try:
        ans=H["run"](D.parent,tv,app,pin=PIN,report=facts.append,
                     deadline=time.monotonic()+(899. if bad=="time" else 1000.),
                     interfaces=lambda:((1,"lo"),(2,"eth0")) if bad=="transport" else ((1,"lo"),),
                     passive=bad in ("wait-kind","late-render-transition","invalid-layout"))
    except ValueError as e:ans=str(e)
    if bad=="same-pid":n=2
    assert ans==tail and facts==list(H["PHASES"][:n]),(bad,ans,facts,d.scene,d.focus)
    assert not d.route and not d.xml,(bad,d.route,d.xml)
    if bad in ("scope","transport","time","api","apk"):assert not d.keys and not d.route_calls
    if bad in ("ok","wait-kind","late-render-transition"):
        assert d.visits==4 and d.restart==2 and d.scene=="HomeActivity" and d.idx==2
        assert [(s,k) for s,f,k in d.keys if s=="VodActivity"]==[("VodActivity","BACK")]*4
        assert d.route_calls.count(("reverse","--no-rebind"))==d.route_calls.count(("reverse","--remove"))==1
print("A06_CATEGORY_HOSTED_ADAPTER_REAL_LOOPBACK 17/17; exact two UI readers, WMS packet, stock config, fake Android")

BASELINE=__import__("os").environ.get("ATLAS_CONFIG_BASELINE")=="1"
for defect,old_status,new_status,new_count in (
    ("original-lingers","V02_LOCAL_CONFIG_RETURN",H["PHASES"][-1],3),
    ("original-never","V02_LOCAL_CONFIG_RETURN","V02_LOCAL_CONFIG_RETURN",0),
    ("same-class-peer","V02_LOCAL_CONFIG_RETURN","V02_LOCAL_CONFIG_RETURN_FOREIGN",0),
    ("foreign-before-original",H["PHASES"][-1],"V02_LOCAL_CONFIG_RETURN_FOREIGN",0),
):
    d=Guest(defect);facts=[]
    tv={"PKG":PKG,"shell":d.sh,"adb":d.adb,"wait":d.wait,"require":require,"Stop":ValueError}
    try:
        found=H["run"](D.parent,tv,OK,pin=PIN,report=facts.append,
             deadline=time.monotonic()+1000.,interfaces=lambda:((1,"lo"),),passive=True)
    except ValueError as e:found=str(e)
    count=(3 if old_status==H["PHASES"][-1] else 0) if BASELINE else new_count
    assert found==(old_status if BASELINE else new_status) and len(facts)==count,(defect,found,facts)
    assert type(d.submit_done) is int and not d.route and not d.xml
    later=d.keys[d.submit_done:]
    if count:
        assert later and later[0]==("SettingActivity","size","BACK") and d.visits==4 and d.restart==2
    else:assert not later,(defect,later)
    print("CONFIG_RETURN_CONTRAST",defect,"OLD" if BASELINE else "CANDIDATE",found)
print("A06_CONFIG_RETURN_SAME_ORIGINAL_WINDOW 4/4; real HTTP, fake API30 WMS, no Android")
