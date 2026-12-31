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
J=runpy.run_path(str(HERE/"journey.py"))
ABI,CASE,STEPS,PKG=J["ABI"],J["CASE"],J["PHASES"],J["N"]["PKG"]
SHA=re.compile(r"[0-9a-f]{64}")
APP_CLEAN=55.
MIN=630.
def need(ok,why):
    if not ok:raise ValueError(why)

def batch(ci,runner,report,apk,abi,pin,deadline,*,clock=time.monotonic,sleep=time.sleep,run=None,isolated=None):
    now=report.load()
    playable=now.get("v")==ci["V09_PLAYABLE_RETRY_VERSION"]
    CASE,STEPS=(J["PLAY_CASE"],J["PLAY_PHASES"]) if playable else (J["CASE"],J["PHASES"])
    prefix="V09_PLAYABLE_RETRY" if playable else "V09_SEARCH_RETRY"
    proof=now.get("tests",{}).get(ABI,{})
    isolated=(lambda:{n for _,n in socket.if_nameindex()}=={"lo"}) if isolated is None else isolated
    need(now["identity"]==report.who and report.who["attempt"]=="1" and now["phase"]=="ANDROID_READY"
         and now["v"]==ci[prefix+"_VERSION"] and set(now["tests"])=={ABI}
         and proof=={"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}
         and ci[prefix+"_STEPS"]=={CASE:STEPS} and abi==ABI
         and isinstance(pin,str) and SHA.fullmatch(pin) and apk.name==ABI+".apk"
         and type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120 and isolated(),
         "V09_RETRY_STAGING_PROOF_SCOPE")
    if deadline-clock()<MIN:
        print(ABI,CASE,"NOT_RUN","V09_RETRY_BOOTSTRAP_BUDGET",flush=True)
        return [CASE]
    S=runpy.run_path(str(BASE/"tv-ci-local-sources.py"))
    C=runpy.run_path(str(BASE/"p05-visual/hosted.py"))
    storage=runpy.run_path(str(BASE/"tv-ci-source-storage.py"))
    if run is None:run=J["playable_runtime" if playable else "runtime"]
    cut=deadline-APP_CLEAN
    adb=C["cap"](runner["adb"],cut,clock);sh=C["cap"](runner["shell"],cut,clock)
    app=C["capped_tv"](runner,sh,adb,cut,clock)
    home_run=runpy.run_path(str(BASE/"tv-ci-vod.py"))
    need(sh("pm","list","packages",PKG,timeout=4)=="","V09_RETRY_APP_PREEXISTING")
    staged,done=[],False
    began=False
    terminal,why="NOT_RUN","V09_RETRY_PRECONDITION"
    start_attempt=False
    def mark(name):
        need(clock()<cut and len(staged)<len(STEPS) and name==STEPS[len(staged)],"V09_RETRY_PHASE_ORDER")
        staged.append(name)
        if name!=STEPS[-1]:
            report.local_phase(ABI,CASE,name)
            print(ABI,CASE,name,"VERIFIED",flush=True)
    try:
        report.install(ABI,"STARTED")
        start_attempt=True
        app["package_info"](ABI,apk,pin,install_timeout=54)
        need(S["same_install"](sh,pin),"V09_RETRY_INSTALLED_HASH")
        report.install(ABI,"VERIFIED",apk_sha256=pin)
        report.case(ABI,CASE,"STARTED")
        began=True
        need(cut-clock()>=510.,"V09_RETRY_BEFORE_HOME_BUDGET")
        need(S["fresh"](app,pin,min(cut-450.,clock()+64.),storage,clock,sleep),"V09_RETRY_FRESH_HOME")
        terminal="ASSERTION_NOT_MET"
        done=(run(app,home_run,mark,ABI,pin,cut,confirmed_isolated=True,package_verified=True)
              is True and tuple(staged)==STEPS)
        why="V09_RETRY_FULL_PATH" if done else "V09_RETRY_INCOMPLETE_PATH"
    except (runner["Stop"],ValueError,OSError,SubprocessError) as exc:
        code=str(exc)
        why=(code if re.fullmatch(r"V09_[A-Z0-9_]{1,72}",code) or code in (
            "ADB_SHELL_TIMEOUT","REVERSE_ALREADY_USED","REVERSE_UNWITNESSED","REVERSE_CLEANUP",
            "P05_ABSOLUTE_ACTION_CUT") else "V09_RETRY_OWNED_PATH_REFUSED")
    finally:
        clean=True
        if start_attempt:
            endsh=C["cap"](runner["shell"],deadline,clock)
            endadb=C["cap"](runner["adb"],deadline,clock)
            try:
                installed=endsh("pm","list","packages",PKG,timeout=4)
                if installed:
                    need(installed==f"package:{PKG}" and S["same_install"](endsh,pin),
                         "V09_RETRY_UNINSTALL_OWNER")
                    out=endadb("uninstall",PKG,timeout=18,check=False)
                    need(out.returncode==0 and out.stdout.splitlines()==["Success"]
                         and endsh("pm","list","packages",PKG,timeout=4)=="","V09_RETRY_UNINSTALL_UNWITNESSED")
            except (runner["Stop"],ValueError,OSError,SubprocessError):
                clean=False
        if not clean:
            done=False;terminal="ASSERTION_NOT_MET" if began else "NOT_RUN";why="V09_RETRY_OWNED_CLEANUP_FAILED"
        if done:
            report.local_phase(ABI,CASE,STEPS[-1]);terminal="VERIFIED"
            print(ABI,CASE,STEPS[-1],"VERIFIED",flush=True)
        if began:report.case(ABI,CASE,terminal)
    print(ABI,CASE,terminal,why,flush=True)
    return [] if done else [CASE]
