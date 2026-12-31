"""Private stock ARM64 V10 manual sidecar; no standalone device launch."""
from pathlib import Path
import re,runpy,time

CASE="V10_SKIP_MANUAL"
MIN=450
OUTER_RESTORE=45

def need(ok,reason):
    if not ok:raise ValueError("V10_MANUAL_"+reason)

def run(ci, media, guest, receipt, apk, abi, expected, folder, *, deadline):
    who=receipt.who
    initial=receipt.load()
    row=initial.get("tests",{}).get(abi,{})
    need(abi=="arm64-v8a" and type(expected) is str and re.fullmatch("[a-f0-9]{64}",expected)
           and initial.get("v")==ci["V10_SKIP_MANUAL_VERSION"] and initial.get("identity")==who
           and who["attempt"]=="1" and who["job"]=="android-test"
           and initial.get("phase")=="ANDROID_READY" and set(initial.get("tests",{}))=={abi}
           and row.get("install")=="VERIFIED" and row.get("apk_sha256")==expected
           and row.get("cases")=={CASE:"STARTED"} and not row.get("proof"),"ADMISSION")
    if type(deadline) is not float or time.monotonic()+MIN>deadline:
        return False
    folder=Path(folder)
    load=lambda name:runpy.run_path(str(folder/name))
    runtime=load("v10-manual/manual-runtime.py")
    vod=load("tv-ci-vod.py")
    reverse=load("v06-profile/profile-journey.py")["reverse"]
    absence=load("v06-profile/session-release.py")["app_absence_status"]
    steps=ci["V10_SKIP_MANUAL_STEPS"][CASE]
    need(runtime["CASE"]==CASE and tuple(runtime["STEPS"])==steps,"STEPS_IDENTITY")
    seen=[];cut=deadline-OUTER_RESTORE
    def record(step):
        need(len(seen)<len(steps) and step==steps[len(seen)] and time.monotonic()<cut,"STAGE_ORDER")
        seen.append(step)
        if step!=steps[-1]:
            receipt.local_phase(abi,CASE,step)
            print(abi,CASE,step,"VERIFIED")
    with media["helper"](guest,apk.parent,who) as controls:
        need(callable(controls),"HELPER_ABSENT")
        if cut-time.monotonic()<runtime["MIN"]:
            return False
        need(runtime["run"](guest,vod,media["MEDIA"],controls,record,scope=(CASE,abi,30,"1",expected),
                            deadline=cut,reverse=reverse,app_absence=absence) is True,"INCOMPLETE")
    need(tuple(seen)==steps and time.monotonic()<deadline-10,"HELPER_CLEANUP_DEADLINE")
    receipt.local_phase(abi,CASE,steps[-1])
    print(abi,CASE,steps[-1],"VERIFIED")
    return True
