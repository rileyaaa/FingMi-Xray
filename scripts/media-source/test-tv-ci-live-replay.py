from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import runpy
import unittest

D=Path(__file__).resolve().parent
TRIAL=runpy.run_path(str(D/"tv-ci-live-replay.py"))


class Scenario:
    def __init__(self, flaw=""):
        self.flaw,self.now,self.calls,self.phases=flaw,10.,[],[]
        self.leg,self.at,self.archive_ready=0,0.,False

    def clock(self):
        return self.now

    def require(self,answer,message):
        if not answer:
            raise ValueError(message)

    def wait(self,predicate,label,timeout):
        stop=self.now+timeout
        while self.now<stop:
            result=predicate()
            if result:
                return result
            self.now+=.25
        raise ValueError(label)

    def session(self):
        if self.flaw=="lost-station" and self.leg==1:
            return ("1",3,0)
        if self.flaw in {"stalled-archive","no-reset"} and self.leg==1:
            return ("0",3,20000 if self.flaw=="no-reset" else 0)
        if self.flaw=="return-no-position-reset" and self.leg==2:
            return ("0",3,23000)
        return ("0",3, (9000 if self.leg==0 else 0)+int((self.now-self.at)*1000))

    def controls(self,mode,*,timeout):
        self.calls.append(mode)
        return not (mode=="LR_PAST" and self.flaw=="no-past-focus")

    def key(self,tv,key,reason):
        self.calls.append(key)
        if self.calls[-2]=="LR_PAST" and key=="DPAD_CENTER":
            raise AssertionError("The focus rule must be rechecked through the live owner")
        if key=="DPAD_CENTER" and self.calls.count(key)==2:
            self.leg,self.at=1,self.now

    def exit(self,*_,**_kw):
        self.calls.append("BACK")
        self.require(self.flaw!="no-release","L07_NORMAL_RELEASE_UNWITNESSED")

    def run(self):
        tv={"require":self.require,"wait":self.wait,"d07_session":self.session}
        return TRIAL["exercise"](tv,
            {"live_owner":lambda _: (42,"A") if not (self.flaw=="owner" and self.leg) else (43,"B")},
            {"dpad_key":self.key},
            {"exit_without_overlay":self.exit},
            self.controls,self,self.phases.append,deadline=self.now+120,clock=self.clock)

    def media_initial(self):
        return True

    def arm_selection(self,**kw):
        self.calls.append("ARM")
        return self.flaw!="early-archive"

    def replay_complete(self):
        return self.leg==1 and self.flaw!="archive-bytes-no"

    def arm_automatic_return(self,*,owned_replay_advancing):
        self.archive_ready=owned_replay_advancing
        return self.archive_ready

    def fresh_return(self):
        if self.archive_ready and self.flaw!="no-new-live":
            if self.leg!=2:
                self.leg,self.at=2,self.now
            return True
        return False

    def live_resumed(self,**_kw):
        return self.leg==2


class Tests(unittest.TestCase):
    def test_real_java_focus_projection(self):
        helper=D/"media-proof-helper"
        with TemporaryDirectory(prefix="l07-qa-focus-") as loc:
            temp=Path(loc)
            test=temp/"TestReplayGuide.java"
            shutil.copyfile(helper/"TestReplayGuide.fixture",test)
            subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                            "-d",str(temp),str(helper/"GuideRows.java"),str(helper/"ReplayGuide.java"),str(test)],
                           check=True,timeout=12)
            out=subprocess.run(["java","-cp",str(temp),"org.fingmi593.wholeproof.TestReplayGuide"],
                               check=True,text=True,capture_output=True,timeout=8)
            self.assertIn("13/13; Android NOT_RUN",out.stdout)

    def test_positive_fake_control_flow(self):
        x=Scenario()
        self.assertTrue(x.run())
        self.assertEqual(x.calls,["LG_PLAYER","LNAV","DPAD_CENTER","LG_LIST","DPAD_RIGHT","LR_PAST",
                                  "ARM","DPAD_CENTER","BACK"])
        self.assertEqual(len(x.phases),5)

    def test_wrong_or_earlier_route_never_triggers_eligible_selection(self):
        for flaw in ("no-past-focus","early-archive"):
            x=Scenario(flaw)
            with self.assertRaises(ValueError):
                x.run()
            self.assertEqual(x.calls.count("DPAD_CENTER"),1)
            self.assertEqual(len(x.phases),1)

    def test_existing_or_stale_player_is_not_replay(self):
        for flaw in ("owner","archive-bytes-no","no-reset","stalled-archive","lost-station"):
            x=Scenario(flaw)
            with self.assertRaises(ValueError):
                x.run()
            self.assertLessEqual(len(x.phases),2)
            self.assertNotIn("BACK",x.calls)

    def test_replay_does_not_imply_late_live_or_cleanup(self):
        for flaw in ("no-new-live","return-no-position-reset","no-release"):
            x=Scenario(flaw)
            with self.assertRaises(ValueError):
                x.run()
            self.assertNotIn("L07_END_AND_NORMAL_BACK_RELEASE",x.phases)


if __name__=="__main__":
    unittest.main(verbosity=2)
