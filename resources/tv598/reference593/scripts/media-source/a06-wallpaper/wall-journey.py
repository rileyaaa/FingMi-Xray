"""Opt-in normal Settings wallpaper acceptance state; no Team/GitHub/ADB commands here."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from runpy import run_path
import threading,time

D=Path(__file__).resolve().parent
P=run_path(str(D/"wall-visible.py"))
E=(
 ("/a.gif","a-animated.gif",5473,"3f7fc7bb5ca0b18e072f4a0ffa0906b5e06332150e82a4cdefeb11b51268ad86","image/gif"),
 ("/b-invalid","b-invalid.bin",48,"0474323c14f82aa3b0bb7ab4d2d8ed82e1329d2d7993042f4d8e74884304d2db","application/octet-stream"),
 ("/c.png","c-static.png",336,"29aed6278504270afe90a6543365268a9f884d042709cb4b9383a7ce5449664b","image/png"),
)
STEPS=("A06_WALL_ANIMATED_ORIGINAL","A06_WALL_INVALID_RESPONSE_RETAINS_ANIMATION",
       "A06_WALL_VALID_ALTERNATE_NORMAL_EXIT")

def need(ok,code):
    if not ok:raise ValueError(code)

def pinned():
    data={}
    for path,asset,size,digest,content_type in E:
        f=D/"fixtures"/asset
        need(not f.is_symlink() and f.is_file() and f.stat().st_size==size,"A06_WALL_FIXTURE_PIN")
        b=f.read_bytes()
        need(sha256(b).hexdigest()==digest and len(b)==size,"A06_WALL_FIXTURE_PIN")
        data[path]=(content_type,b)
    return data

@dataclass(frozen=True)
class Ack:
    # These bounded values come from the actual owned TV dialog adapter and
    # the same monotonic domain, never an HTTP response alone.
    path:str
    key_sent_at:int
    key_ack_at:int
    same_app:bool

class Ledger:
    def __init__(self,ms):
        self.ms,self.lock=ms,threading.RLock()
        self.active,self.start=None,None
        self.done={};self.started={};self.early=False
    def arm(self,path):
        with self.lock:
            need(not self.early and path in {r[0] for r in E} and path not in self.done and
                 (self.active is None or self.active in self.done),"A06_WALL_HTTP_SEQUENCE")
            self.active,self.start=path,self.ms()
            return self.start
    def qualify(self,path,now):
        with self.lock:
            if path not in (r[0] for r in E):return False
            if path!=self.active or type(now) is not int or now<self.start:self.early=True;return False
            self.started.setdefault(path,now)
            return True
    def complete(self,path,started):
        with self.lock:
            if path==self.active:self.done.setdefault(path,(self.started[path],started,self.ms()))
    def read(self,path):
        with self.lock:
            need(not self.early,"A06_WALL_HTTP_PREMATURE_OR_OTHER_SOURCE")
            return self.done.get(path)

class Server(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_HEAD(self):self.reply(False)
    def do_GET(self):self.reply(True)
    def reply(self,full):
        entry=self.server.assets.get(self.path)
        if entry is None or self.headers.get("Range") is not None:
            self.send_error(404);return
        began=self.server.trace.ms()
        if full and not self.server.trace.qualify(self.path,began):
            self.send_error(409);return
        ctype,body=entry
        try:
            self.send_response(200)
            self.send_header("Content-Type",ctype)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            if full:
                self.wfile.write(body);self.wfile.flush()
                self.server.trace.complete(self.path,began)
        except OSError:pass

@contextmanager
def fixture(ms):
    with ThreadingHTTPServer(("127.0.0.1",0),Server) as server:
        trace=server.trace=Ledger(ms)
        server.assets=pinned()
        thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        thread.start()
        try:yield "http://127.0.0.1:"+str(server.server_port),trace
        finally:server.shutdown();thread.join(1);need(not thread.is_alive(),"A06_WALL_FIXTURE_CLEANUP")

def run(io,report,*,ms,deadline,reverse):
    # The external executor must prove current disposable Android/API30/TestAPK scope
    # before invoking any ordinary Settings/remote action. This contract isn't a standalone launcher.
    need(type(deadline) is int and 430_000<=deadline-ms()<=1_120_000,"A06_WALL_PREFLIGHT_NOT_RUN")
    protected=deadline-38_000
    phases=[]
    with fixture(ms) as (origin,trace):
        with reverse(int(origin.rsplit(":",1)[1])):
            first=None
            for k,(path,*_) in enumerate(E):
                need(protected-ms()>85_000*(3-k),"A06_WALL_PHASE_TIME_NOT_RUN")
                begin=ms()
                confirm_cut=min(protected-85_000*(2-k),begin+100_000)
                # Only the final focused dialog witness may open this new
                # resource path. Long navigation is separate from the
                # strictly bounded confirm ACK and HTTP causal clocks.
                fences=[]
                def arm_confirm():
                    need(not fences and begin<=ms()<confirm_cut,"A06_WALL_CONFIRM_CUTOFF_NOT_RUN")
                    gate=trace.arm(path)
                    need(gate<confirm_cut,"A06_WALL_CONFIRM_CUTOFF_NOT_RUN")
                    fences.append(gate)
                    return gate
                a=io.normal_settings_save(origin+path,path,arm_confirm)
                need(type(a) is Ack and a.same_app is True and a.path==path and
                    fences==[a.key_sent_at] and begin<=a.key_sent_at<confirm_cut,
                    "A06_WALL_OWNED_SAVE_NOT_WITNESSED")
                need(a.key_sent_at<=a.key_ack_at<=ms() and a.key_ack_at-a.key_sent_at<=4_500,
                    "A06_WALL_CONFIRM_ACK_CUTOFF")
                bell=io.wait(lambda:trace.read(path),min(protected,ms()+16_000))
                need(type(bell) is tuple and len(bell)==3 and all(type(t) is int for t in bell),
                    "A06_WALL_COMPLETE_BODY_UNWITNESSED")
                earliest,started,complete=bell
                need(a.key_sent_at<=earliest<=started<=complete<=ms() and complete<protected,
                    "A06_WALL_COMPLETE_BODY_UNWITNESSED")
                if k==1:
                    error=io.normal_error_notification(a,complete,min(protected,ms()+10_000))
                    need(type(error) is int and complete<=error<=ms() and error<protected,"A06_WALL_ERROR_NOT_WITNESSED")
                    gate=error
                else:gate=max(complete,a.key_ack_at)
                owner,geometry,samples=io.normal_wall_home_frames(min(protected,ms()+14_000),gate)
                if first is None:first=owner
                if k==1:need(first==owner,"A06_WALL_ORIGINAL_HOME_NOT_WITNESSED")
                need(P["ordered"](samples,owner=owner,gate=gate,geometry=geometry,
                                kind="original_motion" if k<2 else "alternate_static") and samples[-1][0]<=ms(),
                                "A06_WALL_FRAME_PAIR_UNWITNESSED")
                need(ms()<protected,"A06_WALL_PHASE_TIME_NOT_RUN")
                phases.append(STEPS[k])
                if k<2:report(STEPS[k])
            need(io.normal_cleanup(owner,deadline-14_000) is True,"A06_WALL_NORMAL_EXIT_UNWITNESSED")
    need(ms()<deadline and io.own_route_is_clear() is True and tuple(phases)==STEPS,"A06_WALL_CLEANUP_UNWITNESSED")
    report(STEPS[-1])
    return True
