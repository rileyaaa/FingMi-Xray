"""Read and clear the synthetic guide's cache through the normal TV settings row.
Caller owns installation, probe server, a verified live seed, and actual API30.
This module has no shell fallback: all keys pass through the owned Settings driver.
"""
from dataclasses import dataclass
import math
import re
import time

PKG="com.fongmi.android.tv"
SOURCE=re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})/atlas-import-[a-f0-9]{16}/atlas[.]m3u\Z")
ZERO="None"  # the existing Hosted scope uses the fixed English API30 image
ROLE_RANK={"vod":0,"live":1,"wall":2,"player":3,"module":4,"size":5,"incognito":5,
           "doh":6,"backup":7,"restore":7,"cache":8}
CACHE_SCALE={"bytes":1,"KB":1024,"MB":1048576}
POSITIVE=re.compile(r"([1-9][0-9]{0,3}(?:[.][0-9])?) (bytes|KB|MB)\Z")
KEY_SEQUENCE=("DPAD_DOWN","DPAD_CENTER","BACK")
STEPS=("A06_SOURCE_CACHED_BEFORE_CLEAR","A06_CACHE_CLEARED_AND_SOURCE_RETAINED",
       "A06_SOURCE_FRESH_EPG_AFTER_CLEAR_AND_EXIT")

@dataclass(frozen=True)
class Reading:
    owner:tuple
    role:str
    rect:tuple
    source:str|None
    cache:str|None

@dataclass(frozen=True)
class GuideReceipt:
    begun:float
    end:float
    digest:str
    complete:bool

def check(value,why):
    if not value:raise ValueError(why)

def reader(storage,surface):
    if surface is None:return None
    win=surface.owner
    if not isinstance(win,tuple) or len(win)!=3 or win[1]!=PKG or win[2] not in (
        ".ui.activity.SettingActivity",PKG+".ui.activity.SettingActivity"):return None
    ids={k:PKG+":id/"+k for k in (*ROLE_RANK,"liveUrl","cacheText")}
    nodes=surface.nodes
    focus=[n for n in nodes if n.get("focused")=="true"]
    if len(focus)!=1 or focus[0].get("enabled")!="true":return None
    name=[k for k in ROLE_RANK if focus[0].get("resource-id")==ids[k]]
    if len(name)!=1:return None
    role=name[0]
    b=storage["box"]
    def field(row,key):
        roots=[n for n in nodes if n.get("resource-id")==ids[row]]
        if not roots:return None
        if len(roots)!=1:return "?"
        leafs=[n for n in roots[0].iter("node") if n.get("resource-id")==ids[key] and n in nodes]
        if len(leafs)!=1:return "?"
        geom1,geom2=b(roots[0]),b(leafs[0])
        if not geom1 or not geom2 or not all((geom1[0]<=geom2[0],geom1[1]<=geom2[1],
                                       geom1[2]>=geom2[2],geom1[3]>=geom2[3])):return "?"
        return leafs[0].get("text","")
    f=focus[0]
    rect=b(f)
    if len([n for n in nodes if n.get("resource-id")==ids[role]])!=1 or not rect:return None
    if role=="cache" and not (f.get("clickable")=="true" and f.get("focusable")=="true"):return None
    q=Reading(win,role,rect,field("live","liveUrl"),field("cache","cacheText"))
    return q

def run(d,storage,source,seed,ledger,after_clear,report,*,deadline,clock=time.monotonic):
    """seed=(positive normal ON-screen guide proof, real already exited same Home,
    GuideReceipt for new exact XML); after_clear must do genuine default Live launch,
    show new guide title and own clock, and complete normal Back/release.
    """
    uri=SOURCE.fullmatch(source) if isinstance(source,str) else None
    check(uri is not None and 1024<=int(uri[1])<=65535 and type(deadline) is float and
          math.isfinite(deadline) and clock()+220<=deadline and callable(ledger) and
          callable(report) and callable(after_clear),"A06_CACHE_SCOPE")
    home=d.screen("HomeActivity")
    pid=d.pid
    witness,finished,first=seed
    current=clock()
    check(pid and type(witness) is bool and witness and finished==home and len(home)==3 and
          home[1]==PKG and isinstance(first,GuideReceipt) and first.complete is True and
          math.isfinite(first.begun) and 0<first.begun<first.end<=current and
          re.fullmatch(r"[a-f0-9]{64}",first.digest) and tuple(ledger())==(first,),
          "A06_CACHE_NO_SEED")
    def budget():
        check(clock()+16<deadline,"A06_CACHE_DEADLINE")
    def same_settings(expected,accept,why):
        last=None
        def poll():
            nonlocal last
            budget()
            check(d.pid==pid and d.owns(PKG,"SettingActivity")==expected,"A06_CACHE_OWNER")
            result=reader(storage,d.snapshot(PKG,"SettingActivity"))
            if result is not None:check(result.owner==expected,"A06_CACHE_OWNER")
            if not result or not accept(result):last=None;return None
            if result==last:return result
            last=result;return None
        return d.wait(poll,why,14)
    def key(expected,name):
        check(name in KEY_SEQUENCE and d.pid==pid and d.owns(PKG,"SettingActivity")==expected,
              "A06_CACHE_OWNER")
        budget()
        d.key(expected,name)
    def settings_source():
        budget()
        owner=d.settings()
        check(owner!=home and d.pid==pid,"A06_CACHE_OWNER")
        s=same_settings(owner,lambda f:f.source==source and f.role in ("vod","live"),
                        "A06_CACHE_SOURCE_UNWITNESSED")
        return owner,s
    owner,s=settings_source()
    for _ in range(len(ROLE_RANK)):
        if s.role=="cache":break
        check(same_settings(owner,lambda f:f==s,"A06_CACHE_FOCUS_CHANGED")==s,"A06_CACHE_FOCUS_CHANGED")
        previous=s
        key(owner,"DPAD_DOWN")
        s=same_settings(owner,lambda f:ROLE_RANK[f.role]==ROLE_RANK[previous.role]+1,
                        "A06_CACHE_FOCUS_NOT_ADJACENT")
    check(s.role=="cache" and s.cache is not None,"A06_CACHE_ROW_UNWITNESSED")
    m=POSITIVE.fullmatch(s.cache)
    check(m is not None and float(m[1])*CACHE_SCALE[m[2]]>=256 and tuple(ledger())==(first,),
          "A06_CACHE_NOT_SEEDED")
    report(STEPS[0])
    check(same_settings(owner,lambda f:f==s,"A06_CACHE_FOCUS_CHANGED")==s,"A06_CACHE_FOCUS_CHANGED")
    pressed=clock()
    key(owner,"DPAD_CENTER")
    same_settings(owner,lambda f:f.role=="cache" and f.cache==ZERO and f.rect==s.rect,
                  "A06_CACHE_EMPTY_UNWITNESSED")
    key(owner,"BACK")
    check(d.screen("HomeActivity")==home and d.pid==pid,"A06_CACHE_BACK_HOME")
    owner,_=settings_source()
    key(owner,"BACK")
    check(d.screen("HomeActivity")==home and d.pid==pid and tuple(ledger())==(first,),
          "A06_CACHE_SETTING_AUTO_FETCH_OR_HOME_CHANGED")
    report(STEPS[1])
    reopen=clock()
    budget()
    final=after_clear(home,pid,deadline)
    records=tuple(ledger())
    check(final is True and clock()<deadline and d.pid==pid and d.screen("HomeActivity")==home and
          len(records)==2 and records[0]==first and isinstance(records[1],GuideReceipt) and
          records[1].complete is True and pressed<=reopen<=records[1].begun<=records[1].end<=clock()<deadline and
          re.fullmatch(r"[a-f0-9]{64}",records[1].digest) and records[1].digest!=first.digest,
          "A06_CACHE_FRESH_GUIDE_NOT_WITNESSED")
    report(STEPS[2])
    return True
