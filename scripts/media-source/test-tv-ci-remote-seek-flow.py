"""Scope simulation: real matcher and guest flow, fake adb/clock only."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import patch

p=runpy.run_path(str(Path(__file__).with_name("tv-ci-remote-seek.py")))

class Stop(ValueError):pass

class Rig:
    def __init__(self,bad):
        self.bad=bad
        self.now=500.
        self.offset=0
        self.last_key=None
        self.sent=None
        self.normal=[]
        self.notes=[]
        self.poi=0
        self.forwarded=False
        self.fresh=bad!="old body"
        self.ready_checks=0
    def require(self,x,why):
        if not x:raise Stop(why)
    def wait(self,fn,why,seconds):
        end=self.now+seconds
        while self.now<end:
            if result:=fn():
                return result
            self.now+=.08
        raise Stop(why)
    def play(self,*_):
        self.require(self.fresh,"MISSING_INITIAL_TRANSPORT")
    def point(self,*a,**kw):
        seg=self.now-500.
        return SimpleNamespace(position=int(15900+seg*1000+self.offset),updated=230000 if self.bad=="cached" else int(230000+seg*1000),
                               status="PLAYING",title="TITLE_MATCH",owner=(21,"owned"),speed=1.0,
                               active=True,record_tag="replacement" if self.sent is not None and self.bad=="replacement" else "pinned")
    def sh(self,*args,**kw):
        self.require(args==("dumpsys","media_session"),"UNEXPECTED_COMMAND")
        self.now+=.24
        if self.sent is not None and self.now-self.sent>=.32 and not self.forwarded:
            self.forwarded=True
            if self.bad not in ("no seek","replacement"):
                self.offset+=(-10000 if self.last_key=="DPAD_LEFT" else 10000) * (-1 if self.bad=="reverse" else 1)
        return "exact fixture"
    def dpad(self,_tv,key,label):
        self.require(label=="TV_SEEK_KEY_UNCONFIRMED","WRONG_INPUT_SCOPE")
        self.normal.append(key)
        self.sent=self.now
        self.last_key=key
        self.forwarded=False
    @contextmanager
    def catalog(self,*_):
        try:yield "synthetic",SimpleNamespace(gate=lambda pathname:1,follows=lambda *a:self.fresh)
        finally:self.normal.append("FIXTURE_CLOSED")
    def run(self):
        identity={"run":"1","attempt":"1","source":"b"*40,"job":"android-test"}
        receipt=SimpleNamespace(who=identity,load=lambda:{"v":22,"identity":identity,"phase":"ANDROID_READY",
                  "tests":{"arm64-v8a":{"install":"VERIFIED","cases":{"P07_SEEK":"STARTED"}}}})
        tv=dict(require=self.require,wait=self.wait,shell=self.sh,REPORT=receipt,CI={"NAVIGATION_VERSION":22},
                exit_player=lambda *_:self.normal.append("BACK_WITH_STOP"))
        vod=dict(SHOW="SYNTHETIC",EPISODES=("ONE","TWO"),MEDIA=("first.mp4","second.mkv"),catalog_server=self.catalog,
                 show_catalog=lambda *_:SimpleNamespace(pid="21",verify=lambda *_:None),
                 direct_detail=lambda *_:(lambda:True,lambda key:self.normal.append(key)),
                 prime_detail=lambda *_:None,choose_dpad=lambda *_:None,
                 advance_episode=lambda tv,p,name,owner,seen:self.require(seen(),"MISSING_INITIAL_TRANSPORT"),
                 dpad_key=self.dpad,observed_episode=self.point)
        proof=dict(parse=lambda *_:SimpleNamespace(active=False,status="STOPPED"),publication_pair=lambda a,b,age:"POSITION_ADVANCED" if b.position-a.position in range(150,650) and a.record_tag==b.record_tag else "NO")
        def fullscreen(mode,timeout):
            self.ready_checks+=1
            return mode=="OWNED_FULLSCREEN" and self.bad!="overlay" and not (self.bad=="left overlay" and self.ready_checks==3)
        with patch.dict(p["run"].__globals__,time=SimpleNamespace(monotonic=lambda:self.now)),patch.object(socket,"if_nameindex",return_value=[(1,"lo")] if self.bad!="eth" else [(1,"lo"),(2,"eth0")]):
            return p["run"](tv,vod,proof,b"mp4",b"mkv",fullscreen,self.notes.append,deadline=630.)

class Whole(unittest.TestCase):
    def test_normal_route_only_two_seek_keys_then_back(self):
        r=Rig("")
        self.assertIs(r.run(),True)
        self.assertEqual(r.ready_checks,3)
        self.assertEqual(r.normal,["DPAD_CENTER","DPAD_CENTER","DPAD_RIGHT","DPAD_LEFT","BACK_WITH_STOP","FIXTURE_CLOSED"])
        self.assertEqual(r.notes,["EXACT_EPISODE_AND_COMPLETE_INITIAL_BODY_PLAYING","ONE_RIGHT_KEY_TEN_SECONDS_AND_CONTINUED_CLOCK",
                                 "ONE_LEFT_KEY_TEN_SECONDS_AND_CONTINUED_CLOCK","NORMAL_BACK_RELEASED_SESSION"])
    def test_scope_cancel_missing_body_wrong_target_no_motion(self):
        for cause,why,remote_keys in (
            ("eth","TV_SEEK_WRONG_SCOPE",0),("old body","MISSING_INITIAL_TRANSPORT",0),
            ("overlay","TV_SEEK_WRONG_SURFACE",0),("left overlay","TV_SEEK_WRONG_SURFACE",1),
            ("cached","TV_SEEK_PLAYING_FRESH_BASELINE",0),("no seek","TV_SEEK_(JUMP_NOT_WITNESSED|TIMING_UNVERIFIED)",1),
            ("reverse","TV_SEEK_WRONG_DIRECTION_OR_AMOUNT",1),("replacement","TV_SEEK_SESSION_REPLACED",1)):
            with self.subTest(cause=cause):
                r=Rig(cause)
                with self.assertRaisesRegex(Stop,why):r.run()
                self.assertNotIn("NORMAL_BACK_RELEASED_SESSION",r.notes)
                self.assertEqual(len([k for k in r.normal if k in ("DPAD_RIGHT","DPAD_LEFT")]),remote_keys)
                if cause!="eth":self.assertEqual(r.normal[-1],"FIXTURE_CLOSED")

if __name__=="__main__":unittest.main(verbosity=2)
