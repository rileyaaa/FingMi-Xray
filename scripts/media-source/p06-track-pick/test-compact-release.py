"""Same original app command grammar and bounded legacy helper; fake Android."""
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as Result
from unittest import TestCase,main

D=Path(__file__).resolve().parent
W=run_path(str(D/"view_ordinary.py"))
E=run_path(str(D/"compact_entry.py"))
class Stop(ValueError):pass
def receipt(label):
    ok=label=="FOCUSED"
    return Result(returncode=0,stdout=("INSTRUMENTATION_STATUS: probe=P06_COMPACT_READ_"+label+
        "\nINSTRUMENTATION_STATUS_CODE: 1\n"+
        ("INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n" if ok else
        "INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n")))
class Device:
    def __init__(self,kind):
        self.kind=kind;self.now=100.;self.deadline=180.;self.backs=0
        self.owner=Result(pid=5306,video="072a",home="391a",record=(5306,10170,0),tag="owned")
        self.tv={"Stop":Stop};self.calls=[];self.reads=0;self.after_read_samples=0
    def clock(self):return self.now
    def sleep(self,s):self.now+=s
    def window_at(self,activity,pid,token):
        self.now+=.03
        if pid!=self.owner.pid:return False
        at_home=(self.backs>=2 or self.backs>=1 and self.kind=="first home")
        if activity=="HomeActivity":return at_home and token==self.owner.home
        if activity=="VideoActivity":return not at_home and self.kind!="wrong-uid" and token==self.owner.video
        return False
    def sample(self,pid,window):
        if self.kind=="late second guard" and self.reads:
            self.after_read_samples+=1
            if self.after_read_samples==3:self.now+=30.
        if self.kind=="changed record" and self.reads>0:return Result(owner=self.owner.record,record_tag="replacement")
        return Result(owner=self.owner.record,record_tag=self.owner.tag)
    def no_playback(self):
        return self.kind not in ("service stays","incomplete stack")
    def control(self,mode,timeout):
        assert mode=="OWNED_FULLSCREEN" and timeout==4
        return Result(verified=True,reason="VERIFIED")
    def cmd(self,*args,timeout,check):
        self.calls.append(args)
        assert 0<timeout<=4.01 and check is False
        if args==("input","dpad","keyevent","KEYCODE_BACK"):
            self.backs+=1
            if (self.backs==1 and self.kind=="first timeout") or (self.backs==2 and self.kind=="second timeout"):
                raise Stop("ADB_SHELL_TIMEOUT")
            if self.backs==1 and self.kind=="first refused":return Result(returncode=1,stdout="")
            if self.backs==2 and self.kind=="second refused":return Result(returncode=1,stdout="")
            return Result(returncode=0,stdout="")
        assert args==("am","instrument","-w","-r","-e","mode",E["MODE"],"org.fingmi593.wholeproof/.WholeProof")
        assert self.backs==1
        self.reads+=1
        if self.kind=="dump-timeout pattern":raise Stop("ADB_SHELL_TIMEOUT")
        if self.kind=="expired":self.now+=35.
        if self.kind=="bad raw":return Result(returncode=0,stdout="synthetic fake")
        return receipt({"unknown window":"OWNER_WINDOW","occluder":"OWNER_WINDOW_OCCLUDER",
                        "wrong focus":"FOCUS_DIFFERENT","foreign root":"OWNER_ROOT_FOREIGN",
                        "expiry marker":"DEADLINE"}.get(self.kind,"FOCUSED"))

class Tests(TestCase):
    def test_positive_same_window_first_home_and_compact_then_second(self):
        for mode,backs,reads in (("healthy",2,1),("first home",1,0)):
            with self.subTest(mode):
                d=Device(mode); actor=W["Ordinary"](d,d.control)
                self.assertEqual(actor.exit(d.owner,d.deadline),"DIRECT_HOME_RELEASED" if mode=="first home" else "COMPACT_HOME_RELEASED")
                self.assertEqual((d.backs,d.reads),(backs,reads))
                self.assertFalse(any("uiautomator" in x for x in d.calls))
    def test_refuses_bad_identity_visibility_replacement_timeout_no_extra_keys(self):
        for case,count,outcome in (
          ("wrong-uid",0,"NOT_ARMED"),("unknown window",1,"DETAIL_UNWITNESSED"),
          ("occluder",1,"DETAIL_UNWITNESSED"),("wrong focus",1,"DETAIL_UNWITNESSED"),
          ("foreign root",1,"DETAIL_UNWITNESSED"),("expiry marker",1,"DETAIL_UNWITNESSED"),
          ("expired",1,"DETAIL_UNWITNESSED"),("bad raw",1,"DETAIL_UNWITNESSED"),("late second guard",1,"SECOND_ACK_UNWITNESSED"),
          ("changed record",1,"DETAIL_UNWITNESSED"),("first refused",1,"FIRST_ACK_UNWITNESSED"),
          ("second refused",2,"SECOND_ACK_UNWITNESSED"),("service stays",2,"SECOND_RELEASE_UNWITNESSED"),
          ("incomplete stack",2,"SECOND_RELEASE_UNWITNESSED"),
          ("first timeout",1,"P06_VIEW_EXIT_FIRST_BACK_ADB_TIMEOUT"),
          ("second timeout",2,"P06_VIEW_EXIT_SECOND_BACK_ADB_TIMEOUT"),
          ("dump-timeout pattern",1,"P06_VIEW_EXIT_DETAIL_COMPACT_ADB_TIMEOUT"),
        ):
            with self.subTest(case):
                d=Device(case); actor=W["Ordinary"](d,d.control)
                if outcome.endswith("ADB_TIMEOUT"):
                    with self.assertRaisesRegex(ValueError,"^"+outcome+"$"):actor.exit(d.owner,d.deadline)
                else:self.assertEqual(actor.exit(d.owner,d.deadline),outcome)
                self.assertEqual(d.backs,count)
                self.assertFalse(any("uiautomator" in x for x in d.calls))
        d=Device("fenced");actor=W["Ordinary"](d,d.control)
        self.assertEqual(actor.exit(d.owner,d.now+44),"NOT_ARMED")
        self.assertEqual(d.calls,[])

if __name__=="__main__":
    x=main(verbosity=2,exit=False).result
    if not x.wasSuccessful():raise SystemExit(1)
    print("P06_COMPACT_EXIT_EXISTING_SIGNED_MODE 20/20; fake Android, no new signing or XML path")
