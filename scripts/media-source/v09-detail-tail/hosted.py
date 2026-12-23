"""Use one attested stock 593 APK, no helper, on the existing disposable API30."""
import math
from pathlib import Path
import re
import runpy
import socket
from subprocess import SubprocessError
import time

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
J=runpy.run_path(str(HERE/"stock-tail.py"))
ABI,CASE,STEPS,PKG=J["ABI"],J["M"]["TAG"],J["M"]["OUTPUT"],J["PKG"]
SHA=re.compile(r"[0-9a-f]{64}")
APP_CLEAN=55.
MIN=565.
def need(ok,why):
    if not ok:raise ValueError(why)

def batch(ci,runner,report,apk,abi,pin,deadline,*,clock=time.monotonic,sleep=time.sleep,run=None,isolated=None):
    now=report.load()
    version=now["v"]
    autonomous_only=version==ci.get("V09_FIRST_WATCH_VERSION")
    finite_detail=version==ci.get("V09_FINITE_DETAIL_VERSION")
    metadata_only=version==ci.get("V09_METADATA_ONLY_VERSION")
    case,facts,registry=("V09_FIRST_WATCH",J["M"]["PLAYBACK_ONLY"],"V09_FIRST_WATCH_STEPS") if autonomous_only else (
        CASE,STEPS,"V09_DETAIL_TAIL_STEPS")
    if finite_detail:
        case="V09_FINITE_DETAIL_VIEW"
        facts=("V09_OWNED_FIELDS_AFTER_FINITE_MEDIA_RESPONSE","V09_OWNED_SYNOPSIS_AND_RELEASE")
        registry="V09_FINITE_DETAIL_STEPS"
    if metadata_only:
        case="V09_METADATA_ONLY_CATALOGUE"
        facts=("V09_METADATA_ONLY_OWNED_FIELDS","V09_METADATA_ONLY_SYNOPSIS_AND_RELEASE")
        registry="V09_METADATA_ONLY_STEPS"
    proof=now.get("tests",{}).get(ABI,{})
    isolated=(lambda:{n for _,n in socket.if_nameindex()}=={"lo"}) if isolated is None else isolated
    need(now["identity"]==report.who and report.who["attempt"]=="1" and now["phase"]=="ANDROID_READY"
         and (autonomous_only or finite_detail or metadata_only or version==ci["V09_DETAIL_TAIL_VERSION"]) and set(now["tests"])=={ABI}
         and proof=={"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}
         and ci[registry]=={case:facts} and abi==ABI
         and isinstance(pin,str) and SHA.fullmatch(pin) and apk.name==ABI+".apk"
         and type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120 and isolated(),
         "V09_TAIL_STAGING_PROOF_SCOPE")
    if deadline-clock()<MIN:
        print(ABI,case,"NOT_RUN","V09_TAIL_BOOTSTRAP_BUDGET",flush=True)
        return [case]
    S=runpy.run_path(str(BASE/"tv-ci-local-sources.py"))
    C=runpy.run_path(str(BASE/"p05-visual/hosted.py"))
    storage=runpy.run_path(str(BASE/"tv-ci-source-storage.py"))
    if run is None:
        profiles=runpy.run_path(str(BASE/"v06-profile/profile-journey.py"))
        def runtime(app,vod,mark,abi,pin,cut):
            return J["run"](app,vod,J["M"]["OLD"]["N"]["start_config"],mark,abi,pin,cut,
                            same_install=S["same_install"],reverse=profiles["reverse"],playback_only=autonomous_only,finite_detail=finite_detail,metadata_only=metadata_only)
        run=runtime
    cut=deadline-APP_CLEAN
    adb=C["cap"](runner["adb"],cut,clock);sh=C["cap"](runner["shell"],cut,clock)
    app=C["capped_tv"](runner,sh,adb,cut,clock)
    home_run=runpy.run_path(str(BASE/"tv-ci-vod.py"))
    need(sh("pm","list","packages",PKG,timeout=4)=="","V09_TAIL_APP_PREEXISTING")
    staged,done=[],False
    began=False
    terminal,why="NOT_RUN","V09_TAIL_PRECONDITION"
    start_attempt=False
    def mark(name):
        need(clock()<cut and len(staged)<len(facts) and name==facts[len(staged)],"V09_TAIL_PHASE_ORDER")
        staged.append(name)
        if name!=facts[-1]:
            report.local_phase(ABI,case,name)
            print(ABI,case,name,"VERIFIED",flush=True)
    try:
        report.install(ABI,"STARTED")
        start_attempt=True
        app["package_info"](ABI,apk,pin,install_timeout=54)
        need(S["same_install"](sh,pin),"V09_TAIL_INSTALLED_HASH")
        report.install(ABI,"VERIFIED",apk_sha256=pin)
        report.case(ABI,case,"STARTED")
        began=True
        need(cut-clock()>=460.,"V09_TAIL_BEFORE_HOME_BUDGET")
        need(S["fresh"](app,pin,min(cut-390.,clock()+64.),storage,clock,sleep),"V09_TAIL_FRESH_HOME")
        terminal="ASSERTION_NOT_MET"
        done=(run(app,home_run,mark,ABI,pin,cut) is True and tuple(staged)==facts[:-1])
        if done:
            need(clock()<cut,"V09_TAIL_RETURN_CLOCK")
            staged.append(facts[-1])
        why="V09_TAIL_FULL_PATH" if done else "V09_TAIL_INCOMPLETE_PATH"
    except (runner["Stop"],ValueError,OSError,SubprocessError) as exc:
        code=str(exc)
        why=(code if re.fullmatch(r"V09_[A-Z0-9_]{1,72}",code) or code in (
            "ADB_SHELL_TIMEOUT","REVERSE_ALREADY_USED","REVERSE_UNWITNESSED","REVERSE_CLEANUP",
            "P05_ABSOLUTE_ACTION_CUT") else "V09_TAIL_OWNED_PATH_REFUSED")
    finally:
        clean=True
        if start_attempt:
            endsh=C["cap"](runner["shell"],deadline,clock)
            endadb=C["cap"](runner["adb"],deadline,clock)
            try:
                installed=endsh("pm","list","packages",PKG,timeout=4)
                if installed:
                    need(installed==f"package:{PKG}" and S["same_install"](endsh,pin),
                         "V09_TAIL_UNINSTALL_OWNER")
                    out=endadb("uninstall",PKG,timeout=18,check=False)
                    need(out.returncode==0 and out.stdout.splitlines()==["Success"]
                         and endsh("pm","list","packages",PKG,timeout=4)=="","V09_TAIL_UNINSTALL_UNWITNESSED")
            except (runner["Stop"],ValueError,OSError,SubprocessError):
                clean=False
        if not clean:
            done=False;terminal="ASSERTION_NOT_MET" if began else "NOT_RUN";why="V09_TAIL_OWNED_CLEANUP_FAILED"
        if done:
            report.local_phase(ABI,case,facts[-1]);terminal="VERIFIED"
            print(ABI,case,facts[-1],"VERIFIED",flush=True)
        if began:report.case(ABI,case,terminal)
    print(ABI,case,terminal,why,flush=True)
    return [] if done else [case]
