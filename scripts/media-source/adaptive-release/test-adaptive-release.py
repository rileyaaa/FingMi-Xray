"""Exact standard API 30 structure and fake ADB for a new ordinary exit, no Android."""
from pathlib import Path
import runpy
import unittest
from types import SimpleNamespace as N

D=Path(__file__).resolve().parent
R=runpy.run_path(str(D/"adaptive-release.py"))
PKG=R["PKG"]
DISPLAY=R["DISPLAY_HEAD"]
WINDOW=R["WINDOW_HEAD"]
PATH="/data/app/~~normal/com.fongmi.android.tv-fake/base.apk"
PIN="9"*64
class Stop(RuntimeError):pass

def identity(name,window,record,task=23):
    c=f"{PKG}/.ui.activity.{name}Activity"
    return f"  mCurrentFocus=Window{{{window} u0 {c}}}\n  mFocusedApp=ActivityRecord{{{record} u0 {c} t{task}}}\n"

def snapshot(phase="Video",window="1",activity="2",task=23,display=0):
    return DISPLAY+f"\n  Display: mDisplayId=0 stacks=1\n"+identity(phase,window,activity,task)+(
        "" if display!=0 else "  Display: mDisplayId=2 stacks=0 mSingleTaskInstance\n  mCurrentFocus=null\n  mFocusedApp=null\n")

def windows(display=0):
    return WINDOW+f"\n  Window #0 Window{{89 u0 com.android.tv/.Home}}:\n  mTopFocusedDisplayId={display}\n"

def session(active):
    pre=("MEDIA SESSION SERVICE (dumpsys media_session)\n\n0 sessions listeners.\nGlobal priority session is null\nUser Records:\n"
          "Record for full_user=0\n  Volume key long-press listener: null\n  Volume key long-press listener package: null\n"
          "  Media key listener: null\n  Media key listener package: null\n  OnMediaKeyEventDispatchedListener: added 0 listener(s)\n"
          "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)\n  Last MediaButtonReceiver: null\n")
    if active:
        pre+=("  Media button session is com.fongmi.android.tv/Default user\n".replace("Default user","Default (userId=0)")+
         "  Sessions Stack - have 1 sessions:\n"
         "    Default com.fongmi.android.tv/Default (userId=0)\n"
         "      ownerPid=126, ownerUid=10082, userId=0\n"
         "      package=com.fongmi.android.tv\n"
         "      launchIntent=null\n      mediaButtonReceiver=null\n"
         "      active=true\n      flags=3\n      rating type=0\n"
         "      controllers: 1\n      state=active\n      audioAttrs=null\n"
         "      volumeType=1, controlType=2, max=0, current=0\n"
         "      metadata: null\n      queueTitle=null, size=0\n")
    else:
        pre+="  Media button session is null\n  Sessions Stack - have 0 sessions:\n"
    return pre+"Audio playback (lastly played comes first)\n"

class Guest:
    def __init__(self,fault=""):
        self.fault=fault
        self.t=51.
        self.phase="Home"
        self.backs=0
        self.commands=[]
        self.hits=5
        self._traffic=0
        self.r=None

    def env(self):
        return {"shell":self.shell,"PKG":PKG,"Stop":Stop}

    def namespace(self):
        return [(1,"lo"),(2,"eth0")] if self.fault=="scope" else [(1,"lo")]

    def shell(self,*args,timeout,check=True):
        self.commands.append(args)
        self.t+=.025
        if args==("getprop","ro.kernel.qemu"):return "1"
        if args==("getprop","ro.build.version.sdk"):return "29" if self.fault=="wrong_api" else "30"
        if args==("pm","path",PKG):return "package:"+PATH
        if args==("sha256sum",PATH):return ("8"*64 if self.fault=="wrong_apk" else PIN)+"  "+PATH
        if args==("dumpsys","window","displays"):
            if self.phase=="Home":
                return snapshot("Home","11" if self.backs and self.fault=="changed_home" else "9a","ba")
            win="e0" if self.fault=="unstable_window" and self.commands.count(args)==2 else "7d"
            return snapshot("Video",win,"8b",task=24 if self.fault=="other_task" else 23)
        if args==("dumpsys","window","windows"):
            return windows(2 if self.phase=="Video" and self.fault=="other_display" else 0)
        if args==("pidof",PKG):
            if self.phase=="Video" and self.fault=="other_pid":return "129"
            if self.backs and self.fault=="wrong_exit_pid":return "130"
            return "126"
        if args==("dumpsys","media_session"):
            if self.fault=="truncated" and self.backs:return session(False).split("Audio playback")[0]
            return session(self.fault=="tail_session" and self.backs>0)
        if args==("dumpsys","activity","services",R["SERVICE"]):
            return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)" if not (
                self.backs and self.fault=="tail_service") else "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  User 0 active services:\n  * ServiceRecord{ac u0 "+PKG+"/.service.PlaybackService}\n    app=ProcessRecord{ee 126:owned/u0a82}\n    created=-2s started=true connections=0"
        if args==("input","dpad","keyevent","KEYCODE_BACK"):
            self.backs+=1
            if self.fault=="bad_ack":return N(returncode=1,stdout="bounded test refusal")
            if self.fault!="no_transition":self.phase="Home"
            return N(returncode=0,stdout="")
        raise AssertionError(args)

    def now(self):return self.t
    def nap(self,x):self.t+=x
    def read(self,*,timeout):
        if self.fault=="focus_after_session":
            self.phase="Home"
        return N(title="TITLE_OTHER" if self.fault=="wrong_title" else "TITLE_MATCH",
                 status="PLAYING",speed=1.,owner=(126,10082,0),active=self.fault!="inactive",
                 updated=1420,position=10500,record_tag="Default")
    def complete(self):return self.fault!="partial_body"
    def bump(self):
        self._traffic+=1
        if self.fault=="late_http" and self._traffic>1:self.hits+=1
        return self.hits,self.hits if self.fault!="inflight" else self.hits-1

    def run(self,family="HLS"):
        self.r=R["Probe"](self.env(),self.t+(15. if self.fault=="short" else 45.),
                           now=self.now,nap=self.nap,links=self.namespace)
        entry=self.r.arm_home(PIN)
        if entry!="VERIFIED":return entry
        self.phase="Video"
        return self.r.back(self.read,self.complete,self.bump,family=family,position_proved=self.fault!="no_progress")

class Scope(unittest.TestCase):
    def test_standard_window_sections_and_identity(self):
        v=R["active_display"](snapshot(),windows(),R["VIDEO"])
        self.assertEqual(v,("1","2",23))
        combos=[
            (snapshot(),windows(2)),(snapshot()+snapshot(),windows()),
            (snapshot().replace("mFocusedApp=ActivityRecord","mFocusedApp=wrong"),windows()),
            (snapshot().replace(".VideoActivity t23",".HomeActivity t23"),windows()),
            (snapshot().replace("mDisplayId=2","mDisplayId=0"),windows()),
            ("WINDOW MANAGER LAST ANR\n"+snapshot(),windows()),
            (snapshot(),windows()+windows()),
            (snapshot(),"cached "+windows()),
        ]
        for displays,top in combos:
            with self.subTest(displays=displays[:36],top=top[:36]):
                self.assertIsNone(R["active_display"](displays,top,R["VIDEO"]))

    def test_both_adaptive_formats_and_single_normal_action(self):
        for name in ("HLS","DASH"):
            f=Guest();self.assertEqual(f.run(name),"VERIFIED")
            self.assertEqual(f.backs,1)
            self.assertGreaterEqual(f._traffic,2)
            # No shell cleanup, app switch, force-stop or second key was used for evidence.
            self.assertEqual([a for a in f.commands if a[0]=="input"],[("input","dpad","keyevent","KEYCODE_BACK")])
            self.assertEqual(f.r.back(f.read,f.complete,f.bump,family=name,position_proved=True),"BUDGET_NOT_RUN")

    def test_underqualified_does_not_send_keys(self):
        for fault,want in (("scope","BUDGET_NOT_RUN"),("short","BUDGET_NOT_RUN"),("no_progress","BUDGET_NOT_RUN"),
            ("wrong_apk","OWNER_NOT_WITNESSED"),("wrong_api","OWNER_NOT_WITNESSED"),
            ("other_task","OWNER_NOT_WITNESSED"),("other_pid","OWNER_NOT_WITNESSED"),("other_display","OWNER_NOT_WITNESSED"),
            ("focus_after_session","OWNER_NOT_WITNESSED"),("wrong_title","PLAYING_NOT_WITNESSED"),
            ("inactive","PLAYING_NOT_WITNESSED"),("partial_body","PLAYING_NOT_WITNESSED")):
            with self.subTest(fault=fault):
                g=Guest(fault)
                self.assertEqual((g.run(),g.backs),(want,0))
        self.assertEqual(Guest().run("MKV"),"BUDGET_NOT_RUN")

    def test_no_partial_or_unquiet_result_is_pass(self):
        for fault,code in (("bad_ack","KEY_NOT_ACKNOWLEDGED"),("changed_home","HOME_NOT_WITNESSED"),
              ("wrong_exit_pid","HOME_NOT_WITNESSED"),("no_transition","HOME_NOT_WITNESSED"),
              ("late_http","LATE_HTTP"),("inflight","LATE_HTTP"),("tail_service","RELEASE_NOT_WITNESSED"),
              ("tail_session","RELEASE_NOT_WITNESSED"),("truncated","RELEASE_NOT_WITNESSED")):
            with self.subTest(fault=fault):
                f=Guest(fault)
                self.assertEqual((f.run(),f.backs),(code,1))

if __name__=="__main__":unittest.main(verbosity=2)
