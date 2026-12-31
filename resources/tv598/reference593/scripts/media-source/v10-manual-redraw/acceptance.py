"""Private ARM64 ordinary marker recheck and newly redrawn episodes; owned fresh profile per case."""
from pathlib import Path
import re,runpy,time

ONE,TWO,THREE="V10_SKIP_MANUAL","V10_EPISODE_REDRAW","V10_REPEAT_ONE"
ORDER=(ONE,TWO,THREE)
RUNTIME={ONE:"v10-manual/manual-runtime.py",TWO:"v10-manual-redraw/redraw-device.py",
         THREE:"v10-playback-tail/repeat-device.py"}
MIN={ONE:365,TWO:535,THREE:525}
TERMINAL=("NOT_RUN","VERIFIED","ASSERTION_NOT_MET")

def case_deadline(now,deadline,label):
    cut=min(deadline-45,now+{ONE:520,TWO:660,THREE:640}[label])
    # Reserve the new redraw case if the measured budget supports both; it
    # must not be consumed entirely by the existing manual case. Repeat can
    # only run with sufficient actually remaining time in the same run.
    if label==ONE and now+1140<=deadline:
        cut=min(cut,deadline-660)
    return cut
HANDOFF=45
def need(b,reason):
    if not b:raise ValueError("V10_REDRAW_MANUAL_"+reason)

def run(ci,media,guest,receipt,apk,abi,expected,folder,label,*,deadline):
    initial=receipt.load()
    row=initial.get("tests",{}).get(abi,{})
    cases=row.get("cases",{})
    version=initial.get("v")
    # Preserve the v50 receipt format for historical readback/tests. The
    # existing marker's current v51 runner admits only the two changed cases.
    sequences={ci["V10_REDRAW_MANUAL_VERSION"]:(ORDER,ci["V10_REDRAW_MANUAL_STEPS"]),
               ci["V10_OWNED_CONTROLS_VERSION"]:(ORDER[:2],ci["V10_OWNED_CONTROLS_STEPS"])}
    want, table=sequences.get(version,((),{}))
    before_cases=want[:want.index(label)] if label in want else ()
    shape=(label in want and set(cases)==set((*before_cases,label)) and cases.get(label)=="STARTED"
           and all(cases.get(k) in TERMINAL for k in before_cases))
    who=receipt.who
    need(label in RUNTIME and abi=="arm64-v8a" and type(expected) is str and re.fullmatch("[a-f0-9]{64}",expected)
         and shape and initial.get("identity")==who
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
    runtime=load(RUNTIME[label])
    vod=load("tv-ci-vod.py")
    storage=load("tv-ci-source-storage.py")
    reverse=load("v06-profile/profile-journey.py")["reverse"]
    absence=load("v06-profile/session-release.py")["app_absence_status"]
    steps=table[label]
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
        baseline=(guest,vod,media["MEDIA"])
        if label!=ONE:baseline=(*baseline,storage)
        need(runtime["run"](*baseline,controls,emit,scope=(label,abi,30,"1",expected),deadline=cut,
                            reverse=reverse,app_absence=absence) is True,"INCOMPLETE")
    need(tuple(seen)==steps and deadline-time.monotonic()>10 and time.monotonic()>=before and
         not adb("reverse","--list").strip() and not adb("forward","--list").strip(),"CLEANUP_NOT_VERIFIED")
    receipt.local_phase(abi,label,steps[-1])
    print(abi,label,steps[-1],"VERIFIED")
    return True
