from pathlib import Path
from types import SimpleNamespace
import runpy
import unittest
import xml.etree.ElementTree as ET
P=runpy.run_path(str(Path(__file__).with_name("module-readback.py")))
PKG=P["PKG"]
D=P["DESCRIPTION"]
CLOCK=[50.]
PMAP={k:v for k,v in P["LABELS"].items()}
FLIP={"ABSENT":"Not installed","UNAVAILABLE":"Not available yet","CATALOG_FAILURE":"Operation failed","DOWNLOAD_ACTION":"Download"}
def win(n,name):return (n,PKG,".ui.activity."+name)
H=win("ef22","HomeActivity");S=win("ff11","SettingActivity");M=win("bc34","ModuleActivity");Q=win("cc43","ModuleActivity")
def root():return ET.fromstring('<hierarchy rotation="1"><node package="'+PKG+'" bounds="[0,0][1280,640]" enabled="true"/></hierarchy>')
def add(n,tag,bounds,text="",desc="",*,focus=False,action=False,on=True,pkg=PKG):
    return ET.SubElement(n,"node",{"resource-id":pkg+":id/"+tag,"package":pkg,"bounds":bounds,"text":text,"content-desc":desc,
        "focused":str(focus).lower(),"focusable":str(action).lower(),"clickable":str(action).lower(),"enabled":str(on).lower()})
def listing(at,kind,wrong):
    r=root();b=r[0]
    add(b,"label","[30,24][120,55]","Modules")
    c=add(b,"check","[1100,20][1250,68]","Check",action=True,focus=at=="check")
    if wrong=="GLOBAL_CHECK_BUSY":c.set("clickable","false")
    if wrong=="NOT_FOCUSABLE":c.set("focusable","false")
    if wrong=="NO_LOCAL_XML":return ""
    for i,(key,title) in enumerate(P["ROWS"]):
        t=90+85*i
        row=add(b,key,f"[30,{t}][1250,{t+64}]",focus=at==key,action=True)
        add(row,"title",f"[83,{t+8}][255,{t+52}]",title if wrong!="WRONG_TITLE" or key!="bdj" else "Other")
        if key=="bdj" and wrong in ("CHECKING","PENDING_INSTALL","STATUS_MISSING"):
            if wrong!="STATUS_MISSING":
                add(row,"progress",f"[1180,{t+15}][1220,{t+50}]",desc=
                    "Checking…" if wrong=="CHECKING" else "Confirm installation")
        else:
            add(row,"status",f"[1180,{t+15}][1220,{t+50}]",desc=FLIP[kind] if key=="bdj" else "Not installed")
        if wrong=="DUP_ROOT" and key=="bdj":
            add(b,key,f"[30,{t}][1250,{t+64}]",action=True)
    if wrong=="FOREIGN_FOCUS":
        add(b,"focus","[10,10][50,49]",focus=True,pkg="android")
    return ET.tostring(r,encoding="unicode")
def modal(kind,wrong):
    r=root();b=r[0]
    add(b,"title","[290,65][990,115]","BD-J" if wrong!="OTHER_DIALOG" else "Other")
    add(b,"description","[290,132][990,200]",D)
    if kind!="ABSENT" and wrong!="DOWNLOAD_WITHOUT_ERROR":
        add(b,"statusRow","[290,220][990,285]")
        label="Operation failed" if kind=="DOWNLOAD_ACTION" else FLIP[kind]
        add(b,"status","[307,230][975,263]",label if wrong!="DIALOG_WRONG_KIND" else "Checking…")
    if kind in ("CATALOG_FAILURE","DOWNLOAD_ACTION") and wrong not in ("MISSING_ERROR","DOWNLOAD_WITHOUT_ERROR"):
        add(b,"error","[290,298][990,352]","Failed: synthetic offline catalogue")
    if kind=="DOWNLOAD_ACTION":
        add(b,"test","[750,380][900,430]","Test" if wrong=="SUBSTITUTED_DOWNLOAD" else "Download",action=True,focus=True)
    if wrong in ("TEST_ENABLED","TEST_INERT"):
        add(b,"test","[750,380][900,430]","Test",action=True,on=wrong=="TEST_ENABLED")
    if wrong=="FAKE_STATUS":
        add(b,"status","[300,230][910,263]","Check passed")
    if wrong=="CHECK_ACTION":
        add(b,"externalAction","[750,380][900,430]","Download",action=True)
    return ET.tostring(r,encoding="unicode")
class TV:
    def __init__(self,kind,wrong="",initial="check"):
        self.kind,self.wrong,self.focus=kind,wrong,initial
        self.pid="173";self.owner=H;self.keys=[];self.proof=[];self.absence=0;self.views=0
    def owns(self,pkg,cls):return self.owner if self.owner[2].endswith("."+cls) and pkg==PKG else None
    def screen(self,cls):
        x=self.owns(PKG,cls)
        if not x:raise ValueError("FAKE_OWNER")
        return x
    def settings(self):
        assert self.owner==H;self.owner=S;return S
    def click(self,accept,*,cls,anchor):
        assert self.owner==anchor==S and cls=="SettingActivity"
        assert not accept(add(ET.Element("root"),"check","[30,42][400,85]","Check"))
        row=add(ET.Element("root"),"module","[30,42][400,85]",action=True)
        add(row,"(anonymous)","[40,48][370,80]","Modules")
        assert accept(row);self.owner=M
        self.keys.append("OPEN_MODULE")
    def wait(self,fn,why,_seconds):
        for _ in range(5):
            got=fn()
            if got is not None:return got
        raise ValueError(why)
    def key(self,owner,key):
        assert self.owner==owner
        self.keys.append(key)
        if key=="DPAD_DOWN" and self.owner==M:
            steps=("check","mpv","ocr","bdj")
            self.focus=steps[steps.index(self.focus)+1] if self.wrong!="NO_MOVEMENT" else self.focus
            if self.wrong=="WRONG_OWNER":self.owner=win("1234","ModuleActivity")
        elif key=="DPAD_CENTER" and self.owner==M:
            assert self.focus=="bdj"
            self.owner=Q
            if self.wrong=="NEW_PROCESS":self.pid="174"
        else:raise AssertionError(key)
    def back(self,owner):
        assert owner==self.owner
        self.keys.append("BACK")
        self.owner={Q:M,M:S,S:H}[owner]
        if self.wrong=="REPLACED_HOME" and self.owner==H:self.owner=win("abc1","HomeActivity")
    def read(self):
        self.views+=1
        kind=self.wrong
        if kind in ("LATER_READY","LATER_FOCUS_CHANGE"):
            if kind=="LATER_FOCUS_CHANGE" and self.views>=3:self.focus="mpv"
            kind="CHECKING" if self.views<=4 else ""
        return self.owner,modal(self.kind,kind) if self.owner==Q else listing(self.focus,self.kind,kind)
    def absent(self):
        self.absence+=1
        return self.wrong!="PKG_PRESENT" and not (self.wrong=="ARRIVED_DURING_EXIT" and self.absence>=3)
    def run(self):
        return P["journey"](self,self.read,self.absent,self.proof.append)
class Checks(unittest.TestCase):
    def test_normal_menu_three_offline_states_and_initial_focus(self):
        for kind in FLIP:
            for initial in ("check","bdj"):
                with self.subTest(kind=kind,start=initial):
                    t=TV(kind,initial=initial)
                    self.assertTrue(t.run());self.assertEqual(t.proof,list(P["PHASES"]))
                    self.assertEqual(t.keys,["OPEN_MODULE"]+(["DPAD_DOWN"]*3 if initial=="check" else [])+
                                     ["DPAD_CENTER","BACK","BACK","BACK"])
                    self.assertEqual(t.absence,3)
    def test_busy_global_check_is_passive_never_activated(self):
        t=TV("ABSENT","GLOBAL_CHECK_BUSY")
        self.assertTrue(t.run())
        self.assertEqual(t.keys,["OPEN_MODULE","DPAD_DOWN","DPAD_DOWN","DPAD_DOWN","DPAD_CENTER","BACK","BACK","BACK"])
        self.assertEqual(t.proof,list(P["PHASES"]))
    def test_clean_modal_explicitly_disabled_test_is_not_pressed(self):
        t=TV("ABSENT","TEST_INERT")
        self.assertTrue(t.run());self.assertEqual(t.keys.count("DPAD_CENTER"),1)
    def test_download_affordance_without_error_is_not_activated(self):
        t=TV("DOWNLOAD_ACTION","DOWNLOAD_WITHOUT_ERROR")
        self.assertTrue(t.run());self.assertEqual(t.keys.count("DPAD_CENTER"),1)
        self.assertEqual(t.keys[-3:],["BACK"]*3)
    def test_read_only_wait_for_async_bdj_without_hitting_check(self):
        f=TV("DOWNLOAD_ACTION","LATER_READY")
        self.assertTrue(f.run())
        self.assertEqual(f.keys.count("DPAD_CENTER"),1)
        self.assertEqual(f.proof,list(P["PHASES"]))
        for fault in ("LATER_FOCUS_CHANGE","PENDING_INSTALL","STATUS_MISSING","CHECKING"):
            f=TV("ABSENT",fault)
            with self.subTest(fault=fault),self.assertRaisesRegex(ValueError,r"^A08_MODULE_"):f.run()
            self.assertEqual(f.keys,["OPEN_MODULE"])
            self.assertEqual(f.proof,[])
    def test_unproved_list_never_navigates(self):
        for fault in ("DUP_ROOT","WRONG_TITLE","CHECKING","FOREIGN_FOCUS","PKG_PRESENT"):
            with self.subTest(fault=fault):
                t=TV("ABSENT",fault)
                with self.assertRaisesRegex(ValueError,r"^A08_MODULE_"):t.run()
                self.assertEqual(t.keys,["OPEN_MODULE"]);self.assertFalse(t.proof)
    def test_stuck_or_replaced_module_focus_never_opens_dialog(self):
        for fault in ("NO_MOVEMENT","WRONG_OWNER"):
            with self.subTest(fault=fault):
                t=TV("ABSENT",fault)
                with self.assertRaisesRegex(ValueError,r"^A08_MODULE_"):t.run()
                self.assertEqual(t.keys,["OPEN_MODULE","DPAD_DOWN"])
                self.assertEqual(len(t.proof),1)
    def test_bdj_dialog_is_read_only_and_fixed_code(self):
        for kind,fault in (("ABSENT","OTHER_DIALOG"),("ABSENT","TEST_ENABLED"),("ABSENT","FAKE_STATUS"),
                           ("ABSENT","CHECK_ACTION"),("CATALOG_FAILURE","MISSING_ERROR"),
                           ("CATALOG_FAILURE","DIALOG_WRONG_KIND"),("UNAVAILABLE","NEW_PROCESS"),
                           ("DOWNLOAD_ACTION","SUBSTITUTED_DOWNLOAD"),("DOWNLOAD_ACTION","MISSING_ERROR")):
            with self.subTest(fault=fault):
                t=TV(kind,fault)
                with self.assertRaisesRegex(ValueError,r"^A08_MODULE_"):t.run()
                self.assertEqual(t.keys,["OPEN_MODULE","DPAD_DOWN","DPAD_DOWN","DPAD_DOWN","DPAD_CENTER"])
                self.assertEqual(len(t.proof),1)
    def test_wrong_return_or_appeared_package_cannot_attest(self):
        for fault,count in (("ARRIVED_DURING_EXIT",1),("REPLACED_HOME",3)):
            t=TV("ABSENT",fault)
            with self.assertRaisesRegex(ValueError,r"^A08_MODULE_"):t.run()
            self.assertEqual(t.keys.count("BACK"),count);self.assertEqual(len(t.proof),2)
    def test_requires_clean_isolated_installed_proof_before_shell(self):
        ident={"attempt":"1","job":"android-test"};pin="1"*64
        base={"identity":ident,"v":99,"phase":"ANDROID_READY","final":None,"tests":{P["ABI"]:{
             "apk_sha256":pin,"install":"VERIFIED","cases":{P["CASE"]:"STARTED"}}}}
        class Socket:
            def if_nameindex(self):return [(1,"lo")]
        F=P["run"].__globals__; orig=F["socket"]; F["socket"]=Socket()
        try:
            for override,options in (({"v":98},{}),({"phase":"NOT_RUN"},{}),({"final":"INCOMPLETE"},{}),
                                     ({},{"sha":"2"*64}),({},{"deadline":88.}),({"tests":{"x86_64":{}}},{})):
                sh=lambda *a,**k:self.fail("ADB reached outside valid scope")
                receipt=SimpleNamespace(who=ident,load=lambda:{**base,**override})
                params={"sha":pin,"version":99,"deadline":600.,"clock":lambda:50.};params.update(options)
                with self.assertRaisesRegex(ValueError,"A08_MODULE_RUN_SCOPE"):
                    P["run"]({"REPORT":receipt,"shell":sh},{},{},lambda x:None,**params)
        finally:F["socket"]=orig
if __name__=="__main__":unittest.main(verbosity=2)
