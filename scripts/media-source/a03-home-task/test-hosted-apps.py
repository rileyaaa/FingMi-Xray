"""A03 app launcher profile with real receipt and stock prep, fake Android only."""
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

D=Path(__file__).resolve().parent
H=runpy.run_path(str(D/"hosted.py"))
R=runpy.run_path(str(D.parent/"tv-ci-receipt.py"))
Old=runpy.run_path(str(D/"test-hosted.py"))
A=runpy.run_path(str(D/"test-drawer-device.py"))
APK=Old["APK"]
PIN=Old["PIN"]
PKG=H["PKG"]
ABI=H["ABI"]
CASE=H["APPS_CASE"]

class Guest(A["Boundary"]):
    def __init__(self, fault=""):
        super().__init__(fault);self.installed=False;self.prepared=False;self.uninstalls=0
    def shell(self,*a,timeout,check=True):
        def okay(value):return value if check else A["NS"](returncode=0,stdout=value)
        if a==("pm","list","packages",PKG):
            self.calls.append(a)
            return okay("package:"+PKG if self.installed else "")
        if a==("pm","path",PKG):
            self.calls.append(a)
            assert self.installed
            return okay("package:"+APK)
        if a==("sha256sum",APK):
            self.calls.append(a)
            return okay(PIN+" "+APK)
        if a==("pm","clear",PKG):
            self.calls.append(a)
            assert self.installed and not self.prepared
            return okay("Success")
        if a[:3]==("am","start","-W"):
            self.calls.append(a)
            assert self.installed and not self.prepared and not self.keys and a[-1]==A["M"]["G"]["ACT"]
            self.prepared=True
            return okay("Status: ok")
        if a==("dumpsys","window"):
            self.calls.append(a)
            return okay("  mCurrentFocus=Window{456abc u0 "+A["M"]["G"]["ACT"]+"}")
        if a==("pidof",PKG) and not self.prepared:
            self.calls.append(a)
            return okay("874")
        return self.call("shell",*a,timeout=timeout,check=check)
    def adb(self,*a,timeout,check=True):
        self.calls.append(a)
        assert timeout>0
        if a==("reverse","--list"):return ""
        if a==("uninstall",PKG):
            assert self.installed
            self.installed=False;self.uninstalls+=1
            return "Success"
        raise AssertionError(a)
    def package(self,abi,apk,pin,*,install_timeout):
        assert abi==ABI and apk.name=="arm64-v8a.apk" and pin==PIN and not self.installed
        self.installed=True

def run(g,folder,*,apps=True,profile=True,attempt="1",ready=True,deadline=970.):
    who={"run":"45","attempt":attempt,"source":"1"*40,"job":"android-test"}
    receipt=R["Receipt"](folder/"checkpoint",who)
    receipt.start(regression=True,a03_home_apps=profile,a03_home_task=not profile)
    if ready:
        for phase in R["PHASES"][1:]:receipt.advance(phase)
    runner={"shell":g.shell,"adb":g.adb,"package_info":g.package,"Stop":RuntimeError,"HOME":A["M"]["G"]["ACT"]}
    def script(name):
        e=runpy.run_path(str(H["BASE"]/name))
        if name=="v06-profile/session-release.py":
            e["complete_stack_absent"]=lambda raw,user:raw=="CLEAN" and user==0
        if name=="l05-channel/release.py":
            e["service_status"]=lambda raw:"RELEASED" if raw=="CLEAN" else "PRESENT"
        return e
    with patch.object(H["socket"],"if_nameindex",return_value=[(1,"lo")]),patch.dict(H["batch"].__globals__,script=script):
        out=H["batch"](R,runner,receipt,folder/"arm64-v8a.apk",ABI,PIN,deadline,
              apps=apps,clock=g.d.clock,sleep=lambda s:setattr(g.d,"t",g.d.t+s))
    return receipt,out

class TestHostedApps(unittest.TestCase):
    def test_complete_only_new_apps_fact_and_normal_reentry(self):
        f=Guest()
        with tempfile.TemporaryDirectory() as tmp:
            r,res=run(f,Path(tmp));b=r.load()
            self.assertEqual(res,[])
            self.assertEqual(b["v"],81)
            self.assertEqual(b["tests"][ABI]["proof"],{CASE:["A03_RECREATED_FROM_NORMAL_LAUNCHER_ICON"]})
            self.assertEqual(b["tests"][ABI]["apk_sha256"],PIN)
            self.assertTrue(R["complete"](b))
            self.assertLess((r.folder/"receipt.json").stat().st_size,8192)
        self.assertEqual(f.keys,["HOME","ALL_APPS","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER"])
        self.assertEqual(f.uninstalls,1)
        before=f.calls.index(("am","kill","--user","0",PKG))
        self.assertEqual(sum(x[:2]==("am","start") for x in f.calls[:before]),1) # test fixture seed only
        self.assertFalse(any(x[:2] in (("am","start"),("input","tap")) for x in f.calls[before:]))
    def test_bad_ownership_keeps_zero_facts_and_cleans(self):
        for fault,keys in (("wrong-component",[]),("wrong-card",["HOME","ALL_APPS"]),
                           ("component-changes",["HOME","ALL_APPS","DPAD_RIGHT","DPAD_RIGHT"])):
            f=Guest(fault)
            with self.subTest(fault=fault),tempfile.TemporaryDirectory() as tmp:
                r,res=run(f,Path(tmp));b=r.load()
                self.assertEqual(res,[CASE])
                self.assertEqual(b["tests"][ABI]["proof"],{})
                self.assertFalse(R["complete"](b))
                self.assertEqual(f.keys,keys)
                self.assertEqual(f.uninstalls,1)
    def test_low_budget_starts_no_shell(self):
        f=Guest()
        with tempfile.TemporaryDirectory() as tmp:
            r,res=run(f,Path(tmp),deadline=645.)
            self.assertEqual(res,[CASE])
            self.assertEqual(f.calls,[])
            self.assertEqual(r.load()["tests"][ABI]["install"],"NOT_RUN")
    def test_mixed_lane_wrong_attempt_and_not_booted_have_no_shell(self):
        for values in ({"profile":False},{"apps":False},{"attempt":"2"},{"ready":False}):
            f=Guest()
            with self.subTest(values=values),tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError,"HOSTED_SCOPE"):
                run(f,Path(tmp),**values)
            self.assertEqual(f.calls,[])
    def test_new_receipt_accepts_no_overview_or_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            r,res=run(Guest(),Path(tmp))
            x=r.load()
            for earlier in ("A03_HOME_BACKGROUND_SAVED","A03_HOME_RECREATED_FROM_REAL_OVERVIEW"):
                x["tests"][ABI]["proof"][CASE]=[earlier]
                with self.assertRaisesRegex(ValueError,"PROOF_ORDER"):
                    R["encode"](x)
if __name__=="__main__":unittest.main(verbosity=2)
