"""One stock Android 11 ARM64 profile case, bound to the existing private guest."""
from pathlib import Path
import re
import runpy
import time

CASE="V06_PROFILE"
MIN_START=965
OUTER_RESERVE=45


def demand(value, suffix):
    if not value:
        raise ValueError("V06_PROFILE_"+suffix)


def run(ci, media, guest, receipt, apk, abi, expected, folder, *, deadline):
    who=receipt.who
    initial=receipt.load()
    row=initial.get("tests",{}).get(abi,{})
    demand(abi=="arm64-v8a" and type(expected) is str and re.fullmatch("[a-f0-9]{64}",expected)
           and initial.get("v")==ci["V06_PROFILES_VERSION"] and initial.get("identity")==who
           and who["attempt"]=="1" and who["job"]=="android-test"
           and initial.get("phase")=="ANDROID_READY" and set(initial.get("tests",{}))=={abi}
           and row.get("install")=="VERIFIED" and row.get("apk_sha256")==expected
           and row.get("cases")=={CASE:"STARTED"} and not row.get("proof"),"ADMISSION")
    if not time.monotonic()+MIN_START<=deadline:
        return False
    folder=Path(folder)
    load=lambda name:runpy.run_path(str(folder/name))
    case=load("v06-profile/profile-journey.py")
    clips=case["clips_from_checkout"](folder)
    steps=ci["V06_PROFILES_STEPS"][CASE]
    demand(tuple(case["STEPS"])==steps and case["CASE"]==CASE,"STEPS_IDENTITY")
    storage,vod,keep,collection=(load(name) for name in
        ("tv-ci-source-storage.py","tv-ci-vod.py","tv-ci-keep.py","tv-ci-keep-site.py"))
    seen=[]
    cut=deadline-OUTER_RESERVE
    def record(step):
        demand(len(seen)<len(steps) and step==steps[len(seen)] and time.monotonic()<cut,
               "MILESTONE_ORDER")
        seen.append(step)
        # Helper and source cleanup are part of the final evidence boundary.
        if step!="NORMAL_EXIT":
            receipt.local_phase(abi,CASE,step)
            print(abi,CASE,step,"VERIFIED")
    with media["helper"](guest,apk.parent,who) as controls:
        demand(callable(controls),"HELPER_ABSENT")
        if cut-time.monotonic()<case["MIN_SECONDS"]:
            return False
        demand(case["run"](guest,storage,vod,media["MEDIA"],keep,collection,clips,
                controls,record,scope=(CASE,abi,30,"1",expected),deadline=cut) is True,
               "INCOMPLETE")
    demand(tuple(seen)==steps and time.monotonic()<deadline-10,"HELPER_CLEANUP_DEADLINE")
    receipt.local_phase(abi,CASE,"NORMAL_EXIT")
    print(abi,CASE,"NORMAL_EXIT","VERIFIED")
    return True
