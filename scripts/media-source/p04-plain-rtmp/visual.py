"""Fixed optical evidence candidate; no UI key, APK, device creation or raw output."""
import math, os, re, subprocess, time
from dataclasses import dataclass
from pathlib import Path

EARLY,LATE="GRID_PHASE_EARLY","GRID_PHASE_LATE"
WINDOW_MODES=(EARLY,LATE)
PATTERNS=("1010011011010011","1100100100101011")
WINDOWS=((EARLY,2_000_000,12_700_000),(LATE,15_400_000,26_400_000))
SYNTHETIC_APP="com.fongmi.android.tv"
EXPECTED="Atlas Episode Two"
SHOW="Atlas Series 593"
CONTROL_CLOCKS=frozenset(("GRID_NOT_WITNESSED","GRID_CAPTURE_UNAVAILABLE","GRID_ALTERNATE_PHASE","GRID_OWNER_UNWITNESSED"))

def need(ok, code):
    if not ok:raise ValueError(code)

def pgm(which):
    pattern=PATTERNS[which]
    rows=b"".join(b"".join(bytes([228 if pattern[k+4*r]=="1" else 25])*80 for k in range(4))*45 for r in range(4))
    return b"P5\n320 180\n255\n"+rows

def make(work):
    need(isinstance(work,Path) and work==work.resolve() and
         work.is_dir(),"P04_VISUAL_SCRATCH")
    dst=work/"atlas.flv";first=work/"early.pgm";second=work/"late.pgm"
    need(all(not os.path.lexists(p) for p in (dst,first,second)),"P04_VISUAL_SCRATCH")
    for n,where in enumerate((first,second)):
        with where.open("xb") as f:f.write(pgm(n))
    r=subprocess.run(["/usr/bin/ffmpeg","-nostdin","-hide_banner","-loglevel","error","-n",
      "-loop","1","-framerate","12","-t","14","-i",str(first),
      "-loop","1","-framerate","12","-t","22","-i",str(second),
      "-f","lavfi","-i","sine=f=445:r=48000:d=36","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[g]",
      "-map","[g]","-map","2:a:0","-t","36","-c:v","libx264","-preset","ultrafast",
      "-pix_fmt","yuv420p","-g","12","-c:a","aac","-threads","1","-f","flv",str(dst)],
      stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
      timeout=18,check=False)
    need(r.returncode==0 and dst.is_file() and dst.resolve()==dst and
         32_000<=dst.stat().st_size<=2_000_000 and dst.read_bytes()[:3]==b"FLV","P04_VISUAL_AUTHORED_MEDIA")
    return dst

def active_record(raw,vod,proof,transport,pid):
    if type(raw) is not str or len(raw)>65536:return None
    why=transport["reason"](raw,vod,proof,EXPECTED,pid)
    if why not in ("SAME_EPISODE_SAMPLE","MULTIPLE_PUBLICATION_FIELDS_MISSING"):return None
    found=proof["parse"](raw,SHOW)
    if why=="MULTIPLE_PUBLICATION_FIELDS_MISSING":
        # Only the ordinary API30/Media3 legacy LIVE representation:
        # PLAYING, existing timestamp, numeric -1 position, numeric zero rate.
        # Do not treat a malformed, absent or duplicated field as this mode.
        pkgs=list(proof["PACKAGE_LINE"].finditer(raw))
        at,=(i for i,p in enumerate(pkgs) if p[1].strip()==SYNTHETIC_APP)
        actual=raw[pkgs[at].end():pkgs[at+1].start() if at+1<len(pkgs) else len(raw)]
        record,=proof["STATE_LINE"].findall(actual)
        speed=proof["RATE_FIELD"].findall(record)
        p=proof["POSITION"].match(record)
        if not(p is not None and int(p[4])==-1 and
               len(speed)==1 and re.fullmatch(r"0(?:[.]0+)?",speed[0].strip()) and
               found.updated is not None and found.position is found.speed is None):
            return None
    # Both samples and all intervening owned screens must stay this exact
    # PID/UID/user and unique session, kept only in process memory.
    return found.owner,found.record_tag

@dataclass(frozen=True)
class Phase:
    mode:str
    before:float
    after:float
    media_before:int
    media_after:int
    frames_before:int
    frames_after:int

def ordered(a,b,issued):
    return (type(a) is Phase and type(b) is Phase and (a.mode,b.mode)==(EARLY,LATE)
        and issued+1.6<=a.before<a.after<b.before<b.after<=issued+32.0
        and 0.08<=a.after-a.before<=4.5 and 0.08<=b.after-b.before<=4.5
        and b.before-a.after>=1.0
        and 2_000_000<=a.media_before<=a.media_after<=12_700_000
        and 15_400_000<=b.media_before<=b.media_after<=26_400_000
        and 24<=a.frames_before<=a.frames_after<b.frames_before<=b.frames_after<=460)

def read(tv,vod,proof,transport,owner,controls,writer,baseline,new_frames,issued,deadline,
         *,owner_record=None,clock=time.monotonic,sleep=time.sleep):
    """Read-only witness for a new optical fact; never substitute it for stock position."""
    need(all(math.isfinite(x) for x in (issued,deadline,clock())) and
         0<=clock()-issued<13 and issued+38<=deadline,"P04_VISUAL_TIME_ADMISSION")
    cut=issued+32.0
    pid=int(owner.pid);bound=owner_record;phases=[]
    total=0
    for mode,low,high in WINDOWS:
        attempts=0
        while True:
            previous=writer.sample()
            now=clock();total+=1
            need(total<=192 and now<cut,"P04_VISUAL_SAMPLING_UNWITNESSED")
            need(previous.connections in (("0A",),("01",)),"P04_VISUAL_ORIGIN_DETACHED")
            need(previous.micros<=high,"P04_VISUAL_PHASE_MISSED")
            if previous.micros<low or not new_frames(baseline,previous,issued,now):
                sleep(min(.17,cut-now));continue
            owner.verify(tv,"P04_VISUAL_PLAYER_OWNER")
            record=active_record(tv["shell"]("dumpsys","media_session",timeout=4),vod,proof,transport,pid)
            owner.verify(tv,"P04_VISUAL_PLAYER_OWNER")
            if record is None:
                # May transiently be BUFFERING, but never use it for a capture
                # or accept a changed record after first qualifying evidence.
                need(bound is None,"P04_VISUAL_SESSION_LOST")
                sleep(min(.17,max(0.,cut-clock())));continue
            need(bound is None or bound==record,"P04_VISUAL_SESSION_REPLACED")
            bound=record
            x=writer.sample();when=clock()
            need(x.connections==("01",) and x.phase=="STREAMING" and low<=x.micros<=high and
                 new_frames(baseline,x,issued,when) and when+1.<cut,"P04_VISUAL_PHASE_BEFORE")
            attempts+=1
            need(attempts<=4,"P04_VISUAL_CONTROL_BUDGET")
            result=controls(mode,timeout=min(4.,cut-when))
            later=clock();y=writer.sample()
            owner.verify(tv,"P04_VISUAL_PLAYER_OWNER")
            after=active_record(tv["shell"]("dumpsys","media_session",timeout=4),vod,proof,transport,pid)
            owner.verify(tv,"P04_VISUAL_PLAYER_OWNER")
            need(clock()<cut and after==bound and y.connections==("01",)
                 and y.phase=="STREAMING" and x.micros<=y.micros<=high and x.frame<=y.frame,
                 "P04_VISUAL_PHASE_AFTER")
            need(type(result.verified) is bool and type(result.reason) is str and
                 ((result.verified and result.reason=="VERIFIED") or
                  (not result.verified and result.reason in CONTROL_CLOCKS)),"P04_VISUAL_CONTROL_RECEIPT")
            if not result.verified:
                sleep(min(.25,max(0.,cut-clock())));continue
            phases.append(Phase(mode,when,later,x.micros,y.micros,x.frame,y.frame))
            break
    need(ordered(*phases,issued),"P04_VISUAL_PHASE_ORDER")
    need(clock()+10<deadline,"P04_VISUAL_EXIT_RESERVE")
    return True
