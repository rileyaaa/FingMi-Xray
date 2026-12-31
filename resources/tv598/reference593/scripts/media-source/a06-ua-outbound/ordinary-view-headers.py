"""A06 transport proof, separate from previous preferences-only UI coverage."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from runpy import run_path
from hashlib import sha256
from threading import Thread,Lock
import re

BASE=Path(__file__).resolve().parent.parent
NAMES=("tv-ci-resource-runtime.py","tv-ci-resource-fixture.py","tv-ci-resource-budget.py",
       "tv-ci-background.py","tv-ci-media-proof.py","tv-ci-media.py",
       "v06-profile/session-release.py")
PINS=("58b1781b352b2b0df33aaf6ad2451804ad0898dd","b70e5a08e46705103ff6c85c1118a4f816fe8c3e",
      "22254d36ad8e41edbdb98728b7c5384943e1f42c","afb2d37be9534f30c14f7bc0cd70608fb8488604",
      "b1b2bf020bb91e8d5dbb211e8bd66b6d94eb42aa","6c1b68a201775bf8082e832c835aabecc4f30b40",
      "a80be362c5a7d1dbcc74dd4f7367c38614170362")
PKG="com.fongmi.android.tv"
USER="AtlasUA593"
OVERRIDE="AtlasPerMedia593"
MODES=("STORED","AUTHORING","CLEARED")
FACTS=("UA_ON_WIRE_STORED","UA_ON_WIRE_MEDIA_SPEC","UA_ON_WIRE_CLEARED_AND_RELEASED")
PATHS=tuple("/atlas-ua-" + str(i) + ".mp4" for i in range(3))
SERVICE=PKG+"/.service.PlaybackService"

def needs(x,code):
    if not x:raise ValueError("A06_UA_WIRE_"+code)
def deps():
    from hashlib import sha1
    def exact(path,pin):
        p=BASE/path
        data=p.read_bytes()
        needs(not p.is_symlink() and sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==pin,"TESTER_PIN")
        return run_path(str(p))
    return SimpleNamespace(**dict(zip(("runtime","fixture","resource","bg","proof","media","release"),
                              (exact(n,p) for n,p in zip(NAMES,PINS)))))

def matches(mode,seq):
    if len(seq)!=1 or re.fullmatch(r"[ -~]{1,200}",seq[0]) is None:return False
    a=seq[0]
    if mode=="STORED":return a==USER
    if mode=="AUTHORING":return a==OVERRIDE
    return mode=="CLEARED" and a not in (USER,OVERRIDE) and a.startswith(PKG+"/")

def fixture(r,mp4,bytes_pin):
    needs(type(mp4) is bytes and 16000<=len(mp4)<=800000 and mp4[4:8]==b"ftyp" and
          re.fullmatch("[a-f0-9]{64}",bytes_pin) and sha256(mp4).hexdigest()==bytes_pin,"ASSET_BYTES")
    class Clip(r.fixture["Clip"]):
        def __init__(self):
            self.files=dict.fromkeys(PATHS,mp4)
            self.delivery=r.media["MediaDelivery"](self.files)
            self.current=None;self.next=0;self.late_or_early=False
            self.allowed=None;self.bad=set();self.good=set();self.lock=Lock()
        def arm(self,i):
            with self.lock:
                if self.current is not None or self.late_or_early or i!=self.next or i not in range(3):return None
                self.current=PATHS[i];self.next+=1
                return self.current
        def permit(self,p):
            with self.lock:
                if self.current!=p or self.allowed is not None or self.late_or_early:return False
                self.allowed=p
                return True
        def get(self,p,body):
            with self.lock:
                if p not in self.files:return None
                if self.current!=p or body and self.allowed!=p:
                    if body:self.late_or_early=True
                    return None
                return self.files[p]
        def header(self,path,seq,*,body,peer):
            if path not in self.files or not body:return
            with self.lock:
                if peer!="127.0.0.1" or not matches(MODES[PATHS.index(path)],seq):
                    self.bad.add(path)
                elif path==self.current==self.allowed:
                    self.good.add(path)
        def witness_header_body(self,path):
            # Called only after the original real complete-file proof.
            return super().witnessed(path) and self.exact_header(path)
        def exact_header(self,path):
            with self.lock:return path in self.good and path not in self.bad
        def close(self,path,ordinary_stopped):
            result=super().close(path,ordinary_stopped)
            if result:
                with self.lock:self.allowed=None
            return result
    class Handler(r.fixture["Handler"]):
        def send(self,body):
            self.server.fixture.header(self.path,self.headers.get_all("User-Agent",()),
                                       body=body,peer=self.client_address[0])
            return super().send(body)
    return Clip(),Handler

@contextmanager
def listener(r,clip,handler,reverse):
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as s:
        s.daemon_threads=True
        s.fixture=clip
        with reverse(s.server_port):
            t=Thread(target=s.serve_forever,kwargs={"poll_interval":.05},daemon=True)
            t.start()
            try:yield f"http://127.0.0.1:{s.server_port}"
            finally:
                s.shutdown();t.join(2)
                needs(not t.is_alive(),"ORIGIN_CLEANUP")

def actor(r,tv,clip,address,deadline,*,clock,sleep):
    original=r.runtime["Adapter"]
    needs(address.startswith("http://127.0.0.1:") and re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",address)
          and 1024<=int(address.rsplit(":",1)[1])<=65535,"ORIGIN_SCOPE")
    class View(original):
        def open_once(self,path):
            if path not in PATHS or self.sent_view or self.path!=path or self.home()!=self.target or not self.clip.permit(path):
                return False
            if path!=PATHS[1]:return super().open_once(path)
            # Exactly the public ordinary VIEW data and the documented
            # external String[] header pair, containing only fixture text.
            self.sent_view=True
            r_=self.cmd("am","start","-W","-a","android.intent.action.VIEW","-d",self.address+path,
                 "-t","video/mp4","--es","title",r.runtime["TITLE"],"--esa","headers","User-Agent,"+OVERRIDE,
                 "-n",r.runtime["EXTERNAL"],timeout=12,check=False)
            return (r_.returncode==0 and type(r_.stdout) is str and len(r_.stdout)<=4096 and
                    r.runtime["START"].findall(r_.stdout)==["ok"] and
                    not re.search(r"(?im)^\s*(?:error|exception)\s*[: ]",r_.stdout))
    return View(tv,clip,r.resource,None,r.proof,r.bg["window_owner"],address,deadline,now=clock,sleep=sleep)

def same(a,b):
    wa,pa,ga=a;wb,pb,gb=b
    return (wa==wb and pa.owner==pb.owner and pa.record_tag==pb.record_tag and
            type(ga) is type(gb) is int and 300<=gb-ga<=9000 and
            type(pa.position) is type(pb.position) is type(pa.updated) is type(pb.updated) is int and
            0<=pa.position<pb.position<85_000 and 150<=pb.position-pa.position<=pb.updated-pa.updated+800 and
            120<=pb.updated-pa.updated<=gb-ga+1250 and 0<=ga-pa.updated<=2500 and 0<=gb-pb.updated<=2500 and
            pa.speed==pb.speed==1.0)

def service_absent(raw):
    return type(raw) is str and tuple(l.strip() for l in raw.splitlines() if l.strip())==(
           "ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)")

def ordinary_once(io,r,i):
    needs(0<=i<=2 and io.deadline-io.now()>=50,"PLAY_BUDGET")
    home=io.home()
    needs(home is not None and io.home()==home and io.stopped(),"HOME_OWNER")
    needs(r.release["complete_stack_absent"](io.cmd("dumpsys","media_session",timeout=4),0) and
          service_absent(io.cmd("dumpsys","activity","services",SERVICE,timeout=4))
          and io.home()==home,"UNRELEASED_BASELINE")
    io.target=home
    path=io.fresh_fixture(i)
    needs(path==PATHS[i] and io.open_once(path),"VIEW_ACK")
    def playing():
        if not io.new_complete_body(path):return None
        return io.playing(path)
    one=io.wait(playing,24)
    needs(one is not None,"BODY_OR_PLAYING")
    io.pause_for_sample(.48)
    two=io.wait(lambda:(x if (x:=playing()) and same(one,x) else None),8)
    needs(two is not None and io.clip.witness_header_body(path),"PAIR_OR_HEADER")
    needs(io.normal_back(one[0]),"NORMAL_BACK_ACK")
    def released():
        if io.home()!=home or not io.stopped():return None
        raw=io.cmd("dumpsys","media_session",timeout=4)
        service=io.cmd("dumpsys","activity","services",SERVICE,timeout=4)
        if not r.release["complete_stack_absent"](raw,0) or not service_absent(service):
            return None
        guest=io.guest_clock()
        return guest if guest is not None and io.home()==home and io.clip.quiet() else None
    a=io.wait(released,11)
    needs(a is not None,"FIRST_RELEASE")
    io.pause_for_sample(.48)
    b=io.wait(released,5)
    needs(b is not None and 300<=b-a<=7000 and io.clip.exact_header(path),"SECOND_RELEASE")
    return True
