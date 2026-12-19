"""True localhost HTTP, independently automated wire controls; not Android."""
import math
from pathlib import Path
import runpy
from threading import Thread
import time
from types import SimpleNamespace
import unittest
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
J=runpy.run_path(str(ROOT/"l07-edge-journey.py")); F=J["F"]
read=build_opener(ProxyHandler({})).open

class Stop(Exception):pass

class Rig:
    def __init__(self,variant=""):
        self.variant=variant;self.elapsed=1000.;self.position=58000;self.keys=[];self.phases=[]
        self.pid=41;self.window="s1";self.state="home";self.line_actions=0
        self.guide={"live_owner":lambda t:(self.pid,self.window) if self.state!="home" else None}
        self.tv={"select_playlist":self.open,"require":self.require,"wait":self.wait,"d07_session":self.read_position,
                 "shell":lambda *a,**k:None}
        self.vod={"dpad_key":self.key}
        self.n={"exit_without_overlay":self.exit,"clock_read":lambda sh,clk:self.elapsed}
        self.lines={"await_clear":self.fullscreen,"click_latest":lambda a,b,g:(g/1000.)}
    def clock(self):return self.elapsed
    def step(self,dt=.6):
        self.elapsed+=dt;self.position+=int(dt*1000)
    def require(self,ok,label):
        if not ok:raise Stop(label)
    def wait(self,predicate,label,budget):
        stop=self.elapsed+budget
        while self.elapsed<stop:
            match=predicate()
            if match:return match
            self.step()
            time.sleep(.002)  # let the real HTTP writer finish before advancing fake guest time
        raise Stop(label)
    def data(self,path,method="GET",headers=None):
        req=Request(self.origin+path,method=method,headers=headers or {})
        with read(req,timeout=2) as response:return response.read()
    def open(self,origin,host):
        self.origin=origin; self.host=host;self.state="live";self.step(.10)
        self.data(F["FEED"]);self.data(F["XML"],"HEAD" if self.variant=="head" else "GET");self.data(F["A"])
        if self.variant=="preload":self.data(F["B"])
    def read_position(self):
        if self.variant=="lost" and self.state=="replay":self.window="s2"
        return "0",3,self.position
    def key(self,tv,name,error):
        self.keys.append(name);self.step(.10)
        state=self.state
        if state=="live" and name=="DPAD_CENTER":self.state="list"
        elif state=="list" and name=="DPAD_RIGHT":
            if self.empty:
                if self.variant=="fake-empty":self.state="program"
                if self.variant=="wrong-empty-url":
                    try:self.data(F["A"]+"?unexpected=empty")
                    except HTTPError as exc:assert exc.code==404
            else:self.state="program"
        elif state=="program" and name=="DPAD_CENTER":
            self.state="replay";self.position=3000
            self.data(self.host.ledger.f.archive)
        elif state=="replay" and name=="DPAD_RIGHT":
            if self.variant!="no-seek":self.position+=10000
            self.step(.4)
        elif state=="list" and name=="BACK":self.state="live"
        else:raise AssertionError((state,name,error))
    def fullscreen(self,wait,controls,own,reason):
        own();self.require(self.state in ("live","replay","backup"),reason)
        return True
    def exit(self,tv,control,pid,**kwargs):
        if self.variant=="no-release":raise Stop("FAKE_RELEASE_NOT_WITNESSED")
        assert int(pid)==self.pid and self.state in ("live","backup")
        self.state="home"
    def controls(self,mode,*,timeout):
        if mode=="LIVE_LINE_SELECT_REMOTE":
            assert self.state=="replay"
            self.line_actions+=1
            if self.variant=="before-edge":self.data(F["B"])
            self.step(.271)
            issued=int(self.clock()*1000)
            self.step(.120)
            if self.variant!="before-edge":
                self.data(F["B"],headers={"Range":"bytes=0-1023"} if self.variant=="partial-line" else None)
            self.state="backup";self.position=1500
            return SimpleNamespace(guest_ms=issued)
        if mode=="LIVE_LINE_READ_REMOTE":return self.variant!="bad-label" and self.state=="backup"
        if mode=="LG_PLAYER":return self.state in ("live","replay","backup")
        if mode=="LNAV":return self.state in ("live","replay","backup")
        if mode=="LG_LIST":return self.state=="list"
        if mode=="LR_PAST":return self.state=="program"
        raise AssertionError(mode)
    def run(self,empty,seconds=300.):
        self.empty=empty
        from http.server import ThreadingHTTPServer
        with ThreadingHTTPServer(("127.0.0.1",0),F["HTTP"]) as server:
            origin=f"http://127.0.0.1:{server.server_port}"
            synthetic=lambda n:b"\0\0\0\x18ftyp"+bytes([n])*2400
            fixture=F["create"](origin,1797681600,345,synthetic(1),synthetic(2),synthetic(3),empty=empty)
            server.ledger=F["Ledger"](fixture,clock=self.clock)
            worker=Thread(target=server.serve_forever,kwargs={"poll_interval":.04},daemon=True);worker.start()
            try:
                return J["exercise"](self.tv,self.guide,self.vod,self.n,self.lines,self.controls,
                     (origin,server),self.phases.append,empty=empty,deadline=self.elapsed+seconds,clock=self.clock)
            finally:
                server.shutdown();worker.join(1)

class Replay(unittest.TestCase):
    def test_empty_never_creates_archive_or_line_keys(self):
        g=Rig();self.assertTrue(g.run(True));self.assertEqual(g.keys,["DPAD_CENTER","DPAD_RIGHT","BACK"])
        self.assertEqual(tuple(g.phases),J["EMPTY"]);self.assertEqual(g.line_actions,0)

    def test_archive_seek_and_explicit_backup_use_separate_proofs(self):
        g=Rig();self.assertTrue(g.run(False));self.assertEqual(g.keys,["DPAD_CENTER","DPAD_RIGHT","DPAD_CENTER","DPAD_RIGHT"])
        self.assertEqual(tuple(g.phases),J["ARCHIVE"]);self.assertEqual(g.line_actions,1)

    def test_failed_xml_or_hidden_list_is_not_empty_proof(self):
        for name,code,keys,stages in (("head","L07_EDGE_XML_BODY",[],0),
                ("fake-empty","L07_EDGE_LG_LIST_UNWITNESSED",["DPAD_CENTER","DPAD_RIGHT"],1),
                ("wrong-empty-url","L07_EDGE_UNEXPECTED_ROUTE_ATTEMPT",["DPAD_CENTER","DPAD_RIGHT"],1)):
            with self.subTest(name=name):
                g=Rig(name)
                with self.assertRaisesRegex(Stop,"^"+code+"$"):g.run(True)
                self.assertEqual(g.keys,keys);self.assertEqual(len(g.phases),stages)

    def test_liveness_is_not_a_seek_and_never_triggers_next_action(self):
        for flaw, code, minimum in (("preload","L07_EDGE_UNEXPECTED_EARLY_BODY",0),
                ("lost","L07_EDGE_OWNER_OR_TIME",0),("no-seek","L07_EDGE_SEEK_ADVANCE",1)):
            g=Rig(flaw)
            with self.subTest(flaw=flaw),self.assertRaisesRegex(Stop,"^"+code+"$"):g.run(False)
            self.assertEqual(len(g.phases),minimum);self.assertEqual(g.line_actions,0)

    def test_prekey_partial_wrong_label_or_retained_session_never_pass(self):
        for flaw,code,stages in (("before-edge","L07_EDGE_BACKUP_BODY",2),("partial-line","L07_EDGE_BACKUP_BODY",2),
                  ("bad-label","L07_EDGE_LIVE_LINE_READ_REMOTE_UNWITNESSED",2),("no-release","FAKE_RELEASE_NOT_WITNESSED",3)):
            g=Rig(flaw)
            with self.subTest(flaw=flaw),self.assertRaisesRegex(Stop,"^"+code+"$"):g.run(False)
            self.assertEqual(len(g.phases),stages);self.assertEqual(g.line_actions,1)

    def test_natural_nine_seconds_and_stale_positions_do_not_count_as_seek(self):
        ask=J["one_seek"]
        self.assertFalse(ask((100.,10000),(108.,18000),100.1))
        self.assertFalse(ask((100.,10000),(102.,10000),100.1))
        self.assertFalse(ask((100.,10000),(102.,40000),100.1))
        self.assertFalse(ask((100.,10000),(102.,22000),102.1))
        self.assertTrue(ask((100.,10000),(102.,22000),100.1))

    def test_lower_time_limits_hold_before_connect_or_key(self):
        for empty,budget in ((True,94.),(False,181.)):
            g=Rig();self.assertFalse(g.run(empty,budget))
            self.assertEqual(g.state,"home");self.assertEqual(g.phases+g.keys,[])

if __name__=="__main__":unittest.main(verbosity=2)
