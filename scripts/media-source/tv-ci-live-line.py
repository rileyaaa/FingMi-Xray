"""Exercise a user-requested alternative on the same synthetic TV station."""
from contextlib import contextmanager
import http.server
import math
import socket
import subprocess
import threading
import time

PLAYLIST="/live.m3u"
PRIMARY="/atlas-line-one.mp4"
ALTERNATE="/atlas-line-two.mp4"
LINE_REFUSALS=frozenset(("LIVE_LINE_WRONG_WINDOW","LIVE_LINE_PANEL_UNWITNESSED","LIVE_LINE_CHIP_UNWITNESSED",
    "LIVE_LINE_ALIAS_UNWITNESSED","LIVE_LINE_TEXT_NOT_AVAILABLE","LIVE_LINE_ALIAS_MISMATCH",
    "LIVE_LINE_CHIP_NOT_ENABLED","LIVE_LINE_CHIP_ACTION_UNAVAILABLE","LIVE_LINE_CHIP_OUTSIDE_CONTROL_BOUNDS","LIVE_LINE_SNAPSHOT_UNSTABLE","LIVE_LINE_DPAD_FOCUS_UNWITNESSED","LIVE_LINE_ACTION_REFUSED","LIVE_LINE_MENU_KEY_REFUSED",
    "LIVE_LINE_SURFACE_NOT_WITNESSED",
    "LIVE_LINE_REMOTE_SURFACE_UNWITNESSED", "LIVE_LINE_REMOTE_FOCUS_CHANGED", "LIVE_LINE_REMOTE_TAB_REFUSED", "LIVE_LINE_REMOTE_LONG_OK_REFUSED", "LIVE_LINE_REMOTE_FOCUS_UNWITNESSED", "LIVE_LINE_REMOTE_UNAVAILABLE"))
LABELS=("Atlas Primary", "Atlas Alternate")
TITLE="Fixture0"
PATHS=(PLAYLIST,PRIMARY,ALTERNATE)


def make_alternate():
    data=subprocess.check_output(("ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
        "color=c=blue:s=96x64:r=8:d=45","-c:v","libx264","-threads","1","-pix_fmt","yuv420p",
        "-movflags","frag_keyframe+empty_moov","-f","mp4","pipe:1"),stderr=subprocess.DEVNULL,timeout=16)
    if not 8<len(data)<=1048576 or data[4:8]!=b"ftyp":raise ValueError("LINE_FIXTURE_SCOPE")
    return data


class Fixture:
    def __init__(self, port, first, second):
        if (type(port) is not int or not 1024<=port<=65535 or first==second or
            any(type(c) is not bytes or not 8<len(c)<=1048576 or c[4:8]!=b"ftyp" for c in (first,second))):
            raise ValueError("LINE_FIXTURE_SCOPE")
        origin=f"http://127.0.0.1:{port}"
        playlist=(f'#EXTM3U\n#EXTINF:-1 tvg-chno="1" group-title="Atlas",{TITLE}\n'
                  f'{origin}{PRIMARY}${LABELS[0]}\n{origin}{ALTERNATE}${LABELS[1]}\n').encode("ascii")
        self.data={PLAYLIST:playlist,PRIMARY:first,ALTERNATE:second}

    def route(self,path):
        if path in PATHS:
            choice=path!=PLAYLIST
            return path,("video/mp4" if choice else "audio/x-mpegurl"),self.data[path],choice
        return None


class Lines:
    def __init__(self, bodies, *, clock=time.monotonic):
        self.clock=clock
        self.length={path:len(bodies[path]) for path in PATHS}
        self.lock=threading.Lock()
        self.started={}
        self.spans={}
        self.bad=set()
        self.fence=None

    def start_catalog(self,path,at):
        if path in self.length:
            with self.lock:self.started[path]=min(at,self.started.get(path,at))

    def start_media(self,path,at):
        return None

    def complete(self,path,at):
        return None

    def complete_media_file(self,path,at):
        self.complete_span(path,at,0,self.length[path],self.length[path])

    def complete_span(self,path,at,start,end,size):
        with self.lock:
            if (path not in self.started or path in self.bad or size!=self.length.get(path)
                    or not 0<=start<end<=size or at<self.started[path]):
                self.bad.add(path)
                return
            found=[]
            for lo,hi in sorted((*self.spans.get(path,()),(start,end))):
                if found and lo<=found[-1][1]:found[-1]=(found[-1][0],max(found[-1][1],hi))
                else:found.append((lo,hi))
            if len(found)>48:self.bad.add(path)
            else:self.spans[path]=tuple(found)

    def arm(self):
        with self.lock:
            if self.fence is not None or ALTERNATE in self.started:
                raise ValueError("LINE_ALREADY_REQUESTED")
            self.fence=self.clock()

    def full(self,path):
        with self.lock:
            return (path in self.started and path not in self.bad and
                    self.spans.get(path)==((0,self.length[path]),))

    def summary(self,after=None):
        with self.lock:
            if self.fence is None or ALTERNATE in self.bad:return "LINE_EVIDENCE_INVALID"
            start=self.started.get(ALTERNATE)
            if start is None:return "LINE_NEW_GET_MISSING"
            if start<=self.fence or (after is not None and start<=after):return "LINE_GET_PREDATES_ACTION"
            if self.spans.get(ALTERNATE)!=((0,self.length[ALTERNATE]),):return "LINE_NEW_BODY_INCOMPLETE"
            return "LINE_NEW_COMPLETE_BODY"


@contextmanager
def server(tv,vod,first,second):
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as host:
        host.fixture=Fixture(host.server_port,first,second)
        host.journal=Lines(host.fixture.data)
        class Hits:
            def __contains__(self,item):
                return host.journal.full(item) if item in PATHS else False
        host.hits=Hits()
        port=f"tcp:{host.server_port}"
        adb,req=tv["adb"],tv["require"]
        def mappings():
            return [row[-1] for line in adb("reverse","--list",timeout=5).splitlines()
                    if len(row:=line.split())>=2 and row[-2]==port]
        req(mappings()==[],"LINE_REVERSE_PREEXISTING")
        try:
            adb("reverse","--no-rebind",port,port,timeout=5)
            req(mappings()==[port],"LINE_REVERSE_UNWITNESSED")
            worker=threading.Thread(target=host.serve_forever,kwargs={"poll_interval":0.1},daemon=True)
            worker.start()
            try:yield f"http://127.0.0.1:{host.server_port}",host
            finally:
                host.shutdown()
                worker.join(timeout=2)
        finally:
            current=mappings()
            if current==[port]:
                adb("reverse","--remove",port,timeout=5,check=False)
                req(not mappings(),"LINE_REVERSE_NOT_REMOVED")
            else:
                req(not current,"LINE_REVERSE_OWNER_CHANGED")


def click_latest(before,after,guest_ms):
    """Latest possible host timestamp of the real press; no post-menu guessing."""
    if (type(guest_ms) is not int or guest_ms<=0 or
        any(not isinstance(t,tuple) or len(t)!=3 or
            any(type(x) not in (int,float) or not math.isfinite(x) or x<=0 for x in t)
            for t in (before,after))):
        return None
    click=guest_ms/1000
    if not (0<=before[1]-before[0]<=0.22 and 0<=after[1]-after[0]<=0.22 and
            0<=after[0]-before[1]<=10 and before[2]<=click<=after[2]+0.010):
        return None
    low=max(before[0]-before[2]-0.012,after[0]-after[2]-0.012)
    high=min(before[1]-before[2]+0.002,after[1]-after[2]+0.002)
    if 0<=high-low<=0.15:return click+high
    return None


def await_clear(wait,controls,own,reason):
    """Normal Live info and control overlays may take five seconds to hide."""
    def clear():
        own()
        state=controls("LIVE_EXIT_READY",timeout=5)
        own()
        return bool(state)
    return wait(clear,reason,10)


def action_failure(result):
    code=getattr(result,"reason",None)
    return ("LINE_CONTROL_"+code) if code in LINE_REFUSALS else "LINE_CONTROL_NOT_ACTIVATED"


def open_owned_controls(tv,own):
    # One ordinary remote long OK; no trusted witness from key exit status.
    # The separate helper must now observe an already-open exact control row
    # and must not repair it with another Menu or a touch event.
    own()
    call=tv["shell"]("input","dpad","keyevent","--longpress","KEYCODE_DPAD_CENTER",
                     timeout=5,check=False)
    tv["require"](call.returncode==0 and not call.stdout.strip(),"LINE_LONG_OK_NOT_ACKNOWLEDGED")
    own()


def exercise(tv,vod,numeric,guide,controls,origin,host,report,note,*,deadline,clock,dpad=False,open_by_long_ok=False,focus_long_ok=False):
    req,wait,shell=tv["require"],tv["wait"],tv["shell"]
    req(not focus_long_ok or (open_by_long_ok is True and dpad is True),"LINE_WRONG_SCOPE")
    journal=host.journal
    tv["select_playlist"](origin,host)
    window=wait(lambda:guide["live_owner"](tv),"LINE_OWNER_UNWITNESSED",8)
    pid=str(window[0])
    def own():
        req(guide["live_owner"](tv)==window,"LINE_OWNER_CHANGED")
    def witnesses(progress,path):
        own()
        media=tv["d07_session"]()
        own()
        return journal.full(path) and progress.witnessed(media,clock())
    first=tv["D07Progress"]("0")
    wait(lambda:witnesses(first,PRIMARY),"LINE_INITIAL_NOT_PLAYING",25)
    req(journal.full(PLAYLIST) and not journal.full(ALTERNATE),"LINE_INITIAL_WRONG_BODY")
    report("LINE_PRIMARY_SAME_STATION_PLAYING")
    await_clear(wait,controls,own,"LINE_PLAYER_SURFACE_UNWITNESSED")
    try:journal.arm()
    except ValueError:raise tv["Stop"]("LINE_ALREADY_REQUESTED") from None
    own()
    if open_by_long_ok and not focus_long_ok:open_owned_controls(tv,own)
    # Only the witnessed line activation timestamp qualifies a GET, never
    # the normal long OK or TAB. The optional combined helper has the same
    # outer calibration/timeout and an internal input deadline.
    calibrate=lambda:numeric["clock_read"](shell,clock)
    before=calibrate()
    req(before is not None,"LINE_ACTION_CLOCK_UNWITNESSED")
    if focus_long_ok:own()
    action=controls("LIVE_LINE_SELECT_REMOTE" if focus_long_ok else
                    "LIVE_LINE_SELECT_OPEN" if open_by_long_ok else
                    "LIVE_LINE_SELECT_DPAD" if dpad else "LIVE_LINE_SELECT",timeout=9)
    req(action and type(getattr(action,"guest_ms",None)) is int,action_failure(action))
    after=calibrate()
    own()
    edge=click_latest(before,after,action.guest_ms)
    req(edge is not None,"LINE_ACTION_CLOCK_UNWITNESSED")
    report("LINE_EXACT_CONTROL_ACTIVATED")
    latest=tv["D07Progress"]("0")
    try:
        wait(lambda:journal.summary(edge)=="LINE_NEW_COMPLETE_BODY" and witnesses(latest,ALTERNATE),
             "LINE_ALTERNATE_NOT_PLAYING",16)
    except tv["Stop"]:
        note(journal.summary(edge))
        raise
    report("LINE_ALTERNATE_NEW_BODY_AND_SAME_STATION_PLAYING")
    await_clear(wait,controls,own,"LINE_ALTERNATE_SURFACE_UNWITNESSED")
    if open_by_long_ok and not focus_long_ok:open_owned_controls(tv,own)
    if focus_long_ok:own()
    label=controls("LIVE_LINE_READ_REMOTE" if focus_long_ok else
                   "LIVE_LINE_READ_OPEN" if open_by_long_ok else
                   "LIVE_LINE_READ_DPAD" if dpad else "LIVE_LINE_READ",timeout=9)
    req(label,"LINE_ALTERNATE_LABEL_NOT_READ" if getattr(label,"reason",None) not in LINE_REFUSALS else
        "LINE_ALTERNATE_"+label.reason)
    own()
    report("LINE_EXACT_ALTERNATE_LABEL")
    numeric["exit_without_overlay"](tv,controls,pid,deadline=deadline,clock=clock,station="0")
    report("LINE_NORMAL_EXIT")
    return True


def run(tv,vod,numeric,guide,first,alt,controls,report,note,*,deadline,version,clock=time.monotonic,dpad=False,open_by_long_ok=False,focus_long_ok=False):
    req,receipt=tv["require"],tv.get("REPORT")
    req((not dpad or version in (32,35,37,38,40)) and (not open_by_long_ok or (dpad is True and version in (37,38,40))) and receipt is not None and callable(controls) and {name for _,name in socket.if_nameindex()}=={"lo"},
        "LINE_WRONG_SCOPE")
    req(type(focus_long_ok) is bool and (not focus_long_ok or
        (version in (38,40) and open_by_long_ok is True and dpad is True)),"LINE_WRONG_SCOPE")
    req(version!=40 or focus_long_ok is True,"LINE_WRONG_SCOPE")
    req(type(deadline) is float and 125<=deadline-clock()<=200,"LINE_BUDGET")
    state=receipt.load()
    tv_arm=state["tests"].get("arm64-v8a",{})
    req(state["v"]==version and state["identity"]==receipt.who and receipt.who["attempt"]=="1"
        and state["phase"]=="ANDROID_READY" and tv_arm.get("install")=="VERIFIED"
        and tv_arm.get("cases",{}).get("L04_LINES")=="STARTED","LINE_WRONG_SCOPE")
    with server(tv,vod,first,alt) as (origin,host):
        return exercise(tv,vod,numeric,guide,controls,origin,host,report,note,deadline=deadline,clock=clock,dpad=dpad,open_by_long_ok=open_by_long_ok,focus_long_ok=focus_long_ok)
