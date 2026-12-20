"""P07 explicit preview/cancel/confirm case. No ADB, unrelated tests or diagnostic output in this contract."""
from pathlib import Path
import runpy
import time

C=runpy.run_path(str(Path(__file__).with_name("seek-preview-ledger.py")))
STEPS=("OWNED_PAUSED_FOCUSED_TIMEBAR","BACK_CANCELLED_PREVIEW_POSITION_HELD",
       "CONFIRMED_PREVIEW_SEEK_AND_ACTUAL_PROGRESS","NORMAL_BACK_AND_RELEASE")
FOCUS="P07_TIMEBAR_FOCUS"
CANCEL_MODE="P07_CANCEL_FOCUSED_PREVIEW"
COMMIT_MODE="P07_COMMIT_FOCUSED_PREVIEW"

FOCUS_FAILURES=frozenset(("STRUCTURE_OR_NEIGHBOR","SNAPSHOT_CHANGED","UP_DISPATCH","UP_NOT_OBSERVED"))
FOCUS_HOLD_REASONS=frozenset(f"P07_{gate}_{reason}_UNWITNESSED" for gate in ("ENTRY","REOPEN")
    for reason in (*FOCUS_FAILURES,"MENU","WINDOW"))

class Refused(ValueError):pass
def need(yes,code):
    if not yes:raise Refused(code)

def ack(raw,expected):
    return type(getattr(raw,"stdout",None)) is str and len(raw.stdout)<=240 and getattr(raw,"returncode",None)==0 and \
      raw.stdout.splitlines()==["INSTRUMENTATION_STATUS: probe="+expected,
                                 "INSTRUMENTATION_STATUS_CODE: 1",
                                 "INSTRUMENTATION_RESULT: signal=WITNESSED",
                                 "INSTRUMENTATION_CODE: -1"]

def focused(io,owner,gate):
    need(gate in ("ENTRY","REOPEN"),"P07_FOCUS_TEST_SCOPE")
    need(io.open_overlay(owner),f"P07_{gate}_MENU_UNWITNESSED")
    need(io.window()==owner,f"P07_{gate}_WINDOW_UNWITNESSED")
    raw=io.probe(FOCUS,owner)
    if ack(raw,"P07_FOCUSED_BAR_WITNESSED"):return
    payload=getattr(raw,"stdout",None)
    if getattr(raw,"returncode",None)==0 and type(payload) is str and payload.isascii() and 0<len(payload)<=240:
        for reason in FOCUS_FAILURES:
            marker="P07_FOCUS_"+reason+"_UNWITNESSED"
            if payload.splitlines()==["INSTRUMENTATION_STATUS: probe="+marker,"INSTRUMENTATION_STATUS_CODE: 1",
                                     "INSTRUMENTATION_RESULT: signal=NO_MATCH","INSTRUMENTATION_CODE: 0"]:
                raise Refused(f"P07_{gate}_{reason}_UNWITNESSED")
    raise Refused("P07_FOCUSED_BAR_UNWITNESSED" if gate=="ENTRY" else "P07_REOPEN_FOCUSED_BAR_UNWITNESSED")

def scoped_pause(proof,seen,prior,owner,session):
    return (type(seen) is C["Sample"] and C["owned"](prior,seen,session) and seen.read.status=="PAUSED" and
            seen.window==owner and 7500<=seen.read.position<=46_000 and
            proof["paused_consistent"](prior.read,seen.read) and abs(seen.read.position-prior.read.position)<=90)

def run(io,proof,report,*,cut,clock=time.monotonic):
    # io implements only exact package/PID/loopback and normal key paths under
    # an isolated signed stock TV runtime. This contract never grants identity itself.
    need(type(cut) is float and cut-clock()>=80 and io.full_fresh_active_movie(),"P07_ENTRY_OR_FRESH_BODY_UNWITNESSED")
    owner=io.window()
    need(type(owner) is str and owner and io.owned_fullscreen(owner),"P07_OWNED_PLAYING_WINDOW_UNWITNESSED")
    need(io.normal_pause(owner),"P07_PAUSE_KEY_UNWITNESSED")
    paused=io.paused_pair(owner,deadline=cut)
    need(type(paused) is tuple and len(paused)==2,"P07_PAUSED_PAIR_UNWITNESSED")
    a,b=paused
    need(a.window==b.window==owner and C["owned"](a,a,a.read) and scoped_pause(proof,b,a,owner,a.read) and
         proof["paused_hold"](a.read,b.read,b.clock-a.clock),"P07_SAME_PAUSED_POSITION_UNWITNESSED")
    focused(io,owner,"ENTRY")
    base=io.sample()
    need(scoped_pause(proof,base,b,owner,a.read),"P07_FOCUSED_PAUSED_POINT_CHANGED")
    report(STEPS[0])
    preview=io.probe(CANCEL_MODE,owner)
    need(ack(preview,C["ON_CANCEL"]),"P07_BACK_KEY_AFTER_PREVIEW_UNWITNESSED")
    cancelled=C["Ack"](float(clock()),owner,C["ON_CANCEL"])
    need(io.owned_fullscreen(owner),"P07_BACK_DID_NOT_DISMISS_OVERLAY")
    stable=io.paused_after(owner,not_before=cancelled.clock+1.24,deadline=cut)
    need(type(stable) is tuple and len(stable)==2,"P07_CANCEL_PAUSE_UNWITNESSED")
    hold_a,hold_b=stable
    need(scoped_pause(proof,hold_a,base,owner,a.read) and scoped_pause(proof,hold_b,hold_a,owner,a.read) and
         1.24<=hold_a.clock-cancelled.clock<=4.5 and proof["paused_hold"](hold_a.read,hold_b.read,hold_b.clock-hold_a.clock),
         "P07_CANCEL_DID_NOT_HOLD_POINT")
    report(STEPS[1])
    focused(io,owner,"REOPEN")
    before_commit=io.sample()
    need(scoped_pause(proof,before_commit,hold_b,owner,a.read),"P07_REOPEN_PAUSED_POINT_CHANGED")
    result=io.probe(COMMIT_MODE,owner)
    need(ack(result,C["ON_COMMIT"]),"P07_CENTER_AFTER_PREVIEW_UNWITNESSED")
    confirm=C["Ack"](float(clock()),owner,C["ON_COMMIT"])
    need(0<confirm.clock-before_commit.clock<=2.5,"P07_COMMIT_PUBLICATION_ANCHOR_STALE")
    playing=io.playing_pair(owner,deadline=cut)
    need(type(playing) is tuple and len(playing)==2,"P07_SEEK_AND_RESUME_CLOCK_UNWITNESSED")
    tests=C["envelope"](proof,base,cancelled,hold_a,hold_b,before_commit,confirm,*playing,cut=cut)
    need(tests==STEPS[1:3],"P07_SEEK_AND_RESUME_CLOCK_UNWITNESSED")
    report(STEPS[2])
    need(io.normal_back_and_release(owner) and clock()<cut,"P07_RELEASE_UNWITNESSED")
    report(STEPS[3])
    return True
