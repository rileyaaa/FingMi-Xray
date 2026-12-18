"""One normal remote numeric tune on an isolated Android TV acceptance guest."""
from contextlib import contextmanager
import http.server
import re
import socket
import subprocess
import threading
import time

PATHS=("/clip0.mp4","/clip1.mp4","/live.m3u")
PREFIX="INSTRUMENTATION_STATUS: probe=TV_NUMERIC_PRIVATE;"
END=("INSTRUMENTATION_STATUS_CODE: 1","INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1")
NUMERIC="org.fingmi593.wholeproof/.WholeProof"
AUTOMATIC_LIMIT=1.80  # Conservative: prove before first digit's 2s deadline.


def make_target():
    out=subprocess.check_output(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
        "color=c=blue:s=96x64:r=8:d=12","-c:v","libx264","-threads","1","-pix_fmt","yuv420p",
        "-movflags","+empty_moov+frag_keyframe","-f","mp4","pipe:1"],timeout=16)
    if not 8<len(out)<=1024**2 or out[4:8]!=b"ftyp":
        raise ValueError("NUMERIC_FIXTURE_UNVERIFIED")
    return out


def body(port, first, target):
    if (type(port) is not int or not 1024<=port<=65535 or first==target or
            not all(type(x) is bytes and 8<len(x)<=6*1024**2 and x[4:8]==b"ftyp" for x in (first,target))):
        raise ValueError("NUMERIC_FIXTURE_UNVERIFIED")
    u=f"http://127.0.0.1:{port}"
    return {PATHS[0]:first,PATHS[1]:target,PATHS[2]:(
        f'#EXTM3U\n#EXTINF:-1 tvg-chno="1" group-title="Atlas",Fixture0\n{u}{PATHS[0]}\n'
        f'#EXTINF:-1 tvg-chno="12" group-title="Atlas",Fixture1\n{u}{PATHS[1]}\n').encode("ascii")}


class Journal:
    """Only exact byte-backed scope; partial or pre-OK response cannot satisfy it."""
    def __init__(self):
        self._lock=threading.Lock()
        self._first={}
        self._full=set()
        self.lengths={}

    def accept(self,path,started):
        if path not in PATHS:return
        with self._lock:
            self._first[path]=min(started,self._first.get(path,started))

    def delivered(self,path,start,end):
        if path in self.lengths and start==0 and end+1==self.lengths[path]:
            with self._lock:self._full.add(path)

    def initial_media(self):
        with self._lock:return PATHS[0] in self._first and PATHS[2] in self._first and PATHS[2] in self._full

    def target(self):
        with self._lock:return self._first.get(PATHS[1]),PATHS[1] in self._full


@contextmanager
def server(tv,first,target):
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),tv["Clip"]) as h:
        jot=Journal()
        h.files=body(h.server_port,first,target)
        jot.lengths={name:len(value) for name,value in h.files.items()}
        h.hits=set()
        h.d07_requests=jot
        h.on_body_sent=jot.delivered
        port=f"tcp:{h.server_port}"
        tv["adb"]("reverse","--no-rebind",port,port,timeout=5)
        thread=threading.Thread(target=h.serve_forever,daemon=True)
        try:
            thread.start()
            yield f"http://127.0.0.1:{h.server_port}",h,jot
        finally:
            if thread.is_alive():
                h.shutdown()
                thread.join(timeout=4)
            tv["adb"]("reverse","--remove",port,timeout=5)


def clock_read(shell,clock):
    before=clock()
    raw=shell("cat","/proc/uptime",timeout=1)
    after=clock()
    m=re.fullmatch(r"([0-9]{1,9})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}",raw) if isinstance(raw,str) else None
    if m is None or not 0<=after-before<=0.22:return None
    guest=int(m[1])+int(m[2])/100
    # /proc/uptime is hundredth-second rounded down and read somewhere
    # inside this measured host command interval.
    return before,after,guest


def private_trip(reply):
    if getattr(reply,"returncode",None)!=0:return None
    raw=getattr(reply,"stdout",None)
    if not isinstance(raw,str) or not 0<len(raw)<=512:return None
    lines=raw.splitlines()
    if len(lines)!=4 or tuple(lines[1:])!=END or not lines[0].startswith(PREFIX):return None
    m=re.fullmatch(r"([1-9][0-9]{0,11}),([1-9][0-9]{0,11}),([1-9][0-9]{0,11})",lines[0][len(PREFIX):])
    if not m:return None
    ticks=tuple(int(t)/1000 for t in m.groups())
    return ticks if ticks[0]<=ticks[1]<=ticks[2] and ticks[2]-ticks[0]<=1.25 else None


def qualifies(before,after,trip,received,whole):
    if not before or not after or not trip or before[1]>after[0] or after[1]-before[0]>8:
        return "NUMERIC_CLOCK_UNWITNESSED"
    first,up_sent,ack=trip
    if not before[2]<=first<=up_sent<=ack<=after[2]+0.010:
        return "NUMERIC_CLOCK_UNWITNESSED"
    lo=max(before[0]-before[2]-0.012,after[0]-after[2]-0.012)
    hi=min(before[1]-before[2]+0.002,after[1]-after[2]+0.002)
    if lo>hi or hi-lo>0.15:return "NUMERIC_CLOCK_UNWITNESSED"
    if received is None:return "NUMERIC_TARGET_BODY_UNWITNESSED"
    # An early automatic/manual request must not masquerade as the short OK.
    # LiveInput confirms on ACTION_UP, so a request after DOWN alone is not enough.
    if received<hi+up_sent:return "NUMERIC_REQUEST_MAY_PREDATE_OK"
    if received>=lo+first+AUTOMATIC_LIMIT:return "NUMERIC_AUTO_WINDOW_NOT_EXCLUDED"
    if not whole:return "NUMERIC_TARGET_BODY_UNWITNESSED"
    return "NUMERIC_BODY_AFTER_OK"


def run(tv,first,target,report,*,abi,helper,deadline,clock=time.monotonic):
    req,wait,shell=tv["require"],tv["wait"],tv["shell"]
    receipt=tv.get("REPORT")
    req(abi=="arm64-v8a" and callable(helper) and {n for _,n in socket.if_nameindex()}=={"lo"} and
        receipt is not None,"NUMERIC_SCOPE")
    # The isolated child intentionally gets no GitHub job environment.
    # The parent passes the exact run identity through the existing CLI,
    # and Receipt.load verifies that tuple on the same checkpoint.
    job=receipt.load()
    row=job["tests"].get(abi,{})
    req(job["identity"]==receipt.who and receipt.who["attempt"]=="1" and
        job["v"] in (tv["CI"]["STOCK_REMOTE_VERSION"],tv["CI"]["NAVIGATION_VERSION"]) and job["phase"]=="ANDROID_READY" and
        row.get("install")=="VERIFIED" and row["cases"].get("L05_NUMBER")=="STARTED","NUMERIC_SCOPE")
    with server(tv,first,target) as (origin,catalog,journal):
        tv["select_playlist"](origin,catalog)
        tv["d07_initial"](abi,catalog)
        pid=shell("pidof",tv["PKG"],timeout=3)
        req(re.fullmatch(r"[1-9][0-9]{0,9}",pid) is not None,"NUMERIC_OWNER_UNWITNESSED")
        def owned():
            return tv["focus"]("LiveActivity") and shell("pidof",tv["PKG"],timeout=3)==pid
        req(owned() and journal.target()==(None,False),"NUMERIC_TARGET_ALREADY_USED")
        report("NUMERIC_ORIGINAL_STATION_PLAYING")
        before=clock_read(shell,clock)
        req(before is not None and clock()+18<=deadline and owned(),"NUMERIC_CLOCK_UNWITNESSED")
        # The checkout-pinned helper context is installed and verified by the
        # caller. This one command issues 1, 2, one short OK and no other input.
        reply=shell("am","instrument","-w","-r","-e","mode","NUMERIC_12",NUMERIC,check=False,timeout=6)
        trip=private_trip(reply)
        after=clock_read(shell,clock)
        req(trip is not None and owned(),"NUMERIC_SHORT_OK_UNWITNESSED")
        report("NUMERIC_EXACT_UI_SHORT_OK")
        wait(lambda:journal.target()[0] is not None and journal.target()[1],"NUMERIC_TARGET_BODY_UNWITNESSED",5)
        edge,whole=journal.target()
        timing=qualifies(before,after,trip,edge,whole)
        req(timing=="NUMERIC_BODY_AFTER_OK",timing)
        report(timing)
        progress=tv["D07Progress"]("1")
        def same():
            req(owned(),"NUMERIC_OWNER_CHANGED")
            sample=tv["d07_session"]()
            req(owned(),"NUMERIC_OWNER_CHANGED")
            return progress.witnessed(sample,clock())
        wait(same,"NUMERIC_TARGET_CLOCK_UNWITNESSED",8)
        report("NUMERIC_TARGET_PLAYING_ADVANCING")
        tv["key"]("BACK")
        wait(lambda:tv["focus"]("HomeActivity") and shell("pidof",tv["PKG"],timeout=3)==pid
             and tv["media_state"]()[0]!=3,"NUMERIC_NORMAL_EXIT_UNWITNESSED",8)
        report("NUMERIC_NORMAL_EXIT")
    return True
