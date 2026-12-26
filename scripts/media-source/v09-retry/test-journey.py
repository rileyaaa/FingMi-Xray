"""Exact normal UI readers over true local HTTP and a non-Android input double."""
import base64
import json
from pathlib import Path
import runpy
import time
import unittest
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

M=runpy.run_path(str(Path(__file__).resolve().with_name("journey.py")))
N,F,PKG=M["N"],M["F"],M["N"]["PKG"]
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMB/af09SAAAAAASUVORK5CYII=")
A="?"+urlencode({"wd":"A","quick":"false","extend":""})
D="?"+urlencode({"ac":"detail","ids":F["SAME_ID"]})

def data(origin,p):
    with urlopen(origin+p,timeout=2) as f:return json.load(f)

def add(root,name="",text="",box="[8,8][600,456]",*,focus=False,act=False):
    n=ET.SubElement(root,"node",{"package":PKG,"resource-id":PKG+":id/"+name if name else "",
        "text":text,"bounds":box,"enabled":"true","visible-to-user":"true",
        "focusable":str(act).lower(),"clickable":str(act).lower(),"focused":str(focus).lower()})
    return n

class Driver(N["Normal"]):
    def __init__(self,origin,fault):
        self.origin=origin;self.fault=fault;self.pid=707;self.tv={"Stop":ValueError}
        self.page="HomeActivity";self.window="a5";self.sub=None
        self.results=[];self.detail_data=None;self.focus="";self.keys=[]
    def token(self):return self.page,self.window
    def home_search(self,j):
        for p in (F["CONFIG"],"/v09/0"):data(self.origin,p)
        self.until(lambda:j.sent("config") and j.sent("home"),"HOST_LATE_CONFIG")
        self.page="SearchActivity";self.window="5e"
    def query(self,old,new):
        assert (old,new)==("","A")
        self.page="CollectActivity";self.window="e7"
        self.results=[data(self.origin,"/v09/"+str(i)+A)["list"] for i in (0,1)]
        return self.window
    def editor(self):
        if self.page=="SearchActivity":
            return self.window,("B" if self.fault=="changed-word" else "A","EDIT",())
    def choose_key(self,target,value):
        assert (target,value)==("ICON4","A") and self.page=="SearchActivity"
        self.keys.append("SAME_SEARCH")
        self.results=[data(self.origin,"/v09/"+str(i)+A)["list"] for i in (0,1)]
        self.page="CollectActivity";self.window="e7" if self.fault=="reused-result-window" else "ee"
        if self.fault=="extra-provider":
            try:data(self.origin,"/v09/0"+A)
            except HTTPError as e:assert e.code==409
            else:raise AssertionError("unexpected same-query request accepted")
        self.focus="ALL"
    def until(self,f,label,seconds=8):
        end=time.monotonic()+.20
        while time.monotonic()<end:
            if (m:=f()) is not None and m is not False:return m
            time.sleep(.005)
        raise ValueError(label)
    def reserve(self,n=0):pass
    def pair(self,reader,*,win,stage,data):
        return N["Normal"].pair(self,reader,win=win,stage=stage,data=data)
    def snap(self,activity):
        if self.page!=activity:return None
        r=ET.Element("hierarchy")
        if activity=="CollectActivity":
            add(r,"result",M["TITLE"],"[10,1][500,40]")
            row=add(r,"recycler",box="[0,45][1200,130]")
            add(row,"text","All","[3,50][150,89]",act=True,focus=self.focus=="ALL")
            pager=add(r,"pager",box="[0,140][1200,680]")
            if self.fault=="ghost-in-empty" and not any(self.results):add(pager,"name","Stale fixture")
            for i,items in enumerate(self.results):
                for item in items:
                    a=100+i*250
                    card=add(pager,box=f"[{a},180][{a+180},520]",act=True,focus=self.focus==M["SITES"][i])
                    add(card,"site",M["SITES"][i],f"[{a},180][{a+160},239]")
                    add(card,"name",item["vod_name"],f"[{a},290][{a+160},339]")
        elif activity=="VideoActivity":
            o=self.detail_data
            if self.sub is not None:
                box=add(r,"tv_synopsis_scroll")
                add(box,"text",o["vod_content"])
            else:
                add(r,"name",o["vod_name"]);add(r,"site","Site: "+M["SITES"][1])
                add(r,"actor","Actor: "+("Atlas stale actor" if self.fault=="wrong-actor" else o["vod_actor"]))
                add(r,"director","Director: "+o["vod_director"])
                add(r,"video",act=True,focus=self.focus=="VIDEO")
                add(r,"content",o["vod_content"],act=True,focus=self.focus=="CONTENT")
                lane=add(r,"episode")
                for i,item in enumerate(o["vod_play_url"].split("#")):
                    name=item.split("$",1)[0]; x=50+i*100
                    if self.fault=="wrong-episode" and i==1:name="Old North 2"
                    add(lane,"text",name,f"[{x},200][{x+89},276]")
        return self.window,tuple(r.iter("node"))
    def key(self,activity,window,key):
        assert (activity,window)==self.token()
        self.keys.append((activity,key))
        if activity=="CollectActivity":
            if key=="BACK":self.page="SearchActivity";self.window="5e";return
            if key=="DPAD_DOWN":
                assert self.focus=="ALL";self.focus=M["SITES"][0];return
            if key=="DPAD_RIGHT":
                assert self.focus==M["SITES"][0];self.focus=M["SITES"][1];return
            if key=="DPAD_CENTER":
                assert self.focus==M["SITES"][1]
                self.detail_data=data(self.origin,"/v09/1"+D)["list"][0]
                self.page="VideoActivity";self.window="0d";self.focus="VIDEO"
                return
        if activity=="VideoActivity":
            if key=="DPAD_RIGHT":
                assert self.focus=="VIDEO";self.focus="CONTENT";return
            if key=="DPAD_CENTER":
                assert self.focus=="CONTENT";self.sub="d1";self.window=self.sub;return
            if key=="BACK":
                if self.sub is not None:self.sub=None;self.window="0d"
                else:self.page="CollectActivity";self.window="ee"
                return
        if activity=="SearchActivity" and key=="BACK":
            self.page="HomeActivity";self.window="a5";return
        raise AssertionError((activity,window,key))

class Suite(unittest.TestCase):
    def check_case(self,fault=None):
        with M["catalog"](PNG) as (origin,j):
            d=Driver(origin,fault);seen=[]
            home=M["trial"](d,j,seen.append)
            self.assertTrue(j.exact())
            self.assertEqual(set(j.started),set((*M["ROUND0"],*M["ROUND1"],M["DETAIL"])))
            self.assertEqual(home,"a5")
            self.assertEqual(seen,list(M["PHASES"][:3]))
            self.assertEqual(d.keys.count("SAME_SEARCH"),1)
    def test_actual_http_same_query_vod_card_and_metadata(self):self.check_case()
    def test_wrong_owner_or_editor_or_detail_are_not_counted(self):
        tests=(
            ("changed-word","V09_RETRY_SAME_WORD_CHANGED",1),
            ("reused-result-window","V09_RETRY_COLLECT_WINDOW_REUSED",1),
            ("ghost-in-empty","V09_FIRST_FRAME",0),
            ("wrong-actor","V09_DETAIL_ACTOR_UNWITNESSED",2),
            ("wrong-episode","V09_DETAIL_EPISODES_UNWITNESSED",2),
            ("extra-provider","V09_RETRY_REORDER",1),
        )
        for flaw,code,count in tests:
            with self.subTest(flaw=flaw),M["catalog"](PNG) as (origin,j):
                d=Driver(origin,flaw);seen=[]
                with self.assertRaisesRegex(ValueError,code):
                    M["trial"](d,j,seen.append)
                self.assertEqual(seen,list(M["PHASES"][:count]))
    def test_no_success_or_detail_path_before_first_round_is_complete(self):
        with M["catalog"](PNG) as (origin,j):
            data(origin,"/v09/0"+A)
            with self.assertRaisesRegex(ValueError,"V09_RETRY_FIRST_NOT_SETTLED"):j.retry(time.monotonic())
            self.assertFalse(j.sent(M["ROUND1"][0]))
            with self.assertRaises(HTTPError) as e:data(origin,"/v09/1"+D)
            self.assertEqual(e.exception.code,409)
            self.assertFalse(j.exact())
    def test_body_completion_not_first_ui_is_not_causal_proof(self):
        with M["catalog"](PNG) as (origin,j):
            data(origin,"/v09/0"+A)
            early=time.monotonic()
            data(origin,"/v09/1"+A)
            self.assertFalse(j.order(M["ROUND0"],early,early+.2))
            Driver(origin,None).until(lambda:all(j.sent(k) for k in M["ROUND0"]),"HOST_LATE_BODY")
            later=time.monotonic()
            self.assertTrue(j.order(M["ROUND0"],later,later+.2))
    def test_prefetch_is_not_a_result_of_the_users_new_detail_action(self):
        with M["catalog"](PNG) as (origin,j):
            for n in (0,1):data(origin,"/v09/"+str(n)+A)
            d=Driver(origin,None)
            d.until(lambda:all(j.sent(k) for k in M["ROUND0"]),"HOST_FIRST")
            j.retry(time.monotonic())
            for n in (0,1):data(origin,"/v09/"+str(n)+A)
            d.until(lambda:all(j.sent(k) for k in M["ROUND1"]),"HOST_SECOND")
            with self.assertRaises(HTTPError) as exc:data(origin,"/v09/1"+D)
            self.assertEqual(exc.exception.code,409)
            self.assertFalse(j.exact())

    def test_playable_retry_requires_owned_first_episode_once(self):
        class Player(Driver):
            def home_search(self,j):
                self.journal=j
                super().home_search(j)
            def key(self,activity,window,key):
                super().key(activity,window,key)
                if activity!="CollectActivity" or key!="DPAD_CENTER":return
                self.until(lambda:self.journal.sent(M["DETAIL"]),"HOST_DETAIL_BODY")
                links=[part.split("$",1)[1] for part in self.detail_data["vod_play_url"].split("#")]
                if links!=[self.origin+f"/v09-south-{i}.mp4" for i in range(1,4)]:raise AssertionError
                if self.fault=="no-get":return
                headers={"Range":"bytes=0-"} if self.fault=="range" else {}
                with urlopen(Request(links[0],headers=headers),timeout=2) as response:
                    if response.status!=(206 if headers else 200) or response.read()!=M["first_episode"]():
                        raise AssertionError("actual synthetic bytes required")
        for kind in ("full","range","no-get","wrong-actor","wrong-episode"):
            with self.subTest(kind=kind),M["catalog"](PNG,playable=True) as (origin,j):
                seen=[]
                if kind in ("full","range"):
                    self.assertEqual(M["trial"](Player(origin,kind),j,seen.append),"a5")
                    self.assertEqual(seen,list(M["PLAY_PHASES"][:3]))
                    self.assertTrue(j.exact() and j.delivered())
                    with self.assertRaises(HTTPError):urlopen(origin+M["FIRST"],timeout=2)
                    self.assertFalse(j.exact())
                else:
                    with self.assertRaises(ValueError):M["trial"](Player(origin,kind),j,seen.append)
                    self.assertEqual(seen,list(M["PLAY_PHASES"][:2]))
    def test_early_or_wrong_episode_never_counts(self):
        for route in (M["FIRST"],"/v09-south-2.mp4","/v09-never-play.mp4",M["FIRST"]+"?other=1"):
            with self.subTest(route=route),M["catalog"](PNG,playable=True) as (origin,j):
                with self.assertRaises(HTTPError):urlopen(origin+route,timeout=2)
                self.assertTrue(j.dirty)
                self.assertFalse(j.delivered())

    def test_any_attempt_to_play_disqualifies_the_synthetic_scope(self):
        with M["catalog"](PNG) as (origin,j):
            d=Driver(origin,None);out=[]
            self.assertEqual(M["trial"](d,j,out.append),"a5")
            with self.assertRaises(HTTPError) as e:data(origin,"/v09-never-play.mp4")
            self.assertEqual(e.exception.code,404)
            self.assertFalse(j.exact())
            self.assertNotIn(M["PHASES"][3],out)

if __name__=="__main__":unittest.main(verbosity=2)
