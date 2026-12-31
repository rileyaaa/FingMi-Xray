"""Opt-in ordinary TV subtitle-offset proof. Only the one pinned local H.264/SRT control."""
from pathlib import Path
import hashlib
import re
import runpy
import socket
import time
from dataclasses import dataclass

HERE=Path(__file__).resolve().parent
MP4=(12139,"a9f1af5206b1e762e43c4a7ab45218c8380a961bbb39cd5f1e8344c453d0dfe4")
MOVIE=(75206,"1c55bda41554d4a9f53b244e362056429f394b1c1926a883851d82bacca25998")
REQUEST="/atlas-ep02.mkv"
STEP=30100
# Include mutually exclusive phases. Shift of just one edge or a stuck glyph will fail.
SLICES={
    "ZERO":(0,((34000,39350,False),(42300,51400,True),(56000,63700,False))),
    "DELAY":(STEP,((42300,51400,False),(73400,81800,True),(87100,95600,False))),
    "ADVANCE":(-STEP,((2500,9250,False),(11800,21700,True),(26600,34300,False))),
    "RESET":(0,((34000,39350,False),(42300,51400,True),(56000,63700,False))),
}
STAGES=("OFFSET_ZERO_ACTIVITY","OFFSET_DELAY_ACTIVITY","OFFSET_ADVANCE_ACTIVITY","OFFSET_RESET_ACTIVITY","OFFSET_NORMAL_EXIT")
MIN_REMAIN=620.
PKG="com.fongmi.android.tv"

class NotWitnessed(ValueError):
    pass

def take(ok,reason):
    if not ok:raise NotWitnessed(reason)

def fixture(file,pin):
    p=Path(file)
    take(p.is_file() and not p.is_symlink(),"OFFSET_FIXTURE_MISSING")
    with p.open("rb") as read:raw=read.read(pin[0]+1)
    take((len(raw),hashlib.sha256(raw).hexdigest())==pin,"OFFSET_FIXTURE_PIN")
    return raw

def in_sample(before,after,guest_a,guest_b,lo,hi,owner,codec):
    if not codec["scope"](before,owner) or not codec["scope"](after,owner) or not codec["same"](before,after):
        return False
    if type(guest_a) is not int or type(guest_b) is not int or not 0<=guest_b-guest_a<=3300:
        return False
    a,b=before.updated,after.updated
    if not (0<=guest_a-a<=4000 and a<=b<=guest_b+10 and isinstance(lo,int) and isinstance(hi,int)
            and abs((after.position-before.position)-(b-a))<=750):
        return False
    return lo<=before.position+guest_a-a-750<=before.position+guest_b+10-a+750<=hi

def observe(ops,codec,phase,pid,prior,report):
    take(phase in SLICES,"OFFSET_UNKNOWN_PHASE")
    _,parts=SLICES[phase]
    last_sample=prior
    for lo,hi,glyph in parts:
        mode="CUEOVERLAY" if glyph else "CUEEMPTY"
        def sample():
            before=ops.sample()
            if not codec["scope"](before,pid) or not codec["same"](last_sample,before):
                return None
            guest_a=ops.tick()
            if type(guest_a) is not int or guest_a-before.updated>4000:return None
            guess=before.position+guest_a-before.updated
            if guess+1000>hi:raise NotWitnessed("OFFSET_BAND_MISSED")
            if guess<lo+850:return None
            frame=ops.view(mode,timeout=4)
            guest_b=ops.tick()
            after=ops.sample()
            if not frame or not in_sample(before,after,guest_a,guest_b,lo,hi,pid,codec):
                return None
            if after.updated<=last_sample.updated or after.position-last_sample.position<250:return None
            return after
        # Authored playback runs at 1x. Time remains bounded even with no valid pulses.
        duration=max(7.,min(100.,(hi-last_sample.position)/1000.+4))
        last_sample=ops.wait(sample,"OFFSET_EDGE_UNWITNESSED",duration)
    report(STAGES[list(SLICES).index(phase)])
    return last_sample

@dataclass(frozen=True)
class Scope:
    abi: str
    sdk: int
    case: str
    attempt: str
    exact_stock: bool
    disposable: bool

def allowable(s):
    return (isinstance(s,Scope) and s.abi=="arm64-v8a" and type(s.sdk) is int and s.sdk==30 and
            s.case=="P08_OFFSET" and s.attempt=="1" and s.exact_stock is True and s.disposable is True)

def run(tv,vod,proof,codec,controls,scope,known_mp4,report,*,deadline):
    take(allowable(scope) and type(deadline) is float and MIN_REMAIN<=deadline-time.monotonic()<=1120 and
         {n for _,n in socket.if_nameindex()}=={"lo"},"OFFSET_SCOPE_NOT_RUN")
    take(tv["shell"]("getprop","ro.build.version.sdk",timeout=3)=="30" and
         tv["shell"]("getprop","ro.kernel.qemu",timeout=3)=="1","OFFSET_ENVIRONMENT_NOT_RUN")
    clip=fixture(HERE/"data/timed.mkv",MOVIE)
    first_clip=fixture(known_mp4,MP4)
    take(vod["MEDIA"][1]==REQUEST,"OFFSET_CATALOG_SCOPE")
    def wait(fn,label,seconds):
        return tv["wait"](fn,label,min(seconds,max(0.1,deadline-time.monotonic()-24)))
    def budget(extra=0):
        take(time.monotonic()+24+extra<deadline,"OFFSET_TIME_EXPIRED")
    remote=runpy.run_path(str(HERE/"offset-remote.py"))["OffsetRemote"]
    base_reverse=tv["adb"]("reverse","--list",timeout=4)
    try:
        with vod["catalog_server"](tv,first_clip,clip) as (origin,journal):
            take(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) is not None,"OFFSET_CATALOG_NOT_LOCAL")
            owner=vod["show_catalog"](tv,origin,journal,lambda _:None)
            label=vod["EPISODES"][1]
            inspect,key=vod["direct_detail"](tv,owner,controls)
            detail=wait(inspect,"OFFSET_DETAIL_UNWITNESSED",12)
            vod["prime_detail"](tv,detail,inspect,key,lambda _:None)
            vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
            gate=journal.untouched_media_gate(REQUEST)
            key("DPAD_CENTER")
            def raw():return tv["shell"]("dumpsys","media_session",timeout=4)
            pid=int(owner.pid)
            def sample():
                budget()
                owner.verify(tv,"OFFSET_OWNER_REPLACED")
                received=vod["observed_episode"](raw(),label,proof)
                owner.verify(tv,"OFFSET_OWNER_REPLACED")
                return received
            start=wait(lambda:(a if codec["scope"]((a:=sample()),pid) and journal.full_file_after(REQUEST,gate) else None),
                       "OFFSET_PLAYING_BODY_UNWITNESSED",16)
            vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
            key("DPAD_CENTER")
            budget(15)
            take(bool(controls("OWNED_FULLSCREEN",timeout=5)) and bool(controls("ENGINE_CHECK_EXO",timeout=10)),
                 "OFFSET_EXO_FULLSCREEN_UNWITNESSED")
            def popup_playing():
                # The side sheet has its own WMS token, so the detail
                # owner's token cannot be required while it is foreground.
                # Still prove the same app PID, title and MediaSession around
                # the proposed popup key. OffsetRemote separately rechecks
                # the exact popup token and projected input focus.
                budget(11)
                if tv["shell"]("pidof",PKG,timeout=3)!=owner.pid:return False
                current=vod["observed_episode"](raw(),label,proof)
                return (codec["scope"](current,pid) and codec["same"](start,current) and
                        tv["shell"]("pidof",PKG,timeout=3)==owner.pid)
            io=remote(tv,controls,owner,sample,codec,wait,budget,popup_playing=popup_playing)
            for index,phase in enumerate(SLICES):
                # Baseline is observed, not set silently. Change through normal UI only.
                prev=(0,0,STEP,-STEP)[index]
                commands=((),("RIGHT_LONG",),("RESET","LEFT_LONG"),("RESET",))[index]
                io.setting(prev,commands,SLICES[phase][0])
                def before_replay():
                    a=sample()
                    return a if codec["scope"](a,pid) and a.position>=6500 else None
                old=wait(before_replay,"OFFSET_REPLAY_OLD_CLOCK_UNWITNESSED",10)
                io.replay()
                start=wait(lambda:(a if codec["scope"]((a:=sample()),pid) and codec["same"](old,a)
                            and old.updated<a.updated and 0<=a.position<=4800 and old.position-a.position>=3000 else None),
                           "OFFSET_REPLAY_NEW_CLOCK_UNWITNESSED",8)
                observe(io,codec,phase,pid,start,report)
            budget()
            take(bool(controls("OWNED_FULLSCREEN",timeout=5)),"OFFSET_EXIT_OWNER_UNWITNESSED")
            key("BACK")
            detail=wait(inspect,"OFFSET_EXIT_DETAIL_UNWITNESSED",6)
            take(label in detail.order and inspect()==detail,"OFFSET_EXIT_DETAIL_REPLACED")
            key("BACK")
            def released():
                s=raw()
                if not s.startswith("MEDIA SESSION SERVICE (dumpsys media_session)\n") or s.splitlines().count("User Records:")!=1:
                    return False
                v=proof["parse"](s,vod["SHOW"])
                return ((vod["current_window"](tv,"HomeActivity") or vod["current_window"](tv,"VodActivity")) and
                        tv["shell"]("pidof",PKG)==owner.pid and
                        (v.status=="SESSION_MISSING" or (v.active is False and v.status in ("NONE","STOPPED"))))
            wait(released,"OFFSET_EXIT_SESSION_UNWITNESSED",8)
    finally:
        take(tv["adb"]("reverse","--list",timeout=4)==base_reverse,"OFFSET_REVERSE_NOT_RESTORED")
    report(STAGES[-1])
    return True
