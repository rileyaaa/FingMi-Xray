"""Stock TV video-format check, using only fixed authored loopback fixtures."""
import base64
import hashlib
import json
import math
from pathlib import Path
import socket
import time

CODECS={"P05_VP9":"vp9","P05_HEVC":"hevc","P05_AV1":"av1"}
FIXTURE_LOCK=(22688,"6c189d686d5c3a56fda1418cb7102bfb2d6d1977098eb701bc20e5b897f53cf0")
WINDOWS={"PALETTE_EARLY":(500,8000),"PALETTE_LATE":(10_000,16_800)}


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


def scope(sample,owner):
    return (sample is not None and sample.owner is not None and sample.owner[0]==owner and
            sample.owner[2]==0 and sample.active is True and bool(sample.record_tag) and
            sample.status=="PLAYING" and sample.title=="TITLE_MATCH" and sample.speed==1. and
            type(sample.position) is int and sample.position>=0 and
            type(sample.updated) is int and sample.updated>0)


def same(a,b):
    return a.owner==b.owner and a.record_tag==b.record_tag


def frame_valid(mode,seen,before,after,*,owner):
    if mode not in WINDOWS or seen is not True or not scope(before,owner) or not scope(after,owner):
        return False
    a,b=WINDOWS[mode]
    return (same(before,after) and after.updated>=before.updated and
            a<=before.position<=after.position<=b and
            (after.updated>before.updated or after.position==before.position))


def distinct_clock(early,late,elapsed):
    if not same(early,late) or not math.isfinite(elapsed) or not .3<=elapsed<=17.:
        return False
    delta=late.updated-early.updated
    moved=late.position-early.position
    return (0<delta and 250<=moved<=delta+1100 and moved>=max(250,delta-1300) and
            abs(delta-1000*elapsed)<=3600)


TRACE_ORDER=(
    ("FRAME_OBSERVED_BUT_TIME_OR_OWNER_UNCORRELATED",frozenset(("ACCEPTED_BUT_UNCORRELATED",))),
    ("CAPTURED_ALTERNATE_FIXED_PHASE",frozenset(("PALETTE_ALTERNATE_PHASE",))),
    ("CAPTURED_DARK_FIXED_SAMPLES",frozenset(("PALETTE_DARK_SAMPLE",))),
    ("CAPTURED_PATTERN_NOT_RECOGNIZED",frozenset(("PALETTE_NOT_WITNESSED",))),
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

def check_frames(io,report,*,deadline,note=lambda label:None):
    """Two visually distinct states need real, owned PLAYING evidence too."""
    first=None
    for mode,verified_mark,seconds in (
        ("PALETTE_EARLY","EARLY_FORMAT_FRAME_AND_PLAYING",9),
        ("PALETTE_LATE","LATE_FORMAT_FRAME_AND_PLAYING_PROGRESS",13)):
        lo,hi=WINDOWS[mode]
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
            probe=io.controls(mode,timeout=3)
            marker=bool(probe)
            after=io.sample()
            if not frame_valid(mode,marker,before,after,owner=io.pid):
                tag=getattr(probe,"reason",None)
                reasons.add("ACCEPTED_BUT_UNCORRELATED" if marker else
                            tag if type(tag) is str and tag in TRACE_INPUTS else "UNCLASSIFIED")
                return False
            mark=io.now()
            if first is not None:
                io.require(distinct_clock(first[0],after,mark-first[1]),"CODEC_CLOCK_PROOF_NOT_MET")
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
    req(case in CODECS and receipt is not None and callable(controls)
        and type(deadline) is float and deadline-now()>=105
        and {x for _,x in socket.if_nameindex()}=={"lo"},"CODEC_SCOPE")
    state=receipt.load()
    row=state["tests"].get("arm64-v8a",{})
    req(state["identity"]==receipt.who and receipt.who["attempt"]=="1"
        and state["v"] in (tv["CI"]["COVERAGE_VERSION"],tv["CI"]["PAGING_VERSION"])
        and state["phase"]=="ANDROID_READY"
        and row.get("install")=="VERIFIED" and row["cases"].get(case)=="STARTED","CODEC_SCOPE")
    data=fixture(case)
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
        check_frames(SimpleNamespace(require=req,wait=wait,sample=sample,controls=view,now=now,pid=pid,Stop=tv["Stop"]),
                     report,deadline=deadline,note=note if case=="P05_AV1" else lambda label:None)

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
