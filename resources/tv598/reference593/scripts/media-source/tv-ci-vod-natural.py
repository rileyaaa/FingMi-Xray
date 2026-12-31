
"""Ordinary 593 TV auto-next: only the initial episode gets a selection key."""
from dataclasses import dataclass
import base64
import hashlib
import json
from pathlib import Path
import math
import socket
import time

LOCK=(11223,"dfbf083602c7c2399363b0bd0f729759a8e57aea23bfbad3e713902b0c7891c3")
AFTER={"E02":12_000,"E03":19_000}
ORDER=("Atlas Episode Two","Atlas Episode Three")
FILES=("/atlas-ep02.mkv","/atlas-ep03.mp4")

def clips(root=Path(__file__).resolve().with_name("fixtures")):
    location=root/"ordinary-vod-episode-end.json"
    if location.is_symlink() or not location.is_file():
        raise ValueError("V10_END_FIXTURE_MISSING")
    with location.open("rb") as fp:
        code=fp.read(LOCK[0]+1)
    if (len(code),hashlib.sha256(code).hexdigest())!=LOCK:
        raise ValueError("V10_END_FIXTURE_LOCK")
    doc=json.loads(code)
    if type(doc) is not dict or set(doc)!={"schema","cases"} or doc["schema"]!=1 or set(doc["cases"])!=set(AFTER):
        raise ValueError("V10_END_FIXTURE_SCHEMA")
    samples=[]
    for name in AFTER:
        row=doc["cases"][name]
        is_mkv=name=="E02"
        if (set(row)!={"duration_ms","size","sha256","base64"} or row["duration_ms"]!=AFTER[name] or
            type(row["size"]) is not int or not 255<row["size"]<20_000):
            raise ValueError("V10_END_FIXTURE_SCHEMA")
        raw=base64.b64decode(row["base64"].encode("ascii"),validate=True)
        kind_ok=raw.startswith(b"\x1a\x45\xdf\xa3") if is_mkv else raw[4:8]==b"ftyp"
        if not kind_ok or (len(raw),hashlib.sha256(raw).hexdigest())!=(row["size"],row["sha256"]):
            raise ValueError("V10_END_FIXTURE_MEDIA")
        samples.append(raw)
    return tuple(samples)


@dataclass(frozen=True)
class Moment:
    episode:str
    window:str
    seen:float
    media:object


def playing(mark,owner,window):
    s=mark.media
    return (type(mark.seen) is float and math.isfinite(mark.seen) and mark.window==window and
            s is not None and s.owner is not None and s.owner[0]==owner and s.owner[2]==0 and
            bool(s.record_tag) and s.active is True and s.status=="PLAYING" and s.title=="TITLE_MATCH" and
            s.speed==1. and type(s.updated) is int and s.updated>0 and type(s.position) is int and s.position>=0)


def watch(io,proof,report,*,start,deadline):
    """Read only after the caller's one witnessed episode selection.

    Requires the preceding episode's own near-end playhead and physically
    plausible timestamp from that publication to the successor. Preload is
    allowed but cannot substitute for the successor's playback.
    """
    req=io.require
    req(type(start) is float and type(deadline) is float and deadline-start>=47,"V10_END_TIME_BUDGET")
    first=tail=after=present=None
    low,high=ORDER
    def verified():
        nonlocal first,tail,after,present
        req(io.now()<=deadline-12,"V10_END_CLEANUP_RESERVE")
        mark=io.observe()
        if mark is None:return False
        req(start<=mark.seen<=io.now() and mark.episode in ORDER,"V10_END_OUT_OF_SCOPE_EPISODE")
        s=mark.media
        if mark.episode==low and s.status=="STOPPED":
            # The source can briefly publish real EOF before auto-next. It
            # must match the old title/owner and plausibly finish its tail.
            req(tail is not None and after is None and mark.window==tail.window and
                (s.owner,s.record_tag)==(tail.media.owner,tail.media.record_tag) and s.title=="TITLE_MATCH" and
                type(s.position) is int and AFTER["E02"]-800<=s.position<=AFTER["E02"]+250 and
                type(s.updated) is int and max(170,AFTER["E02"]-tail.media.position-850)<=
                s.updated-tail.media.updated<=AFTER["E02"]-tail.media.position+3800,
                "V10_END_ORIGINAL_STOPPED_PREMATURELY")
            return False
        req(playing(mark,io.pid,io.window),"V10_END_OWNER_OR_STATE_CHANGED")
        if first is not None:
            req((s.owner,s.record_tag)==(first.media.owner,first.media.record_tag),"V10_END_SESSION_REPLACED")
        if mark.episode==low:
            req(after is None,"V10_END_WRONG_EPISODE_RETURNED")
            if not io.fresh(FILES[0]):
                return False
            if first is None:
                if mark.media.position<=4000:
                    first=mark
                    report("ORIGINAL_BODY_AND_OWNED_EPISODE_STARTED")
                return False
            previous=tail or first
            if mark.media==previous.media:
                return False
            req(mark.media.updated>=previous.media.updated and mark.media.position>=previous.media.position,
                "V10_END_ORIGINAL_POSITION_JUMPED")
            if not 0<=AFTER["E02"]-mark.media.position<=3800:
                # Keep a recent physically advancing pre-tail anchor as
                # Media3 publishes every ~3s. Never turn interior movement
                # into a tail phase.
                if proof["publication_pair"](first.media,mark.media,mark.seen-first.seen,anchored=True)=="POSITION_ADVANCED":
                    first=mark
                return False
            delta=proof["publication_pair"](previous.media,mark.media,mark.seen-previous.seen,anchored=True)
            if delta!="POSITION_ADVANCED":return False
            if tail is None:report("ORIGINAL_NEAR_END_WITHOUT_FURTHER_INPUT")
            tail=mark
            return False
        req(tail is not None,"V10_END_SUCCESSOR_BEFORE_TAIL")
        req(mark.media.position<=9000,"V10_END_SUCCESSOR_NOT_FROM_START")
        if not io.fresh(FILES[1]):
            return False
        if after is not None:
            if mark.media==after.media:
                return False  # ordinary repeated reads do not publish another position.
            req(mark.media.updated>after.media.updated and mark.media.position>=after.media.position,
                "V10_END_SUCCESSOR_PROGRESS_REVERSED")
            if proof["publication_pair"](after.media,mark.media,mark.seen-after.seen,anchored=True)!="POSITION_ADVANCED":
                return False
            present=mark
            return True
        expected=AFTER["E02"]-tail.media.position
        advanced=mark.media.updated-tail.media.updated
        elapsed=mark.seen-tail.seen
        req(max(200,expected-850)<=advanced<=expected+8500 and
            max(.15,(expected-1000)/1000.)<=elapsed<=(expected+9500)/1000. and
            abs(advanced-1000*elapsed)<=2100,"V10_END_SUCCESSOR_TIME_UNWITNESSED")
        req(mark.media.position<=4500,"V10_END_SUCCESSOR_NOT_FROM_START")
        after=mark
        return False
    io.wait(verified,"V10_END_SUCCESSOR_NOT_WITNESSED",30)
    report("DIFFERENT_SUCCESSOR_BODY_AND_NEW_ADVANCING_PUBLICATIONS")
    return present


def terminal(io,proof,last,report,*,deadline):
    req=io.require
    anchor=last
    tail=closed=None
    def stopped():
        nonlocal anchor,tail,closed
        req(io.now()<=deadline-12,"V10_END_CLEANUP_RESERVE")
        mark=io.observe()
        if mark is None:return False
        s=mark.media
        req(mark.episode==ORDER[1] and mark.window==last.window and
            (s.owner,s.record_tag)==(last.media.owner,last.media.record_tag),
            "V10_END_TERMINAL_OWNER_OR_EPISODE_CHANGED")
        req(last.seen<mark.seen<=io.now(),"V10_END_TERMINAL_CLOCK_REVERSED")
        if s.status=="PLAYING":
            req(closed is None and playing(mark,io.pid,io.window) and s.position>=anchor.media.position,
                "V10_END_UNEXPECTED_TERMINAL_REPLAY")
            if proof["publication_pair"](anchor.media,s,mark.seen-anchor.seen,anchored=True)=="POSITION_ADVANCED":
                anchor=mark
                if 0<=AFTER["E03"]-s.position<=3800:tail=mark
            return False
        req(s.status=="STOPPED" and s.title=="TITLE_MATCH" and type(s.updated) is int and
            type(s.position) is int and AFTER["E03"]-800<=s.position<=AFTER["E03"]+250 and
            tail is not None,"V10_END_TERMINAL_STOP_UNWITNESSED")
        natural=AFTER["E03"]-tail.media.position
        interval=s.updated-tail.media.updated
        req(max(170,natural-850)<=interval<=natural+3800,"V10_END_TERMINAL_TIME_UNWITNESSED")
        if closed is None:
            if abs(interval-1000*(mark.seen-tail.seen))>2100:return False
            closed=mark
            return False
        req(s.updated>=closed.media.updated and abs(s.position-closed.media.position)<=100,
            "V10_END_TERMINAL_STOP_UNSTABLE")
        return mark.seen-closed.seen>=.9
    io.wait(stopped,"V10_END_LAST_EPISODE_STOP_NOT_WITNESSED",23)
    report("LAST_EPISODE_REACHED_TAIL_AND_STAYED_STOPPED")
    return True


def run(tv,vod,proof,mp4,controls,report,*,deadline,version):
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    now=time.monotonic
    receipt=tv.get("REPORT")
    req(type(deadline) is float and deadline-now()>=145 and type(version) is int and receipt is not None and
        callable(controls) and {x for _,x in socket.if_nameindex()}=={"lo"},"V10_END_NOT_IN_SCOPE")
    state=receipt.load()
    record=state["tests"].get("arm64-v8a",{})
    req(state["v"]==version and state["identity"]==receipt.who and receipt.who["attempt"]=="1" and
        state["phase"]=="ANDROID_READY" and record.get("install")=="VERIFIED" and
        record["cases"].get("V10_NATURAL")=="STARTED" and tuple(vod["EPISODES"][1:])==ORDER
        and tuple(vod["MEDIA"][1:])==FILES,"V10_END_NOT_IN_SCOPE")
    second,third=clips()
    with vod["catalog_server"](tv,mp4,second,third_mp4=third) as (origin,journal):
        owner=vod["show_catalog"](tv,origin,journal,lambda _:None)
        inspect,key=vod["direct_detail"](tv,owner,controls)
        initial=wait(inspect,"V10_END_DETAIL_NOT_READY",11)
        vod["prime_detail"](tv,initial,inspect,key,lambda _:None)
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{ORDER[0]})
        fences={path:journal.untouched_media_gate(path) for path in FILES}
        key("DPAD_CENTER")
        def observe():
            owner.verify(tv,"V10_END_WINDOW_REPLACED")
            raw=sh("dumpsys","media_session",timeout=4)
            parsed=[(name,vod["observed_episode"](raw,name,proof)) for name in (*ORDER,vod["EPISODES"][0])]
            parsed.extend((name,vod["observed_episode"](raw,name,proof,ended=True)) for name in ORDER)
            owner.verify(tv,"V10_END_WINDOW_REPLACED")
            actual=[(name,s) for name,s in parsed if s is not None]
            if len(actual)!=1:return None
            name,s=actual[0]
            return Moment(name,owner.window,now(),s)
        from types import SimpleNamespace
        interface=SimpleNamespace(now=now,observe=observe,
             wait=wait,require=req,pid=int(owner.pid),window=owner.window,
             fresh=lambda path:journal.full_file_after(path,fences[path]))
        confirmed=watch(interface,proof,report,start=min(fences.values()),deadline=deadline)
        terminal(interface,proof,confirmed,report,deadline=deadline)
        # There were no input actions for the natural transition. Exit only
        # after rechecking the same normal details/catalog owner.
        req(deadline-now()>=13,"V10_END_CLEANUP_RESERVE")
        before=wait(inspect,"V10_END_NATURAL_DETAIL_NOT_WITNESSED",5)
        req(inspect()==before and ORDER[1] in before.order,"V10_END_EXIT_SURFACE_REPLACED")
        key("BACK")
        def released():
            if sh("pidof",vod["PKG"],timeout=3)!=owner.pid:return False
            if not (vod["current_window"](tv,"VodActivity") or vod["current_window"](tv,"HomeActivity")):return False
            raw=sh("dumpsys","media_session",timeout=4)
            lines=raw.splitlines()
            if not lines or lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or lines.count("User Records:")!=1:
                return False
            s=proof["parse"](raw,vod["SHOW"])
            return s.status=="SESSION_MISSING" or (s.active is False and s.status in ("NONE","STOPPED"))
        wait(released,"V10_END_NORMAL_RELEASE_NOT_WITNESSED",8)
        report("NORMAL_BACK_AND_RELEASE")
    return True
