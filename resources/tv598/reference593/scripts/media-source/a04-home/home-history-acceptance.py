"""One narrow 593 ARM64 ordinary Home-history lane; no direct test CLI."""
from pathlib import Path
import math
import re
import runpy
import secrets
import socket
import subprocess
import time

ABI="arm64-v8a"
PKG="com.fongmi.android.tv"
CASE="A04_HOME_HISTORY"
PHASES=("SEEDED_HISTORY_AND_REAL_FOCUS","LONG_OK_ENTERED_VISIBLE_DELETE_MODE",
        "BACK_CANCELLED_WITH_BOTH_CARDS_INTACT","SCROLLED_BACK_TO_TOP_FUNCTIONS")
APP_CLEAN=43.
HELPER_CLEAN=48.
BOOTSTRAP=110.
WORK=530.

def need(ok,why):
    if not ok:raise ValueError(why)

def read(media,name):
    return runpy.run_path(str(Path(media)/name))

def attested(ci,report,abi,sha,deadline,*,installed):
    body=report.load()
    row=body.get("tests",{}).get(ABI,{})
    return (abi==ABI and type(deadline) is float and math.isfinite(deadline) and
            type(sha) is str and re.fullmatch(r"[a-f0-9]{64}",sha) is not None and
            {n for _,n in socket.if_nameindex()}=={"lo"} and
            body.get("v")==ci["HOME_HISTORY_VIEW_VERSION"] and body.get("phase")=="ANDROID_READY" and
            body.get("identity")==report.who and report.who.get("attempt")=="1" and
            set(body.get("tests",{}))=={ABI} and body.get("final") is None and not row.get("cases") and
            not row.get("proof") and row.get("install")==("VERIFIED" if installed else "NOT_RUN") and
            row.get("apk_sha256")== (sha if installed else None))

def drive(ci,media,runner,report,apk,abi,sha,source,deadline,*,clock=time.monotonic,sleep=time.sleep):
    need(attested(ci,report,abi,sha,deadline,installed=True),"A04_BATCH_STOCK_OWNER")
    end=deadline-APP_CLEAN
    stage=end-HELPER_CLEAN
    report.case(ABI,CASE,"STARTED")
    how,status="A04_BATCH_START_BUDGET","NOT_RUN"
    seen=[]
    if stage-clock()>=WORK+BOOTSTRAP:
        stock=read(source,"tv-ci-local-sources.py")
        mods={k:read(source,path) for k,path in (
            ("vod","tv-ci-vod.py"),("storage","tv-ci-source-storage.py"),("v06","v06-profile/profile-journey.py"),
            ("proof","tv-ci-media-proof.py"),("category","a04-home/home-history-seed.py"),
            ("progress","a04-home/home-history-seed-media.py"),("keys","a04-home/home-history-keys.py"),
            ("host","a04-home/home-history-stock.py"),("fixture","a04-home/home-history-fixture.py"))}
        scope=read(source,"a04-home/home-history-scope.py")
        try:
            need(stock["clean_handoff"](runner,media["PACKAGE"],min(stage,clock()+12.),clock),
                 "A04_BATCH_PRIOR_STATE")
            need(stock["fresh"](runner,sha,min(stage-WORK,clock()+65.),mods["storage"],clock,sleep),
                 "A04_BATCH_FRESH_HOME")
            status="ASSERTION_NOT_MET"
            def phase(code):
                need(clock()<stage and len(seen)<len(PHASES) and PHASES[len(seen)]==code,
                     "A04_BATCH_PHASE_SCOPE")
                seen.append(code);report.local_phase(ABI,CASE,code);print(ABI,CASE,code,"VERIFIED")
            with stock["line_gateway"](runner,media["PACKAGE"],apk.parent/"media-helper.apk",
                                       lambda:stage,end,clock) as approved:
                with media["helper"](approved,apk.parent,report.who) as controls:
                    need(callable(controls),"A04_BATCH_HELPER")
                    held=read(source,"a04-home/held-project.py")
                    def control(mode,*,timeout=8):
                        if mode!=held["MODE"]:return controls(mode,timeout=timeout)
                        need(0<timeout<=6,"A04_HELD_CALL_SCOPE")
                        out=approved["shell"]("am","instrument","-w","-r","-e","mode",mode,
                            media["PACKAGE"]+"/.WholeProof",timeout=timeout,check=False)
                        code=held["outcome"](out)
                        print("A04_HOME_HELD_OUTCOME",code,flush=True)
                        return code in held["ACKS"]
                    ok=scope["run"](approved,mods,control,phase,scope=(CASE,ABI,30,"1",sha),
                                    deadline=stage,nonce=secrets.token_hex(8),
                                    fixture_root=Path(source)/"fixtures",clock=clock)
            if (ok is True and tuple(seen)==PHASES and
                    stock["clean_handoff"](runner,media["PACKAGE"],min(end,clock()+12.),clock)):
                how,status="A04_BATCH_CLEAN_COMPLETE","VERIFIED"
            else:how="A04_BATCH_INCOMPLETE_OR_CLEANUP"
        except (runner["Stop"],ValueError,OSError,subprocess.SubprocessError) as exc:
            text=str(exc)
            how=text if re.fullmatch(r"(?:A04_[A-Z0-9_]{4,65}|VOD_DETAIL_[A-Z0-9_]{4,38})",text) else "A04_BATCH_PROOF_REFUSED"
    report.case(ABI,CASE,status)
    print(ABI,CASE,status,how)
    return [] if status=="VERIFIED" else [CASE]

def batch(ci,media,runner,report,apk,abi,sha,source,deadline,*,clock=time.monotonic,sleep=time.sleep):
    need(attested(ci,report,abi,sha,deadline,installed=False),"A04_BATCH_SCOPE")
    stock=read(source,"tv-ci-local-sources.py")
    sh=runner["shell"];adb=runner["adb"]
    def installed():return "package:"+PKG in sh("pm","list","packages",PKG,timeout=4).splitlines()
    need(not installed(),"A04_BATCH_PREEXISTING_STOCK")
    if deadline-clock()<WORK+BOOTSTRAP+APP_CLEAN+HELPER_CLEAN+28.:
        print(ABI,CASE,"NOT_RUN","A04_BATCH_INSTALL_BUDGET")
        return [CASE]
    report.install(ABI,"STARTED")
    try:
        runner["package_info"](ABI,apk,sha)
        report.install(ABI,"VERIFIED",apk_sha256=sha)
        return drive(ci,media,runner,report,apk,abi,sha,source,deadline,clock=clock,sleep=sleep)
    finally:
        if installed():
            need(stock["same_install"](sh,sha),"A04_BATCH_UNINSTALL_OWNER")
            need("Success" in adb("uninstall",PKG,timeout=18).splitlines() and not installed(),
                 "A04_BATCH_UNINSTALL_REFUSED")
