from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

D=Path(__file__).resolve().parent
P=D
OUT=runpy.run_path(str(D/"tv-ci-resource-churn.py"))
M=runpy.run_path(str(D/"test-tv-ci-resource-budget.py"),run_name="same_case_host_fixture")
PROOF=runpy.run_path(str(P/"tv-ci-media-proof.py"))
R=M["Q"];OWN=M["OWN"];PID=M["PID"]


class Case:
    def __init__(self,error=None):
        self.error=error;self.t=160.0;self.start=None
        self.window=None;self.generation=-1;self.actions=[];self.tags=[]
    def now(self):return self.t
    def pause_for_sample(self,n):self.t+=n
    def guest_clock(self):return int(self.t*1000)
    def home(self):
        return OWN if self.window is None else None
    def stopped(self):
        return self.window is None and not (self.error=="still-running" and self.generation==3)
    def fresh_fixture(self,generation):
        assert generation==self.generation+1
        return generation+1
    def open_once(self,target):
        assert self.home()==OWN and self.stopped()
        self.generation=target-1
        self.window="a"+str(target)
        self.start=self.now()
        self.actions.append("OPEN"+str(target))
        return True
    def new_complete_body(self,target):
        return self.error!="wrong-body" or target!=3
    def playing(self,target):
        if self.window is None or target!=self.generation+1:return None
        quotient=int((self.now()-self.start)//3)
        owner=(int(PID),10202,0)
        tag="tv-media"
        if self.error=="other-owner" and quotient>=4 and target==2:
            owner=(8800,10202,0)
        if self.error=="same-frame" and target==3:
            p=0
        elif self.error=="jump" and quotient>=4 and target==2:
            p=200000
        else:p=quotient*3000
        return self.window,PROOF["Read"]("TITLE_MATCH","PLAYING",p,1.0,10000+quotient*3000,owner,True,False,tag),self.guest_clock()

    def normal_back(self,window):
        assert window==self.window
        if self.error=="back-unseen" and self.generation==3:return False
        self.window=None
        self.actions.append("BACK")
        return True

    def wait(self,callback,seconds):
        end=self.t+seconds
        while self.t<end:
            got=callback()
            if got:return got
            self.t+=.25
        return None
    def settled_summary(self):
        memory=M["raw"](96000 if self.error!="grow" else 96000+(self.generation*8600))
        if self.error=="bad-home-sample" and self.generation==1:memory=M["raw"](96000,pid="41")
        sample=R["extract"](memory,PID)
        return R["Point"](OWN,self.guest_clock(),sample,self.home()==OWN,self.stopped())
    def run(self,seconds=300):
        return OUT["run"](self,PROOF,R,OWN,self.tags.append,deadline=self.now()+seconds,now=self.now)


class Proof(unittest.TestCase):
    def test_four_normal_real_timing_parser_paths_not_a_resource_pass_by_exit_0(self):
        x=Case();result=x.run()
        self.assertEqual(result,R["BAND"])
        self.assertEqual(x.actions,[name for i in range(1,6) for name in ("OPEN"+str(i),"BACK")])
        self.assertEqual(x.tags,["N04_WARMUP_NORMAL_BACK_RELEASE","N04_POST_WARMUP_SETTLED_BASELINE",
                                 *("N04_CYCLE_"+str(i)+"_RELEASE_AND_SETTLED" for i in range(1,5))])
        self.assertEqual(Case("grow").run(),R["GROW"])

    def test_no_credit_for_missing_timeline_reuse_or_release(self):
        for anomaly in ("wrong-body","other-owner","same-frame","jump","back-unseen","still-running","bad-home-sample"):
            with self.subTest(anomaly=anomaly):
                a=Case(anomaly)
                self.assertIsNone(a.run())
                self.assertNotIn("N04_CYCLE_4_RELEASE_AND_SETTLED",a.tags)

    def test_fail_small_budget_before_normal_actions(self):
        a=Case();self.assertIsNone(a.run(seconds=90))
        self.assertFalse(a.actions)


if __name__=="__main__":unittest.main(verbosity=2)
