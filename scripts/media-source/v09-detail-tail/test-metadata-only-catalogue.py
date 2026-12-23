"""Actual normal details fact selection and loopback transport with synthetic Android XML."""
from pathlib import Path
from runpy import run_path
from urllib.error import HTTPError
from urllib.request import urlopen,Request
from xml.etree.ElementTree import Element
from dataclasses import replace
import json

D=Path(__file__).resolve().parent
C=run_path(str(D/"metadata-only-catalogue.py"))
T=run_path(str(D/"test-tail.py"))
A=run_path(str(D.parent/"v09-retry/test-journey.py"))
F=C["F"];O=C["O"]
OUT=C["STEPS"]
def media(origin,head=False):
    path=origin+C["A"]["CLIPS"][0]
    try:
        with urlopen(Request(path,method="HEAD" if head else "GET"),timeout=2.) as r:
            raise AssertionError(r.status)
    except HTTPError as e:assert e.code==404 and e.read()==b""

class Device(T["Driver"]):
    def __init__(self,origin,flaw):
        super().__init__(origin,"no-media",b"")
        self.flaw=flaw;self.dialog=0
    def key(self,act,win,key):
        super().key(act,win,key)
        if (act,key)==("CollectActivity","DPAD_CENTER"):
            assert all(k not in self.detail_data for k in ("vod_play_url","vod_play_from","vod_play_server","vod_play_note"))
            assert self.detail_data["vod_name"]==C["TITLE"]
            if self.flaw in ("early-media","unexpected-head"):media(self.origin,head=self.flaw=="unexpected-head")
        if self.flaw=="late-media" and (act,key)==("VideoActivity","DPAD_CENTER"):media(self.origin)
        if self.flaw=="bad-back" and (act,key)==("SearchActivity","BACK"):self.page="SearchActivity"
    def snap(self,activity):
        if self.page!=activity or activity!="VideoActivity" or self.sub is not None:
            return super().snap(activity)
        o=self.detail_data;n=Element("hierarchy")
        add=A["add"]
        add(n,"name",o["vod_name"] if self.flaw!="wrong-title" else "Not the selected title")
        add(n,"site","Site: "+F["SITES"][0 if self.flaw=="wrong-site" else 1])
        add(n,"actor","Actor: "+(o["vod_actor"] if self.flaw!="wrong-actor" else "Previous actor"))
        add(n,"director","Director: "+(o["vod_director"] if self.flaw!="wrong-director" else "Previous director"))
        add(n,"video",act=True,focus=self.focus=="VIDEO")
        add(n,"content",o["vod_content"],act=self.flaw!="missing-action",focus=self.focus=="CONTENT")
        if self.flaw in ("stable-empty-row","stale-episode","ambiguous-empty"):
            lane=add(n,"episode")
            if self.flaw=="stale-episode":add(lane,"text","Previous Show E03")
            if self.flaw=="ambiguous-empty":add(n,"episode")
        return ("a01" if self.flaw=="late-window" else self.window),tuple(n.iter("node"))
    def synopsis(self,kind,win):
        self.dialog+=1
        if self.flaw=="wrong-dialog":return False
        return super().synopsis(kind,win)
    def pair(self,reader,*,win,stage,data):
        left,right=super().pair(reader,win=win,stage=stage,data=data)
        if self.flaw=="early-fields" and stage=="DETAIL":left=replace(left,at=0.)
        return left,right

cases=(
    ("no-row",1,True),("stable-empty-row",1,True),("wrong-title",0,False),("wrong-site",0,False),
    ("wrong-actor",0,False),("wrong-director",0,False),("stale-episode",0,False),("ambiguous-empty",0,False),
    ("missing-action",0,False),("early-media",0,False),("unexpected-head",0,False),("late-window",0,False),
    ("early-fields",0,False),("late-media",1,False),("wrong-dialog",1,False),("bad-back",1,False),
    ("service-stayed",1,False),
)
for flaw,count,ok in cases:
    with C["fixture"](T["PNG"]) as (o,j):
        d=Device(o,flaw);facts=[]
        try:ans=C["trial"](d,j,lambda h:flaw!="service-stayed" and d.token()==("HomeActivity",h),facts.append)
        except ValueError as e:ans=str(e)
        assert facts==list(OUT[:count]) and (ans==("a5",OUT[-1])) is ok,(flaw,ans,facts)
        if count==0:assert d.dialog==0
        if flaw in ("early-media","late-media","unexpected-head"):
            assert ans==j.fault=="V09_METADATA_ONLY_UNEXPECTED_MEDIA"
        if ok:assert j.no_play() and d.dialog==1 and j.media==[] and j.media_attempts==[]
print("V09_METADATA_ONLY_NORMAL_CATALOGUE 17/17; real loopback + menu/dialog and Android XML doubles")
