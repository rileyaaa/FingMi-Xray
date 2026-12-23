from pathlib import Path
from runpy import run_path
from urllib.request import urlopen,Request
from urllib.error import HTTPError
import dataclasses
import time

D=Path(__file__).resolve().parent
C=run_path(str(D/"finite-metadata.py"))
T=run_path(str(C["BASE"]/"test-tail.py"))
raw=run_path(str(C["BASE"]/"stock-tail.py"))["checked_clip"]()
W=C["A"];META=C["O"]
def reject(o,p,code,head=False):
    try:
        with urlopen(Request(o+p,method="HEAD" if head else "GET"),timeout=3) as r:
            raise AssertionError(r.status)
    except HTTPError as e:
        assert e.code==code and e.read()==b"",(e.code,code)

class Device(T["Driver"]):
    def __init__(self,origin,bad):
        super().__init__(origin,"no-media",raw)
        self.case=bad;self.synopsis_calls=0
    def key(self,act,win,key):
        super().key(act,win,key)
        if (act,key)==("CollectActivity","DPAD_CENTER"):
            if self.case in ("head-then-right","head-only"):
                reject(self.origin,W["CLIPS"][0],404,head=True)
            if self.case in ("wrong-then-right","wrong-episode"):
                reject(self.origin,W["CLIPS"][1],404)
            if self.case not in ("no-media","head-only","wrong-episode"):
                reject(self.origin,W["CLIPS"][0],404)
            if self.case=="right-then-wrong":
                reject(self.origin,W["CLIPS"][2],404)
        if (act,key)==("VideoActivity","BACK") and self.case=="wrong-return":self.window="d8"
    def select_card(self,site):
        observed=super().select_card(site)
        if self.case=="changed-window":self.window="10f7"
        return observed
    def pair(self,*a,**kw):
        if kw["stage"]=="DETAIL":
            if self.case=="idle-refusal":raise ValueError("V09_TAIL_VIDEO_XML_DEVICE_IDLE")
            if self.case=="wrong-fields":raise ValueError("V09_DETAILS_SOUTH_NOT_WITNESSED")
        before,after=super().pair(*a,**kw)
        if kw["stage"]=="DETAIL" and self.case=="early-evidence":
            before=dataclasses.replace(before,at=0.)
        return before,after
    def synopsis(self,kind,win):
        self.synopsis_calls+=1
        if self.case=="wrong-synopsis":return False
        super().synopsis(kind,win)
        return self.token()==("VideoActivity",win)

for bad,num,ok,dialog in (
    ("normal",1,True,1),("no-media",0,False,0),("head-only",0,False,0),("wrong-episode",0,False,0),
    ("wrong-then-right",0,False,0),("right-then-wrong",0,False,0),("head-then-right",1,True,1),
    ("changed-window",0,False,0),("idle-refusal",0,False,0),("wrong-fields",0,False,0),
    ("early-evidence",0,False,0),("wrong-synopsis",1,False,1),("wrong-return",1,False,1),("not-released",1,False,1),
):
    with C["fixture"](T["PNG"]) as(o,j):
        d=Device(o,bad);facts=[]
        try:result=C["trial"](d,j,lambda h:bad!="not-released" and d.token()==("HomeActivity",h),facts.append)
        except ValueError as e:result=str(e)
        assert (result==("a5",C["STEPS"][-1]))==ok,(bad,result)
        assert facts==list(C["STEPS"][:num]) and d.synopsis_calls==dialog,(bad,result,facts)
        assert j.release_at is None and j.media==[]
        if bad in ("wrong-episode","wrong-then-right","right-then-wrong"):
            assert result==j.fault=="V09_DETAIL_COMPETING_EPISODE",(bad,result,j.fault)
        else:
            assert not j.fully_playable(len(raw),time.monotonic())
        if ok:assert len(j.missing)==1 and j.finite()
with C["fixture"](T["PNG"]) as(o,j):
    reject(o,W["CLIPS"][0],409)
    assert j.missing==[] and j.fault=="V09_TAIL_MEDIA_BEFORE_DETAIL_COMPLETE"
print("V09_FINITE_UNAVAILABLE_FIRST_DETAIL_HOST 15/15; real localhost, normal UI doubles, no media held, no Android")
