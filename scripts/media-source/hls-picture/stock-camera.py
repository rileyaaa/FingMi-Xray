"""One stock, already package-admitted HLS Android guest. No input, writes, helper or raw output."""
from hashlib import sha256
from pathlib import Path
import os
import re
import runpy
import selectors
import socket
import subprocess
import time

D=Path(__file__).resolve().parent
H=runpy.run_path(str(D/"composed-proof.py"))
BG=runpy.run_path(str(H["COMMON"]/"tv-ci-background.py"))
PKG="com.fongmi.android.tv"
P=H["FOCUS"]
CAP=2_000_000

def dimensions(out):
    if type(out)is not str or len(out)>180:return None
    r=re.fullmatch(r"Physical size: ([1-9]\d{2,3})x([1-9]\d{2,3})(?:\nOverride size: ([1-9]\d{2,3})x([1-9]\d{2,3}))?",out)
    if r is None:return None
    w,h=sorted(map(int,r.groups()[-2:] if r[3] is not None else r.groups()[:2]),reverse=True)
    return (w,h) if 320<=w<=1920 and 180<=h<w and w*h<=2_500_000 else None

def capture(exe,limit,clock):
    H["stop"](type(exe) is not str and isinstance(exe,Path) and exe.is_absolute()
        and exe.name=="adb" and exe.parent.name=="platform-tools" and exe.is_file() and not exe.is_symlink(),
        "HLS_PICTURE_ADB_SCOPE")
    begin=clock()
    limit=min(limit,begin+1.8)
    out=bytearray()
    with subprocess.Popen([str(exe),"-s","emulator-5554","exec-out","screencap","-p"],
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as child:
        try:
            with selectors.DefaultSelector() as reader:
                reader.register(child.stdout,selectors.EVENT_READ)
                while True:
                    remains=limit-clock()
                    H["stop"](remains>.01 and reader.select(remains),"HLS_PICTURE_CAP_TIMEOUT")
                    x=os.read(child.stdout.fileno(),min(65536,CAP+1-len(out)))
                    if not x:break
                    out.extend(x); H["stop"](len(out)<=CAP,"HLS_PICTURE_CAP_SIZE")
            remains=limit-clock()
            H["stop"](remains>.01 and child.wait(timeout=remains)==0 and clock()<limit,
                       "HLS_PICTURE_CAP_TIMEOUT")
            return H["Frame"](begin,clock(),bytes(out))
        finally:
            if child.poll() is None:
                child.kill(); child.wait(timeout=.7)

def observe(tv,reader,delivery,*,pin,deadline,exe,clock=time.monotonic,sleep=time.sleep,
            snap=capture,interfaces=socket.if_nameindex):
    check=H["stop"]; sh=tv["shell"]
    if (type(pin)is not str or H["PIN"].fullmatch(pin) is None or
        tv["PKG"]!=PKG or {n for _,n in interfaces()}!={"lo"} or deadline-clock()<43):
        return "HLS_PICTURE_ADMISSION_NOT_WITNESSED"
    try:
        # This is before any capture, but after still-owned stock VIEW, hash
        # and adaptive body/position checks in the parent HLS-only runner.
        dims=dimensions(sh("wm","size",timeout=3))
        check(dims is not None,"HLS_PICTURE_DISPLAY")
        original=None
        tries=0
        def own(window_limit):
            if clock()>=window_limit-.4:return None
            def call(*args):
                left=window_limit-clock()
                check(left>.04,"HLS_PICTURE_WINDOW_TIMEOUT")
                return sh(*args,timeout=min(1.,left))
            pid=call("pidof",PKG)
            w=BG["window_owner"](call("dumpsys","window","displays"))
            a,hist=BG["activity_records"](call("dumpsys","activity","activities"))
            check(type(pid)is str and re.fullmatch(r"[1-9]\d{0,8}",pid) is not None and w is not None and w[1]==P
                  and a is not None and a.component==P and hist.count(a)==1,"HLS_PICTURE_WINDOW")
            return (int(pid),w[0],a.token,a.task)
        def current(until):
            nonlocal original
            before=own(until)
            if before is None:return None
            t=reader(timeout=max(.05,min(1.1,until-clock())))
            stamped=clock()
            after=own(until)
            check(before==after,"HLS_PICTURE_WINDOW")
            if (t.title!="TITLE_MATCH" or t.status!="PLAYING" or t.speed!=1. or t.active is not True or t.owner is None
                or t.owner[0]!=before[0] or t.owner[2]!=0 or type(t.record_tag)is not str):
                raise H["Refused"]("HLS_PICTURE_SESSION")
            x=H["Reading"](pin,before[3],before[2],before[1],P,t.owner[0],t.owner[1],
                          sha256(t.record_tag.encode()).hexdigest(),H["TITLE"],stamped,t.updated,t.position,True,dims)
            o=H["owner"](x);check(o is not None,"HLS_PICTURE_SESSION")
            if original is None:original=o
            check(o==original,"HLS_PICTURE_OWNER")
            return x
        results=[]
        for tag in ("FIRST","SECOND"):
            end=min(deadline-6.,clock()+(24. if tag=="FIRST" else 45.))
            lower,upper=H["EPOCHS"][tag]
            proved=None
            while clock()<end-3.5 and tries<100:
                tries+=1
                first=current(end)
                if first is None:break
                if first.position>upper-2300:break
                if first.position<lower:
                    sleep(.42);continue
                hits=frozenset(delivery())
                if "/index.m3u8" not in hits or f"/s{first.position//8000:02d}.ts" not in hits:
                    sleep(.32);continue
                frame=snap(exe,min(end-2.,clock()+1.8),clock)
                # The after capture MediaSession and WMS must still be the
                # same target and report a genuinely new published position.
                while clock()<min(end,first.at+3.5):
                    after=current(min(end,first.at+3.5))
                    if after is None:break
                    if after.published>first.published:
                        proved=H["phase"](first,frame,after,tag,frozenset(delivery()))
                        break
                    sleep(.12)
                del frame
                check(proved is not None,"HLS_PICTURE_CLOCK")
                break
            check(proved is not None,"HLS_PICTURE_"+tag+"_NOT_WITNESSED")
            results.append(proved)
        return H["complete_pair"](*results)
    except (OSError,subprocess.TimeoutExpired,ValueError,tv["Stop"]) as exc:
        s=str(exc)
        return s if type(exc)is H["Refused"] and re.fullmatch(r"HLS_PICTURE_[A-Z0-9_]{1,45}",s) else "HLS_PICTURE_READ_UNWITNESSED"
