"""Host-side evidence for an ordinary stock TV rate change."""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Snapshot:
    media: object
    earliest_ms: int
    latest_ms: int


def owned(snapshot,pid,rate):
    if not isinstance(snapshot,Snapshot) or type(pid) is not int or pid<=0:
        return False
    r=snapshot.media
    if r is None or not isinstance(r.owner,tuple) or len(r.owner)!=3:return False
    if r.owner[0]!=pid or r.owner[2]!=0 or not r.record_tag:return False
    if r.title!="TITLE_MATCH" or r.status!="PLAYING" or r.active is not True or r.speed!=rate:
        return False
    if any(type(n) is not int for n in (snapshot.earliest_ms,snapshot.latest_ms,r.position,r.updated)):
        return False
    return (0<=r.position<=42_000 and 0<r.updated and
            r.updated<=snapshot.latest_ms and 0<=snapshot.latest_ms-snapshot.earliest_ms<=500 and
            snapshot.latest_ms-r.updated<=1600)


def interval(a,b,pid,rate,*,transition_after):
    """Two newer Android publications must actually advance at the rate.

    A speed field by itself, a seek masquerading as one sample, a stale
    owner/episode, or extrapolation from an old publication proves nothing.
    """
    if type(rate) not in (int,float) or not isfinite(rate) or rate not in (1,2):
        return "RATE_NOT_ALLOWED"
    if not owned(a,pid,rate) or not owned(b,pid,rate):
        return "PLAYBACK_UNWITNESSED"
    old,new=a.media,b.media
    if (old.owner,old.record_tag)!=(new.owner,new.record_tag):
        return "SESSION_CHANGED"
    if type(transition_after) is not int or not 0<=transition_after<old.updated:
        return "STALE_RATE_PUBLICATION"
    if a.latest_ms>=b.earliest_ms or new.updated<=old.updated:
        return "STALE_RATE_PUBLICATION"
    duration=new.updated-old.updated
    if duration<2400:return "SAMPLE_INTERVAL_TOO_SHORT"
    if duration>5500:return "SAMPLE_INTERVAL_TOO_LONG"
    if abs(duration-(b.earliest_ms-a.earliest_ms))>1250:
        return "PUBLICATION_CLOCK_UNALIGNED"
    progressed=new.position-old.position
    if not 1000<=progressed or abs(progressed-duration*rate)>720:
        return "POSITION_NOT_AT_RATE"
    return "RATE_AND_POSITION_WITNESSED"


def expected_transition(previous,first,pid,old_rate,new_rate,key_guest_tick):
    """The same selected item is not allowed to reset or jump at a rate change."""
    if (not owned(previous,pid,old_rate) or not owned(first,pid,new_rate)
            or type(key_guest_tick) is not int):
        return False
    a,b=previous.media,first.media
    if (a.owner,a.record_tag)!=(b.owner,b.record_tag):
        return False
    if not previous.latest_ms<=key_guest_tick<b.updated or b.updated<=a.updated:
        return False
    if not 0<b.updated-key_guest_tick<=2400:return False
    left=key_guest_tick-a.updated
    right=b.updated-key_guest_tick
    progressed=b.position-a.position
    theoretical=left*old_rate+right*new_rate
    return 0<=progressed and abs(progressed-theoretical)<=1050


def diagnose_rate(capture,sample,anchor,pid,rate,after,observe):
    """Corroborate a failed publication with independent frames, not extra keys."""
    if not owned(anchor,pid,rate) or type(after) is not int or not 0<after<anchor.earliest_ms:
        return "SPEED_DECODE_UNWITNESSED"
    frames=capture()
    latest=sample()
    if not owned(latest,pid,rate) or latest.earliest_ms<=anchor.latest_ms:
        return "SPEED_DECODE_UNWITNESSED"
    a,b=anchor.media,latest.media
    if (a.owner,a.record_tag)!=(b.owner,b.record_tag):return "SPEED_DECODE_UNWITNESSED"
    return observe(frames,after=anchor.latest_ms,before=latest.earliest_ms)


def run(tv,vod,proof,mp4,mkv,controls,report,*,deadline,version,optical=None,note=lambda _:None):
    import re
    import socket
    import time
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    receipt=tv.get("REPORT")
    req(receipt is not None and callable(controls) and {name for _,name in socket.if_nameindex()}=={"lo"},
        "TV_SPEED_WRONG_SCOPE")
    req(type(deadline) is float and deadline-time.monotonic()>=140,"TV_SPEED_BUDGET")
    state=receipt.load()
    arm=state["tests"].get("arm64-v8a",{})
    req(state["v"]==version and state["identity"]==receipt.who and receipt.who["attempt"]=="1"
        and state["phase"]=="ANDROID_READY" and arm.get("install")=="VERIFIED"
        and arm["cases"].get("P07_SPEED")=="STARTED","TV_SPEED_WRONG_SCOPE")

    def guest():
        raw=sh("cat","/proc/uptime",timeout=1.5)
        match=re.fullmatch(r"([0-9]{1,9})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}",raw)
        return 1000*int(match[1])+10*int(match[2]) if match is not None else None

    label,path=vod["EPISODES"][2],vod["MEDIA"][2]
    if optical is None:
        fixture=vod["catalog_server"](tv,mp4,mkv)
    else:
        from pathlib import Path
        fixture=vod["catalog_server"](tv,mp4,mkv,third_mp4=optical["fixture"](Path(__file__).resolve().parent/"fixtures"))
    with fixture as (origin,requests):
        owner=vod["show_catalog"](tv,origin,requests,lambda _:None)
        inspect,key=vod["direct_detail"](tv,owner,controls)
        initial=wait(inspect,"TV_SPEED_DETAIL_UNAVAILABLE",12)
        vod["prime_detail"](tv,initial,inspect,key,lambda _:None)
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        try:fence=requests.untouched_media_gate(path)
        except ValueError:raise tv["Stop"]("TV_SPEED_MEDIA_ROUTE_NOT_FRESH") from None
        key("DPAD_CENTER")
        vod["advance_episode"](tv,proof,label,owner,lambda:requests.full_file_after(path,fence))
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        key("DPAD_CENTER")
        req(controls("OWNED_FULLSCREEN",timeout=7),"TV_SPEED_WRONG_SURFACE")
        pid=int(owner.pid)

        def sample():
            owner.verify(tv,"TV_SPEED_WINDOW_OWNER_CHANGED")
            earliest=guest()
            value=vod["observed_episode"](sh("dumpsys","media_session",timeout=4),label,proof)
            latest=guest()
            owner.verify(tv,"TV_SPEED_WINDOW_OWNER_CHANGED")
            return Snapshot(value,earliest,latest) if value is not None else None

        def good(rate):
            value=sample()
            return value if owned(value,pid,rate) else None

        def speed_after(anchor,rate,gate):
            def one():
                current=good(rate)
                if current is None:return None
                code=interval(anchor,current,pid,rate,transition_after=gate)
                if code=="RATE_AND_POSITION_WITNESSED":return current
                if (code=="POSITION_NOT_AT_RATE" and optical is not None and rate==2
                        and deadline-time.monotonic()>=25):
                    # The current exact source, title, process and rate
                    # are already bound. Report only a finite observation;
                    # never upgrade the original failing media-clock gate.
                    try:
                        observation=diagnose_rate(lambda:optical["capture"](sh),sample,current,pid,rate,gate,
                                                optical["observed"])
                    except (tv["Stop"],ValueError,TypeError):
                        observation="SPEED_DECODE_UNWITNESSED"
                    note(observation if observation in ("SPEED_DECODE_1X","SPEED_DECODE_2X","SPEED_DECODE_HELD",
                        "SPEED_DECODE_NONMONOTONIC","SPEED_DECODE_CLOCK_INCONSISTENT") else "SPEED_DECODE_UNWITNESSED")
                req(code in ("STALE_RATE_PUBLICATION","SAMPLE_INTERVAL_TOO_SHORT","SAMPLE_INTERVAL_TOO_LONG",
                             "PUBLICATION_CLOCK_UNALIGNED"),"TV_SPEED_"+code)
                return None
            return wait(one,"TV_SPEED_POSITION_RATE_UNWITNESSED",8)

        base=wait(lambda:good(1),"TV_SPEED_BASELINE_UNWITNESSED",7)
        last=speed_after(base,1,base.media.updated-1)
        report("BASELINE_EXACT_EPISODE_AND_ONE_X_CLOCK")

        def transition(start,old,new):
            req(start.media.position<=33_000 and time.monotonic()+10<=deadline,"TV_SPEED_INSUFFICIENT_TAIL")
            owner.verify(tv,"TV_SPEED_WINDOW_OWNER_CHANGED")
            action=controls("SPEED_TOGGLE",timeout=8)
            owner.verify(tv,"TV_SPEED_WINDOW_OWNER_CHANGED")
            req(action and type(action.guest_ms) is int and action.guest_ms>=start.latest_ms,"TV_SPEED_CHIP_NOT_ACTIVATED")
            def first_new():
                value=good(new)
                if value is None:return None
                req(expected_transition(start,value,pid,old,new,action.guest_ms),"TV_SPEED_TRANSITION_NOT_SAME_ITEM")
                return value
            seen=wait(first_new,"TV_SPEED_NEW_RATE_UNWITNESSED",6)
            return speed_after(seen,new,action.guest_ms)

        fast=transition(last,1,2)
        report("TWO_X_SAME_EPISODE_AND_MATCHING_CLOCK")
        transition(fast,2,1)
        report("RETURNED_ONE_X_SAME_EPISODE_AND_MATCHING_CLOCK")
        owner.verify(tv,"TV_SPEED_WINDOW_OWNER_CHANGED")
        vod["dpad_key"](tv,"BACK","TV_SPEED_BACK_NOT_ACKNOWLEDGED")
        # Full-screen Back may return to an owned detail preview; do not
        # blindly press a second key if the first Back left its window.
        def exit_or_detail():
            home=vod["current_window"](tv,"HomeActivity")
            catalog=vod["current_window"](tv,"VodActivity")
            if sh("pidof",vod["PKG"])!=owner.pid:return None
            if home or catalog:return "OUTSIDE"
            if vod["current_window"](tv,"VideoActivity")!=owner.window:return None
            found=inspect()
            return "DETAIL" if found is not None and label in found.order else None
        if wait(exit_or_detail,"TV_SPEED_BACK_DESTINATION_UNWITNESSED",8)=="DETAIL":
            key("BACK")
        def released():
            if sh("pidof",vod["PKG"])!=owner.pid:return False
            if not (vod["current_window"](tv,"HomeActivity") or vod["current_window"](tv,"VodActivity")):return False
            raw=sh("dumpsys","media_session",timeout=4)
            lines=raw.splitlines()
            if not lines or lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or lines.count("User Records:")!=1:
                return False
            sample=proof["parse"](raw,vod["SHOW"])
            return sample.status=="SESSION_MISSING" or (sample.active is False and sample.status in ("NONE","STOPPED"))
        wait(released,"TV_SPEED_SESSION_NOT_RELEASED",8)
        report("NORMAL_BACK_RELEASED_SPEED_SESSION")
    return True
