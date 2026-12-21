from pathlib import Path
import runpy,unittest
from types import SimpleNamespace as NS

HERE=Path(__file__).resolve().parent
M=runpy.run_path(str(HERE/"drawer_device.py"))
F=runpy.run_path(str(HERE/"test-drawer.py"))
Q=runpy.run_path(str(HERE/"test-overview-restore.py"))
L=F["L"]; A=M["A"]; OWN=A["PKG"]

class Boundary:
    def __init__(self,bad=""):
        self.bad=bad;self.d=Q["Device"]();self.files={}
        self.keys=[];self.calls=[];self.slot=0;self.drawer=False
    def call(self,method,*a,timeout,check):
        self.calls.append(a)
        assert method=="shell"
        def ok(v="",rc=0):return v if check else NS(stdout=v,returncode=rc)
        if a[:1]==("getprop",):return ok({"ro.build.version.sdk":"30","ro.kernel.qemu":"1","sys.boot_completed":"1"}[a[1]])
        if a==("cmd","package","has-feature","android.software.leanback"):
            if self.bad=="unknown-feature":return ok("unknown",1)
            return ok("true" if self.bad.startswith("leanback-") else "false",
                      0 if self.bad.startswith("leanback-") else 1)
        if a[:4]==("cmd","package","resolve-activity","--brief"):
            if "--query-flags" in a:
                mode=a[a.index("--query-flags")+1]
                if mode=="0x00100000":
                    assert a[-4:]==("-a","android.intent.action.MAIN","-c","android.intent.category.HOME"),a
                    if self.bad=="leanback-system-home-mismatch":return ok("third.owner/.DefaultHome")
                    if self.bad in ("leanback-global-owned","leanback-global-foreign","leanback-global-missing") or (
                            self.bad=="leanback-global-route-changes" and self.d.mode=="FRONT"):
                        return ok("No activity found")
                    if self.bad=="leanback-error-text-no-result":return ok("No activity found",1)
                    if self.bad=="leanback-altered-no-result":return ok("No activity found\nsynthetic additional line",0)
                    return ok("priority=0 preferredOrder=0\n"+L+"/.uioverrides.QuickstepLauncher")
                assert mode=="0x00010000",a
                scoped=self.bad.startswith("leanback-") and not self.bad.startswith("leanback-global-")
                if self.bad=="leanback-global-route-changes" and self.d.mode!="FRONT":scoped=True
                if scoped:
                    assert a[-4:]==("-a","android.intent.action.ALL_APPS","-p",L),a
                else:
                    assert a[-2:]==("-a","android.intent.action.ALL_APPS"),a
                if self.bad in ("wrong-launcher","leanback-scoped-different","leanback-global-foreign"):return ok("third.owner/.Draw")
                if self.bad=="leanback-global-missing":return ok("No activity found")
                if self.bad=="leanback-ambiguous":return ok(L+"/.Draw\n"+L+"/.Alternate")
                return ok("priority=0 preferredOrder=0\n"+L+"/.uioverrides.QuickstepLauncher")
            if "-p" in a:
                assert a[-6:]==("-a","android.intent.action.MAIN","-c",M["ICON_CATEGORY"],"-p",OWN),a
                expected=OWN+"/.ui.activity.HomeActivity"
                if self.bad=="wrong-component" or (self.bad=="component-changes" and self.drawer):
                    return ok("priority=0 preferredOrder=0\n"+OWN+"/.ui.activity.VideoActivity")
                if self.bad=="ambiguous-component":
                    return ok(expected+"\n"+expected)
                if self.bad=="no-component":
                    return ok("No activity found")
                if self.bad=="wrong-target-package":
                    return ok("third.pkg/.ui.activity.HomeActivity")
                if self.bad=="full-component":
                    return ok("priority=0 preferredOrder=0\n"+OWN+"/"+OWN+".ui.activity.HomeActivity")
                return ok("priority=0 preferredOrder=0\n"+expected)
            pkg= ("third.owner" if a[-1]=="android.intent.action.ALL_APPS" and self.bad in
                  ("wrong-launcher","leanback-default-global-different") else L)
            return ok("priority=0 preferredOrder=0\n"+pkg+"/.uioverrides.QuickstepLauncher")
        if a==("dumpsys","window","displays"):
            win= (f"456abc u0 {OWN}/.ui.activity.HomeActivity" if self.d.mode in ("FRONT","RETURN") else
                  f"abc679 u0 {L}/.uioverrides.QuickstepLauncher")
            return ok(ROOT_HEADER+"\n  Display: mDisplayId=0 stacks=2\n  mCurrentFocus=Window{"+win+"}")
        if a==("dumpsys","activity","-a","activities"):return ok(self.d.dump_activity())
        if a[0]=="pidof":return ok(self.d.pid(),0 if self.d.pid() else 1)
        if a==("dumpsys","media_session"):return ok("CLEAN")
        if a[:3]==("dumpsys","activity","services"):return ok("CLEAN")
        if a==("am","kill","--user","0",OWN):self.d.kill_owned_background();return ok()
        if a[:1]==("input",):
            key=a[-1].removeprefix("KEYCODE_")
            self.keys.append(key)
            if key=="HOME":self.d.home_key()
            elif key=="ALL_APPS":self.drawer=True
            elif key=="DPAD_RIGHT":self.slot+=1
            elif key=="DPAD_CENTER":
                assert self.drawer and self.slot==2
                self.d.mode="RETURN"
            else:raise AssertionError(a)
            return ok()
        if a[:1]==("test",):return ok(rc=0 if a[1]=="-e" and a[2] in self.files else 1)
        if a[:2]==("uiautomator","dump"):
            assert self.drawer
            self.files[a[2]]=F["layout"](self.slot,duplicate=self.bad=="wrong-card")
            if self.bad=="dump-timeout":self.d.t=936.
            return ok("UI hierarchy dumped.")
        if a[:1]==("cat",):return ok(self.files[a[1]])
        if a==("rm","-f",a[-1]):self.files.pop(a[-1],None);return ok()
        raise AssertionError(a)
    def test(self):
        g=M["Drawer"](self.call,(lambda x,user:x=="CLEAN" and user==0,lambda x:"RELEASED" if x=="CLEAN" else "PRESENT"),
                     930.,980.,abi="arm64-v8a",clock=self.d.clock,sleep=lambda s:setattr(self.d,"t",self.d.t+s),
                     interfaces={"lo"})
        out=[]
        self.result=out
        return M["seed_and_reenter"](g,out.append,confirmed_isolated=True,deadline=930.,clock=self.d.clock)

ROOT_HEADER=M["ROOT"]["DISPLAY_HEADER"]
class Tests(unittest.TestCase):
    def test_normal_suspended_session_and_app_drawer_activation(self):
        b=Boundary()
        self.assertTrue(b.test())
        self.assertEqual(b.keys,["HOME","ALL_APPS","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER"])
        self.assertEqual(b.result,[A["FACT"]])
        self.assertFalse(b.files)
        self.assertIn(("am","kill","--user","0",OWN),b.calls)
        self.assertFalse(any(c[:2] in (("am","start"),("input","tap")) for c in b.calls))
    def test_shared_launcher_resolution_and_ui_owner_fail_closed(self):
        for how,sent in (("wrong-launcher",[]),("wrong-card",["HOME","ALL_APPS"])):
            b=Boundary(how)
            with self.subTest(how=how),self.assertRaises(ValueError):b.test()
            self.assertEqual(b.keys,sent)
            self.assertEqual(b.result,[])
            self.assertFalse(b.files)
    def test_package_manager_owns_exact_home_icon_before_home_and_center(self):
        for how in ("wrong-component","ambiguous-component","no-component","wrong-target-package"):
            b=Boundary(how)
            with self.subTest(how=how),self.assertRaisesRegex(ValueError,"APP_COMPONENT_UNWITNESSED"):
                b.test()
            self.assertEqual((b.keys,b.result,b.files),([],[],{}))
            self.assertFalse(any(call[:2]==("am","kill") for call in b.calls))
        changed=Boundary("component-changes")
        with self.assertRaisesRegex(ValueError,"DRAWER_APP_COMPONENT_CHANGED"):changed.test()
        self.assertEqual(changed.keys,["HOME","ALL_APPS","DPAD_RIGHT","DPAD_RIGHT"])
        self.assertEqual((changed.result,changed.files),([],{}))
        full=Boundary("full-component")
        self.assertTrue(full.test())
        self.assertEqual(full.keys[-1],"DPAD_CENTER")
    def test_late_dump_still_removes_only_owned_xml(self):
        b=Boundary("dump-timeout")
        with self.assertRaisesRegex(ValueError,"A03_CLOCK_BUDGET"):b.test()
        self.assertEqual(b.keys,["HOME","ALL_APPS"])
        self.assertFalse(b.files)
        self.assertEqual(b.result,[])

    def test_api30_leanback_policy_package_is_not_global_resolver(self):
        b=Boundary("leanback-default-global-different")
        self.assertTrue(b.test())
        self.assertEqual(b.result,[A["FACT"]])
        self.assertEqual(b.keys,["HOME","ALL_APPS","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER"])
        homes=[a for a in b.calls if "0x00100000" in a]
        acts=[a for a in b.calls if "0x00010000" in a]
        self.assertEqual(len(homes),len(acts))
        self.assertGreaterEqual(len(homes),2)
        self.assertTrue(all(a[-2:]==("-p",L) for a in acts))

    def test_api30_unknown_feature_mismatched_home_and_foreign_scoped_action_do_not_send_keys(self):
        for why,reason in (
                ("unknown-feature","FEATURE_UNWITNESSED"),
                ("leanback-system-home-mismatch","SYSTEM_HOME_CHANGED"),
                ("leanback-scoped-different","APPS_OWNER_CHANGED"),
                ("leanback-ambiguous","APPS_OUTPUT_UNWITNESSED"),
                ("leanback-global-foreign","APPS_OWNER_CHANGED"),
                ("leanback-global-missing","APPS_NOT_RESOLVED"),
                ("leanback-error-text-no-result","SYSTEM_HOME_COMMAND_REFUSED"),
                ("leanback-altered-no-result","SYSTEM_HOME_OUTPUT_UNWITNESSED")):
            b=Boundary(why)
            with self.subTest(why=why),self.assertRaisesRegex(ValueError,"A03_LAUNCHER_APPS_KEY_TARGET_"+reason+r"\Z"):
                b.test()
            self.assertEqual((b.keys,b.result,b.files),([],[],{}))
            self.assertFalse(any(call[:2]==("am","kill") for call in b.calls))

    def test_api30_leanback_exact_absent_system_home_uses_normal_global_route_only_when_owned(self):
        b=Boundary("leanback-global-owned")
        self.assertTrue(b.test())
        self.assertEqual(b.keys,["HOME","ALL_APPS","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER"])
        self.assertEqual((b.result,b.files),([A["FACT"]],{}))
        matches=[c for c in b.calls if "0x00010000" in c]
        home_reads=[c for c in b.calls if "0x00100000" in c]
        self.assertGreaterEqual(len(matches),2)
        self.assertEqual(len(matches),len(home_reads))
        self.assertTrue(all(c[-2:]==("-a","android.intent.action.ALL_APPS") for c in matches))
    def test_prearm_route_change_no_apps_key_even_when_owner_label_matches(self):
        b=Boundary("leanback-global-route-changes")
        with self.assertRaisesRegex(ValueError,"DRAWER_PREARM"):b.test()
        self.assertEqual((b.keys,b.result,b.files),(["HOME"],[],{}))
        self.assertFalse(any(c[-1]=="KEYCODE_ALL_APPS" for c in b.calls))

if __name__=="__main__":unittest.main(verbosity=2)
