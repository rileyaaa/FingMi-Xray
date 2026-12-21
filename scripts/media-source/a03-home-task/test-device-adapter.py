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
WINDOWS="WINDOW MANAGER WINDOWS (dumpsys window windows)"
HEADER="WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)"
HOME_WIN=f"Window{{a07c0de u0 {PKG}/.ui.activity.HomeActivity}}"
LAUNCH_WIN=f"Window{{faeba u0 {L}/.uioverrides.QuickstepLauncher}}"

def display_dump(window,display_id=0):
    # Source structure as emitted by the pinned API30 official WMS/DisplayContent,
    # with only synthetic dimensions, identity, state and other inessential fields.
    return (f"{HEADER}\n  Display: mDisplayId={display_id} stacks=3\n"
            f"    init=640x320 160dpi\n  mLayoutSeq=42\n  mCurrentFocus={window}\n"
            f"  mLastFocus={LAUNCH_WIN}\n  mFocusedApp=null")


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
            return ok(WINDOWS+"\n  Window #0 "+HOME_WIN+":\n    mDisplayId=0")
        if a in (("dumpsys","window","displays"),("dumpsys","window")):
            win=HOME_WIN if self.d.mode in ("FRONT","RETURN") else LAUNCH_WIN
            if self.changed:win=LAUNCH_WIN
            return ok(display_dump(win))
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
    def test_exact_ordinary_api30_display_is_not_windows(self):
        d=Boundary()
        raw=d.poll("shell","dumpsys","window","windows",timeout=5,check=True)
        self.assertIsNone(R["focused_display"](raw))
        self.assertEqual(d.rig().owner(),("a07c0de",PKG,".ui.activity.HomeActivity"))
        self.assertEqual(d.args[-1],("shell","dumpsys","window","displays"))

    def test_other_or_missing_display_must_not_drive_remote(self):
        values=(display_dump(HOME_WIN,2),display_dump("null"),
                display_dump(HOME_WIN)+"\n  Display: mDisplayId=2 stacks=1",
                display_dump(HOME_WIN)+"\n  mCurrentFocus="+LAUNCH_WIN,
                display_dump(HOME_WIN).replace("  mCurrentFocus=","  mLastFocus="),
                display_dump(HOME_WIN).replace(HEADER,WINDOWS))
        for raw in values:
            with self.subTest(raw=raw.splitlines()[1]),self.assertRaisesRegex(ValueError,"HOME_DISPLAY_OWNER_UNWITNESSED"):
                # Other normal ATS/PID/session proofs are positive. There
                # must be no input solely from a Window or last-focus match.
                b=Boundary();dev=b.rig();orig=dev.run
                dev.run=lambda *args,**kw:raw if args[-3:]==("dumpsys","window","displays") else orig(*args,**kw)
                dev.home_launcher();dev.home_key()
            self.assertEqual(b.syskeys,[])
            self.assertNotIn(("shell","am","kill","--user","0",PKG),b.args)

    def test_exact_wrong_package_and_switch_between_reads_emit_no_key(self):
        for flipped in (False,True):
            b=Boundary();dev=b.rig();initial=dev.owner(); count=[0]
            self.assertEqual(initial[1],PKG)
            def moving():
                count[0]+=1
                return initial if flipped and count[0]==1 else ("other",L,".uioverrides.QuickstepLauncher")
            dev.owner=moving;dev.home_launcher()
            code="HOME_DISPLAY_OWNER_CHANGED_BEFORE_KEY" if flipped else "HOME_DISPLAY_OWNER_UNWITNESSED"
            with self.assertRaisesRegex(ValueError,code):dev.home_key()
            self.assertFalse(b.syskeys)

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
