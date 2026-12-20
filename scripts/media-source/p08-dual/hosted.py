"""One v66 stock Android11 ARM64 dual-subtitle case, using the existing owned synthetic transport."""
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
R=runpy.run_path(str(HERE/"stock-dual-run.py"))
# Scope is nominal. Build it from the very module that consumes it.
D=R["D"]
ABI="arm64-v8a"
CASE="P08_DUAL_TRACKS"
STEPS=D["STEPS"]
APP=D["PKG"]
HELPER="org.fingmi593.wholeproof"
BOOTSTRAP=155.
ACTIVE=650.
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
 "p08-offset/offset-remote.py":"4336058e6fbec7d3f4d84291724ffd329f64d62f",
 "v06-profile/session-release.py":"a80be362c5a7d1dbcc74dd4f7367c38614170362",
}
def must(ok,error):
    if not ok:raise ValueError(error)

def pin(root,name,dig):
    p=root/name
    must(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()) and
         0<p.stat().st_size<=180_000,"DUAL_HOSTED_SOURCE_NOT_REGULAR")
    raw=p.read_bytes()
    must(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==dig,"DUAL_HOSTED_SOURCE_PIN")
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
    must(apk==pair/(ABI+".apk") and sha==digest and SHA.fullmatch(sha),"DUAL_STOCK_STAGE_PIN")
    helper=pair/"media-helper.apk"
    doc=json.loads(ci["read_fixed"](pair/"media-helper.json",512).decode("ascii"),object_pairs_hook=ci["unique"])
    must(type(doc) is dict and set(doc)=={"identity","sha256","size"} and doc["identity"]==who and
         type(doc["sha256"]) is str and SHA.fullmatch(doc["sha256"]) and
         type(doc["size"]) is int and 0<doc["size"]<=128*1024,"DUAL_HELPER_STAGE_IDENTITY")
    raw=ci["read_fixed"](helper,doc["size"])
    must(len(raw)==doc["size"] and hashlib.sha256(raw).hexdigest()==doc["sha256"],"DUAL_HELPER_STAGE_PIN")
    return Input(apk,sha,helper,doc["sha256"])

# Immutable allowlist: unfamiliar exception contents stay private.
REFUSALS=frozenset((
    "DUAL_STOCK_SCOPE_NOT_RUN","DUAL_STOCK_RUNTIME_PIN","DUAL_ANDROID11_NOT_RUN","DUAL_BEFORE_MODE_OWNER_OR_CLOCK",
    "DUAL_DIALOG_OWNER_UNWITNESSED","DUAL_DIALOG_STATE_CHANGED","DUAL_NORMAL_SETTINGS_BACK_UNWITNESSED",
    "DUAL_FULLSCREEN_WINDOW_CHANGED","DUAL_AFTER_CAPTURE_OWNER_CHANGED","DUAL_SCOPED_REVERSE_RESTORE_FAILED",
    "DUAL_NORMAL_RELEASE_UNWITNESSED","DUAL_PAIR_HELPER_TIMEOUT","DUAL_PAIR_AFTER_CUTOFF",
    "DUAL_ACTUAL_EXO_NOT_WITNESSED","DUAL_COMPLETE_NEW_H264_EPISODE_UNWITNESSED","DUAL_OWNER_OR_PACKAGE_CHANGED",
    "DUAL_CAPTURE_FULLSCREEN_UNWITNESSED","DUAL_SIMULTANEOUS_CUE_WINDOW_UNWITNESSED","DUAL_EXIT_DETAIL_UNWITNESSED",
    "DUAL_GUEST_CLOCK","DUAL_PAIR_RETURN_OWNER","DUAL_FRESH_HOME_UNWITNESSED","DUAL_STOCK_INSTALLED_PIN",
    "DUAL_HELPER_INSTALL_PIN","DUAL_HELPER_INSTALL_ACK","DUAL_HELPER_SELF_TARGET","DUAL_DETAIL_UNWITNESSED",
    "DUAL_EXIT_SURFACE","DUAL_PLAYER_PROCESS_CHANGED","DUAL_EPISODE_OWNER_CHANGED","DUAL_WORK_CUT",
))|frozenset("DUAL_"+stage+"_"+mode+"_UNWITNESSED" for stage in ("REMOTE","COMPOSED_CLOCK") for mode in D["MODES"])|frozenset("DUAL_"+mode+"_"+reason+"_UNWITNESSED"
    for mode in D["MODES"] for reason in D["CUES"]["REASONS"])

def batch(ci,media,runner,report,apk,abi,expected,data,deadline,*,media_root=ROOT,
          clock=time.monotonic,run=R["run"],isolated=D["loopback"]):
    body=report.load()
    must(body["identity"]==report.who and report.who["attempt"]=="1" and body["phase"]=="ANDROID_READY" and
         body["v"]==ci["P08_DUAL_TRACKS_VERSION"] and ci["P08_DUAL_TRACKS_STEPS"]=={CASE:STEPS} and
         set(body["tests"])=={ABI} and body["tests"][ABI]=={"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}
         and abi==ABI and SHA.fullmatch(expected) and type(data) is Input and data.apk==apk and
         data.stock_sha==expected and data.helper==apk.parent/"media-helper.apk" and SHA.fullmatch(data.helper_sha)
         and type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120 and isolated(),
         "DUAL_HOSTED_SCOPE")
    if deadline-clock()<BOOTSTRAP+ACTIVE+CLEANUP:
        print(ABI,CASE,"NOT_RUN","DUAL_COMPLETE_BUDGET_NOT_AVAILABLE")
        return [CASE]
    paths=trusted(media_root)
    # Proven generic ownership/cleanup functions from the prior stock runner, not its P05 test or fixture.
    ctx=runpy.run_path(str(paths["p05-visual/hosted.py"]))
    own=ctx["O"]
    cut=min(deadline-CLEANUP,clock()+BOOTSTRAP+ACTIVE)
    sh,adb=(ctx["cap"](runner[k],cut,clock) for k in ("shell","adb"))
    route=ctx["Loopback"](adb,ctx["cap"](runner["adb"],cut+REVERSE_RESERVE,clock))
    must(own["user_uid"](sh,APP) is None and own["user_uid"](sh,HELPER) is None and
         ctx["reverse_list"](adb)[1]==(),"DUAL_PREEXISTING_PACKAGE_OR_REVERSE")
    env=ctx["capped_tv"](runner,sh,adb,cut,clock)
    env["REPORT"]=report
    apk_attempt=helper_attempt=started=complete=end=False
    seen=[]
    state,reason="NOT_RUN","DUAL_NOT_STARTED"
    try:
        report.install(ABI,"STARTED")
        apk_attempt=True
        env["package_info"](ABI,apk,expected,install_timeout=54)
        uid=own["user_uid"](sh,APP)
        must(uid is not None and own["installed"](sh,APP)==expected,"DUAL_STOCK_INSTALLED_PIN")
        report.install(ABI,"VERIFIED",apk_sha256=expected)
        report.case(ABI,CASE,"STARTED")
        started=True
        helper_attempt=True
        out=adb("install","-t","--streaming","--no-incremental",str(data.helper),timeout=28,check=False)
        install=ctx["INSTALL"]
        must(install["status"](out)==install["READY"],"DUAL_HELPER_INSTALL_ACK")
        huid=own["user_uid"](sh,HELPER)
        must(huid is not None and huid!=uid and own["installed"](sh,HELPER)==data.helper_sha,
             "DUAL_HELPER_INSTALL_PIN")
        inst=sh("pm","list","instrumentation",HELPER,timeout=4)
        must(inst in (f"instrumentation:{own['INSTRUMENT']} (target={HELPER})",
                      f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})"),"DUAL_HELPER_SELF_TARGET")
        must(runner["HOME"]==ctx["HOME"],"DUAL_STOCK_HOME")
        ready=sh("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
                 "-f","0x10200000","-n",runner["HOME"],timeout=18)
        must(ready.splitlines().count("Status: ok")==1 and cut-clock()>=D["MIN_RUN"]+1,"DUAL_FRESH_HOME_UNWITNESSED")
        print(ABI,"DUAL_SYNTHETIC_HELPER_INSTALL_VERIFIED",flush=True)
        def controls(mode,*,timeout):
            must(mode in {"OWNED_FULLSCREEN","ENGINE_CHECK_EXO","VOD_DETAIL","OFFSET_READ_ONLY"},
                 "DUAL_ALLOWED_STOCK_CONTROL")
            response=sh("am","instrument","-w","-r","-e","mode",mode,own["INSTRUMENT"],check=False,timeout=timeout)
            return media["parse_control_output"](mode,response)
        def mark(phase):
            nonlocal end
            must(not end and len(seen)<len(STEPS) and phase==STEPS[len(seen)] and clock()<cut,
                 "DUAL_RECEIPT_PHASE_BOUNDARY")
            if phase==STEPS[-1]:end=True;return
            report.local_phase(ABI,CASE,phase)
            seen.append(phase)
            print(ABI,CASE,phase,"VERIFIED")
        scope=D["Scope"](1,30,ABI,True,True,expected,data.helper_sha)
        def identity(wanted):
            return (wanted==scope and own["user_uid"](sh,APP)==uid and own["installed"](sh,APP)==expected and
                    own["user_uid"](sh,HELPER)==huid and own["installed"](sh,HELPER)==data.helper_sha)
        def load(name):return runpy.run_path(str(paths[name]))
        vod,proof,codec=(load(x) for x in ("tv-ci-vod.py","tv-ci-media-proof.py","tv-ci-vod-codec.py"))
        remote=load("p08-offset/offset-remote.py")["OffsetRemote"]
        release=load("v06-profile/session-release.py")
        state="ASSERTION_NOT_MET"
        complete=(run({**env,"adb":route},vod,proof,codec,controls,scope,media_root/"fixtures/synthetic-sidecar-intro.mp4",
                      mark,deadline=cut,remote_ctor=remote,identity=identity,
                      release=lambda tv,vod,pid,until:own["strict_release"](tv,vod,release,pid,until,clock=clock),
                      clock=clock) is True and end and tuple(seen)==STEPS[:-1])
        reason="DUAL_JOURNEY_NOT_WITNESSED"
    except (runner["Stop"],ValueError,OSError,sp.SubprocessError) as exc:
        candidate=str(exc)
        reason=candidate if candidate in REFUSALS else "DUAL_PROOF_REFUSED"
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
            state,reason=("ASSERTION_NOT_MET" if started else "NOT_RUN"),"DUAL_OWNED_CLEANUP_UNWITNESSED"
        elif complete:
            state,reason="VERIFIED","DUAL_THREE_STATES_AND_NORMAL_RELEASE"
            report.local_phase(ABI,CASE,STEPS[-1])
            print(ABI,CASE,STEPS[-1],"VERIFIED")
        if started:report.case(ABI,CASE,state)
    print(ABI,CASE,state,reason)
    return [] if state=="VERIFIED" else [CASE]
