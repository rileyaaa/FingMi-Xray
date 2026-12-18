"""N04 isolated ARM64 stock-player adapter. Never invoked by earlier lanes."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
import re
import runpy
import socket
import threading
import time

HERE=Path(__file__).resolve().parent
PKG="com.fongmi.android.tv"
HOME=PKG+"/"+PKG+".ui.activity.HomeActivity"
VIDEO=PKG+"/"+PKG+".ui.activity.VideoActivity"
EXTERNAL=PKG+"/.ui.activity.ExternalActivity"
TITLE="Atlas593"
ABI="arm64-v8a"
CASE="N04_PLAYBACK_CHURN"
PROFILE=35
MEDIA_HEAD="MEDIA SESSION SERVICE (dumpsys media_session)"
PID=re.compile(r"[1-9][0-9]{0,9}")
UPTIME=re.compile(r"(\d{1,10})\.(\d{2}) \d{1,12}\.\d{2}")
START=re.compile(r"(?m)^Status: (\w+)\r?$")
FIXED={
    "N04_WARMUP_NORMAL_BACK_RELEASE",
    "N04_POST_WARMUP_SETTLED_BASELINE",
    *(f"N04_CYCLE_{j}_RELEASE_AND_SETTLED" for j in range(1,5))
}


def allowed(tv,isolation):
    if tv.get("PKG")!=PKG or {name for _,name in isolation()}!={"lo"}:
        return False
    receipt=tv.get("REPORT")
    if receipt is None or receipt.who.get("attempt")!="1":
        return False
    body=receipt.load()
    test=body.get("tests",{}).get(ABI,{})
    return (body.get("v")==PROFILE and body.get("identity")==receipt.who and body.get("phase")=="ANDROID_READY"
            and test.get("install")=="VERIFIED" and re.fullmatch("[a-f0-9]{64}",test.get("apk_sha256",""))
            and test.get("cases",{}).get(CASE)=="STARTED")


@contextmanager
def fixture_server(tv,fixture,clip):
    # Same non-rebinding, same-number localhost route used by the stock media
    # suite. Claim and remove only the exact port owned by this context.
    with ThreadingHTTPServer(("127.0.0.1",0),fixture["Handler"]) as server:
        server.fixture=clip
        server.daemon_threads=True
        port=f"tcp:{server.server_port}"
        def mappings():
            raw=tv["adb"]("reverse","--list",timeout=6)
            if not isinstance(raw,str) or len(raw)>4096:
                raise ValueError("N04_REVERSE_LIST_UNWITNESSED")
            return [v[-1] for line in raw.splitlines() if len(v:=line.split())>=2 and v[-2]==port]
        if mappings():raise ValueError("N04_REVERSE_PREEXISTING")
        tv["adb"]("reverse","--no-rebind",port,port,timeout=7)
        thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.15},daemon=True)
        started=False
        try:
            if mappings()!=[port]:raise ValueError("N04_REVERSE_NOT_CONFIRMED")
            thread.start()
            started=True
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            try:
                if started:
                    server.shutdown()
                    thread.join(timeout=2)
                    if thread.is_alive():
                        raise ValueError("N04_CLEANUP_UNVERIFIED")
            finally:
                existing=mappings()
                if existing==[port]:
                    tv["adb"]("reverse","--remove",port,timeout=7)
                if mappings():raise ValueError("N04_REVERSE_CLEANUP_UNWITNESSED")


class Adapter:
    def __init__(self,tv,clip,resource,sample,proof,window_owner,address,deadline,
                 *,now=time.monotonic,sleep=time.sleep,isolation=socket.if_nameindex):
        self.tv,self.clip,self.resource,self.sample,self.proof=tv,clip,resource,sample,proof
        self.window_owner,self.address,self.deadline=window_owner,address,deadline
        self.now,self.sleep,self.isolation=now,sleep,isolation
        self.target=self.path=None
        self.sent_view=self.sent_back=False

    def cmd(self,*args,timeout=3,check=True):
        remainder=self.deadline-self.now()
        if remainder<.3:
            raise ValueError("N04_RESOURCE_DEADLINE")
        return self.tv["shell"](*args,timeout=min(remainder,timeout),check=check)

    def owner(self):
        p=self.cmd("pidof",PKG)
        return p if isinstance(p,str) and PID.fullmatch(p) else None

    def window(self):
        return self.window_owner(self.cmd("dumpsys","window"))

    def home(self):
        window=self.window()
        p=self.owner()
        if p is None or window is None or window[1]!=HOME:
            return None
        # Avoid taking an owner if the window changes during the PID read.
        if window!=self.window():
            return None
        return self.resource["Owner"](p,window[0])

    def raw_media(self):
        raw=self.cmd("dumpsys","media_session")
        if (not isinstance(raw,str) or not 0<len(raw)<=1_048_576 or "\0" in raw or
                raw.splitlines()[0].strip()!=MEDIA_HEAD or raw.splitlines().count("User Records:")!=1):
            return None
        return self.proof["parse"](raw,TITLE)

    def stopped(self):
        s=self.raw_media()
        if s is None or s.status!="SESSION_MISSING":
            return False
        # Only a real ordinary Back + same idle Home permits concluding
        # quiescence of this exact fixture epoch; no force-stop can count.
        if self.path is not None:
            if not (self.sent_back and self.home()==self.target and self.clip.close(self.path,True)):
                return False
            self.path=None
        return self.clip.quiet()

    def fresh_fixture(self,j):
        if self.path is not None or self.home()!=self.target:
            return None
        self.path=self.clip.arm(j)
        self.sent_view=self.sent_back=False
        return self.path

    def open_once(self,path):
        if self.sent_view or path!=self.path or self.path is None or self.home()!=self.target:
            return False
        self.sent_view=True
        r=self.cmd("am","start","-W","-a","android.intent.action.VIEW","-d",self.address+path,
                   "-t","video/mp4","--es","title",TITLE,"-n",EXTERNAL,timeout=12,check=False)
        return (r.returncode==0 and START.findall(r.stdout)==["ok"] and
                not re.search(r"(?im)^\s*(?:error|exception)\s*[: ]",r.stdout))

    def new_complete_body(self,path):
        return path==self.path and self.sent_view and not self.sent_back and self.clip.witnessed(path)

    def guest_clock(self):
        words=self.cmd("cat","/proc/uptime")
        m=UPTIME.fullmatch(words) if isinstance(words,str) else None
        return int(m[1])*1000+int(m[2])*10 if m else None

    def playing(self,path):
        if path!=self.path or not self.sent_view or self.sent_back:
            return None
        w=self.window()
        if w is None or w[1]!=VIDEO or self.owner()!=self.target.pid:
            return None
        s=self.raw_media()
        guest=self.guest_clock()
        if (s is None or not self.proof["same_control_target"](s) or s.active is not True or
                s.owner is None or s.owner[0]!=int(self.target.pid) or s.owner[2]!=0 or
                s.updated is None or not s.record_tag or guest is None or self.window()!=w):
            return None
        return w[0],s,guest

    def normal_back(self,window):
        w=self.window()
        if (self.path is None or not self.sent_view or self.sent_back or w!=(window,VIDEO) or
                self.owner()!=self.target.pid or self.window()!=w):
            return False
        self.sent_back=True
        r=self.cmd("input","dpad","keyevent","KEYCODE_BACK",timeout=4,check=False)
        return r.returncode==0 and not r.stdout.strip()

    def settled_summary(self):
        env={**self.tv,"shell":self.cmd}
        return self.sample["read"](env,self.resource,self.target,
            lambda:(w[0] if (w:=self.window()) is not None and w[1]==HOME else None),
            self.stopped,self.guest_clock,isolation=self.isolation)

    def pause_for_sample(self,duration):
        until=min(self.deadline,self.now()+duration)
        remaining=until-self.now()
        if remaining>0:
            self.sleep(remaining)

    def wait(self,predicate,seconds):
        stop=min(self.deadline,self.now()+max(0,seconds))
        while self.now()<stop:
            v=predicate()
            if self.now()>=stop:
                return None
            if v:
                return v
            self.pause_for_sample(min(.5,stop-self.now()))
        return None


def run(tv,report,*,seconds,isolated=False,now=time.monotonic,sleep=time.sleep,isolation=socket.if_nameindex):
    # Preflight before touching ADB or starting the local test server.
    if (isolated is not True or not isinstance(seconds,(int,float)) or
            not 220<=seconds<=380 or not allowed(tv,isolation)):
        return None
    def load(name):
        return runpy.run_path(str(HERE/("tv-ci-"+name+".py")))
    resource,fixture,sample,proof=[load(n) for n in ("resource-budget","resource-fixture","resource-sample","media-proof")]
    clip=fixture["Clip"]((HERE/"fixtures"/"atlas-stability.mp4").read_bytes(),load("media")["MediaDelivery"])
    churn=load("resource-churn")
    window_owner=load("background")["window_owner"]
    limit=now()+seconds
    if tv["shell"]("getprop","ro.build.version.sdk",timeout=3)!="30":
        return None
    def fixed(phase):
        if phase not in FIXED:
            raise ValueError("N04_RESOURCE_STAGE_UNCERTAIN")
        report(phase)
    with fixture_server(tv,fixture,clip) as address:
        io=Adapter(tv,clip,resource,sample,proof,window_owner,address,limit,now=now,sleep=sleep,isolation=isolation)
        io.target=io.home()
        if io.target is None or io.home()!=io.target or not io.stopped():
            return None
        # Qualification is local until scope and the proof of startup/custody
        # are registered in the existing official runner.
        return churn["run"](io,proof,resource,io.target,fixed,deadline=limit,now=now)
