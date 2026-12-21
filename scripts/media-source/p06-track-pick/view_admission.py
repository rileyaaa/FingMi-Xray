"""Standalone proof of a normal VIEW admission; does not select or score tracks."""
from dataclasses import dataclass
from pathlib import Path
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from threading import Thread
import re
import runpy
import time

D=Path(__file__).resolve().parent
A=runpy.run_path(str(D/"asset.py"))
V=runpy.run_path(str(D.parent/"tv-ci-vod.py"))
P=runpy.run_path(str(D.parent/"tv-ci-media-proof.py"))
C=runpy.run_path(str(D.parent/"tv-ci-vod-codec.py"))
SESSION=runpy.run_path(str(D.parent/"v06-profile/session-release.py"))
PKG=V["PKG"]
EXTERNAL=PKG+"/.ui.activity.ExternalActivity"
SERVICE=PKG+"/.service.PlaybackService"
TITLE="Atlas593"  # exact stock ExternalActivity title already used on Android 11
PATH=A["ASSET"]  # identity comes from this fresh asset, not a claimed catalogue episode
MIME="video/x-matroska"
RECORD="androidx.media3.session.id."
LOCAL=re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})\Z")
PID=re.compile(r"[1-9][0-9]{0,9}\Z")
TOKEN=re.compile(r"[0-9a-fA-F]{1,16}\Z")
HEADER="MEDIA SESSION SERVICE (dumpsys media_session)"
SERVICE_ABSENT=("ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)")

def need(ok,reason):
    if not ok:raise ValueError(reason)

class Asset:
    def __init__(self,data,size,sha):
        need(A["validate"](data,size,sha),"P06_VIEW_ASSET_IDENTITY")
        self.data=data
    def route(self,path):
        if path==PATH:return PATH,MIME,self.data,True
        return None

@contextmanager
def local_asset(data,size,sha,*,clock=time.monotonic):
    asset=Asset(data,size,sha)
    with ThreadingHTTPServer(("127.0.0.1",0),V["Handler"]) as server:
        server.daemon_threads=True
        server.fixture=asset
        result=A["InitialCoverage"](V["Journal"](clock=clock),PATH,size)
        server.journal=result
        worker=Thread(target=server.serve_forever,kwargs={"poll_interval":.045},daemon=True)
        worker.start()
        try:
            yield "http://127.0.0.1:"+str(server.server_port),result
        finally:
            server.shutdown()
            worker.join(2)
            need(not worker.is_alive(),"P06_VIEW_LOCAL_CLEANUP")

def safely_routed(open_origin):
    m=LOCAL.fullmatch(open_origin) if type(open_origin) is str else None
    return m is not None and 1024<=int(m[1])<=65535

@dataclass(frozen=True)
class Owner:
    pid:int
    home:str
    video:str
    record:tuple
    tag:str

class Entry:
    def __init__(self,tv,origin,body,deadline,*,clock=time.monotonic,sleep=time.sleep):
        need(safely_routed(origin) and type(deadline) is float and 45<=deadline-clock()<=1120,
             "P06_VIEW_SCOPE")
        self.tv,self.origin,self.body,self.deadline=tv,origin,body,deadline
        self.clock,self.sleep=clock,sleep
        self.sent=self.back_sent=False
        self.owner=None
    def cmd(self,*args,timeout=3,check=True):
        left=self.deadline-self.clock()
        need(left>.1,"P06_VIEW_DEADLINE")
        result=self.tv["shell"](*args,timeout=min(left,timeout),check=check)
        need(self.clock()<self.deadline,"P06_VIEW_DEADLINE")
        return result
    def window(self,kind):
        token=V["current_window"]({"shell":self.cmd},kind)
        return token if type(token) is str and TOKEN.fullmatch(token) else None
    def pid(self):
        p=self.cmd("pidof",PKG,timeout=2)
        return int(p) if type(p) is str and PID.fullmatch(p) and int(p)<2**31 else None
    def raw(self):
        raw=self.cmd("dumpsys","media_session",timeout=4)
        if (type(raw) is str and 0<len(raw)<=1048576 and "\0" not in raw and
                raw.splitlines()[0].strip()==HEADER and raw.splitlines().count("User Records:")==1):
            return raw
        return None
    def no_playback(self):
        raw=self.raw()
        if raw is None or not SESSION["complete_stack_absent"](raw,0):return False
        service=self.cmd("dumpsys","activity","services",SERVICE)
        return type(service) is str and tuple(x.strip() for x in service.splitlines() if x.strip())==SERVICE_ABSENT
    def window_at(self,kind,pid,token):
        return self.window(kind)==token and self.pid()==pid and self.window(kind)==token
    def sample(self,pid,video):
        if not self.body.proved_initial_body() or not self.window_at("VideoActivity",pid,video):return None
        raw=self.raw()
        p=P["parse"](raw,TITLE) if raw is not None else None
        if not C["scope"](p,pid) or p.record_tag!=RECORD or p.position>=155000:return None
        return p if self.window_at("VideoActivity",pid,video) else None
    def open_once(self):
        need(not self.sent,"P06_VIEW_ALREADY_SENT")
        home=self.window("HomeActivity"); pid=self.pid()
        need(home and pid and self.no_playback() and self.window_at("HomeActivity",pid,home),
             "P06_VIEW_COLD_HOME")
        self.body.arm()
        self.sent=True
        host=self.origin
        done=self.cmd("am","start","-W","-a","android.intent.action.VIEW","-d",host+PATH,
                      "-t",MIME,"--es","title",TITLE,"-n",EXTERNAL,timeout=12,check=False)
        need(done.returncode==0 and type(done.stdout) is str and len(done.stdout)<=4096 and
             re.findall(r"(?m)^Status: (\w+)\r?$",done.stdout)==["ok"] and
             not re.search(r"(?im)^\s*(?:Error|Exception)\s*[: ]",done.stdout),"P06_VIEW_DISPATCH_UNWITNESSED")
        cutoff=min(self.deadline,self.clock()+24)
        before=video=None
        while self.clock()<cutoff:
            visible=self.window("VideoActivity")
            if video is not None and visible is not None and visible!=video:
                raise ValueError("P06_VIEW_VIDEO_CHANGED")
            if visible and visible!=home:
                p=self.sample(pid,visible)
                if p is not None:
                    if before is None:
                        before,video=p,visible
                    elif not C["same"](before,p):
                        raise ValueError("P06_VIEW_SESSION_CHANGED")
                    elif (p.updated>before.updated and
                          150<=p.position-before.position<=p.updated-before.updated+750):
                        need(self.clock()<cutoff,"P06_VIEW_CLOCK_LATE")
                        self.owner=Owner(pid,home,visible,p.owner,p.record_tag)
                        return self.owner
            self.sleep(.35)
        raise ValueError("P06_VIEW_CLOCK_UNWITNESSED" if self.body.proved_initial_body() else "P06_VIEW_BODY_UNWITNESSED")
    def same_player(self):
        a=self.owner
        if a is None or self.back_sent:return None
        p=self.sample(a.pid,a.video)
        return p if p is not None and p.owner==a.record and p.record_tag==a.tag else None
    def normal_exit(self,controls):
        a=self.owner
        if a is None or self.back_sent or self.deadline-self.clock()<17:return False
        if self.same_player() is None or not controls("OWNED_FULLSCREEN",timeout=5) or self.same_player() is None:
            return False
        self.back_sent=True
        edge=min(self.deadline,self.clock()+14)
        done=self.cmd("input","dpad","keyevent","KEYCODE_BACK",timeout=4,check=False)
        if done.returncode!=0 or done.stdout!="":return False
        first=None
        # Same home and two complete session/service reads in its exact epoch.
        while self.clock()<edge:
            if (self.window_at("HomeActivity",a.pid,a.home) and self.no_playback() and
                    self.window_at("HomeActivity",a.pid,a.home)):
                now=self.clock()
                if first is None:first=now
                elif .30<=now-first<=5:return now<edge
                elif now-first>5:first=now
            else:first=None
            self.sleep(.36)
        return False
