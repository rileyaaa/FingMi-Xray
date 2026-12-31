"""One ordinary four-minute play on disposable API30 TV; no legacy churn or native diagnostics."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import re
import runpy
import socket
import stat
from threading import Lock,Thread
import time

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
S=runpy.run_path(str(HERE/"span.py"))
PKG="com.fongmi.android.tv"
ABI="arm64-v8a"
CASE="N04_SUSTAINED_PLAY"
PHASES=("N04_SUSTAINED_BODY_AND_OWNED_PLAYING","N04_SUSTAINED_FOUR_MINUTE_PROGRESS",
        "N04_SUSTAINED_NORMAL_HOME_AND_RELEASE")
MEDIA_SHA="c4007359ebc4a0b8ab51d7064aed7c18c0016ca16758234e2e00cb844023b80f"
MEDIA_SIZE=217243
HEX=re.compile(r"[a-f0-9]{64}\Z")
APK=re.compile(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)\Z")
SERVICE=PKG+"/.service.PlaybackService"
MINIMUM=430
OBSERVE=350
CLEAN=60

def need(value,code):
    if not value:raise ValueError(code)

def refs():
    return {k:runpy.run_path(str(BASE/v)) for k,v in {
      "runtime":"tv-ci-resource-runtime.py","fixture":"tv-ci-resource-fixture.py",
      "codec":"tv-ci-vod-codec.py","proof":"tv-ci-media-proof.py","media":"tv-ci-media.py",
      "bg":"tv-ci-background.py","source":"v06-profile/profile-journey.py",
      "release":"v06-profile/session-release.py","resource":"tv-ci-resource-budget.py"}.items()}

def sealed(path=HERE/"atlas-five-minute-synthetic.mp4"):
    fd=os.open(path,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as f:
        s=os.fstat(f.fileno())
        need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_size==MEDIA_SIZE,"N04_SUSTAINED_MEDIA_SHAPE")
        data=f.read(MEDIA_SIZE+1)
    need(len(data)==MEDIA_SIZE and data[4:8]==b"ftyp" and sha256(data).hexdigest()==MEDIA_SHA,
         "N04_SUSTAINED_MEDIA_BYTES")
    return data

def make_clip(lib,media):
    old=lib["fixture"]
    class Clip(old["Clip"]):
        # Same packet/epoch/quiet tracking. One novel asset on one slot only;
        # the prior short four-cycle fixture has its own exact lane and SHA.
        def __init__(self):
            self.files={old["PORTS"][0]:media}
            self.delivery=lib["media"]["MediaDelivery"](self.files)
            self.lock=Lock()
            self.current=None;self.next=0;self.late_or_early=False
        def arm(self,index):
            return super().arm(index) if type(index) is int and index==0 else None
    return Clip()

@contextmanager
def serve(lib,tv,clip):
    with ThreadingHTTPServer(("127.0.0.1",0),lib["fixture"]["Handler"]) as server:
        server.daemon_threads=True;server.fixture=clip
        port=server.server_port
        with lib["source"]["reverse"](tv,port):
            runner=Thread(target=server.serve_forever,kwargs={"poll_interval":.044},daemon=True)
            runner.start()
            try:yield "http://127.0.0.1:"+str(port)
            finally:
                server.shutdown();runner.join(2)
                need(not runner.is_alive(),"N04_SUSTAINED_SERVER_CLEANUP")

def prepared(tv,report,sha,version,deadline,clock):
    who=report.who
    state=report.load();cases=state.get("tests",{})
    need(type(deadline) is float and MINIMUM<=deadline-clock()<=1120 and type(version) is int
         and state.get("v")==version and who.get("attempt")=="1" and who.get("job")=="android-test"
         and state.get("identity")==who and state.get("phase")=="ANDROID_READY" and state.get("final") is None
         and set(cases)=={ABI} and cases[ABI].get("install")=="VERIFIED" and type(sha) is str and HEX.fullmatch(sha)
         and cases[ABI].get("apk_sha256")==sha and cases[ABI].get("cases")=={CASE:"STARTED"}
         and cases[ABI].get("proof",{})=={} and {n for _,n in socket.if_nameindex()}=={"lo"},"N04_SUSTAINED_RUN_SCOPE")
    sh=tv["shell"]
    need(sh("getprop","ro.kernel.qemu",timeout=3)=="1" and sh("getprop","ro.build.version.sdk",timeout=3)=="30",
         "N04_SUSTAINED_DEVICE_SCOPE")
    p=sh("pm","path",PKG,timeout=3)
    leaf=APK.fullmatch(p) if type(p) is str else None
    need(leaf is not None and ".." not in leaf[1],"N04_SUSTAINED_CURRENT_APK_PATH")
    v=sh("sha256sum",leaf[1],timeout=4)
    need(type(v) is str and v.split()==[sha,leaf[1]],"N04_SUSTAINED_CURRENT_APK_HASH")

def journey(io,lib,report,memory=None):
    proof,codec=lib["proof"],lib["codec"]
    home=io.home()
    need(home is not None and io.home()==home and io.stopped(),"N04_SUSTAINED_HOME_OWNER")
    io.target=home
    path=io.fresh_fixture(0)
    need(path is not None and io.open_once(path) is True,"N04_SUSTAINED_NORMAL_VIEW")
    body=None
    def playback():
        nonlocal body
        if not io.new_complete_body(path):return None
        if body is None:body=io.guest_clock()
        if body is None:return None
        got=io.playing(path)
        if got is None:return None
        token,state,guest=got
        return S["Capture"](guest,home.pid,token,state)
    first=io.wait(playback,24)
    need(first is not None and body is not None,"N04_SUSTAINED_BODY_START")
    corroborated=S["Continuous"](proof,codec,home.pid,home.home_window,first.window)
    need(corroborated.arm(first,attested_body_guest_tick=body),"N04_SUSTAINED_INITIAL_CLOCK")
    report(PHASES[0])
    measure=memory(io,first,home) if memory is not None else None
    good=False
    finish_by=min(io.deadline-22,io.now()+290)
    while io.now()<finish_by:
        io.pause_for_sample(1.)
        current=playback()
        if current is None:raise ValueError("N04_SUSTAINED_PLAYING_NOT_WITNESSED")
        what=corroborated.observe(current)
        need(what in ("N04_SUSTAINED_OBSERVING","N04_SUSTAINED_SAME_TITLE_POSITION_ADVANCED"),
             "N04_SUSTAINED_INCOHERENT_CLOCK")
        if what=="N04_SUSTAINED_SAME_TITLE_POSITION_ADVANCED":
            good=True
            break
        if measure is not None:measure.observe(current)
    need(good and io.now()<finish_by,"N04_SUSTAINED_FOUR_MINUTES_NOT_WITNESSED")
    report(PHASES[1])
    at=io.guest_clock()
    need(corroborated.acknowledge_normal_back(stamp=at,pid=home.pid,window=first.window)
         and io.normal_back(first.window),"N04_SUSTAINED_NORMAL_BACK")
    def released():
        if io.home()!=home or not io.stopped():return None
        if not lib["release"]["complete_stack_absent"](io.cmd("dumpsys","media_session",timeout=4),0):
            return None
        if lib["source"]["service_observation"](io.cmd("dumpsys","activity","services",SERVICE,timeout=4))!="SERVICE_NOT_LISTED":
            return None
        guest=io.guest_clock()
        if guest is None or io.home()!=home or not io.clip.quiet():return None
        return S["Released"](guest,home.pid,home.home_window,True,True,False)
    first_out=io.wait(released,12)
    need(first_out is not None and corroborated.returned(first_out)=="N04_SUSTAINED_WAIT_SECOND_RELEASE",
         "N04_SUSTAINED_FIRST_RELEASE")
    io.pause_for_sample(.65)
    second_out=io.wait(released,5)
    need(second_out is not None and corroborated.returned(second_out)=="N04_SUSTAINED_SAME_HOME_AND_NO_SERVICE",
         "N04_SUSTAINED_SECOND_RELEASE")
    if measure is not None:measure.after_evidence(second_out,released)
    return True

def run(tv,receipt,emit,*,sha,version,deadline,clock=time.monotonic,sleep=time.sleep,libs=None,memory_observation=None):
    prepared(tv,receipt,sha,version,deadline,clock)
    lib=refs() if libs is None else libs
    clip=make_clip(lib,sealed())
    active=min(deadline-CLEAN,clock()+OBSERVE)
    need(active-clock()>=335,"N04_SUSTAINED_PLAY_BUDGET")
    phases=[]; measurements=[]
    memory=None
    if memory_observation is not None:
        need(callable(memory_observation) and libs is None,"N04_MEMORY_SCOPE")
        observer=runpy.run_path(str(HERE/"memory-sampler.py"))["Adapter"]
        memory=lambda adapter,sample,home:observer(adapter,sample,home,measurements.append,tv.get("Stop"))
    def report(code):
        need(clock()<deadline-CLEAN and len(phases)<len(PHASES) and PHASES[len(phases)]==code,
             "N04_SUSTAINED_STAGE_ORDER")
        phases.append(code);emit(code)
    with serve(lib,tv,clip) as origin:
        io=lib["runtime"]["Adapter"](tv,clip,lib["resource"],None,lib["proof"],
                 lib["bg"]["window_owner"],origin,active,now=clock,sleep=sleep)
        valid=journey(io,lib,report,memory=memory)
    # Last phase includes the scoped reverse confirmation. Outer job still
    # owns removal of this trial APK and the existing AVD child.
    need(valid is True and clip.quiet() and clock()<deadline-CLEAN,"N04_SUSTAINED_CLEAN_RELEASE")
    report(PHASES[2])
    if memory_observation is not None:
        memory_observation(measurements[0] if len(measurements)==1 else None)
    return tuple(phases)==PHASES

def show_memory_observation(value):
    # Sighted only by the one registered N04 stock journey. No raw dumps,
    # owner values or additional receipt artifact ever leave the run.
    log=runpy.run_path(str(HERE/"owned-meminfo.py"))["bounded_log"]
    print(log(value),flush=True)
