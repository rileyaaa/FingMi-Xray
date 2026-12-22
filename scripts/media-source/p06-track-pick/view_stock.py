"""Isolated normal VIEW alternative; leave the existing catalogue path unchanged."""
import re
import runpy
import socket
import time
from pathlib import Path

D=Path(__file__).resolve().parent
M=runpy.run_path(str(D/"view_admission.py"))
J=runpy.run_path(str(D/"journey.py"))
W=J["W"]
O=runpy.run_path(str(D/"view_ordinary.py"))
SCOPE="tv-p06-view-audio"
CASE="P06_ORDINARY_VIEW_AUDIO"
VERSION=91
APP=M["PKG"];MODULE="org.fingmi593.wholeproof";INST=MODULE+"/.WholeProof"

def view_once(tv,vod,engine,codec,controls,emit,*,scope,ci,apk_sha,helper_sha,media,size,sha,deadline,
              observe,reverse,now=time.monotonic,sleep=time.sleep,ports=socket.if_nameindex):
    need=tv["require"];wait=tv["wait"];raw=tv["shell"]
    state=ci.load()
    target=state.get("tests",{}).get("arm64-v8a",{})
    need(scope==SCOPE and ci.who.get("attempt")=="1" and ci.who.get("job")=="android-test" and
         state.get("identity")==ci.who and state.get("v")==VERSION and state.get("phase")=="ANDROID_READY" and state.get("final") is None and
         set(state.get("tests",{}))=={"arm64-v8a"} and target.get("apk_sha256")==apk_sha and
         target.get("install")=="VERIFIED" and target.get("cases")=={CASE:"STARTED"} and
         target.get("proof",{})=={} and {n for _,n in ports()}=={"lo"} and
         all(type(x) is str and re.fullmatch("[0-9a-f]{64}",x) for x in (apk_sha,helper_sha)) and
         185<=deadline-now()<=1120,"P06_VIEW_HOSTED_SCOPE")
    need(observe["installed"](raw,APP)==apk_sha and observe["installed"](raw,MODULE)==helper_sha,
         "P06_VIEW_EXACT_PAIR")
    need(tuple(raw("getprop",x,timeout=3) for x in ("ro.build.version.sdk","ro.kernel.qemu",
                                                    "ro.dalvik.vm.native.bridge","sys.boot_completed"))==
         ("30","1","libndk_translation.so","1"),"P06_VIEW_API_ABI")
    need(raw("pm","list","instrumentation",MODULE,timeout=3) in (
        f"instrumentation:{INST} (target={MODULE})",f"instrumentation:{MODULE}/{MODULE}.WholeProof (target={MODULE})"),
         "P06_VIEW_HELPER_ATTESTATION")
    need(engine["choose"](tv,vod,controls,"EXO")=="EXO","P06_VIEW_EXO_PREFERENCE")
    stages=[]
    def append(fact):
        need(len(stages)<5 and J["STEP"][len(stages)]==fact,"P06_VIEW_STAGE_ORDER")
        stages.append(fact)
        if len(stages)<5:emit(fact)
    with M["local_asset"](media,size,sha,clock=now) as (origin,body):
        with reverse(tv,int(origin.rsplit(":",1)[1])):
            entry=M["Entry"](tv,origin,body,deadline-15,clock=now,sleep=sleep)
            original=entry.open_once()
            own=O["Ordinary"](entry,controls)
            arrival=own.enter(original,min(entry.deadline-85,now()+47))
            need(arrival in O["ARRIVED"],O["entry_reason"](arrival))
            print("P06_VIEW_SURFACE",arrival,flush=True)
            need(own.same_player(original) and
                 engine["active"]("EXO",controls,entry.same_player,codec["same"],need) and
                 own.same_player(original),"P06_VIEW_ACTUAL_EXO")
            anchor=J["Owner"](original.pid,"VideoActivity",original.video,original.tag)
            class Device:
                def now(self):return now()
                def sleep(self,s):sleep(s)
                def current(self):
                    if entry.pid()!=original.pid:return None
                    w=entry.window("VideoActivity")
                    return w if w and entry.pid()==original.pid and entry.window("VideoActivity")==w else None
                def player(self):
                    return anchor if self.current()==original.video else None
                def playback(self):
                    p=entry.same_player()
                    if p is None:return None
                    return J["Media"](anchor,M["TITLE"],None,"EXO",True,p.speed,p.updated,p.position)
                def exact_synthetic_initial_body(self):return body.proved_initial_body()
                def modal_owner(self):
                    w=self.current()
                    return (original.pid,"VideoActivity",w) if w and w!=original.video else None
                def open_normal_audio_menu(self):
                    return bool(self.player()==anchor and controls("AUDIO",timeout=9))
                def instrument(self,mode):
                    need(mode in (*J["CHOICES"],J["READ"]) and self.modal_owner() is not None,
                         "P06_VIEW_AUDIO_MODE")
                    return entry.cmd("am","instrument","-w","-r","-e","mode",mode,INST,timeout=4,check=False)
                def close_normal_audio_menu(self):
                    t=self.modal_owner()
                    need(t is not None,"P06_VIEW_BACK_NO_MODAL")
                    r=self.instrument(J["READ"])
                    try:W["frame"](r.stdout,r.returncode,J["READ"])
                    except ValueError:return False
                    if self.modal_owner()!=t:return False
                    done=entry.cmd("input","dpad","keyevent","KEYCODE_BACK",timeout=4,check=False)
                    return done.returncode==0 and done.stdout=="" and bool(wait(self.player,"P06_VIEW_MENU_BACK",5))
                def release_by_normal_back(self,pin,end):
                    if pin!=anchor or entry.deadline>end:
                        return False
                    result=own.exit(original,entry.deadline)
                    print("P06_VIEW_STANDARD_BACK",O["exit_reason"](result),flush=True)
                    return result in ("DIRECT_HOME_RELEASED","COMPACT_HOME_RELEASED")
            valid=J["run"](Device(),append,asset_time_ms=155000,deadline=entry.deadline,entry="view-asset",
                       note=lambda stage,reason:print("P06_VIEW_PANEL",stage,reason,flush=True))
    need(valid is True and tuple(stages)==J["STEP"] and now()<deadline,"P06_VIEW_CLEAN_EXIT")
    emit(stages[-1])
    return True
