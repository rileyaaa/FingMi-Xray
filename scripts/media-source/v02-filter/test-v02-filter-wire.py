"""True localhost Type-1 bodies and negative proof gates (no ADB/Android)."""
from contextlib import closing
from dataclasses import replace
from http.client import HTTPConnection
import json
from pathlib import Path
import runpy
import time
import unittest
from urllib.parse import urlencode
from types import SimpleNamespace

W=SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("v02-filter-wire.py"))))
Q={"ac":"detail","pg":"1","t":"1"}
F={"f":'{"genre":"blue"}'}

def get(port,path):
    with closing(HTTPConnection("127.0.0.1",port,timeout=2)) as client:
        client.request("GET",path)
        with client.getresponse() as r:
            raw=r.read()
            assert len(raw)==int(r.getheader("Content-Length"))
            return r.status,json.loads(raw)

def path(site,filtered=None,**more):
    return site+"?"+urlencode({**Q,**(F if filtered else {}),**more})

def ui(site,card=None,pid="340",win="a123abc",activity="VodActivity",tab=W.CAT):
    return W.View(pid,win,activity,site,tab,card,card is None,time.monotonic_ns())

def complete(j):
    end=time.monotonic()+1
    while not (j.shot and j.shot[1]) and time.monotonic()<end:
        time.sleep(.005)
    assert j.shot and j.shot[1]

class Proof(unittest.TestCase):
    def test_full_true_wire_including_distinct_refresh_response_and_site_switch(self):
        with W.loopback() as (p,j):
            config=get(p,W.ROOT)[1]["sites"]
            self.assertEqual([(x["type"],x["api"].split("/")[-1]) for x in config],[(1,"north"),(1,"south")])
            self.assertIn("filters",get(p,W.NORTH)[1])
            self.assertNotIn("filters",get(p,W.SOUTH)[1])
            prior_title=None
            for step,(site,filtered,card) in W.CASES.items():
                k=j.arm(step)
                code,body=get(p,path(site,filtered));self.assertEqual(code,200)
                self.assertEqual([x["vod_name"] for x in body["list"]],[] if card is None else [card])
                complete(j)
                win="a123abc" if site==W.NORTH else "b123abc"
                if step=="REFRESH_BLUE":
                    self.assertFalse(j.verify(k,ui(site,prior_title,win=win),ui(site,prior_title,win=win)))
                if step=="CHANGE_SITE":
                    self.assertFalse(j.verify(k,ui(site,card),ui(site,card)))
                self.assertTrue(j.verify(k,ui(site,card,win=win),ui(site,card,win=win)))
                self.assertFalse(j.verify(k,ui(site,card,win=win),ui(site,card,win=win)))
                prior_title=card
            self.assertEqual(j.events,list(W.STEPS))
    def test_pre_key_requests_never_supply_body_evidence(self):
        with W.loopback() as (p,j):
            self.assertEqual(get(p,path(W.NORTH))[0],409)
            k=j.arm("INITIAL_EMPTY")
            self.assertFalse(j.verify(k,ui(W.NORTH),ui(W.NORTH)))
            self.assertEqual(j.events,[])
    def test_wrong_owner_pid_and_surface_are_distinct_and_rejected(self):
        with W.loopback() as (p,j):
            k=j.arm("INITIAL_EMPTY");self.assertEqual(get(p,path(W.NORTH))[0],200);complete(j)
            for y in (ui(W.NORTH,pid="341"),ui(W.NORTH,win="b123abc"),ui(W.NORTH,activity="HomeActivity"),ui(W.NORTH,tab="Wrong"),ui(W.SOUTH)):
                self.assertFalse(j.verify(k,ui(W.NORTH),y))
            self.assertEqual(j.events,[])
    def test_same_timestamp_and_pre_response_ui_do_not_count(self):
        with W.loopback() as (p,j):
            k=j.arm("INITIAL_EMPTY");old=ui(W.NORTH)
            self.assertEqual(get(p,path(W.NORTH))[0],200);complete(j)
            a=ui(W.NORTH);self.assertFalse(j.verify(k,old,a));self.assertFalse(j.verify(k,a,a))
            self.assertEqual(j.events,[])
    def test_false_empty_requires_explicit_true_marker(self):
        with W.loopback() as (p,j):
            k=j.arm("INITIAL_EMPTY");self.assertEqual(get(p,path(W.NORTH))[0],200);complete(j)
            self.assertFalse(j.verify(k,replace(ui(W.NORTH),empty=False),replace(ui(W.NORTH),empty=False)))
    def test_duplicate_after_response_but_before_ui_refuses_false_credit(self):
        with W.loopback() as (p,j):
            k=j.arm("INITIAL_EMPTY");self.assertEqual(get(p,path(W.NORTH))[0],200);complete(j)
            self.assertEqual(get(p,path(W.NORTH))[0],409);self.assertFalse(j.verify(k,ui(W.NORTH),ui(W.NORTH)))
    def test_unfinished_or_wrong_complete_body_never_earns_ui_pass(self):
        j=W.Journal();k=j.arm("INITIAL_EMPTY")
        issued,raw=j.begin(W.NORTH,None)
        self.assertFalse(j.finish(issued,raw+b"x"))
        self.assertFalse(j.verify(k,ui(W.NORTH),ui(W.NORTH)))
        self.assertTrue(j.finish(issued,raw))
        self.assertTrue(j.verify(k,ui(W.NORTH),ui(W.NORTH)))
    def test_mismatched_site_filter_page_wrong_query_and_duplicate_key(self):
        with W.loopback() as (p,j):
            k=j.arm("INITIAL_EMPTY")
            for req in (path(W.SOUTH),path(W.NORTH,True),path(W.NORTH,pg="2"),path(W.NORTH,ac="videolist"),
                        path(W.NORTH)+"&t=1",path(W.NORTH,f='{"genre":"blue","genre":"blue"}'),
                        path(W.NORTH,f='{}'),path(W.NORTH,f='{"wrong":"blue"}')):
                self.assertIn(get(p,req)[0],(404,409))
            self.assertFalse(j.verify(k,ui(W.NORTH),ui(W.NORTH)))
    def test_wrong_step_failed_without_arming(self):
        j=W.Journal()
        with self.assertRaisesRegex(ValueError,"V02_STAGE_ORDER"):j.arm("REFRESH_BLUE")
        self.assertIsNone(j.begin(W.NORTH,None))
        self.assertEqual(j.events,[])

if __name__=="__main__": unittest.main(verbosity=2)
