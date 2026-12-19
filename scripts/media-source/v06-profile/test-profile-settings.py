"""Exact normal Settings/History adapters with guarded fake windows and real HTTP."""
from pathlib import Path
from types import SimpleNamespace as N
from xml.etree import ElementTree as ET
import runpy,time,unittest
P=Path(__file__).resolve().parent
T=runpy.run_path(str(P/"test-profile-journey.py"))
W,V,req,CLIPS=T["W"],T["V"],T["req"],T["CLIPS"]
NORMAL=W["Normal"];BAD=W["Refused"];PKG=W["PKG"]
class FakeSettings:
    def __init__(self,port,fault):
        self.port=port;self.fault=fault
        self.mode="Home";self.profile=None;self.value=""
        self.trace=[];self.hread=0
    def require(self,result,code):
        if not result:raise BAD(code)
    def screen(self,cls):
        answer=self.owns(PKG,cls)
        self.require(answer,"FAKE_WINDOW")
        return answer
    def owns(self,pkg,cls=None):
        a="HomeActivity" if self.mode=="Home" else "SettingActivity"
        if pkg!=PKG or cls not in (None,a):return None
        return "a"+{"Home":"1","Settings":"2","Editor":"3","History":"4"}[self.mode],PKG,".ui.activity."+a
    def snapshot(self,pkg,cls=None):
        owner=self.owns(pkg,cls)
        if not owner:return None
        r=ET.Element("node")
        def add(parent,key,b,txt="",**k):
            conf={"package":PKG,"resource-id":PKG+":id/"+key,
                  "enabled":"true","text":txt,"bounds":b,
                  "focusable":"true","clickable":"true"}
            conf.update(k)
            return ET.SubElement(parent,"node",conf)
        n=add(r,"decor","[0,0][1280,720]")
        if self.mode=="Home":
            add(n,"title","[20,20][280,85]",W["NAMES"].get(self.profile,"FongMi-Xray"),clickable="false")
            grid=add(n,"recycler","[0,95][1280,710]")
            rail=add(grid,"row_content","[15,105][1260,280]",**{"class":V["MENU_ROW"]})
            names=V["HOME_LABELS"]
            for i,role in enumerate(names):
                if role=="live":continue
                x=20+190*i
                c=add(rail,"",f"[{x},112][{x+155},240]",focused=str(role=="setting").lower())
                c.set("resource-id","")
                add(c,"text",f"[{x+2},150][{x+150},210]",sorted(names[role],key=lambda t:(not t.isascii(),len(t),t))[0],
                    clickable="false",focusable="false")
        if self.mode=="Settings":
            for i,(key,value) in enumerate((("vod","Catalog"),("vodHistory","History"),("vodUrl",W["NAMES"].get(self.profile,"")))):
                add(n,key,f"[60,{70+i*100}][580,{140+i*100}]",value)
        if self.mode=="Editor":
            add(n,"text","[90,200][1130,290]",self.value if self.fault!="entered" else "unrelated configured value",
                **{"class":"android.widget.EditText","focused":"true"})
            add(n,"positive","[150,340][260,400]","OK")
        if self.mode=="History":
            target=next(p for p in W["PROFILES"] if p!=self.profile)
            grid=add(n,"recycler","[40,170][1200,550]")
            add(grid,"text","[110,200][620,270]",W["NAMES"][target],focused="true")
            if self.fault=="duplicate":add(grid,"text","[110,310][620,380]",W["NAMES"][target])
        return N(owner=owner,nodes=list(r.iter("node")))
    def key(self,owner,k):
        assert owner==self.owns(PKG)
        self.trace.append(("key",k))
        assert (self.mode,k)==("Home","DPAD_CENTER")
        self.mode="Settings"
    def click(self,select,cls,anchor):
        view=self.snapshot(PKG,cls)
        assert view.owner==anchor
        chosen=[n for n in view.nodes if select(n)]
        assert len(chosen)==1
        n,=chosen
        action=n.get("resource-id").split("/")[-1]
        self.trace.append(("normal click",action))
        if (self.mode,action)==("Settings","vod"):self.mode="Editor"
        elif (self.mode,action)==("Editor","positive"):
            assert self.value.endswith(W["BOOT"])
            self.require(req(self.port,W["BOOT"])[0]==200,"BOOT")
            self.selected("north")
        elif (self.mode,action)==("Settings","vodHistory"):self.mode="History"
        elif (self.mode,action)==("History","text"):
            target=next(p for p in W["PROFILES"] if W["NAMES"][p]==n.get("text"))
            self.selected(target)
        else:raise AssertionError((self.mode,action))
    def selected(self,p):
        self.require(req(self.port,"/"+p+"/config.json")[0]==200,"PROFILE")
        self.require(req(self.port,"/"+p+"/api.json")[0]==200,"HOME")
        self.profile=p;self.mode="Settings"
    def work_shell(self,*a,**kw):
        assert self.mode=="Editor" and a[:2]==("input","text")
        self.trace.append(("text",a[2]=="h"))
        if a[2]=="h":
            self.value="http://"
        else:self.value+=a[2]
    def back(self,win):
        assert win==self.owns(PKG,"SettingActivity")
        assert self.mode=="Settings"
        self.mode="Home";self.trace.append(("normal BACK",))
    def wait(self,fn,why,_):
        for i in range(4):
            if x:=fn():return x
        raise BAD(why)
class Test(unittest.TestCase):
    def run_case(self,fault):
        with W["server"](V,CLIPS) as (origin,port,j):
            d=FakeSettings(port,fault)
            tv={"profile_driver":d,"wait":d.wait,"shell":d.work_shell}
            n=NORMAL(tv,V,{},None,None,j,"613",time.monotonic()+300,lambda *_:False)
            if fault=="entered":
                with self.assertRaisesRegex(BAD,"CONFIG_NOT_PRISTINE"):n.setup(origin+W["BOOT"])
                self.assertEqual(d.trace,[("key","DPAD_CENTER"),("normal click","vod")]);return
            gate=j.gate();n.setup(origin+W["BOOT"]);self.assertTrue(j.settled("north","home",gate))
            self.assertEqual(d.trace[:5],[("key","DPAD_CENTER"),("normal click","vod"),("text",True),("text",False),("normal click","positive")])
            if fault=="duplicate":
                with self.assertRaisesRegex(BAD,"CONFIG_HISTORY_TARGET"):n.switch("north","south")
                self.assertEqual(d.trace[-1],("normal click","vodHistory"))
                return
            for a,b in (("north","south"),("south","north")):
                gate=j.gate();n.switch(a,b);self.assertTrue(j.settled(b,"home",gate))
                self.assertEqual(d.trace[-3:],[("normal click","vodHistory"),("normal click","text"),("normal BACK",)])
    def test_normal_home_setup_profile_history_and_back(self):
        self.run_case("")
    def test_refuses_nonpristine_config_and_duplicate_target_without_commit(self):
        for fault in ("entered","duplicate"):
            with self.subTest(fault=fault):self.run_case(fault)
if __name__=="__main__":unittest.main(verbosity=2)
