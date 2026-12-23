"""Existing stock + WholeProof signer, one isolated normal direct MP4 job."""
from pathlib import Path
from runpy import run_path
import math,re,socket,time
H=Path(__file__).resolve().parent
BASE=H.parent.parent
APP="com.fongmi.android.tv"
ABI="arm64-v8a"
CASE="A07_DIRECT_FILE_VIEW"
VERSION="A07_DIRECT_FILE_VERSION"
FACTS=("A07_DIRECT_VIDEO_OWNER","A07_DIRECT_VOD_FRAMES_ADVANCED","A07_DIRECT_VOD_EXIT_RELEASED")
MIN=795.
APP_OUT=65.
HELPER_OUT=42.
FILE_OUT=115.
INSTALL=155

def need(x,s):
    if not x:raise ValueError("A07_DIRECT_"+s)
def batch(ci,media,runner,report,apk,abi,pin,base,deadline,*,
          clock=time.monotonic,sleep=time.sleep,load=run_path,interfaces=socket.if_nameindex):
    x=report.load()
    need(type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120 and BASE==base
         and type(pin) is str and re.fullmatch("[0-9a-f]{64}",pin) and abi==ABI and apk.name==ABI+".apk"
         and ci["A07_DIRECT_FILE_STEPS"]=={CASE:FACTS}
         and x["v"]==ci[VERSION] and x["identity"]==report.who and report.who["attempt"]=="1"
         and report.who["job"]=="android-test" and x["final"] is None and x["phase"]=="ANDROID_READY"
         and x["tests"]=={ABI:{"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}}
         and {n for _,n in interfaces()}=={"lo"},"BATCH_SCOPE")
    if deadline-clock()<MIN:
        print(abi,CASE,"NOT_RUN","A07_DIRECT_REQUIRED_BUDGET",flush=True)
        return [CASE]
    stock=load(str(BASE/"tv-ci-local-sources.py"))
    storage=load(str(BASE/"tv-ci-source-storage.py"))
    bridge=load(str(H/"direct-bridge.py"))
    sh,adb=runner["shell"],runner["adb"]
    helper=media["PACKAGE"]
    files=deadline-APP_OUT-HELPER_OUT; action=files-FILE_OUT
    scope=[action]
    def cleanup():scope[0]=files
    due=deadline-APP_OUT
    need(not sh("pm","list","packages",APP,timeout=4).strip() and
         stock["clean_handoff"](runner,helper,min(action,clock()+10.),clock),"BATCH_NOT_FRESH")
    report.install(abi,"STARTED")
    opened=False; completed=False; cause="A07_DIRECT_PREPARATION_UNWITNESSED"; log=[]
    try:
        runner["package_info"](abi,apk,pin,install_timeout=INSTALL)
        need(stock["same_install"](sh,pin) is True,"INSTALL_BYTES")
        report.install(abi,"VERIFIED",apk_sha256=pin)
        report.case(abi,CASE,"STARTED");opened=True
        need(clock()+350<action and stock["fresh"](runner,pin,min(action,clock()+90.),storage,clock,sleep),
             "BATCH_HOME_NOT_WITNESSED")
        def phase(f):
            need(len(log)<2 and FACTS[len(log)]==f and clock()<action,"BATCH_PHASE")
            report.local_phase(abi,CASE,f);log.append(f)
            print(abi,CASE,f,"VERIFIED",flush=True)
        with stock["line_gateway"](runner,helper,apk.parent/"media-helper.apk",lambda:scope[0],due,clock) as tv:
            outcome=bridge["exercise"](tv,media,report,apk,pin,phase,action,files,cleanup,clock,sleep)
        need(outcome==FACTS[-1] and tuple(log)==FACTS[:2] and
             stock["clean_handoff"](runner,helper,min(deadline-31.,clock()+15.),clock),"BATCH_TERMINAL_OR_HELPER")
        completed=True
    except (runner["Stop"],ValueError,OSError) as exc:
        if not opened:raise
        e=str(exc)
        if re.fullmatch("(?:A07_DIRECT|A07_LOCAL|STORAGE|L04_IMPORT|L04_LINE|MEDIA_HELPER)_[A-Z0-9_]{1,65}",e):cause=e
    finally:
        got=sh("pm","list","packages",APP,timeout=5)
        if got.strip():
            need(got.strip()=="package:"+APP and clock()+28<deadline and
                 stock["same_install"](sh,pin) is True,"BATCH_UNINSTALL_OWNER")
            r=adb("uninstall",APP,timeout=18,check=False)
            need(r.returncode==0 and r.stdout.splitlines()==["Success"] and
                 not sh("pm","list","packages",APP,timeout=5).strip(),"BATCH_UNINSTALL_UNWITNESSED")
        elif completed:
            need(False,"BATCH_INSTALL_DISAPPEARED")
    if completed and opened:
        report.local_phase(abi,CASE,FACTS[-1])
        print(abi,CASE,FACTS[-1],"VERIFIED",flush=True)
        status="VERIFIED";cause="A07_DIRECT_COMPLETE"
    elif opened:status="ASSERTION_NOT_MET"
    else:status="NOT_RUN"
    if opened:report.case(abi,CASE,status)
    print(abi,CASE,status,cause,flush=True)
    return [] if completed else [CASE]
