from pathlib import Path
import runpy
from types import SimpleNamespace as NS
import unittest

R=runpy.run_path(str(Path(__file__).with_name("device_adapter.py")))
Q=runpy.run_path(str(Path(__file__).with_name("test-overview-restore.py")))
P=R["P"]
D=Q["Device"]
L=Q["L"]
G=Q["F"]
PKG=R["PKG"]


class Boundary:
    def __init__(self):
        self.d=D()
        self.args=[]
        self.files={}
        self.syskeys=[]
        self.changed=False
    def poll(self,*argv,timeout,check):
        self.args.append(argv)
        assert argv[0]=="shell"
        a=argv[1:]
        ok=lambda x="":x if check else NS(returncode=0,stdout=x)
        if a[:1]==("getprop",):
            return ok({"ro.build.version.sdk":"30","ro.kernel.qemu":"1","sys.boot_completed":"1"}[a[1]])
        if a[:4]==("cmd","package","resolve-activity","--brief"):
            return ok("priority=0 preferredOrder=0 match=0x108000 specificIndex=-1 isDefault=true\n"+L+"/.uioverrides.QuickstepLauncher")
        if a==("dumpsys","activity","-a","activities"):return ok(self.d.dump_activity())
        if a==("dumpsys","window","windows"):
            if self.d.mode in ("FRONT","RETURN"):
                return ok(f"  mCurrentFocus=Window{{a07c0de u0 {PKG}/.ui.activity.HomeActivity}}")
            return ok(f"  mCurrentFocus=Window{{faeba u0 {L}/.uioverrides.QuickstepLauncher}}")
        if a[:1]==("pidof",):return ok(self.d.pid()) if self.d.pid() else NS(returncode=1,stdout="")
        if a==("dumpsys","media_session"):return ok("CLEAN_MEDIA")
        if a[:3]==("dumpsys","activity","services"):return ok("CLEAN_SERVICE")
        if a[:2]==("input","keyevent"):
            key=a[-1].removeprefix("KEYCODE_")
            self.syskeys.append(key)
            if key=="HOME":self.d.home_key()
            elif key=="APP_SWITCH":self.d.overview_key()
            else:self.d.key_overview(Q["O"],key)
            return ok()
        if a==("am","kill","--user","0",PKG):
            self.d.kill_owned_background()
            return ok()
        if a[:1]==("test",):return NS(returncode=0 if a[-1] in self.files else 1,stdout="")
        if a[:2]==("uiautomator","dump"):
            self.files[a[-1]]=self.d.read_overview(L)[1]
            return ok("UI hierarchy dumped")
        if a[:1]==("cat",):return ok(self.files[a[-1]])
        if a[:2]==("rm","-f"):
            del self.files[a[-1]]
            return ok()
        raise AssertionError(a)
    def rig(self):
        return R["Device"](self.poll,(lambda x,user:x=="CLEAN_MEDIA" and user==0,
                   lambda x:"RELEASED" if x=="CLEAN_SERVICE" else "PRESENT"),930.,980.,
                   abi="arm64-v8a",clock=self.d.clock,sleep=lambda sec:setattr(self.d,"t",self.d.t+sec),
                   interfaces={"lo"})

class Checks(unittest.TestCase):
    def run_case(self,a,m):
        return P["restore"](a.rig(),m.append,confirmed_isolated=True,deadline=910.,clock=a.d.clock)
    def test_exact_normal_actions_and_same_task(self):
        a=Boundary();m=[]
        self.assertTrue(self.run_case(a,m));self.assertEqual(len(m),3)
        self.assertEqual(a.syskeys,["HOME","APP_SWITCH","DPAD_CENTER"])
        self.assertIn(("shell","am","kill","--user","0",PKG),a.args)
        self.assertFalse(a.files)
    def test_one_tab_only_verified_overview(self):
        a=Boundary();a.d.focus=False;m=[]
        self.assertTrue(self.run_case(a,m))
        self.assertEqual(a.syskeys,["HOME","APP_SWITCH","TAB","DPAD_CENTER"])
        self.assertFalse(a.files)
    def test_no_owner_focus_no_late_activation(self):
        a=Boundary();a.d.bad=True;m=[]
        with self.assertRaisesRegex(ValueError,"OVERVIEW_UNWITNESSED"):self.run_case(a,m)
        self.assertEqual(a.syskeys,["HOME","APP_SWITCH"])
        self.assertEqual(len(m),2);self.assertFalse(a.files)
    def test_saved_guard_prevents_any_kill_from_foreground_or_unknown(self):
        a=Boundary();d=a.rig()
        with self.assertRaisesRegex(ValueError,"KILL_SCOPE"):d.kill_owned_background()
        a.d.unsaved=True
        with self.assertRaisesRegex(ValueError,"TASK_NO_SAVED_STATE"):self.run_case(a,[])
        self.assertNotIn(("shell","am","kill","--user","0",PKG),a.args)
if __name__=="__main__":unittest.main(verbosity=2)
