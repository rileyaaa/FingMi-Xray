from pathlib import Path
import tempfile
import runpy
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent;BASE=HERE.parent
H=runpy.run_path(str(HERE/"hosted.py")); C=runpy.run_path(str(BASE/"tv-ci-receipt.py"))
A=runpy.run_path(str(HERE/"test-device-adapter.py"))
PIN="9"*64; ABI=H["ABI"]; PKG=H["PKG"]
APK="/data/app/~~test-token/com.fongmi.android.tv~case/base.apk"

class Fake(A["Boundary"]):
    def __init__(self):
        super().__init__()
        self.installed=False;self.started=False;self.uninstalls=0;self.commands=[]
    def shell(self,*a,timeout,check=True):
        self.commands.append(a)
        def ok(s=""):return s if check else A["NS"](returncode=0,stdout=s)
        if a==("pm","list","packages",PKG):return ok("package:"+PKG if self.installed else "")
        if a==("pm","path",PKG):return ok("package:"+APK)
        if a==("sha256sum",APK):return ok(PIN+" "+APK)
        if a==("pm","clear",PKG):self.started=False;return ok("Success")
        if a[:3]==("am","start","-W"):
            assert a[-1]==PKG+"/.ui.activity.HomeActivity"
            self.started=True;return ok("Status: ok")
        if a==("pidof",PKG) and not self.started:return ok("874")
        if a==("dumpsys","window") and self.started:a=("dumpsys","window","windows")
        return self.poll("shell",*a,timeout=timeout,check=check)
    def adb(self,*a,timeout,check=True):
        self.commands.append(a)
        if a==("reverse","--list"):return ""
        if a==("uninstall",PKG):
            assert self.installed
            self.installed=False
            self.uninstalls+=1
            return "Success"
        raise AssertionError(a)
    def install(self,abi,apk,pin,*,install_timeout):
        assert abi==ABI and apk.name=="arm64-v8a.apk" and pin==PIN and not self.installed
        self.installed=True

def launch(fake,folder,*,deadline=940.,ready=True):
    who={"run":"45","attempt":"1","source":"1"*40,"job":"android-test"}
    report=C["Receipt"](folder/"receipt",who);report.start(regression=True,a03_home_task=True)
    if ready:
        for phase in C["PHASES"][1:]:report.advance(phase)
    runner={"shell":fake.shell,"adb":fake.adb,"package_info":fake.install,
            "Stop":RuntimeError,"HOME":PKG+"/.ui.activity.HomeActivity"}
    def actual(name):
        s=runpy.run_path(str(H["BASE"]/name))
        if name=="v06-profile/session-release.py":s["complete_stack_absent"]=lambda raw,user:raw=="CLEAN_MEDIA" and user==0
        if name=="l05-channel/release.py":s["service_status"]=lambda raw:"RELEASED" if raw=="CLEAN_SERVICE" else "PRESENT"
        return s
    with patch.object(H["socket"],"if_nameindex",return_value=[(1,"lo")]),patch.dict(H["batch"].__globals__,script=actual):
        result=H["batch"](C,runner,report,folder/"arm64-v8a.apk",ABI,PIN,deadline,
                   clock=fake.d.clock,sleep=lambda seconds:setattr(fake.d,"t",fake.d.t+seconds))
    return report,result

class Tests(unittest.TestCase):
    def test_normal_three_phase_receipt_using_fake_adb(self):
        f=Fake()
        with tempfile.TemporaryDirectory() as work:
            report,out=launch(f,Path(work));body=report.load()
            self.assertEqual(out,[])
            self.assertEqual(body["tests"][ABI]["proof"],{H["CASE"]:list(H["STEPS"])})
            self.assertTrue(C["complete"](body))
            self.assertLess((report.folder/"receipt.json").stat().st_size,8192)
        self.assertEqual(f.uninstalls,1)
        self.assertEqual(f.syskeys,["HOME","APP_SWITCH","DPAD_CENTER"])
    def test_wrong_card_keeps_two_phases_and_uninstalls(self):
        f=Fake();f.d.bad=True
        with tempfile.TemporaryDirectory() as work:
            report,out=launch(f,Path(work));body=report.load()
            self.assertEqual(out,[H["CASE"]])
            self.assertFalse(C["complete"](body))
            self.assertEqual(body["tests"][ABI]["proof"],{H["CASE"]:list(H["STEPS"][:2])})
        self.assertEqual(f.uninstalls,1)
        self.assertNotIn("DPAD_CENTER",f.syskeys)
    def test_low_budget_zero_shell(self):
        f=Fake()
        with tempfile.TemporaryDirectory() as work:
            report,out=launch(f,Path(work),deadline=500.)
            self.assertEqual(out,[H["CASE"]])
            self.assertEqual(f.commands,[])
            self.assertFalse(C["complete"](report.load()))
    def test_before_boot_no_shell(self):
        f=Fake()
        with tempfile.TemporaryDirectory() as work,self.assertRaisesRegex(ValueError,"HOSTED_SCOPE"):
            launch(f,Path(work),ready=False)
        self.assertEqual(f.commands,[])
    def test_foreign_package_is_never_uninstalled(self):
        f=Fake();f.installed=True
        with tempfile.TemporaryDirectory() as work,self.assertRaisesRegex(ValueError,"PRIOR_INSTALL_OR_ROUTE"):
            launch(f,Path(work))
        self.assertEqual(f.uninstalls,0)
        self.assertTrue(f.installed)
if __name__=="__main__":unittest.main(verbosity=2)
