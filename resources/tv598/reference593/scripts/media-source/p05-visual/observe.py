"""Isolated P05 host acceptance. No CLI dispatch, signing, output files or APK assets."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import hashlib
from pathlib import Path
import math
import re
import runpy
import socket
import time

HERE=Path(__file__).resolve().parent
SCOPE="tv-p05-mpv-visual"
CASE="P05_H264_MPV_TEXTURE"
APP="com.fongmi.android.tv"
HELPER="org.fingmi593.wholeproof"
INSTRUMENT=HELPER+"/.WholeProof"
COMPONENT=APP+"/.service.PlaybackService"
ABI="arm64-v8a"
MODE="P05_OWNED_FRAME_PAIR"
INFO_MODE="P05_ORDINARY_PLAYER_INFO"
INFO_RESULTS=frozenset(("P05_PUBLIC_INFO_TEXTURE_REPORTED_AND_CLOCK_ADVANCING",
                       "P05_PUBLIC_INFO_NON_TEXTURE_OR_PENDING_AND_CLOCK_ADVANCING"))
INFO_FAIL=frozenset(("P05_PUBLIC_INFO_NORMAL_NAVIGATION_UNWITNESSED","P05_PUBLIC_INFO_NORMAL_RESTORE_UNWITNESSED"))
INFO_UNKNOWN="P05_PUBLIC_INFO_WIRE_UNWITNESSED"
SOURCE_PIN=(16654,"76c8677936fb2065b68946bb03000706a1e43c343a5a031afe5dda8be2f3e41f")
TAIL_PIN=(22508,"cd29680dd337981847d2caf4b17e72bc2026a7e773b1fbb96070de0a041168ec")
FORMAT="e514a909841cfcfc7b83abc927316fcb6bad22c7"
SESSION="a80be362c5a7d1dbcc74dd4f7367c38614170362"
CODEC="8e11f4196367c722e160023de85690cdd3ffdf71"
ENGINE="99907c4e03d37f52c6269643b101d0b1ac8ad439"
A="PALETTE_EARLY"
B="PALETTE_LATE"
BUILD=runpy.run_path(str(HERE/"project.py"))
STEPS=("FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED","MPV_TEXTURE_SETTING_NORMAL_READBACK",
       "EXACT_FORMAT_BODY_AND_OWNED_EPISODE_PLAYING","ACTUAL_FORMAT_ENGINE_WITNESSED",
       "EARLY_GRID_AND_PLAYING_WITNESSED","LATE_GRID_AND_PROGRESS_WITNESSED","NORMAL_BACK_AND_RELEASE")
STAMP=re.compile(r"P05_PAIR_PRIVATE;([1-9][0-9]{0,12}),([1-9][0-9]{0,12}),([1-9][0-9]{0,12}),([1-9][0-9]{0,12})")
FAILURES=frozenset(("P05_PAIR_OWNER_UNWITNESSED","P05_PAIR_CAPTURE_CLOCK_UNWITNESSED",
                    "P05_PAIR_CAPTURE_UNAVAILABLE","P05_PAIR_EARLY_UNWITNESSED","P05_PAIR_LATE_UNWITNESSED",
                    "P05_PAIR_LATE_PATTERN_BEFORE_FIRST","P05_PAIR_LATE_STABILITY_UNWITNESSED",
                    "P05_PAIR_PRE_FIRST_DARK_GRID_SAMPLES",
                    "P05_PAIR_PRE_FIRST_OTHER_GRID_SAMPLES","P05_PAIR_PRE_FIRST_MIXED_GRID_SAMPLES"))
SHA=re.compile(r"[0-9a-f]{64}")
APK_PATH=re.compile(r"package:(/data/app/[A-Za-z0-9_+.=/~-]+/base[.]apk)")

@dataclass(frozen=True)
class Pair:
    first:int
    first_end:int
    second:int
    second_end:int

@dataclass(frozen=True)
class Sample:
    lower:int
    upper:int
    watch:float
    item:object

def need(ok,reason):
    if not ok:raise ValueError(reason)

def packet(out):
    raw=getattr(out,"stdout",None)
    if (getattr(out,"returncode",None)!=0 or type(raw) is not str or not raw.isascii()
            or not 0<len(raw)<=350):return "P05_PAIR_WIRE_UNWITNESSED"
    a=raw.splitlines()
    if (len(a)!=4 or not a[0].startswith("INSTRUMENTATION_STATUS: probe=") or
            a[1]!="INSTRUMENTATION_STATUS_CODE: 1"):
        return "P05_PAIR_WIRE_UNWITNESSED"
    value=a[0].split("=",1)[1]
    if a[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        return value if value in FAILURES else "P05_PAIR_WIRE_UNWITNESSED"
    matched=STAMP.fullmatch(value)
    if a[2:]!=["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"] or not matched:
        return "P05_PAIR_WIRE_UNWITNESSED"
    x,y,z,w=map(int,matched.groups())
    if not (x<=y<z<=w and 0<z-x<=25000 and w-x<=25000 and y-x<=1200 and w-z<=1200):
        return "P05_PAIR_CAPTURE_CLOCK_UNWITNESSED"
    return Pair(x,y,z,w)

def only_loopback():
    try:return {name for _,name in socket.if_nameindex()}=={"lo"}
    except OSError:return False

def load(path,expected):
    data=BUILD["take"](path)
    need(BUILD["pinned"](data,expected),"P05_PINNED_BASE_MISMATCH")
    return runpy.run_path(str(path))

def installed(shell,pkg):
    value=shell("pm","path",pkg,timeout=4)
    hit=APK_PATH.fullmatch(value) if type(value) is str else None
    if not hit:return None
    report=shell("sha256sum",hit[1],timeout=12)
    match=re.fullmatch(r"([0-9a-f]{64})[ \t]+\*?"+re.escape(hit[1]),report) if type(report) is str else None
    return match[1] if match else None

def user_uid(shell,pkg):
    need(pkg in (APP,HELPER),"P05_PACKAGE_SCOPE")
    raw=shell("pm","list","packages","-U","--user","0",pkg,timeout=4)
    if raw=="":return None
    found=re.fullmatch(r"package:"+re.escape(pkg)+r" uid:(1[0-9]{4})",raw) if type(raw) is str else None
    need(found is not None,"P05_PACKAGE_UID_UNWITNESSED")
    return int(found[1])

def phase_clock_reason(before,after,start,right_edge):
    # Diagnostics only. Acceptance is owned by the original pinned codec gate.
    if not 0<=right_edge-start<=3300:return "SHUTTER_WINDOW_STRETCHED"
    if not 0<=start-before.updated<=4000:return "PUBLICATION_AT_CAPTURE_UNWITNESSED"
    if not before.updated<=after.updated<=right_edge+10:return "PUBLICATION_ORDER_UNWITNESSED"
    if abs(after.position-before.position-(after.updated-before.updated))>750:return "POSITION_RATE_DRIFT"
    return "OUTSIDE_FIXED_PHASE_MARGIN"

def phase_witness(samples,start,end,pid,codec,kind,owner_uid):
    # Same proximity, identity and clock requirements. The only extra output
    # is a fixed category, never raw window IDs or times.
    left=next((x for x in reversed(samples) if x.upper<=start),None)
    right=next((x for x in samples if x.lower>=end),None)
    if left is None or right is None or not 0<=start-left.upper<=2000 or not 0<=right.lower-end<=2000:
        return "NO_NEARBY_BRACKET",None
    before,after=left.item,right.item
    if not (codec["scope"](before,pid) and codec["scope"](after,pid) and codec["same"](before,after)
            and before.owner[2]==0 and 10000<=before.owner[1]<=19999
            and (owner_uid is None or before.owner[1]==owner_uid)):
        return "OWNER_OR_PLAYING_UNWITNESSED",None
    if not codec["paced_phase_clock"](kind,before,after,start,right.upper):
        return phase_clock_reason(before,after,start,right.upper),None
    if not codec["frame_valid"](kind,True,before,after,owner=pid,windows=codec["PACED_WINDOWS"]):
        return "RAW_PUBLISHED_POSITION_UNWITNESSED",None
    return None,(left,right)

def lower_upper(samples,start,end,pid,codec,kind,owner_uid):
    return phase_witness(samples,start,end,pid,codec,kind,owner_uid)[1]

def match_refusal(pair,series,pid,codec,*,owner_uid=None):
    if type(pair) is not Pair or not 4<=len(series)<=110:
        return "POLL_COUNT_UNWITNESSED"
    if any(not (type(x.lower) is int and type(x.upper) is int and 0<=x.lower<=x.upper and
                x.upper-x.lower<=1800 and math.isfinite(x.watch)) for x in series):
        return "POLL_SHUTTER_UNWITNESSED"
    if any(a.upper>b.lower or a.watch>=b.watch for a,b in zip(series,series[1:])):
        return "POLL_ORDER_UNWITNESSED"
    x,one=phase_witness(series,pair.first,pair.first_end,pid,codec,A,owner_uid)
    if x is not None:return "EARLY_"+x
    y,two=phase_witness(series,pair.second,pair.second_end,pid,codec,B,owner_uid)
    if y is not None:return "LATE_"+y
    first,last=one[1],two[1]
    if not codec["distinct_clock"](first.item,last.item,last.watch-first.watch,max_elapsed=34.):
        return "CROSS_PHASE_CLOCK_UNWITNESSED"
    return None

def match(pair,series,pid,codec,*,owner_uid=None):
    return match_refusal(pair,series,pid,codec,owner_uid=owner_uid) is None

def raw_capture(shell,budget):
    return shell("am","instrument","-w","-r","-e","mode",MODE,INSTRUMENT,
                 timeout=budget,check=False)

def pre_capture_clock(x,pid,codec,uid):
    """One pre-instrumentation publication; does NOT timestamp a later raster."""
    if type(x) is not Sample or type(x.lower) is not int or type(x.upper) is not int or not 0<=x.upper-x.lower<=1200:
        return "UNWITNESSED"
    val=x.item
    if not codec["scope"](val,pid) or (uid is not None and val.owner[1]!=uid):
        return "UNWITNESSED"
    tick,speed,pos=val.updated,val.speed,val.position
    if (type(tick) is not int or type(pos) is not int or pos<0 or type(speed) not in (int,float)
        or not math.isfinite(speed) or not .90<=speed<=1.10 or not 0<=x.lower-tick<=x.upper-tick<=1400):
        return "UNWITNESSED"
    low,high=(pos+(a-tick)*speed for a in (x.lower,x.upper))
    (a0,a1),(b0,b1)=(codec["PACED_WINDOWS"][v] for v in (A,B))
    if high<a0:return "BEFORE_FIRST_WINDOW"
    if a0<=low<=high<=a1:return "FIRST_WINDOW_AT_PRE_READ"
    if a1<low and high<b0:return "BETWEEN_WINDOWS"
    if b0<=low<=high<=b1:return "SECOND_WINDOW_AT_PRE_READ"
    if b1<low:return "AFTER_BOTH_WINDOWS"
    return "BOUNDARY_UNWITNESSED"

def sample_pair(io,shell,codec,*,check_identity,owner_uid=None,sleep=time.sleep):
    need(io.deadline-io.now()>=45 and check_identity(),"P05_CAPTURE_ADMISSION_REFUSED")
    logs=[]
    until=io.now()+30
    def poll():
        lo=io.guest()
        state=io.sample()
        hi=io.guest()
        logs.append(Sample(lo,hi,io.now(),state))
    poll()
    # Absolutely no second UiAutomation connection in this interval.
    # Sample only public dumpsys and the virtual guest clock via io.
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending=pool.submit(raw_capture,shell,28)
        for _ in range(80):
            if pending.done() or io.now()>=until:break
            if len(logs)>=106:break
            poll()
            sleep(.35)
        try:
            value=packet(pending.result(timeout=max(.1,until-io.now())))
        except (TimeoutError,OSError,io.Stop):
            raise ValueError("P05_CAPTURE_TOOL_UNWITNESSED") from None
    if not isinstance(value,Pair):
        if value in FAILURES:
            print("P05_CAPTURE_NONCREDIT_PRE_START",pre_capture_clock(logs[0],io.pid,codec,owner_uid),flush=True)
        raise ValueError(value)
    need(io.now()<until and check_identity(),"P05_CAPTURE_LATE_OR_IDENTITY_CHANGED")
    poll()
    reason=match_refusal(value,logs,io.pid,codec,owner_uid=owner_uid)
    if reason is not None:
        print("P05_CAPTURE_CLOCK_REJECTION",reason,flush=True)
        raise ValueError("P05_PHASE_CLOCK_OR_SESSION_UNWITNESSED")
    return True

def public_info_wire(out):
    raw=getattr(out,"stdout",None)
    if getattr(out,"returncode",None)!=0 or type(raw) is not str or not raw.isascii() or not 0<len(raw)<=260:
        return INFO_UNKNOWN
    lines=raw.splitlines()
    if len(lines)!=4 or not lines[0].startswith("INSTRUMENTATION_STATUS: probe=") or lines[1]!="INSTRUMENTATION_STATUS_CODE: 1":
        return INFO_UNKNOWN
    tag=lines[0].split("=",1)[1]
    if tag in INFO_RESULTS and lines[2:]==["INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"]:
        return tag
    if tag in INFO_FAIL and lines[2:]==["INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
        return tag
    return INFO_UNKNOWN

def pinned_asset(blob,pin):
    return type(blob) is bytes and (len(blob),hashlib.sha256(blob).hexdigest())==pin and blob[:4]==bytes.fromhex("1a45dfa3")

def tail():
    raw=BUILD["take"](HERE/"p05-ordinary-info-tail.mkv")
    need(pinned_asset(raw,TAIL_PIN),"P05_INFO_TAIL_PIN")
    return raw

def tail_catalog(normal_catalog):
    def catalog(tv,vod,mp4,movie,guard):
        need(pinned_asset(movie,SOURCE_PIN),"P05_INFO_ORIGINAL_FORMAT_PIN")
        return normal_catalog(tv,vod,mp4,tail(),guard)
    return catalog

def info_after_visual_refusal(io,shell,codec,check_identity,uid):
    """Normal optional post-miss overlay; never a substitute frame or score."""
    if not callable(getattr(io,"now",None)) or not callable(getattr(io,"sample",None)):
        return None
    try:
        end=io.deadline
        if end-io.now()<34 or not check_identity():return None
        a=io.sample()
        if not codec["scope"](a,io.pid) or a.owner[1]!=uid or not 0<a.position<=65000:
            return None
        if end-io.now()<33 or not check_identity():return None
        out=shell("am","instrument","-w","-r","-e","mode",INFO_MODE,INSTRUMENT,check=False,timeout=28)
        value=public_info_wire(out)
        if end-io.now()<4 or not check_identity():return INFO_UNKNOWN
        b=io.sample()
        if not codec["scope"](b,io.pid) or not codec["same"](a,b) or b.owner[1]!=uid or b.position<a.position:
            return INFO_UNKNOWN
        return value
    except (ValueError,OSError,io.Stop):
        return INFO_UNKNOWN

def strict_release(tv,vod,release,pid,until,*,clock=time.monotonic,sleep=time.sleep):
    def home():
        token=vod["current_window"](tv,"HomeActivity")
        return ("Home",token) if token else ("Vod",vod["current_window"](tv,"VodActivity"))
    sh=tv["shell"]
    x=home()
    if not x[1]:return False
    first=None
    for _ in range(24):
        if clock()>=until:return False
        valid=(sh("pidof",APP,timeout=2)==str(pid) and home()==x and
               release["complete_stack_absent"](sh("dumpsys","media_session",timeout=3),0) and
               tuple(z.strip() for z in sh("dumpsys","activity","services",COMPONENT,timeout=3).splitlines() if z.strip())==
                   ("ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)") and
               home()==x and sh("pidof",APP,timeout=2)==str(pid))
        now=clock()
        if now>=until:return False
        if valid:
            if first is None:first=now
            elif .30<=now-first<=6:return True
            elif now-first>6:first=now
        else:first=None
        sleep(.45)
    return False

def run(tv,vod,proof,controls,report,*,scope,apk_sha,helper_sha,media_source,base_mp4,deadline,version,
        staged_same_job,verify_once_signed):
    """Only explicit v-new stock ARM64 scope. The standard tester owns installation/retirement."""
    ci=tv["REPORT"]
    identity=ci.load()
    row=identity.get("tests",{}).get(ABI,{})
    need(scope==SCOPE and staged_same_job is True and verify_once_signed is True and only_loopback()
         and type(version) is int and identity.get("v")==version and identity.get("identity")==ci.who
         and ci.who["attempt"]=="1" and set(identity["tests"])=={ABI} and identity["phase"]=="ANDROID_READY"
         and row.get("install")=="VERIFIED" and row.get("apk_sha256")==apk_sha and row.get("cases",{}).get(CASE)=="STARTED"
         and type(apk_sha) is str and SHA.fullmatch(apk_sha) and type(helper_sha) is str and SHA.fullmatch(helper_sha)
         and callable(controls) and callable(report) and type(deadline) is float and math.isfinite(deadline)
         and 285<=deadline-time.monotonic()<=1120,"P05_STOCK_SCOPE")
    sh=tv["shell"]
    need(tuple(sh("getprop",name,timeout=3) for name in ("ro.build.version.sdk","ro.kernel.qemu",
         "ro.dalvik.vm.native.bridge","sys.boot_completed"))==("30","1","libndk_translation.so","1"),
         "P05_API30_ARM64_TRANSLATED_REQUIRED")
    listing=sh("pm","list","instrumentation",HELPER,timeout=3)
    need(listing in (f"instrumentation:{INSTRUMENT} (target={HELPER})",
                     f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})"),
         "P05_HELPER_SELF_TARGET")
    uid,huid=user_uid(sh,APP),user_uid(sh,HELPER)
    need(uid is not None and huid is not None and uid!=huid and installed(sh,APP)==apk_sha
         and installed(sh,HELPER)==helper_sha,"P05_INSTALLED_IDENTITY")
    base=Path(media_source)
    fmt=load(base/"tv-ci-format-pair.py",FORMAT)
    release=load(base/"v06-profile/session-release.py",SESSION)
    codec=load(base/"tv-ci-vod-codec.py",CODEC)
    engine=load(base/"tv-ci-av1-engine-ab.py",ENGINE)
    seen=[]
    owner=None
    legacy_end=False
    def on_phase(code):
        nonlocal legacy_end
        need(not legacy_end and len(seen)<len(STEPS) and code==STEPS[len(seen)]
             and time.monotonic()<deadline,"P05_UNEXPECTED_PHASE")
        if code=="NORMAL_BACK_AND_RELEASE":
            legacy_end=True
            return
        seen.append(code)
        report(code)
    def frames(io,_codec, emit,_note,**_ignored):
        nonlocal owner
        need(_codec is codec and owner is None and "ACTUAL_FORMAT_ENGINE_WITNESSED" in seen,
             "P05_OWNED_ACTUAL_MPV_MISSING")
        owner=io.pid
        # Installed hashes are already proved by the staging path; the scoped
        # PID gate stays cheap around the 36s film, to avoid consuming phase A.
        verify=lambda:sh("pidof",APP,timeout=2)==str(io.pid)
        try:
            need(sample_pair(io,sh,codec,check_identity=verify,owner_uid=uid),"P05_COMPOSITOR_UNWITNESSED")
        except ValueError as exc:
            # After the first visual path is finished, and only when there
            # is a same playing episode still available. No second capture.
            if str(exc) in FAILURES or str(exc) in ("P05_COMPOSITOR_UNWITNESSED","P05_PHASE_CLOCK_OR_SESSION_UNWITNESSED"):
                detail=info_after_visual_refusal(io,sh,codec,verify,uid)
                if detail is not None:print("P05_NONCREDIT_NORMAL_PLAYER_INFO",detail,flush=True)
            raise
        need(engine["active"]("MPV",io.view,io.sample,codec["same"],tv["require"]),
             "P05_POST_CAPTURE_ENGINE_UNWITNESSED")
        for code in ("EARLY_GRID_AND_PLAYING_WITNESSED","LATE_GRID_AND_PROGRESS_WITNESSED"):
            emit(code)
    inner=fmt["run"]
    inner.__globals__["frames"]=frames
    inner.__globals__["catalog"]=tail_catalog(fmt["catalog"])
    route=runpy.run_path(str(HERE/"render-route.py"))
    def stock_settings(tv,vod,_engine,controls,case,mode,report):
        need(case==CASE and mode=="MPV","P05_RENDER_FORMAT_SCOPE")
        need(route["setup"](tv,vod,controls,report,min(deadline-148.,time.monotonic()+106.)) is True,
             "P05_RENDER_SETTINGS_UNWITNESSED")
    inner.__globals__["setting_preflight"]=stock_settings
    # Keep an independent hold for the stronger V06-era retirement proof.
    ok=inner(tv,vod,proof,codec,engine,CASE,base_mp4,controls,on_phase,lambda _:None,
             deadline=deadline-15,version=version,fixtures=base/"fixtures")
    need(ok is True and legacy_end and owner is not None and
         strict_release(tv,vod,release,owner,min(deadline,time.monotonic()+13.)),
         "P05_EXACT_PLAYER_RELEASE_UNWITNESSED")
    report("NORMAL_BACK_AND_RELEASE")
    return True
