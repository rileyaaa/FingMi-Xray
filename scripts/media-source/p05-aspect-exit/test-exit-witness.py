import unittest
from dataclasses import replace
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exit_witness import *

F=Surface(321,"original-window","VideoActivity","OWNED_FULLSCREEN",FIXTURE_EPISODE)
D=Surface(321,"original-window","VideoActivity","OWNED_DETAIL",FIXTURE_EPISODE)
H=Surface(321,"catalog-window","HomeActivity","OWNED_CATALOG")
V=replace(H,activity="VodActivity")
P=Playback(321,"media-session",FIXTURE_EPISODE,"EXO",True,1000,4500)
class Fixture:
    def __init__(self,opts=None):
        self.opts=opts or {};self.t=0.;self.n=0;self.shots=0;self.release=0;self.last_step=0
    def now(self):return self.t
    def sleep(self,s):self.t+=s
    def surface(self):
        self.shots+=1
        v=F if self.n==0 else D if self.n==1 else H
        if self.n==1 and self.t-self.last_step<.30:return F
        if self.n==2 and self.t-self.last_step<.30:return D
        return self.opts.get(f"stage{self.n}",v)
    def playback(self):return self.opts.get("playing",P)
    def back(self):
        self.n+=1
        self.last_step=self.t
        return self.opts.get("ack",True)
    def complete_owned_session_absent(self):return self.opts.get("session",True)
    def complete_owned_service_absent(self):
        self.release+=1
        self.t+=self.opts.get("delay",0.)
        return self.opts.get("service",True)
class Cases(unittest.TestCase):
    def test_real_double_counts_after_normal_back(self):
        for view in (H,V):
            f=Fixture({"stage2":view})
            self.assertEqual(finish(f,F,P,deadline=41),ONLY_PHASE)
            self.assertEqual((f.n,f.release),(2,2))
    def refused(self,opts,reason,keys,deadline=41):
        f=Fixture(opts)
        with self.assertRaisesRegex(NotWitnessed,reason):finish(f,F,P,deadline=deadline)
        self.assertEqual(f.n,keys)
    def test_seed_wrong_screen(self):self.refused({"stage0":D},"FULLSCREEN",0)
    def test_seed_wrong_playback(self):
        for p in (replace(P,record="stale"),replace(P,engine="MPV"),replace(P,playing=False),
                  replace(P,position=1),replace(P,published=999)):
            self.refused({"playing":p},"FULLSCREEN_CLOCK",0)
    def test_short_budget(self):self.refused({},"MINIMUM_TIME",0,deadline=34.99)
    def test_first_ack_not_retried(self):self.refused({"ack":False},"FIRST_DISPATCH",1)
    def test_no_detail_no_second_key(self):self.refused({"stage1":F},"DETAIL",1)
    def test_no_detail_skipped(self):self.refused({"stage1":H},"UNEXPECTED_NAVIGATION",1)
    def test_wrong_detail_owner(self):
        self.refused({"stage1":replace(D,pid=100)},"OWNER_CHANGED",1)
        self.refused({"stage1":replace(D,token="another")},"UNEXPECTED_NAVIGATION",1)
        self.refused({"stage1":replace(D,episode="other")},"UNEXPECTED_NAVIGATION",1)
    def test_no_catalog(self):self.refused({"stage2":D},"CATALOG",2)
    def test_stale_pid(self):self.refused({"stage2":replace(H,pid=222)},"OWNER_CHANGED",2)
    def test_session_or_service_still_up(self):
        self.refused({"session":False},"RELEASE_DOUBLE",2)
        self.refused({"service":False},"RELEASE_DOUBLE",2)
    def test_time_cross_mid_read(self):self.refused({"delay":40},"RELEASE_DOUBLE",2)

unittest.main(verbosity=2)
