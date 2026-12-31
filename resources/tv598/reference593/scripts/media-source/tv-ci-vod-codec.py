"""Stock TV video-format check, using only fixed authored loopback fixtures."""
import base64
import hashlib
import json
import math
from pathlib import Path
import re
import runpy
import socket
import time

CODECS={"P05_VP9":"vp9","P05_HEVC":"hevc","P05_AV1":"av1"}
FIXTURE_LOCK=(22688,"6c189d686d5c3a56fda1418cb7102bfb2d6d1977098eb701bc20e5b897f53cf0")
WINDOWS={"PALETTE_EARLY":(500,8000),"PALETTE_LATE":(10_000,16_800)}
PACED_LOCK=(12239,"8438de7bf0d83813acbcf10f5cf2bc40e689e61f1ddd1f8a89f41e7831018530")
PACED_WINDOWS={"PALETTE_EARLY":(1000,15_500),"PALETTE_LATE":(19_600,33_800)}


def fixture(case,*,folder=Path(__file__).resolve().with_name("fixtures")):
    if case not in CODECS:
        raise ValueError("CODEC_SCOPE")
    path=folder/"ordinary-video-format-palette.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("CODEC_LOCK_MISSING")
    with path.open("rb") as handle:
        data=handle.read(FIXTURE_LOCK[0]+1)
    if (len(data),hashlib.sha256(data).hexdigest())!=FIXTURE_LOCK:
        raise ValueError("CODEC_LOCK_MISMATCH")
    parsed=json.loads(data)
    if set(parsed)!={"schema","cases"} or parsed["schema"]!=1 or set(parsed["cases"])!=set(CODECS):
        raise ValueError("CODEC_SCHEMA")
    encoded=parsed["cases"][case]
    if (set(encoded)!={"codec","duration_ms","cut_ms","bytes","sha256","base64"} or
        encoded["codec"]!=CODECS[case] or (encoded["duration_ms"],encoded["cut_ms"])!=(18000,9000) or
        type(encoded["bytes"]) is not int or not 1<=encoded["bytes"]<=20_000):
        raise ValueError("CODEC_SCHEMA")
    raw=base64.b64decode(encoded["base64"].encode("ascii"),validate=True)
    if (not raw.startswith(b"\x1a\x45\xdf\xa3") or len(raw)!=encoded["bytes"] or
         hashlib.sha256(raw).hexdigest()!=encoded["sha256"]):
        raise ValueError("CODEC_MEDIA_MISMATCH")
    return raw


def paced_av1(*,folder=Path(__file__).resolve().with_name("fixtures")):
    path=folder/"ordinary-av1-timing-palette.json"
    if path.is_symlink() or not path.is_file():
        raise ValueError("CODEC_PACED_LOCK_MISSING")
    with path.open("rb") as handle:
        data=handle.read(PACED_LOCK[0]+1)
    if (len(data),hashlib.sha256(data).hexdigest())!=PACED_LOCK:
        raise ValueError("CODEC_PACED_LOCK_MISMATCH")
    row=json.loads(data)
    if (set(row)!={"schema","codec","duration_ms","cut_ms","bytes","sha256","base64"} or
        row["schema"]!=1 or row["codec"]!="av1" or (row["duration_ms"],row["cut_ms"])!=(36000,18000)
        or type(row["bytes"]) is not int or not 1<=row["bytes"]<=20_000):
        raise ValueError("CODEC_PACED_SCHEMA")
    raw=base64.b64decode(row["base64"].encode("ascii"),validate=True)
    if not raw.startswith(b"\x1a\x45\xdf\xa3") or (len(raw),hashlib.sha256(raw).hexdigest())!=(row["bytes"],row["sha256"]):
        raise ValueError("CODEC_PACED_MEDIA_MISMATCH")
    return raw


def guest_tick(shell):
    # Both the Android session timestamp and /proc/uptime use elapsed
    # boot time. Read only this virtual guest clock, never raw frames here.
    raw=shell("cat","/proc/uptime",timeout=1.0)
    m=re.fullmatch(r"([0-9]{1,9})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}",raw) if isinstance(raw,str) else None
    return 1000*int(m[1])+10*int(m[2]) if m else None


def paced_phase_clock(mode,before,after,first,last):
    # Screenshots are taken between the two guest observations. Independently
    # constrain the whole plausible frame interval to the authored phase.
    if mode not in PACED_WINDOWS or type(first) is not int or type(last) is not int or not 0<=last-first<=3300:
        return False
    if not (0<=first-before.updated<=4000 and before.updated<=after.updated<=last+10 and
            abs(after.position-before.position-(after.updated-before.updated))<=750):
        return False
    left,right=PACED_WINDOWS[mode]
    low=before.position+(first-before.updated)-750
    high=before.position+(last+10-before.updated)+750
    return left<=low<=high<=right


def scope(sample,owner):
    return (sample is not None and sample.owner is not None and sample.owner[0]==owner and
            sample.owner[2]==0 and sample.active is True and bool(sample.record_tag) and
            sample.status=="PLAYING" and sample.title=="TITLE_MATCH" and sample.speed==1. and
            type(sample.position) is int and sample.position>=0 and
            type(sample.updated) is int and sample.updated>0)


def same(a,b):
    return a.owner==b.owner and a.record_tag==b.record_tag


def frame_valid(mode,seen,before,after,*,owner,windows=WINDOWS):
    if mode not in windows or seen is not True or not scope(before,owner) or not scope(after,owner):
        return False
    a,b=windows[mode]
    return (same(before,after) and after.updated>=before.updated and
            a<=before.position<=after.position<=b and
            (after.updated>before.updated or after.position==before.position))


def distinct_clock(early,late,elapsed,*,max_elapsed=17.):
    if not same(early,late) or not math.isfinite(elapsed) or not .3<=elapsed<=max_elapsed:
        return False
    delta=late.updated-early.updated
    moved=late.position-early.position
    return (0<delta and 250<=moved<=delta+1100 and moved>=max(250,delta-1300) and
            abs(delta-1000*elapsed)<=3600)


CAPTURED=frozenset(("PALETTE_ALTERNATE_PHASE","PALETTE_DARK_SAMPLE","PALETTE_NOT_WITNESSED",
                    "PALETTE_ONLY_CENTER_INSET","PALETTE_COMPONENTS_PERMUTED"))
TRACE_ORDER=(
    ("FRAME_OBSERVED_BUT_TIME_OR_OWNER_UNCORRELATED",frozenset(("ACCEPTED_BUT_UNCORRELATED",))),
    ("CAPTURED_ALTERNATE_FIXED_PHASE",frozenset(("PALETTE_ALTERNATE_PHASE",))),
    ("CAPTURED_DARK_FIXED_SAMPLES",frozenset(("PALETTE_DARK_SAMPLE",))),
    ("CAPTURED_PATTERN_ONLY_IN_CENTERED_CROP",frozenset(("PALETTE_ONLY_CENTER_INSET",))),
    ("CAPTURED_PRIMARY_ORDER_VARIANT",frozenset(("PALETTE_COMPONENTS_PERMUTED",))),
    ("CAPTURED_PATTERN_NOT_RECOGNIZED",frozenset(("PALETTE_NOT_WITNESSED",))),
    ("OWNED_CAPTURE_NOT_ALIGNED_TO_GUEST_CLOCK",frozenset(("PACED_CLOCK_UNCORRELATED",))),
    ("NO_OWNED_CAPTURE_AVAILABLE",frozenset(("PALETTE_OWNER_UNWITNESSED","PALETTE_CAPTURE_UNAVAILABLE"))),
    ("HELPER_RECEIPT_NOT_VERIFIED",frozenset(("PROTOCOL","COMMAND_FAILED","NO_MATCH","UNCLASSIFIED"))),
    ("OWNED_PLAYING_WINDOW_ALREADY_PASSED",frozenset(("AFTER_WINDOW",))),
    ("OWNED_PLAYING_WINDOW_NOT_REACHED",frozenset(("BEFORE_WINDOW",))),
    ("OWNED_PLAYING_SAMPLE_NOT_WITNESSED",frozenset(("NO_OWNED_PLAYING",))))
TRACE_INPUTS=frozenset().union(*(keys for _,keys in TRACE_ORDER))

def summarize_trace(reasons):
    for reason,explicit in TRACE_ORDER:
        if reasons & explicit:return reason
    return "NO_ELIGIBLE_CAPTURE_ATTEMPT"

def check_frames(io,report,*,deadline,note=lambda label:None,paced=False):
    """Two visually distinct states need real, owned PLAYING evidence too."""
    first=None
    windows=PACED_WINDOWS if paced else WINDOWS
    for mode,verified_mark,seconds in (
        ("PALETTE_EARLY","EARLY_FORMAT_FRAME_AND_PLAYING",14 if paced else 9),
        ("PALETTE_LATE","LATE_FORMAT_FRAME_AND_PLAYING_PROGRESS",24 if paced else 13)):
        lo,hi=windows[mode]
        reasons=set()
        def see():
            io.require(io.now()+8<=deadline,"CODEC_RUNTIME_EXPIRED")
            before=io.sample()
            if not scope(before,io.pid):
                reasons.add("NO_OWNED_PLAYING")
                return False
            if not lo<=before.position<=hi:
                reasons.add("BEFORE_WINDOW" if before.position<lo else "AFTER_WINDOW")
                return False
            if first is not None:
                io.require(same(first[0],before),"CODEC_SESSION_REPLACED")
            # This helper takes no keys or arbitrary data and keeps any
            # screenshot in guest memory. Repeated observations are read-only.
            start_tick=io.guest_tick() if paced else None
            probe=io.controls(mode,timeout=3)
            marker=bool(probe)
            after=io.sample()
            end_tick=io.guest_tick() if paced else None
            # A refusal is still a real private capture when tagged as such,
            # but only a clock-bracketed one may diagnose the authored phase.
            tag=getattr(probe,"reason",None)
            captured=marker or (type(tag) is str and tag in CAPTURED)
            if paced and captured:
                if not scope(after,io.pid) or not same(before,after):
                    reasons.add("ACCEPTED_BUT_UNCORRELATED")
                    return False
                if not paced_phase_clock(mode,before,after,start_tick,end_tick):
                    reasons.add("PACED_CLOCK_UNCORRELATED")
                    return False
            if not frame_valid(mode,marker,before,after,owner=io.pid,windows=windows):
                reasons.add("ACCEPTED_BUT_UNCORRELATED" if marker else
                            tag if type(tag) is str and tag in TRACE_INPUTS else "UNCLASSIFIED")
                return False
            mark=io.now()
            if first is not None:
                io.require(distinct_clock(first[0],after,mark-first[1],max_elapsed=34. if paced else 17.),
                           "CODEC_CLOCK_PROOF_NOT_MET")
            return after,mark
        try:
            accepted=io.wait(see,"CODEC_"+mode+"_UNWITNESSED",seconds)
        except io.Stop:
            note(mode+"_"+summarize_trace(reasons))
            raise
        if first is None:first=accepted
        report(verified_mark)
    return True


def run(tv,vod,proof,case,mp4,controls,report,*,deadline,note=lambda label:None):
    from types import SimpleNamespace
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    now=time.monotonic
    receipt=tv.get("REPORT")
    variant={"P05_AV1_EXO":"EXO","P05_AV1_MPV":"MPV"}.get(case)
    req((case in CODECS or variant is not None) and receipt is not None and callable(controls)
        and type(deadline) is float and deadline-now()>=(155 if variant else 105)
        and {x for _,x in socket.if_nameindex()}=={"lo"},"CODEC_SCOPE")
    state=receipt.load()
    row=state["tests"].get("arm64-v8a",{})
    version=tv["CI"].get("AV1_AB_VERSION")
    valid=(type(version) is int and state["v"]==version) if variant else (
        state["v"] in (tv["CI"]["COVERAGE_VERSION"],tv["CI"]["PAGING_VERSION"]))
    req(state["identity"]==receipt.who and receipt.who["attempt"]=="1" and valid
        and state["phase"]=="ANDROID_READY"
        and row.get("install")=="VERIFIED" and row["cases"].get(case)=="STARTED","CODEC_SCOPE")
    # Legacy coverage remains byte-for-byte; only the same paging lane
    # gets this deliberately paced, phase-correlated AV1 repeat.
    paced=variant is not None or case=="P05_AV1" and state["v"]==tv["CI"]["PAGING_VERSION"]
    data=paced_av1() if paced else fixture(case)
    pair=None
    if variant is not None:
        pair=runpy.run_path(str(Path(__file__).with_name("tv-ci-av1-engine-ab.py")))
        req(pair["AB"].get(case)==variant and pair["choose"](tv,vod,controls,variant)==variant,"AV1_AB_ENGINE_SCOPE")
        report("FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED")
    label,path=vod["EPISODES"][1],vod["MEDIA"][1]
    with vod["catalog_server"](tv,mp4,data) as (origin,journal):
        owner=vod["show_catalog"](tv,origin,journal,lambda _stage:None)
        pid=int(owner.pid)
        def verify():
            owner.verify(tv,"CODEC_ACTIVITY_REPLACED")
        def sample():
            verify()
            got=vod["observed_episode"](sh("dumpsys","media_session",timeout=4),label,proof)
            verify()
            return got
        def view(mode,timeout):
            verify()
            a=controls(mode,timeout=timeout)
            verify()
            return a
        inspect,key=vod["direct_detail"](tv,owner,controls)
        start=wait(inspect,"CODEC_DETAIL_NOT_VISIBLE",12)
        vod["prime_detail"](tv,start,inspect,key,lambda _stage:None)
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        try:fence=journal.untouched_media_gate(path)
        except ValueError:raise tv["Stop"]("CODEC_MEDIA_ALREADY_REQUESTED") from None
        key("DPAD_CENTER")
        wait(lambda:journal.full_file_after(path,fence) and scope(sample(),pid),"CODEC_INITIAL_BODY_OR_TITLE_UNWITNESSED",15)
        report("EXACT_FORMAT_BODY_AND_TITLE_PLAYING")
        # Do not wait for periodic publications here; go fullscreen early
        # enough to capture both distinct authored frames.
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        key("DPAD_CENTER")
        req(view("OWNED_FULLSCREEN",timeout=5),"CODEC_FULLSCREEN_NOT_WITNESSED")
        if pair is not None:
            req(pair["active"](variant,view,sample,same,req),"AV1_AB_ENGINE_NOT_OBSERVED")
            report("OWNED_PLAYER_ENGINE_MENU_READBACK_VERIFIED")
        def clock_probe():
            try:
                return guest_tick(sh)
            except (tv["Stop"],OSError):
                return None  # No trustworthy guest clock: do not affirm a frame.
        check_frames(SimpleNamespace(require=req,wait=wait,sample=sample,controls=view,now=now,pid=pid,Stop=tv["Stop"],
                                     guest_tick=clock_probe),
                     report,deadline=deadline,note=note if case=="P05_AV1" or variant else lambda label:None,paced=paced)

        verify()
        req(view("OWNED_FULLSCREEN",timeout=4),"CODEC_EXIT_SURFACE_UNWITNESSED")
        key("BACK")
        detail=wait(inspect,"CODEC_BACK_DETAIL_NOT_WITNESSED",5)
        req(label in detail.order and inspect()==detail,"CODEC_BACK_DETAIL_REPLACED")
        key("BACK")
        def stopped():
            if sh("pidof",vod["PKG"],timeout=3)!=owner.pid:return False
            if not (vod["current_window"](tv,"VodActivity") or vod["current_window"](tv,"HomeActivity")):return False
            raw=sh("dumpsys","media_session",timeout=4)
            lines=raw.splitlines()
            if not lines or lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or lines.count("User Records:")!=1:
                return False
            p=proof["parse"](raw,vod["SHOW"])
            return p.status=="SESSION_MISSING" or (p.active is False and p.status in ("NONE","STOPPED"))
        wait(stopped,"CODEC_NORMAL_STOP_NOT_WITNESSED",8)
        report("NORMAL_BACK_AND_RELEASE")
    return True
