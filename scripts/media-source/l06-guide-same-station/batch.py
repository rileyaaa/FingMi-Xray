"""Exact stock Android 11 guide-late package and helper; separate receipt version."""
import math
from pathlib import Path
import re
import runpy
import socket
import time

HERE=Path(__file__).resolve().parent
APP="com.fongmi.android.tv"
ABI="arm64-v8a"
CASE="L06_GUIDE_SAME_STATION"
STEP="A_B_A_NEW_GUIDE_RETAINED_AND_RELEASED"
ACCEPTED=("L06_SAME_CHANNEL_OLD_SENT","L06_SAME_CHANNEL_OLD_DISCONNECTED")

def batch(ci,media,runner,report,apk,abi,expected,media_source,deadline,*,
          run=runpy.run_path,if_names=socket.if_nameindex,clock=time.monotonic):
    b=report.load(); need=runner["require"]
    who=report.who
    need(b["identity"]==who and who["attempt"]=="1" and who["job"]=="android-test"
         and b["phase"]=="ANDROID_READY" and b["v"]==ci["GUIDE_SAME_STATION_VERSION"]
         and set(b["tests"])=={ABI} and abi==ABI and b["tests"][ABI]["install"]=="NOT_RUN"
         and ci["GUIDE_SAME_STATION_STEPS"]=={CASE:(STEP,)} and {n for _,n in if_names()}=={"lo"}
         and type(expected) is str and re.fullmatch(r"[a-f0-9]{64}",expected) is not None
         and apk.name==ABI+".apk" and type(deadline) is float and math.isfinite(deadline),
         "GUIDE_SAME_STATION_BATCH_SCOPE")
    if deadline-clock()<445.:
        print(ABI,CASE,"NOT_RUN_TIME",flush=True)
        return [CASE]
    stock=run(str(media_source/"tv-ci-local-sources.py"))
    side=run(str(HERE/"stock_sidecar.py"))
    sh=runner["shell"];adb=runner["adb"]
    need(not sh("pm","list","packages",APP,timeout=4).strip(),"GUIDE_SAME_STATION_PREEXISTING_STOCK")
    report.install(abi,"STARTED")
    result="L06_SAME_CHANNEL_STOCK_NOT_RUN"
    try:
        runner["package_info"](abi,apk,expected)
        report.install(abi,"VERIFIED",apk_sha256=expected)
        report.case(abi,CASE,"STARTED")
        result=side["run"](media,runner,media_source,apk,expected,who,deadline,clock=clock)
    finally:
        if sh("pm","list","packages",APP,timeout=5).strip():
            need(stock["same_install"](sh,expected),"GUIDE_SAME_STATION_UNINSTALL_OWNER")
            need("Success" in adb("uninstall",APP,timeout=18).splitlines() and
                 not sh("pm","list","packages",APP,timeout=5).strip(),"GUIDE_SAME_STATION_UNINSTALL_FAILED")
    if result not in ACCEPTED:
        if type(result) is not str or len(result)>92 or re.fullmatch(r"(?:L06_SAME_CHANNEL|GUIDE_LATE|L04_IMPORT|L04_LINE|MEDIA_HELPER)_[A-Z0-9_]{3,59}",result) is None:
            result="L06_SAME_CHANNEL_STOCK_ADAPTER_REFUSED"
        not_run=result.endswith("_NOT_RUN")
        report.case(abi,CASE,"NOT_RUN" if not_run else "ASSERTION_NOT_MET")
        print(abi,CASE,"NOT_RUN" if not_run else "ASSERTION_NOT_MET",result,flush=True)
        return [CASE]
    report.local_phase(abi,CASE,STEP)
    report.case(abi,CASE,"VERIFIED")
    print(abi,CASE,"OBSERVATION",result,flush=True)
    print(abi,CASE,STEP,"VERIFIED",flush=True)
    return []
