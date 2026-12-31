"""Private ARM64 V10 follow-up, one stock install and owned fresh profile per case."""
from pathlib import Path
import re,runpy,time

ONE,TWO="V10_PRELOAD","V10_REPEAT_ONE"
RUNTIME={ONE:"device-runtime.py",TWO:"repeat-device.py"}
MIN={ONE:510,TWO:525}
HANDOFF=45
def need(b,reason):
    if not b:raise ValueError("V10_PLAYBACK_TAIL_"+reason)

def run(ci,media,guest,receipt,apk,abi,expected,folder,label,*,deadline):
    initial=receipt.load()
    row=initial.get("tests",{}).get(abi,{})
    cases=row.get("cases",{})
    shape=(cases=={ONE:"STARTED"}) if label==ONE else (
        set(cases)=={ONE,TWO} and cases.get(ONE) in ("NOT_RUN","VERIFIED","ASSERTION_NOT_MET") and cases.get(TWO)=="STARTED")
    who=receipt.who
    need(label in RUNTIME and abi=="arm64-v8a" and type(expected) is str and re.fullmatch("[a-f0-9]{64}",expected)
         and shape and initial.get("v")==ci["V10_PLAYBACK_TAIL_VERSION"] and initial.get("identity")==who
         and set(initial.get("tests",{}))=={abi} and initial.get("phase")=="ANDROID_READY"
         and who.get("attempt")=="1" and who.get("job")=="android-test"
         and row.get("install")=="VERIFIED" and row.get("apk_sha256")==expected and label not in row.get("proof",{}),"ADMISSION")
    if type(deadline) is not float or deadline-time.monotonic()<MIN[label]+HANDOFF:
        return False
    # A failed/short first case may still be reported, but never run a
    # second journey next to any live reverse/forward mapping from it.
    adb=guest["adb"]
    need(not adb("reverse","--list").strip() and not adb("forward","--list").strip(),"INHERITED_MAPPING")
    folder=Path(folder)
    load=lambda name:runpy.run_path(str(folder/name))
    runtime=load("v10-playback-tail/"+RUNTIME[label])
    vod=load("tv-ci-vod.py")
    storage=load("tv-ci-source-storage.py")
    reverse=load("v06-profile/profile-journey.py")["reverse"]
    absence=load("v06-profile/session-release.py")["app_absence_status"]
    steps=ci["V10_PLAYBACK_TAIL_STEPS"][label]
    need(runtime["CASE"]==label and tuple(runtime["STEPS"])==steps and runtime["MIN"]==MIN[label],"RUNTIME_SCOPE")
    before=time.monotonic();cut=deadline-HANDOFF
    seen=[]
    def emit(step):
        need(len(seen)<len(steps) and step==steps[len(seen)] and time.monotonic()<cut,"ORDER")
        seen.append(step)
        if step!=steps[-1]:
            receipt.local_phase(abi,label,step)
            print(abi,label,step,"VERIFIED")
    with media["helper"](guest,apk.parent,who) as controls:
        need(callable(controls),"HELPER_UNAVAILABLE")
        if cut-time.monotonic()<MIN[label]:
            return False
        need(runtime["run"](guest,vod,media["MEDIA"],storage,controls,emit,scope=(label,abi,30,"1",expected),
                            deadline=cut,reverse=reverse,app_absence=absence) is True,"INCOMPLETE")
    need(tuple(seen)==steps and deadline-time.monotonic()>10 and time.monotonic()>=before and
         not adb("reverse","--list").strip() and not adb("forward","--list").strip(),"CLEANUP_NOT_VERIFIED")
    receipt.local_phase(abi,label,steps[-1])
    print(abi,label,steps[-1],"VERIFIED")
    return True
