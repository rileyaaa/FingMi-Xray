"""One stock Android11 ARM64 TimeBar case using proven scoped QA transactions."""
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import runpy
import subprocess as sp
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
R=runpy.run_path(str(HERE/"stock-timebar-route.py"))
D=R["X"]
ABI="arm64-v8a"
CASE="P07_FOCUSED_TIMEBAR"
STEPS=D["STEPS"]
APP=R["PKG"]
HELPER="org.fingmi593.wholeproof"
BOOTSTRAP=155.
ACTIVE=580.
REVERSE_RESERVE=26.
CLEANUP=120.
SHA=re.compile(r"[a-f0-9]{64}")
HOST_DEPS={
 "p05-visual/hosted.py":"20803c3f4238858b3196035563709b4530a80c53",
 "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
 "tv-ci-local-sources-stage.py":"4487bddb7a0727854eae9a10601310f35ae27adf",
 "tv-ci-streamed-install.py":"030b86cc8176430d5ec4f3e73c2ecda1e9cce47d",
 "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
 "tv-ci-media-proof.py":"bc82f73cf90b7ae00e05805a3ece38f1eec51807",
 "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
  "v06-profile/session-release.py":"a80be362c5a7d1dbcc74dd4f7367c38614170362",
}
def must(ok,error):
    if not ok:raise ValueError(error)

def pin(root,name,dig):
    p=root/name
    must(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()) and
         0<p.stat().st_size<=180_000,"P07_TIMEBAR_HOSTED_SOURCE_NOT_REGULAR")
    raw=p.read_bytes()
    must(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==dig,"P07_TIMEBAR_HOSTED_SOURCE_PIN")
    return p
def trusted(root):
    return {name: pin(root,name,dig) for name,dig in HOST_DEPS.items()}

@dataclass(frozen=True)
class Input:
    apk:Path
    stock_sha:str
    helper:Path
    helper_sha:str

def staged(ci,pair,who,digest,media_root=ROOT):
    paths=trusted(media_root)
    st=runpy.run_path(str(paths["tv-ci-local-sources-stage.py"]))
    apk,sha=st["verify"](ci,pair,who)
    must(apk==pair/(ABI+".apk") and sha==digest and SHA.fullmatch(sha),"P07_TIMEBAR_STOCK_STAGE_PIN")
    helper=pair/"media-helper.apk"
    doc=json.loads(ci["read_fixed"](pair/"media-helper.json",512).decode("ascii"),object_pairs_hook=ci["unique"])
    must(type(doc) is dict and set(doc)=={"identity","sha256","size"} and doc["identity"]==who and
         type(doc["sha256"]) is str and SHA.fullmatch(doc["sha256"]) and
         type(doc["size"]) is int and 0<doc["size"]<=128*1024,"P07_TIMEBAR_HELPER_STAGE_IDENTITY")
    raw=ci["read_fixed"](helper,doc["size"])
    must(len(raw)==doc["size"] and hashlib.sha256(raw).hexdigest()==doc["sha256"],"P07_TIMEBAR_HELPER_STAGE_PIN")
    return Input(apk,sha,helper,doc["sha256"])

# Immutable allowlist: unfamiliar exception contents stay private.
REFUSALS=frozenset((
 "P07_SCOPE_NOT_RUN","P07_API30_NOT_RUN","P07_OWNED_PLAYING_WINDOW_UNWITNESSED",
 "P07_PAUSE_KEY_UNWITNESSED","P07_SAME_PAUSED_POSITION_UNWITNESSED","P07_FOCUSED_BAR_UNWITNESSED",
 "P07_FOCUSED_PAUSED_POINT_CHANGED","P07_BACK_KEY_AFTER_PREVIEW_UNWITNESSED","P07_BACK_DID_NOT_DISMISS_OVERLAY",
 "P07_CANCEL_PAUSE_UNWITNESSED","P07_CANCEL_DID_NOT_HOLD_POINT","P07_REOPEN_FOCUSED_BAR_UNWITNESSED",
 "P07_REOPEN_PAUSED_POINT_CHANGED","P07_CENTER_AFTER_PREVIEW_UNWITNESSED","P07_COMMIT_PUBLICATION_ANCHOR_STALE",
 "P07_SEEK_AND_RESUME_CLOCK_UNWITNESSED","P07_RELEASE_UNWITNESSED","P07_REVERSE_RESTORE_UNWITNESSED",
 "P07_STARTED_OWNER_OR_PACKAGE","P07_REAL_STOCK_EXO_UNWITNESSED","P07_ACTIVE_DEADLINE","P07_PROBE_SCREEN_SCOPE",
 "P07_SCOPE_FRESH_BODY_UNWITNESSED","P07_TIMEBAR_HELPER_INSTALL_PIN","P07_TIMEBAR_HELPER_INSTALL_ACK",
 "P07_TIMEBAR_HELPER_SELF_TARGET","P07_TIMEBAR_FRESH_HOME_UNWITNESSED","P07_TIMEBAR_STOCK_INSTALLED_PIN"))|D["FOCUS_HOLD_REASONS"]
def isolated_net():
    import socket
    try:return {n for _,n in socket.if_nameindex()}=={"lo"}
    except OSError:return False

def batch(ci,media,runner,report,apk,abi,expected,data,deadline,*,media_root=ROOT,
          clock=time.monotonic,run=R["run"],isolated=isolated_net):
    body=report.load()
    must(body["identity"]==report.who and report.who["attempt"]=="1" and body["phase"]=="ANDROID_READY" and
         body["v"]==ci["P07_FOCUSED_TIMEBAR_VERSION"] and ci["P07_FOCUSED_TIMEBAR_STEPS"]=={CASE:STEPS} and
         set(body["tests"])=={ABI} and body["tests"][ABI]=={"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}
         and abi==ABI and SHA.fullmatch(expected) and type(data) is Input and data.apk==apk and
         data.stock_sha==expected and data.helper==apk.parent/"media-helper.apk" and SHA.fullmatch(data.helper_sha)
         and type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120 and isolated(),
         "P07_TIMEBAR_HOSTED_SCOPE")
    if deadline-clock()<BOOTSTRAP+ACTIVE+CLEANUP:
        print(ABI,CASE,"NOT_RUN","P07_TIMEBAR_COMPLETE_BUDGET_NOT_AVAILABLE")
        return [CASE]
    paths=trusted(media_root)
    # Proven generic ownership/cleanup functions from the prior stock runner, not its P05 test or fixture.
    ctx=runpy.run_path(str(paths["p05-visual/hosted.py"]))
    own=ctx["O"]
    cut=min(deadline-CLEANUP,clock()+BOOTSTRAP+ACTIVE)
    sh,adb=(ctx["cap"](runner[k],cut,clock) for k in ("shell","adb"))
    route=ctx["Loopback"](adb,ctx["cap"](runner["adb"],cut+REVERSE_RESERVE,clock))
    must(own["user_uid"](sh,APP) is None and own["user_uid"](sh,HELPER) is None and
         ctx["reverse_list"](adb)[1]==(),"P07_TIMEBAR_PREEXISTING_PACKAGE_OR_REVERSE")
    env=ctx["capped_tv"](runner,sh,adb,cut,clock)
    env["REPORT"]=report
    apk_attempt=helper_attempt=started=complete=end=False
    seen=[]
    state,reason="NOT_RUN","P07_TIMEBAR_NOT_STARTED"
    try:
        report.install(ABI,"STARTED")
        apk_attempt=True
        env["package_info"](ABI,apk,expected,install_timeout=54)
        uid=own["user_uid"](sh,APP)
        must(uid is not None and own["installed"](sh,APP)==expected,"P07_TIMEBAR_STOCK_INSTALLED_PIN")
        report.install(ABI,"VERIFIED",apk_sha256=expected)
        report.case(ABI,CASE,"STARTED")
        started=True
        helper_attempt=True
        out=adb("install","-t","--streaming","--no-incremental",str(data.helper),timeout=28,check=False)
        install=ctx["INSTALL"]
        must(install["status"](out)==install["READY"],"P07_TIMEBAR_HELPER_INSTALL_ACK")
        huid=own["user_uid"](sh,HELPER)
        must(huid is not None and huid!=uid and own["installed"](sh,HELPER)==data.helper_sha,
             "P07_TIMEBAR_HELPER_INSTALL_PIN")
        inst=sh("pm","list","instrumentation",HELPER,timeout=4)
        must(inst in (f"instrumentation:{own['INSTRUMENT']} (target={HELPER})",
                      f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})"),"P07_TIMEBAR_HELPER_SELF_TARGET")
        must(runner["HOME"]==ctx["HOME"],"P07_TIMEBAR_STOCK_HOME")
        ready=sh("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
                 "-f","0x10200000","-n",runner["HOME"],timeout=18)
        must(ready.splitlines().count("Status: ok")==1 and cut-clock()>=555.+1,"P07_TIMEBAR_FRESH_HOME_UNWITNESSED")
        print(ABI,"P07_TIMEBAR_SYNTHETIC_HELPER_INSTALL_VERIFIED",flush=True)
        def controls(mode,*,timeout):
            must(mode in {"OWNED_FULLSCREEN","ENGINE_CHECK_EXO","VOD_DETAIL"},
                 "P07_TIMEBAR_ALLOWED_STOCK_CONTROL")
            response=sh("am","instrument","-w","-r","-e","mode",mode,own["INSTRUMENT"],check=False,timeout=timeout)
            return media["parse_control_output"](mode,response)
        def mark(phase):
            nonlocal end
            must(not end and len(seen)<len(STEPS) and phase==STEPS[len(seen)] and clock()<cut,
                 "P07_TIMEBAR_RECEIPT_PHASE_BOUNDARY")
            if phase==STEPS[-1]:end=True;return
            report.local_phase(ABI,CASE,phase)
            seen.append(phase)
            print(ABI,CASE,phase,"VERIFIED")
        scope=R["Scope"](attempt=1,sdk=30,abi=ABI,disposable=True,stock=expected,helper=data.helper_sha)
        def identity(wanted):
            return (wanted==scope and own["user_uid"](sh,APP)==uid and own["installed"](sh,APP)==expected and
                    own["user_uid"](sh,HELPER)==huid and own["installed"](sh,HELPER)==data.helper_sha)
        def load(name):return runpy.run_path(str(paths[name]))
        vod,proof=(load(x) for x in ("tv-ci-vod.py","tv-ci-media-proof.py"))
        release=load("v06-profile/session-release.py")
        state="ASSERTION_NOT_MET"
        complete=(run({**env,"adb":route},vod,proof,controls,scope,
                      (media_root/"fixtures/synthetic-sidecar-intro.mp4",media_root/"p08-dual/dual-distinct-glyphs.mkv"),
                      mark,deadline=cut,identity=identity,
                      release=lambda tv,vod,pid,until:own["strict_release"](tv,vod,release,pid,until,clock=clock),
                      clock=clock) is True and end and tuple(seen)==STEPS[:-1])
        reason="P07_TIMEBAR_JOURNEY_NOT_WITNESSED"
    except (runner["Stop"],ValueError,OSError,sp.SubprocessError) as exc:
        candidate=str(exc)
        reason=candidate if candidate in REFUSALS else "P07_TIMEBAR_PROOF_REFUSED"
        if seen:state="ASSERTION_NOT_MET"
    finally:
        clean=True
        errors=(runner["Stop"],ValueError,OSError,sp.SubprocessError)
        try:route.retire()
        except errors:clean=False
        sh_clean,adb_clean=(ctx["cap"](runner[k],deadline,clock) for k in ("shell","adb"))
        for attempt,pkg,pin in ((helper_attempt,HELPER,data.helper_sha),(apk_attempt,APP,expected)):
            if attempt:
                try:ctx["retire"](sh_clean,adb_clean,pkg,pin)
                except errors:clean=False
        if not clean:
            state,reason=("ASSERTION_NOT_MET" if started else "NOT_RUN"),"P07_TIMEBAR_OWNED_CLEANUP_UNWITNESSED"
        elif complete:
            state,reason="VERIFIED","P07_TIMEBAR_PREVIEW_CANCEL_AND_SEEK_VERIFIED"
            report.local_phase(ABI,CASE,STEPS[-1])
            print(ABI,CASE,STEPS[-1],"VERIFIED")
        if started:report.case(ABI,CASE,state)
    print(ABI,CASE,state,reason)
    return [] if state=="VERIFIED" else [CASE]
