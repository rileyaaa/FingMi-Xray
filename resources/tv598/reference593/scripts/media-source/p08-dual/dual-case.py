"""A single ordinary dual-subtitle stock TV journey. No network beyond the existing loopback fixture."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import runpy
import socket
import time

HERE=Path(__file__).resolve().parent
E01=(12139,"a9f1af5206b1e762e43c4a7ab45218c8380a961bbb39cd5f1e8344c453d0dfe4")
E02=(31560,"b4bb507d9627022b4100fe44c85d30bad250d9f433e8c37abdc381501f3166d8")
REQUEST="/atlas-ep02.mkv"
PKG="com.fongmi.android.tv"
MODES=("DEFAULT","SELECT","OFF")
STEPS=("PRIMARY_BEFORE_DUAL","TWO_DISTINCT_SUBTITLE_TRACKS","PRIMARY_RETAINS_AFTER_OFF","NORMAL_BACK_AND_RELEASE")
UI={
   "DEFAULT":("P08_DUAL_READ_DEFAULT","P08_DUAL_REMOTE_DEFAULT_WITNESSED","P08_DUAL_FRAME_PRIMARY"),
   "SELECT":("P08_DUAL_SELECT_TRACK","P08_DUAL_REMOTE_SECOND_WITNESSED","P08_DUAL_FRAME_BOTH"),
   "OFF":("P08_DUAL_SECONDARY_OFF","P08_DUAL_REMOTE_OFF_WITNESSED","P08_DUAL_FRAME_PRIMARY")
}
MIN_RUN=625.0
CLEANUP=35.0
OP_LIMIT=570.0
CUES=runpy.run_path(str(HERE/"dual-device-wire.py"))
class Stop(ValueError):pass
def need(ready,code):
    if not ready:raise Stop(code)
def private_status(proc,expected):
    return (getattr(proc,"returncode",None)==0 and type(getattr(proc,"stdout",None)) is str and
            len(proc.stdout)<=256 and proc.stdout.splitlines()==[
                "INSTRUMENTATION_STATUS: probe="+expected, "INSTRUMENTATION_STATUS_CODE: 1",
                "INSTRUMENTATION_RESULT: signal=WITNESSED","INSTRUMENTATION_CODE: -1"])
def pinned(path,pin):
    p=Path(path)
    need(p.is_file() and not p.is_symlink(),"DUAL_FIXTURE_NOT_REGULAR")
    with p.open("rb") as f: raw=f.read(pin[0]+1)
    need((len(raw),hashlib.sha256(raw).hexdigest())==pin,"DUAL_FIXTURE_IDENTITY")
    return raw

@dataclass(frozen=True)
class Scope:
    attempt:int
    sdk:int
    abi:str
    armed:bool
    disposable:bool
    stock_sha:str
    helper_sha:str

def admits(scope,deadline,*,now,only_loopback):
    valid=lambda x:type(x) is str and re.fullmatch(r"[a-f0-9]{64}",x) is not None
    return (type(scope) is Scope and type(scope.attempt) is int and scope.attempt==1 and
       type(scope.sdk) is int and scope.sdk==30 and scope.abi=="arm64-v8a" and
       scope.armed is True and scope.disposable is True and valid(scope.stock_sha) and
       valid(scope.helper_sha) and scope.stock_sha!=scope.helper_sha and
       type(deadline) is float and 625.0<=deadline-now<=1120.0 and only_loopback())
def loopback():
    try:return {name for _,name in socket.if_nameindex()}=={"lo"}
    except OSError:return False

def journey(io, report, *, cut, uid, pid, codec, origin,census,run_clock=time.monotonic):
    """Stops on first missing witness; only emits reached prefix, and cleanup is independent."""
    current=io.before_phase()
    need(codec["scope"](current,pid) and current.owner==(pid,uid,0) and codec["same"](origin,current),
         "DUAL_EPISODE_OWNER_CHANGED")
    before_any=(current.updated,current.position)
    for mode,key in zip(MODES,STEPS):
        active=io.before_phase()
        need(run_clock()+21<cut and codec["scope"](active,pid) and active.owner==(pid,uid,0) and
             codec["same"](origin,active) and before_any[0]<=active.updated and before_any[1]<=active.position and
             0<=active.position<130_000,
             "DUAL_BEFORE_MODE_OWNER_OR_CLOCK")
        dialog=io.open_settings()
        need(type(dialog) is str and dialog and dialog!=census and io.current_window()==dialog,
             "DUAL_DIALOG_OWNER_UNWITNESSED")
        mode_cmd,want,optical=UI[mode]
        need(private_status(io.instrument(mode_cmd,15),want),"DUAL_REMOTE_"+mode+"_UNWITNESSED")
        need(io.current_window()==dialog and io.same_playing(active),"DUAL_DIALOG_STATE_CHANGED")
        need(io.close_settings(dialog,census),"DUAL_NORMAL_SETTINGS_BACK_UNWITNESSED")
        need(io.current_window()==census and io.same_playing(active),"DUAL_FULLSCREEN_WINDOW_CHANGED")
        raw,samples,final_guest_cut=io.capture(optical,mode,cut)
        flaw=CUES["proof_reason"](mode,raw,samples,codec=codec,base=active,pid=pid,uid=uid,
                                  cutoff_ms=final_guest_cut)
        if flaw is not None:
            need(flaw in CUES["REASONS"],"DUAL_PROOF_REFUSED")
            raise Stop("DUAL_"+mode+"_"+flaw+"_UNWITNESSED")
        need(io.current_window()==census and io.same_playing(active) and run_clock()<cut,"DUAL_AFTER_CAPTURE_OWNER_CHANGED")
        before_any=(samples[-1].media.updated,samples[-1].media.position)
        report(key)
    need(io.normal_exit(census) and run_clock()<cut,"DUAL_NORMAL_RELEASE_UNWITNESSED")
    report(STEPS[-1])
    return True
