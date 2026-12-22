"""Run the exact host Android-case dispatch on a fake device; never execute ADB."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import runpy,time,unittest
HERE=Path(__file__).resolve().parent
TV=runpy.run_path(str(HERE.parent/"tv-emulator-test.py"))
CI=TV["CI"]
A=runpy.run_path(str(HERE/"acceptance.py"))
D=runpy.run_path(str(HERE/"test-settings-persistence.py"))
ABI="arm64-v8a"
PIN="1"*64
X={"run":"891","attempt":"1","source":"3"*40,"job":"android-test"}
FILE="/data/app/~~api30/synthetic-owner/base.apk"
STOCK="stock.apk"

class Dispatch(unittest.TestCase):
    def one(self,mode,budget):
        calls=[]
        with TemporaryDirectory(prefix="a06-stock-case-") as t:
            folder=Path(t)
            r=CI["Receipt"](folder/"owned-proof",X)
            r.start(regression=True,a06_settings=True)
            for phase in CI["PHASES"][1:]:r.advance(phase)
            def adb(*p,**__):
                calls.append(p)
                if p==("uninstall",TV["PKG"]):return "Success"
                if p[:2]==("logcat","-b") or p[:2]==("logcat","-d"):return ""
                raise AssertionError(p)
            def shell(*p,**__):
                calls.append(p)
                if p==("dumpsys","activity","lastanr"):return "synthetic not-an-ANR"
                if p==("pm","clear",TV["PKG"]):return "Success"
                if p==("pm","path",TV["PKG"]):return "package:"+FILE
                if p==("sha256sum",FILE):return ("2"*64 if mode=="wrong" else PIN)+"  "+FILE
                raise AssertionError(p)
            def start():
                calls.append(("HOME",));return "420"
            def package(abi,apk,pin):
                assert (abi,apk.name,pin)==(ABI,STOCK,PIN)
                calls.append(("A01_ATTESTED_FIXTURE_ONLY",))
            def select(path):
                p=Path(path)
                if p==HERE/"acceptance.py":return A
                if p.name=="tv-ci-source-storage.py":return {}
                raise AssertionError(f"runner sent unrelated suite: {p.name}")
            with patch.dict(TV["batch"].__globals__,REPORT=r,adb=adb,shell=shell,start=start,package_info=package), \
                    patch.object(TV["runpy"],"run_path",select), \
                    patch.dict(A["P"],run=lambda *x,deadline:A["P"]["trial"](D["Fake"](),x[-1])):
                failed=TV["batch"](ABI,folder/STOCK,folder,PIN,regression=(None,time.monotonic()+budget))
            result=r.load()["tests"][ABI]
            self.assertEqual(calls[-1],("uninstall",TV["PKG"]))
            if mode=="ready":
                self.assertEqual(failed,[])
                self.assertEqual(result["cases"],{"A06_PREFS":"VERIFIED"})
                self.assertEqual(tuple(result["proof"]["A06_PREFS"]),A["P"]["PHASES"])
                self.assertTrue(CI["complete"](r.load()))
            elif mode=="short":
                self.assertEqual(failed,["A06_PREFS"])
                self.assertEqual(result["cases"],{"A06_PREFS":"NOT_RUN"})
                self.assertFalse(result["proof"])
                self.assertNotIn(("pm","clear",TV["PKG"]),calls)
                self.assertNotIn(("HOME",),calls)
            else:
                self.assertEqual(failed,["A06_PREFS"])
                self.assertEqual(result["cases"],{"A06_PREFS":"ASSERTION_NOT_MET"})
                self.assertFalse(result["proof"])
    def test_only_a06_on_same_stock_install_and_all_phases(self):
        self.one("ready",530)
    def test_low_budget_never_enters_settings_or_resets_the_app(self):
        self.one("short",300)
    def test_installed_hash_mismatch_never_advances_preferences(self):
        self.one("wrong",530)

# Run the actual batch, package_info, stock receipt and both exact modules.
# Only the ADB process boundary (and wall clock) is simulated.
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
from types import SimpleNamespace as NS
import xml.etree.ElementTree as ET

STORAGE=runpy.run_path(str(HERE.parent/"tv-ci-source-storage.py"))
STAGE=runpy.run_path(str(HERE.parent/"tv-ci-local-sources-stage.py"))
P=A["PKG"]
LABELS=A["P"]["PHASES"]
MANIFEST=("primaryCpuAbi=arm64-v8a\nversionCode=593 minSdk=24\nversionName=5.9.3")
APK_BYTES=b"synthetic bytes for this fake install only"
APK_PIN=hashlib.sha256(APK_BYTES).hexdigest()

class Guest:
    def __init__(self,issue=""):
        self.issue=issue;self.now=1000.;self.xml={};self.keys=[];self.calls=[]
        self.pid=None;self.generation=0;self.frame=0;self.page="HomeActivity";self.focus="vod"
        self.installed=False;self.pins=0;self.val=[False,2];self.done=0
    def mono(self):return self.now
    def sleep(self,delta):self.now+=delta
    def activate(self):
        if self.page=="HomeActivity":
            assert self.focus=="settings"
            self.page="SettingActivity";self.frame+=1;self.focus="size"
        elif self.focus=="incognito":self.val[0]=not self.val[0]
        elif self.focus=="size":self.val[1]=(self.val[1]+1)%4
        else:raise AssertionError("foreign control")
    def key(self,k):
        self.keys.append((self.page,k,self.focus))
        if k=="DPAD_CENTER":self.activate();return
        if k=="BACK" and self.page=="SettingActivity":
            self.page="HomeActivity";self.focus="settings";return
        if self.page=="HomeActivity":
            if self.issue=="HOME_STUCK":self.drift=True;return
            if k=="DPAD_DOWN":
                assert self.focus=="title";self.focus="vod";return
            assert k=="DPAD_RIGHT" and self.focus in self.home_roles
            if self.issue=="HOME_PID_CHANGED":self.pid="980"
            if self.issue=="HOME_WINDOW_CHANGED":self.frame+=1
            if self.issue=="HOME_RESUME_OTHER":self.focus="title";return
            step=2 if self.issue=="HOME_SKIP" else 1
            self.focus=self.home_roles[self.home_roles.index(self.focus)+step]
            return
        if self.issue=="SETTINGS_STUCK":return
        destinations={("SettingActivity","size","DPAD_DOWN"):"incognito",
                      ("SettingActivity","incognito","DPAD_UP"):"size"}
        self.focus=destinations[(self.page,self.focus,k)]

    @property
    def home_roles(self):
        return (("vod","live","search","keep","connect","settings") if self.issue=="HOME_TITLE_OPTIONAL_LIVE"
                else ("vod","search","keep","connect","settings"))
    def tree(self):
        root=ET.Element("hierarchy")
        def elem(parent,rid,bounds,text="",focus=False,action=False):
            return ET.SubElement(parent,"node",{"package":P,"resource-id":P+":id/"+rid,"bounds":bounds,"text":text,
                "enabled":"true","focused":str(focus).lower(),"focusable":str(action).lower(),"clickable":str(action).lower()})
        top=elem(root,"decor","[0,0][640,480]")
        if self.page=="HomeActivity":
            title=elem(top,"title","[18,5][630,38]","FongMi-Xray",self.focus=="title")
            title.set("focusable","true")
            scroll=elem(top,"recycler","[0,40][640,475]")
            row=elem(scroll,"row_content","[5,52][634,145]")
            row.set("class","androidx.leanback.widget.HorizontalGridView")
            labels={"vod":"Vod","live":"Live","search":"Search","keep":"Keep","connect":"Connect","settings":"Setting"}
            if self.issue=="HOME_DUPLICATE":labels["connect"]="Setting"
            if self.issue=="WRONG_HOME_LABEL":labels["settings"]="Something else"
            if self.issue=="HOME_WRONG_TITLE":title.set("text","Another screen")
            for i,key in enumerate(self.home_roles):
                x=15+100*i+(2 if getattr(self,"drift",False) or
                             self.issue=="HOME_ZOOM_BOUND_CHANGED" and self.focus==key else 0)
                card=elem(row,"",f"[{x},64][{x+84},138]",focus=self.focus==key,action=True)
                # The actual AdapterFuncBinding sets only the descendant label;
                # all focusable card roots share no resource id or text.
                card.set("resource-id","")
                card.set("class","androidx.appcompat.widget.LinearLayoutCompat")
                elem(card,"icon",f"[{x+12},71][{x+72},88]")
                elem(card,"text",f"[{x+12},95][{x+72},124]",text=labels[key])
            if self.issue=="HOME_FOREIGN_FOCUS":
                extra=elem(top,"foreign","[500,150][570,190]",focus=True)
                extra.set("package","fixture.outside")
            if self.issue=="HOME_UNKNOWN_FOCUS":
                for node in top.iter("node"):node.set("focused","false")
        else:
            for idx,(key,value) in enumerate((("size",("Small","Medium","Large","Extra")[self.val[1]]),
                                               ("incognito",("Off","On")[self.val[0]]))):
                y=70+idx*70
                row=elem(top,key,f"[30,{y}][530,{y+60}]",focus=self.focus==key,action=True)
                elem(row,key+"Text",f"[340,{y+10}][520,{y+40}]",text=value)
        return ET.tostring(root,encoding="unicode")
    def adb(self,*cmd,timeout=20,check=True):
        self.calls.append(cmd);self.now+=.01
        def ret(out="",rc=0):return out.strip() if check else NS(returncode=rc,stdout=out)
        if cmd[:3]==("install","--streaming","--no-incremental"):
            assert Path(cmd[3]).read_bytes()==APK_BYTES and not self.installed
            self.installed=True;return ret("Success")
        if cmd==("uninstall",P):
            assert self.installed;self.installed=False;self.pid=None;return ret("Success")
        if cmd[:1]==("logcat",):return ret()
        raise AssertionError(cmd)
    def shell(self,*cmd,timeout=20,check=True):
        self.calls.append(cmd);self.now+=.01
        def ret(out="",rc=0):
            assert not(check and rc)
            return out.strip() if check else NS(returncode=rc,stdout=out)
        if cmd==("pm","list","packages",P):return ret()
        if cmd==("pm","path",P):return ret("package:"+FILE)
        if cmd==("sha256sum",FILE):
            self.pins+=1
            pin="2"*64 if self.issue=="WRONG_PIN" and self.pins==2 else APK_PIN
            return ret(pin+"  "+FILE)
        if cmd==("dumpsys","package",P):return ret(MANIFEST)
        if cmd==("dumpsys","activity","lastanr"):return ret("No ANR has occurred")
        if cmd==("pm","clear",P):return ret("Success")
        if cmd==("getprop","ro.kernel.qemu"):return ret("1")
        if cmd==("getprop","ro.build.version.sdk"):return ret("28" if self.issue=="WRONG_API" else "30")
        if cmd[:3]==("am","start","-W"):
            assert cmd[-1]==TV["HOME"] and self.pid is None
            self.generation+=1;self.frame+=1;self.pid=str(419+self.generation)
            self.page="HomeActivity";self.focus="title" if self.issue=="HOME_TITLE_OPTIONAL_LIVE" else "vod"
            if self.issue=="LOST_COLD" and self.generation==2:self.val=[False,2]
            return ret("Status: ok")
        if cmd==("am","force-stop",P):
            self.pid=None;self.done+=1;return ret()
        if cmd==("pidof",P):return ret(self.pid or "",0 if self.pid else 1)
        if cmd==("dumpsys","activity","activities"):
            return ret("mResumedActivity: ActivityRecord{aa u0 "+P+"/.ui.activity."+self.page+" t7}")
        if cmd==("dumpsys","window"):
            prefix=".unrelated.activity." if self.issue=="HOME_WRONG_ACTIVITY" and self.page=="HomeActivity" else ".ui.activity."
            return ret(f"  mCurrentFocus=Window{{{self.frame:x} u0 {P}/{prefix}{self.page}}}")
        if cmd[:2]==("uiautomator","dump"):
            self.xml[cmd[2]]=self.tree()
            if self.issue=="LATE_XML" and self.page=="SettingActivity":
                self.now+=530-6-45
            return ret("UI hierchary dumped to: "+cmd[2])
        if cmd[0]=="cat" and cmd[1] in self.xml:return ret(self.xml[cmd[1]])
        if cmd[:2]==("rm","-f") and cmd[2] in self.xml:
            del self.xml[cmd[2]];return ret()
        if cmd[:3]==("input","dpad","keyevent"):
            self.key(cmd[3].removeprefix("KEYCODE_"));return ret()
        if cmd[:2]==("input","tap"):
            # Baseline contrast only. The revised success assertion forbids this.
            self.keys.append((self.page,"TAP",self.focus))
            self.focus="settings";self.activate();return ret()
        raise AssertionError(cmd)
    def batch(self,budget=530.):
        with TemporaryDirectory(prefix="a06-exact-adb-edge-") as tmp:
            folder=Path(tmp)
            apk=folder/STOCK;apk.write_bytes(APK_BYTES)
            r=CI["Receipt"](folder/"proof",X)
            r.start(regression=True,a06_settings=True)
            for stage in CI["PHASES"][1:]:r.advance(stage)
            g=TV["batch"].__globals__
            stdout=io.StringIO()
            with patch.dict(g,REPORT=r,adb=self.adb,shell=self.shell), \
                    patch.object(A["P"]["socket"],"if_nameindex",lambda:[(1,"lo")]), \
                    patch.object(time,"monotonic",self.mono),patch.object(time,"sleep",self.sleep), \
                    contextlib.redirect_stdout(stdout):
                failed=TV["batch"](ABI,apk,folder,APK_PIN,regression=(None,self.now+budget))
            r.finish()
            receipt=r.export(folder/"out","success")
            raw=(folder/"out/receipt.json").read_bytes()
            assert CI["decode"](raw,X)==receipt and len(raw)<8192 and b"atlas593-a06-" not in raw
            assert set((folder/"out").iterdir())=={folder/"out/receipt.json"}
            return failed,receipt,len(raw),stdout.getvalue()

class EndToEnd(unittest.TestCase):
    def test_real_batch_through_stock_driver_only_normal_remote_keys(self):
        f=Guest()
        failed,proof,length,_=f.batch()
        entry=proof["tests"][ABI]
        self.assertEqual((failed,proof["final"]),([],"VERIFIED_TV_ARM64_SETTINGS_PREFS"))
        self.assertEqual((entry["cases"],entry["proof"],entry["apk_sha256"]),
                         ({"A06_PREFS":"VERIFIED"},{"A06_PREFS":list(LABELS)},APK_PIN))
        self.assertEqual((f.done,f.generation,f.val),(2,3,[False,2]))
        self.assertEqual([focus for screen,key,focus in f.keys if screen=="SettingActivity" and key=="DPAD_CENTER"],
                         ["incognito","size","incognito","size","size","size"])
        self.assertEqual(sum(a==("HomeActivity","DPAD_CENTER","settings") for a in f.keys),4)
        self.assertFalse(f.installed or f.xml or any(k=="TAP" for _,k,_ in f.keys))
        self.assertEqual(f.calls[-1],("uninstall",P))
        print(f"A06 complete fake ADB boundary: 2 controls, 2 cold restarts, one {length} B receipt, zero touch/companion")

    def test_real_batch_refuses_wrong_bytes_api_home_or_late_read(self):
        for issue,code,num in (("WRONG_PIN","A06_CURRENT_APK_DIGEST",0),
                               ("WRONG_API","A06_PREFERENCE_DEVICE_NOT_RUN",0),
                               ("WRONG_HOME_LABEL","A06_HOME_FUNCTION_ROW_UNWITNESSED",0),
                               ("LATE_XML","A06_ACTIVE_DEADLINE",0),
                               ("LOST_COLD","A06_PREFERENCE_READBACK_UNWITNESSED",2)):
            with self.subTest(issue=issue):
                f=Guest(issue);failed,proof,_,log=f.batch()
                self.assertIn(code,log)
                self.assertEqual((failed,proof["final"]),(["A06_PREFS"],"INCOMPLETE"))
                row=proof["tests"][ABI]
                self.assertEqual(row["cases"],{"A06_PREFS":"ASSERTION_NOT_MET"})
                self.assertEqual(row["proof"].get("A06_PREFS",[]),list(LABELS[:num]))
                self.assertFalse(f.installed or f.xml)
                if num==0:self.assertFalse(any(screen=="SettingActivity" for screen,_,_ in f.keys))
        f=Guest();failed,receipt,_,_=f.batch(350.)
        self.assertEqual(failed,["A06_PREFS"])
        self.assertEqual(receipt["tests"][ABI]["cases"],{"A06_PREFS":"NOT_RUN"})
        self.assertFalse(f.keys or f.done or f.generation or f.installed or f.xml)

    def test_normal_title_and_optional_live_role_are_dpad_only(self):
        f=Guest("HOME_TITLE_OPTIONAL_LIVE")
        failed,body,_,_=f.batch()
        self.assertEqual((failed,body["final"],f.done),([],"VERIFIED_TV_ARM64_SETTINGS_PREFS",2))
        self.assertEqual([focus for stage,key,focus in f.keys if stage=="HomeActivity" and key=="DPAD_DOWN"],
                         ["title"]*3)
        self.assertEqual(sum(step==("HomeActivity","DPAD_CENTER","settings") for step in f.keys),4)
        self.assertNotIn("TAP",[key for _,key,_ in f.keys])
        self.assertFalse(f.xml or f.installed)

    def test_named_home_neighbours_and_owner_before_opening_settings(self):
        for issue,why,n in (("HOME_DUPLICATE","FUNCTION_ROW_UNWITNESSED",0),
                            ("HOME_WRONG_TITLE","FUNCTION_ROW_UNWITNESSED",0),
                            ("HOME_WRONG_ACTIVITY","SCREEN_UNWITNESSED",0),
                            ("HOME_FOREIGN_FOCUS","FUNCTION_ROW_UNWITNESSED",0),
                            ("HOME_UNKNOWN_FOCUS","FUNCTION_FOCUS_UNWITNESSED",0),
                            ("HOME_SKIP","FOCUS_MOVE_UNWITNESSED",1),
                            ("HOME_RESUME_OTHER","FOCUS_MOVE_UNWITNESSED",1),
                            ("HOME_STUCK","FOCUS_MOVE_UNWITNESSED",1),
                            ("HOME_PID_CHANGED","OWNER_CHANGED",1),
                            ("HOME_WINDOW_CHANGED","OWNER_CHANGED",1)):
            with self.subTest(issue=issue):
                f=Guest(issue);failed,body,_,trace=f.batch()
                self.assertEqual((failed,body["final"]),(["A06_PREFS"],"INCOMPLETE"))
                self.assertIn("A06_HOME_"+why,trace)
                self.assertEqual(body["tests"][ABI]["proof"],{})
                self.assertEqual(f.keys,[("HomeActivity","DPAD_RIGHT","vod")]*n)
                self.assertFalse(f.xml or f.installed or f.done)

    def test_focus_zoom_is_not_an_identity_and_may_change_when_real_role_moves(self):
        f=Guest("HOME_ZOOM_BOUND_CHANGED");failed,body,_,_=f.batch()
        self.assertEqual((failed,body["final"]),([],"VERIFIED_TV_ARM64_SETTINGS_PREFS"))
        first=[event[2] for event in f.keys if event[:2]==("HomeActivity","DPAD_RIGHT")][:4]
        self.assertEqual(first,["vod","search","keep","connect"])
        self.assertFalse(f.xml or f.installed)

    def test_settings_list_focus_refusal_not_home_failure(self):
        f=Guest("SETTINGS_STUCK")
        failed,body,_,trace=f.batch()
        self.assertEqual(failed,["A06_PREFS"])
        self.assertIn("A06_SETTINGS_FOCUS_NO_PROGRESSION",trace)
        self.assertEqual(body["tests"][ABI]["proof"],{"A06_PREFS":[LABELS[0]]})
        self.assertEqual([key for p,key,_ in f.keys if p=="SettingActivity"],["DPAD_DOWN"])
        self.assertFalse(f.done or f.xml or f.installed)

    def test_actual_stock_cleanup_cli_retains_foreign_owner_and_other_files(self):
        with TemporaryDirectory(prefix="a06-actual-cli-") as tmp:
            root=Path(tmp)
            here=root/"scripts/media-source"
            here.mkdir(parents=True)
            for name in ("tv-ci-local-sources-stage.py","tv-ci-lane.py","tv-ci-receipt.py"):
                shutil.copyfile(HERE.parent/name,here/name)
            ac=root/".ac"
            ac.mkdir()
            marker=ac/"fingmi593-tv-test"
            marker.write_bytes(b"mode=full\nscope=tv-settings-prefs\nrun=20261219t012000z-01\n")
            temp=root/"runner"
            temp.mkdir()
            sibling=temp/"unchanged"
            sibling.write_bytes(b"outside A06")
            owner=STAGE["scratch"](CI,temp,X)
            owner.joinpath("test-key").write_bytes(b"dummy fixture, not a credential")
            env={**os.environ,"GITHUB_ACTIONS":"true","GITHUB_JOB":"android-test",
                 "GITHUB_RUN_ID":X["run"],"GITHUB_RUN_ATTEMPT":"1","GITHUB_SHA":X["source"],"RUNNER_TEMP":str(temp)}
            argv=[sys.executable,"-I","-B",str(here/"tv-ci-local-sources-stage.py"),"cleanup"]
            for bad in ({"GITHUB_SHA":"a"*40},{"GITHUB_RUN_ATTEMPT":"2"},{"GITHUB_JOB":"not-test"}):
                ret=subprocess.run(argv,env={**env,**bad},capture_output=True,text=True,timeout=8)
                self.assertNotEqual(ret.returncode,0)
                self.assertTrue(owner.is_dir())
            ret=subprocess.run(argv,env=env,capture_output=True,text=True,timeout=8)
            self.assertEqual(ret.returncode,0,ret.stderr)
            self.assertEqual(ret.stdout.strip(),"L04_OWNED_SIGNATURE_AND_APK_WORKSPACE_CLEAN")
            self.assertFalse(owner.exists())
            self.assertEqual(sibling.read_bytes(),b"outside A06")
            print("A06 stock-only cleanup CLI: same owner removed; 3 wrong identity gates retained; sibling unchanged")

if __name__=="__main__":
    # The existing QA preflight also exercises the new, separately scored
    # stock-only User-Agent case; the v43 ordinary preference tests remain.
    UserAgent=runpy.run_path(str(HERE.parent/"a06-ua/test-integrated.py"))["Tests"]
    AgentDialog=runpy.run_path(str(HERE.parent/"a06-ua/test-ua-settings-sidecar.py"))["Tests"]
    AgentDevice=runpy.run_path(str(HERE.parent/"a06-ua/test-ua-stock-android-adapter.py"))["Tests"]
    unittest.main(verbosity=2)
