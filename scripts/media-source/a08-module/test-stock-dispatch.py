"""Replay actual 593 batch/receipt/home and module reader at the fake ADB boundary."""
import contextlib
import io
from pathlib import Path
import runpy
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
D=runpy.run_path(str(HERE.parent/"a06-settings/test-dispatch.py"))
R=runpy.run_path(str(HERE/"test-readback.py"))
P=R["P"]
CI,TV=D["CI"],D["TV"]
ABI=D["ABI"]
PIN=D["APK_PIN"]
PKG=P["PKG"]
C=P["CASE"]
PHASES=P["PHASES"]

class A08Guest(D["Guest"]):
    def __init__(self,issue="",mode="ABSENT"):
        super().__init__(issue)
        self.windows={"HomeActivity":1,"SettingActivity":2,"ModuleActivity":3,"dialog":4}
        self.mode=mode;self.dialog=False;self.popup_count=0;self.module_views=0
    def key(self,key):
        if self.page=="HomeActivity":
            # Known normal function row; only the real settings card opens.
            super().key(key)
            if self.page=="SettingActivity":self.focus="player"
            return
        self.keys.append((self.page if not self.dialog else "dialog",key,self.focus))
        if self.page=="SettingActivity":
            if key=="DPAD_DOWN" and self.focus=="player":self.focus="module";return
            if key=="DPAD_CENTER" and self.focus=="module":self.page="ModuleActivity";self.focus="check";return
            if key=="BACK":self.page="HomeActivity";self.focus="settings";return
        if self.page=="ModuleActivity" and not self.dialog:
            if key=="DPAD_DOWN":
                roles=("check","mpv","ocr","bdj")
                self.focus=roles[roles.index(self.focus)+1];return
            if key=="DPAD_CENTER" and self.focus=="bdj":
                self.dialog=True;self.popup_count+=1;return
            if key=="BACK":self.page="SettingActivity";self.focus="module";return
        if self.dialog and key=="BACK":
            self.dialog=False;self.focus="bdj";return
        raise AssertionError((self.page,key,self.focus,self.dialog))
    def tree(self):
        if self.page=="HomeActivity":return super().tree()
        if self.page=="SettingActivity":
            r=R["root"]()
            for i,(role,label) in enumerate((("player","Playback"),("module","Modules"),("size","Size"))):
                z=65+i*65
                a=R["add"](r[0],role,f"[25,{z}][550,{z+55}]",focus=self.focus==role,action=True)
                R["add"](a,"",f"[34,{z+7}][200,{z+45}]",label)
            return ET.tostring(r,encoding="unicode")
        if self.dialog:return R["modal"](self.mode,self.issue)
        self.module_views+=1
        scenario=self.issue
        if scenario=="LATER_READY":scenario="CHECKING" if self.module_views<=4 else ""
        return R["listing"](self.focus,self.mode,scenario)
    def shell(self,*command,timeout=20,check=True):
        def say(output="",rc=0):
            self.calls.append(command)
            return output if check else SimpleNamespace(stdout=output,returncode=rc)
        if command==("dumpsys","window"):
            scope="dialog" if self.dialog else self.page
            return say(f"  mCurrentFocus=Window{{{self.windows[scope]:x} u0 {PKG}/.ui.activity.{self.page}}}")
        if command==("pm","list","packages","--user","0",P["MODULE_PKG"]):
            return say("package:"+P["MODULE_PKG"] if self.issue=="PKG_PRESENT" else "")
        if command[:2]==("test","-e"):
            assert command[2].startswith("/data/local/tmp/atlas593-a08-")
            return say("",0 if command[2] in self.xml else 1)
        if command[:2]==("uiautomator","dump") and self.page=="ModuleActivity" and self.issue=="MODULE_DUMP_LATE":
            self.now+=620
        return super().shell(*command,timeout=timeout,check=check)
    def batch_a08(self,budget=670.,job_status="success"):
        with tempfile.TemporaryDirectory(prefix="a08-stock-module-fixture-") as tmp:
            t=Path(tmp); apk=t/D["STOCK"];apk.write_bytes(D["APK_BYTES"])
            receipt=CI["Receipt"](t/"proof",D["X"])
            receipt.start(regression=True,a08_module=True)
            for phase in CI["PHASES"][1:]:receipt.advance(phase)
            out=io.StringIO()
            with patch.dict(TV["batch"].__globals__,REPORT=receipt,adb=self.adb,shell=self.shell), \
                 patch.object(time,"monotonic",self.mono),patch.object(time,"sleep",self.sleep), \
                 patch.object(P["socket"],"if_nameindex",lambda:[(1,"lo")]),contextlib.redirect_stdout(out):
                failing=TV["batch"](ABI,apk,t,PIN,regression=(None,self.now+budget))
            receipt.finish()
            body=receipt.export(t/"export",job_status)
            raw=(t/"export/receipt.json").read_bytes()
            assert CI["decode"](raw,D["X"])==body and len(raw)<8192 and b"atlas593-a08" not in raw and b"Failed: " not in raw
            assert {x.name for x in (t/"export").iterdir()}=={"receipt.json"}
            return failing,body,raw,out.getvalue()

class EndToEnd(unittest.TestCase):
    def test_scope_real_readers_and_three_same_owned_states(self):
        for kind in R["FLIP"]:
            with self.subTest(kind=kind):
                f=A08Guest(mode=kind)
                failures,body,raw,_=f.batch_a08()
                self.assertEqual((failures,body["final"]),([],"VERIFIED_TV_ARM64_MODULE_ADMISSION"))
                self.assertEqual(body["tests"][ABI]["proof"],{C:list(PHASES)})
                self.assertEqual([j for j in f.keys if j[1]=="DPAD_CENTER"],[
                    ("HomeActivity","DPAD_CENTER","settings"),("SettingActivity","DPAD_CENTER","module"),
                    ("ModuleActivity","DPAD_CENTER","bdj")])
                self.assertEqual(f.popup_count,1)
                self.assertFalse(f.xml or f.installed)
                self.assertEqual(f.calls[-1],("uninstall",PKG))
                self.assertFalse(any(x[:2] in (("input","tap"),("am","force-stop")) for x in f.calls))
                print("A08_REAL_SCOPED_HOST_SEQUENCE",kind,len(raw),"B single receipt")
    def test_true_batch_busy_check_uses_down_only_and_root_reasons_are_finite(self):
        f=A08Guest("GLOBAL_CHECK_BUSY")
        fail,body,_,log=f.batch_a08()
        self.assertEqual((fail,body["final"]),([],"VERIFIED_TV_ARM64_MODULE_ADMISSION"))
        self.assertNotIn(("ModuleActivity","DPAD_CENTER","check"),f.keys)
        self.assertFalse(f.xml or f.installed)
        for error,category in (("NOT_FOCUSABLE","HEADER"),("DUP_ROOT","CARD_ROLE"),
                               ("WRONG_TITLE","CARD_LABEL"),("FOREIGN_FOCUS","ROOT"),("NO_LOCAL_XML","ROOT")):
            with self.subTest(error=error):
                f=A08Guest(error);failed,body,_,trace=f.batch_a08()
                self.assertEqual((failed,body["final"]),([C],"INCOMPLETE"))
                self.assertIn("A08_MODULE_LIST_OBSERVATION_"+category,trace)
                self.assertFalse(f.popup_count or f.xml or f.installed)
    def test_product_async_delay_is_waited_not_forced_and_unknown_install_never_pressed(self):
        f=A08Guest("LATER_READY","DOWNLOAD_ACTION")
        fail,body,_,_=f.batch_a08()
        self.assertEqual((fail,body["final"]),([],"VERIFIED_TV_ARM64_MODULE_ADMISSION"))
        self.assertEqual(f.popup_count,1)
        self.assertNotIn(("ModuleActivity","DPAD_CENTER","check"),f.keys)
        for fault,kind in (("PENDING_INSTALL","UNKNOWN_STATE"),("STATUS_MISSING","NO_STATUS"),
                           ("CHECKING","CHECKING")):
            f=A08Guest(fault)
            fail,report,_,trace=f.batch_a08()
            self.assertEqual((fail,report["final"]),([C],"INCOMPLETE"))
            self.assertIn("A08_MODULE_BDJ_OBSERVATION_"+kind,trace)
            self.assertFalse(f.popup_count or f.xml or f.installed)
            self.assertFalse(any(k[0]=="ModuleActivity" for k in f.keys))
    def test_foreground_negative_passes_keep_only_true_prefix_and_clean(self):
        for e,c,n in (("PKG_PRESENT","A08_MODULE_PACKAGE_ABSENCE_NOT_WITNESSED",0),
                      ("TEST_ENABLED","A08_MODULE_NO_TEST_NOT_WITNESSED",1),
                      ("WRONG_PIN","A08_MODULE_APK_HASH",0),
                      ("WRONG_API","A08_MODULE_DEVICE_SCOPE",0)):
            with self.subTest(case=e):
                f=A08Guest(e)
                failed,body,_,log=f.batch_a08()
                self.assertEqual((failed,body["final"]),([C],"INCOMPLETE"))
                self.assertEqual(body["tests"][ABI]["proof"].get(C,[]),list(PHASES[:n]))
                self.assertIn(c,log)
                self.assertFalse(f.xml or f.installed)
    def test_low_budget_refuses_before_reset(self):
        f=A08Guest()
        failed,body,_,_=f.batch_a08(355.)
        self.assertEqual(failed,[C]);self.assertEqual(body["tests"][ABI]["cases"],{C:"NOT_RUN"})
        self.assertNotIn(("pm","clear",PKG),f.calls);self.assertFalse(f.keys or f.xml or f.installed)
    def test_failed_job_cannot_export_all_case_marks_as_verified(self):
        f=A08Guest()
        _,body,_,_=f.batch_a08(job_status="failure")
        self.assertNotEqual(body["final"],"VERIFIED_TV_ARM64_MODULE_ADMISSION")
        self.assertFalse(f.xml or f.installed)
if __name__=="__main__":unittest.main(verbosity=2)
