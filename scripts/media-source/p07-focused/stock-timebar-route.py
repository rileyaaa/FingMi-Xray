"""Ordinary stock VOD preview case using only the existing synthetic catalogue and safe helper."""
from pathlib import Path
import hashlib
import re
import runpy
import socket
import time

HOME=Path(__file__).resolve().parent
X=runpy.run_path(str(HOME/"focused-preview-case.py"))
Scope=__import__("types").SimpleNamespace
PKG="com.fongmi.android.tv"
HELPER="org.fingmi593.wholeproof/.WholeProof"
CLIP=(24246,"bac2559a56c85efbfbacd5aa7d5987b41bef1c28501198a1166ce80ad9f5c025")
E01=(12139,"a9f1af5206b1e762e43c4a7ab45218c8380a961bbb39cd5f1e8344c453d0dfe4")
E02=(31560,"b4bb507d9627022b4100fe44c85d30bad250d9f433e8c37abdc381501f3166d8")

def pin(p,pin):
    p=Path(p)
    X["need"](p.is_file() and not p.is_symlink(),"P07_OWNED_MEDIA_NOT_REGULAR")
    with p.open("rb") as f:raw=f.read(pin[0]+1)
    X["need"]((len(raw),hashlib.sha256(raw).hexdigest())==pin,"P07_OWNED_MEDIA_PIN")
    return raw

class Driver:
    def __init__(self,tv,vod,proof,controls,owner,label,initial,inspect,key,release,*,cut,clock=time.monotonic,sleep=time.sleep):
        self.tv,self.vod,self.proof,self.controls=tv,vod,proof,controls
        self.owner,self.label,self.initial,self.inspect,self.key,self.release=owner,label,initial,inspect,key,release
        self.cut,self.clock,self.sleep=cut,clock,sleep
    def budget(self,n):
        d=self.cut-self.clock()
        X["need"](d>.25,"P07_ACTIVE_DEADLINE")
        return min(n,d)
    def wait(self,predicate,maximum):
        end=min(self.cut,self.clock()+maximum)
        while self.clock()<end:
            found=predicate()
            if found and self.clock()<end:return found
            self.sleep(min(.28,max(0,end-self.clock())))
        return None
    def window(self):
        self.budget(5)
        if self.tv["shell"]("pidof",PKG,timeout=3)!=self.owner.pid:return None
        return self.vod["current_window"](self.tv,"VideoActivity")
    def sample_any(self,paused):
        if self.window()!=self.owner.window:return None
        raw=self.tv["shell"]("dumpsys","media_session",timeout=self.budget(4))
        row=self.vod["observed_episode"](raw,self.label,self.proof,paused=paused)
        if row is None or row.owner!=self.initial.owner or row.record_tag!=self.initial.record_tag or self.window()!=self.owner.window:
            return None
        return X["C"]["Sample"](float(self.clock()),self.owner.window,row)
    def sample(self):
        return self.sample_any(True)
    def full_fresh_active_movie(self):
        return bool(self.sample_any(False))
    def owned_fullscreen(self,w):
        if w!=self.owner.window:return False
        return bool(self.window()==w and self.controls("OWNED_FULLSCREEN",timeout=self.budget(5)) and self.window()==w)
    def normal_pause(self,w):
        ready=self.wait(lambda:(x if (x:=self.sample_any(False)) is not None and 9500<=x.read.position<=30000 else None),20)
        if ready is None or self.window()!=w or not self.owned_fullscreen(w):return False
        self.vod["dpad_key"](self.tv,"DPAD_CENTER","P07_NORMAL_PAUSE_KEY_UNCONFIRMED")
        return True
    def paused_pair(self,w,*,deadline):
        return self.paused_after(w,not_before=self.clock(),deadline=deadline)
    def paused_after(self,w,*,not_before,deadline):
        X["need"](w==self.owner.window and deadline==self.cut and 0<=not_before<=self.cut,"P07_PAUSED_READ_SCOPE")
        first=self.wait(lambda:(x if self.clock()>=not_before and (x:=self.sample()) is not None else None),4)
        if first is None:return ()
        hold=self.wait(lambda:(y if self.clock()-first.clock>=.85 and (y:=self.sample()) is not None and
              self.proof["paused_hold"](first.read,y.read,y.clock-first.clock) else None),3)
        return (first,hold) if hold is not None else ()
    def open_overlay(self,w):
        if not self.owned_fullscreen(w) or self.sample() is None or self.window()!=w:return False
        self.vod["dpad_key"](self.tv,"MENU","P07_OPEN_OWNED_MENU_UNCONFIRMED")
        return self.window()==w
    def probe(self,mode,w):
        X["need"](mode in (X["FOCUS"],X["CANCEL_MODE"],X["COMMIT_MODE"]) and w==self.owner.window and
                  self.sample() is not None and self.window()==w,"P07_PROBE_SCREEN_SCOPE")
        return self.tv["shell"]("am","instrument","-w","-r","-e","mode",mode,HELPER,
                                timeout=self.budget(5),check=False)
    def playing_pair(self,w,*,deadline):
        if w!=self.owner.window or deadline!=self.cut:return ()
        first=self.wait(lambda:self.sample_any(False),4.8)
        if first is None:return ()
        second=self.wait(lambda:(x if (x:=self.sample_any(False)) is not None and
             self.proof["publication_pair"](first.read,x.read,x.clock-first.clock)=="POSITION_ADVANCED" else None),5)
        return (first,second) if second is not None else ()
    def normal_back_and_release(self,w):
        # Let the real player hide its controls. Never press MENU on an unknown state.
        if not self.wait(lambda:self.owned_fullscreen(w),12) or self.sample_any(False) is None:return False
        self.key("BACK")
        new=self.wait(self.inspect,6)
        if new is None or self.label not in new.order or self.inspect()!=new:return False
        self.key("BACK")
        return self.release(self.tv,self.vod,int(self.owner.pid),min(self.cut,self.clock()+13))

def run(tv,vod,proof,controls,scope,clips,report,*,deadline,release,identity,clock=time.monotonic,sleep=time.sleep):
    ask=X["need"]
    expected_fields={"abi","sdk","attempt","stock","helper","disposable"}
    ask(type(scope) is Scope and set(vars(scope))==expected_fields and scope.abi=="arm64-v8a" and scope.sdk==30
        and type(scope.attempt) is int and scope.attempt==1 and scope.disposable is True
        and all(type(x) is str and re.fullmatch(r"[a-f0-9]{64}",x) for x in (scope.stock,scope.helper))
        and scope.stock!=scope.helper and type(deadline) is float and 555<=deadline-clock()<=1120 and
        {name for _,name in socket.if_nameindex()}=={"lo"} and identity(scope) is True,"P07_SCOPE_NOT_RUN")
    sh=tv["shell"]
    ask(sh("getprop","ro.build.version.sdk",timeout=3)=="30" and sh("getprop","ro.kernel.qemu",timeout=3)=="1","P07_API30_NOT_RUN")
    baseline=tv["adb"]("reverse","--list",timeout=4)
    intro=pin(clips[0],E01)
    mkv=pin(clips[1],E02)
    mp4=pin(HOME/"timebar-stock.mp4",CLIP)
    cut=min(deadline-38,clock()+480.)
    seen=[]
    try:
        with vod["catalog_server"](tv,intro,mkv,third_mp4=mp4) as (origin,journal):
            ask(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) is not None,"P07_CLIP_ORIGIN_SCOPE")
            label,path=vod["EPISODES"][2],vod["MEDIA"][2]
            owner=vod["show_catalog"](tv,origin,journal,lambda _:None)
            inspect,key=vod["direct_detail"](tv,owner,controls)
            row=tv["wait"](inspect,"P07_DETAIL_UNWITNESSED",12)
            vod["prime_detail"](tv,row,inspect,key,lambda _:None)
            vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
            fence=journal.untouched_media_gate(path)
            key("DPAD_CENTER")
            vod["advance_episode"](tv,proof,label,owner,lambda:journal.full_file_after(path,fence))
            vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
            key("DPAD_CENTER")
            ask(bool(controls("OWNED_FULLSCREEN",timeout=5)) and bool(controls("ENGINE_CHECK_EXO",timeout=8)),
                "P07_REAL_STOCK_EXO_UNWITNESSED")
            initial=vod["observed_episode"](sh("dumpsys","media_session",timeout=4),label,proof)
            ask(initial is not None and initial.owner[0]==int(owner.pid) and identity(scope) is True,
                "P07_STARTED_OWNER_OR_PACKAGE")
            bridge=Driver(tv,vod,proof,controls,owner,label,initial,inspect,key,release,cut=cut,clock=clock,sleep=sleep)
            X["run"](bridge,proof,seen.append,cut=cut,clock=clock)
    finally:
        ask(clock()<deadline and tv["adb"]("reverse","--list",timeout=4)==baseline and clock()<deadline,
            "P07_REVERSE_RESTORE_UNWITNESSED")
        for stage in seen:report(stage)
    return tuple(seen)==X["STEPS"]
