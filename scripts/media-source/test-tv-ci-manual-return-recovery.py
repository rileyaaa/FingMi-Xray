"""Actual normal API30 owner + MediaSession parser and fake D-pad transport.
No Android, video bytes, optical/trace or protected operations."""
import runpy
from pathlib import Path
from types import SimpleNamespace
import unittest

HERE=Path(__file__).resolve().parent
OLD=runpy.run_path(str(HERE/"test-tv-ci-background.py"))
BG=OLD["BG"]; PROOF=OLD["PROOF"]; VOD=OLD["VOD"]; Fake=OLD["Fake"]; Stop=OLD["Stop"]
MANUAL=runpy.run_path(str(HERE/"tv-ci-manual-return-recovery.py"))
PKG,VIDEO,SERVICE=(BG[k] for k in ("PKG","VIDEO","SERVICE"))
require=OLD["require"]

class Remote(Fake):
    def __init__(self,kind):
        super().__init__(kind)
        self.kind=kind; self.manual_start=None; self.manual_stamp=None; self.manual_base=None
    def sleep(self,seconds):self.now+=seconds
    def controls(self,mode,*,timeout):
        if mode=="OWNED_FULLSCREEN":
            require(0<timeout<=8,"CONTROL_TIMEOUT")
            if self.kind=="unknown_fullscreen":return False
            if self.kind=="window_change":self.window="bbb"
            if self.kind=="late_helper":self.now+=100
            return True
        return super().controls(mode,timeout=timeout)
    def shell(self,*args,**kwargs):
        if args[:2]==("sh","-c"):
            require(args[2]==BG["OFF_RETURN_FOCUSED_SCRIPT"],"UNEXPECTED_READ_SCOPE")
            out=[]
            for name,command in BG["OFF_RETURN_FOCUSED_FRAMES"]:
                out.append(BG["OFF_RETURN_PREFIX"]+name)
                if command=="cat /proc/uptime":
                    out.append(f"{self.now:.2f} 500.00")
                elif command=="dumpsys window displays":
                    out.append("WINDOW MANAGER DISPLAY CONTENTS (dumpsys window displays)\nDisplay: mDisplayId=0 stacks=1\n"+
                               self.shell("dumpsys","window"))
                else:
                    out.append(self.shell(*command.split()))
            out.append(BG["OFF_RETURN_END"])
            return "\n".join(out)
        if args[:2]==("input","keyevent"):
            require(args in (("input","keyevent","KEYCODE_MEDIA_PAUSE"),
                             ("input","keyevent","KEYCODE_MEDIA_PLAY")),"UNEXPECTED_MANUAL_KEY")
            name=args[-1].removeprefix("KEYCODE_")
            require(self.scene=="video","UNOWNED_MANUAL_KEY")
            self.ops.append(name)
            self.now+=.25
            if name=="MEDIA_PAUSE":
                if self.kind=="pause_ack":return SimpleNamespace(returncode=1,stdout="")
                self.pos=self.seekable()
                self.pstamp=round(self.now*1000);self.last_background=self.now
            else:
                require(self.pstamp is not None,"PLAY_WITHOUT_PAUSE")
                if self.kind=="play_ack":return SimpleNamespace(returncode=1,stdout="")
                self.segment=self.now; self.pstamp=None
                self.manual_start=self.now; self.manual_stamp=round(self.now*1000); self.manual_base=self.pos
            return SimpleNamespace(returncode=0,stdout="")
        if args==("dumpsys","media_session") and self.manual_start is not None and not self.retired:
            elapsed=self.now-self.manual_start
            if self.kind=="frozen" or (self.kind=="late_publication" and elapsed<6.5):
                return OLD["media"](3,self.manual_base,self.manual_stamp,pid=self.pid,tag=self.tag)
            if self.kind=="rewind" and elapsed>=.2:
                return OLD["media"](3,self.manual_base-100,round(self.now*1000),pid=self.pid,tag=self.tag)
            if self.kind=="wrong_episode":
                return OLD["media"](3,self.seekable(),round(self.now*1000),pid=self.pid,tag=self.tag,episode=VOD["EPISODES"][2])
        return super().shell(*args,**kwargs)

    def prepare(self):
        t=BG["Lifecycle"](self.tv,PROOF,self.owner,clock=self.clock)
        t.enroll()
        t.bundled_off_return=True
        t.gap_note=lambda _:None
        return t

class Tests(unittest.TestCase):
    def scenario(self,kind,code,keys,*,budget=200,alter=None):
        f=Remote(kind); t=f.prepare()
        if alter:alter(t,f)
        result=MANUAL["attempt"](t,f.controls,f.now+budget,sleep=f.sleep)
        self.assertEqual(result,code)
        self.assertEqual(f.ops,keys)
        # No new owner, test variant decision or original X14 report is altered.
        self.assertEqual(f.report,[])
        return f,t
    def test_actual_owner_parser_and_user_remote_recovery(self):
        self.scenario("normal","MANUAL_RETURN_FOREGROUND_PAUSE_PLAY_AND_EXIT_VERIFIED",
                      ["MEDIA_PAUSE","MEDIA_PLAY","BACK"])
    def test_six_second_threshold_still_applies(self):
        for kind in ("late_publication","frozen","rewind"):
            with self.subTest(kind=kind):
                self.scenario(kind,"MANUAL_RETURN_SIX_SECOND_PAIR_UNWITNESSED",["MEDIA_PAUSE","MEDIA_PLAY"])
    def test_wrong_owner_or_ui_never_sends_key(self):
        for kind in ("unknown_fullscreen","window_change","late_helper"):
            with self.subTest(kind=kind):self.scenario(kind,"MANUAL_RETURN_NOT_RUN_OWNER",[])
        self.scenario("normal","MANUAL_RETURN_NOT_RUN_OWNER",[],alter=lambda t,f:setattr(f,"tag","DifferentSession"))
    def test_budget_or_other_scope_never_sends_key(self):
        self.scenario("normal","MANUAL_RETURN_NOT_RUN_BUDGET",[],budget=89)
        self.scenario("normal","MANUAL_RETURN_NOT_RUN_OWNER",[],alter=lambda t,f:setattr(t,"bundled_off_return",False))
        self.scenario("normal","MANUAL_RETURN_NOT_RUN_OWNER",[],alter=lambda t,f:setattr(t,"optical",object()))
    def test_failed_pause_or_resume_does_not_resend(self):
        for kind in ("pause_ack","pause_drift"):
            with self.subTest(kind=kind):self.scenario(kind,"MANUAL_RETURN_PAUSE_UNWITNESSED",["MEDIA_PAUSE"])
        for kind in ("play_ack","wrong_episode"):
            with self.subTest(kind=kind):self.scenario(kind,"MANUAL_RETURN_PLAY_UNWITNESSED",["MEDIA_PAUSE","MEDIA_PLAY"])
    def test_original_gap_fails_even_if_manual_followup_says_success(self):
        # The original automatic HOME -> return must remain the one failed
        # result. No quick-return or successful X14 release facts are emitted.
        for sequence,why,calls in (
            ([(3,100,120,None),(3,500,7120,None)],"BG_OFF_RETURN_PUBLICATION_GAP",1),
            ([(3,100,120,None),(3,90,170,None)],"BG_OFF_RETURN_POSITION_REWOUND",0)):
            with self.subTest(why=why):
                f=Fake(enabled=False); f.on_return=sequence
                trial=BG["Lifecycle"](f.tv,PROOF,f.owner,clock=f.clock)
                base=trial.enroll()
                seen=[]
                with self.assertRaisesRegex(Stop,"^"+why+"$"):
                    trial.disabled(base,f.report.append,manual_followup=lambda t:seen.append("MANUAL_DONE"))
                self.assertEqual(len(seen),calls)
                self.assertEqual(f.report,["OFF_PAUSED_HELD"])
                self.assertEqual(f.ops,["HOME","LAUNCHER_ENTRY"])
        f=Fake(enabled=False)
        trial=BG["Lifecycle"](f.tv,PROOF,f.owner,clock=f.clock)
        baseline=trial.enroll(); seen=[]
        trial.disabled(baseline,f.report.append,manual_followup=lambda t:seen.append("UNEXPECTED"))
        self.assertEqual(seen,[])
        with self.assertRaisesRegex(Stop,"^BG_MANUAL_FOREGROUND_SCOPE$"):
            BG["run"](f.tv,PROOF,b"",b"",f.report.append,controls=f.controls,enabled=False,
                      manual_recovery_note=lambda _:None,manual_recovery_deadline=1000.0)

    def test_same_catalog_but_service_not_released_not_complete(self):
        self.scenario("remaining_service","MANUAL_RETURN_EXIT_UNWITNESSED",["MEDIA_PAUSE","MEDIA_PLAY","BACK"])

if __name__=="__main__":
    unittest.main(verbosity=2)
