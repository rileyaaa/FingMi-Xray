"""Normal stock TV ARM64/API30 adapter, one app-owned synthetic episode; no workflow enabled here."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path
import re
import runpy
import time

HERE=Path(__file__).resolve().parent
D=runpy.run_path(str(HERE/"dual-case.py"))
need=D["need"]
PKG=D["PKG"]
INSTRUMENT="org.fingmi593.wholeproof/.WholeProof"
S=D["CUES"]["Sample"]
AVOID="DUAL_GUEST_"
ACTIVE_LIMIT=570.

class Actual:
    def __init__(self, tv, vod, proof, codec, controls, *, owner, initial, label, key, inspect, ring,
                 remote, release, deadline, clock=time.monotonic, sleep=time.sleep):
        self.tv,self.vod,self.proof,self.codec,self.controls=tv,vod,proof,codec,controls
        self.owner,self.initial,self.label,self.key,self.inspect=owner,initial,label,key,inspect
        self.remote,self.release,self.cut,self.clock,self.sleep=remote,release,deadline,clock,sleep
        self.pid=int(owner.pid)
        self.ring=ring
        self.playback=owner.window
        self.shell=tv["shell"]
        self.scope=codec["scope"]
    def cap(self,n):
        left=self.cut-self.clock()
        need(left>.25,"DUAL_WORK_CUT")
        return min(n,left)
    def wait(self,action,label,n):
        limit=min(self.cut,self.clock()+n)
        while self.clock()<limit:
            x=action()
            if x and self.clock()<limit:return x
            self.sleep(min(.30,max(0.,limit-self.clock())))
        raise D["Stop"](label)
    def current_window(self):
        self.cap(12)
        return self.remote.window()
    def raw(self):
        return self.shell("dumpsys","media_session",timeout=self.cap(4))
    def before_phase(self):
        need(self.shell("pidof",PKG,timeout=self.cap(3))==self.owner.pid,"DUAL_PLAYER_PROCESS_CHANGED")
        val=self.vod["observed_episode"](self.raw(),self.label,self.proof)
        need(self.shell("pidof",PKG,timeout=self.cap(3))==self.owner.pid,"DUAL_PLAYER_PROCESS_CHANGED")
        return val
    def same_playing(self,anchor):
        x=self.before_phase()
        return self.scope(x,self.pid) and self.codec["same"](anchor,x)
    def open_settings(self):
        self.remote.key(self.remote.strip("text"),"DPAD_CENTER")
        dialog=self.remote.stable("TRACK")
        self.remote.key(self.remote.target("TRACK",dialog,"setting"),"DPAD_CENTER")
        opened=self.remote.stable("SETTINGS",lambda x:x.owner!=dialog.owner,phase="ENTER")
        return opened.owner
    def instrument(self,mode,timeout):
        allowed={k for args in D["UI"].values() for k in (args[0],args[2])}
        need(mode in allowed,"DUAL_UNKNOWN_INSTRUMENT")
        return self.shell("am","instrument","-w","-r","-e","mode",mode,INSTRUMENT,
                          timeout=self.cap(timeout),check=False)
    def close_settings(self,exact,census):
        need(self.current_window()==exact and self.same_playing(self.initial) and self.current_window()==exact,
             "DUAL_NORMAL_SETTINGS_BACK_OWNER")
        self.remote.send("BACK")
        return bool(self.wait(lambda:self.current_window()==census,"DUAL_NORMAL_SETTINGS_BACK_UNWITNESSED",7))
    def capture(self,variant,mode,cut):
        need(variant==D["UI"][mode][2] and cut==self.cut,"DUAL_CAPTURE_SCOPE")
        # Only wait for natural controls expiry. No extra MENU or speculative key.
        self.wait(lambda:self.current_window()==self.playback and self.controls("OWNED_FULLSCREEN",timeout=self.cap(5)),
                  "DUAL_CAPTURE_FULLSCREEN_UNWITNESSED",10)
        def get_sample():
            lo=self.codec["guest_tick"](self.shell)
            # Do not run UI automation here: only shell MediaSession/clock while the optical helper owns its connection.
            x=self.vod["observed_episode"](self.raw(),self.label,self.proof)
            hi=self.codec["guest_tick"](self.shell)
            need(type(lo) is int and type(hi) is int and lo<=hi,"DUAL_GUEST_CLOCK")
            return S(lo,hi,float(self.clock()),x)
        start=self.wait(lambda:(x if self.scope((x:=self.before_phase()),self.pid)
           and self.codec["same"](x,self.initial) and 19800<=x.position<=129000 else None),
           "DUAL_SIMULTANEOUS_CUE_WINDOW_UNWITNESSED",22)
        end=min(self.cut,self.clock()+9)
        frames=[get_sample()]
        with ThreadPoolExecutor(max_workers=1) as executor:
            evidence=executor.submit(self.instrument,variant,7.2)
            for _ in range(20):
                if evidence.done() or self.clock()>=end:break
                frames.append(get_sample())
                self.sleep(.31)
            try:value=evidence.result(timeout=max(.01,end-self.clock()))
            except (OSError,TimeoutError):
                raise D["Stop"]("DUAL_PAIR_HELPER_TIMEOUT") from None
        need(self.clock()<end,"DUAL_PAIR_AFTER_CUTOFF")
        frames.append(get_sample())
        need(self.clock()<end and self.codec["same"](start,frames[-1].media),"DUAL_PAIR_RETURN_OWNER")
        return value,tuple(frames),frames[-1].upper+10
    def normal_exit(self,census):
        need(self.current_window()==census and self.controls("OWNED_FULLSCREEN",timeout=self.cap(5)) and
             self.same_playing(self.initial) and self.current_window()==census,"DUAL_EXIT_SURFACE")
        self.key("BACK")
        detail=self.wait(self.inspect,"DUAL_EXIT_DETAIL_UNWITNESSED",8)
        need(self.label in detail.order and self.inspect()==detail,"DUAL_EXIT_DETAIL_REPLACED")
        self.key("BACK")
        return bool(self.release(self.tv,self.vod,self.pid,min(self.cut,self.clock()+13)))

def run(tv,vod,proof,codec,controls,scope,known_mp4,report,*,deadline,remote_ctor,release,
        identity, clock=time.monotonic,sleep=time.sleep):
    """identity(scope) must attest exact same-job verified stock/helper, not compare claimed strings."""
    need(D["admits"](scope,deadline,now=clock(),only_loopback=D["loopback"]),"DUAL_STOCK_SCOPE_NOT_RUN")
    need(identity(scope) is True,"DUAL_STOCK_RUNTIME_PIN")
    sh=tv["shell"]
    need(sh("getprop","ro.build.version.sdk",timeout=3)=="30" and
         sh("getprop","ro.kernel.qemu",timeout=3)=="1","DUAL_ANDROID11_NOT_RUN")
    known=D["pinned"](known_mp4,D["E01"])
    mkv=D["pinned"](HERE/"dual-distinct-glyphs.mkv",D["E02"])
    cut=min(deadline-D["CLEANUP"],clock()+ACTIVE_LIMIT)
    reverse=tv["adb"]("reverse","--list",timeout=4)
    need(vod["MEDIA"][1]==D["REQUEST"],"DUAL_CATALOG_PATH_CHANGED")
    def wait(fn,reason,n):
        end=min(cut,clock()+n)
        while clock()<end:
            r=fn()
            if r and clock()<end:return r
            sleep(min(.3,max(0.,end-clock())))
        raise D["Stop"](reason)
    def cap(n=0):
        need(clock()+n+.5<cut,"DUAL_ACTIVE_CUT")
    steps=[]
    try:
        with vod["catalog_server"](tv,known,mkv) as (url,ring):
            need(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",url) is not None,"DUAL_MEDIA_ROUTE_NOT_LOOPBACK")
            owner=vod["show_catalog"](tv,url,ring,lambda _:None)
            label=vod["EPISODES"][1]
            inspect,key=vod["direct_detail"](tv,owner,controls)
            detail=wait(inspect,"DUAL_DETAIL_UNWITNESSED",12)
            vod["prime_detail"](tv,detail,inspect,key,lambda _:None)
            vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
            gate=ring.untouched_media_gate(D["REQUEST"])
            key("DPAD_CENTER")
            def sample():
                cap()
                need(sh("pidof",PKG,timeout=3)==owner.pid,"DUAL_PLAYER_PROCESS_CHANGED")
                x=vod["observed_episode"](sh("dumpsys","media_session",timeout=4),label,proof)
                need(sh("pidof",PKG,timeout=3)==owner.pid,"DUAL_PLAYER_PROCESS_CHANGED")
                return x
            pid=int(owner.pid)
            initial=wait(lambda:(x if codec["scope"]((x:=sample()),pid) and ring.full_file_after(D["REQUEST"],gate) else None),
                         "DUAL_COMPLETE_NEW_H264_EPISODE_UNWITNESSED",19)
            need(10000<=initial.owner[1]<=19999,"DUAL_UID_SCOPE")
            vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
            key("DPAD_CENTER")
            cap(20)
            need(bool(controls("OWNED_FULLSCREEN",timeout=5)) and bool(controls("ENGINE_CHECK_EXO",timeout=10)),
                 "DUAL_ACTUAL_EXO_NOT_WITNESSED")
            def popup():
                x=sample()
                return codec["scope"](x,pid) and codec["same"](initial,x)
            remote=remote_ctor(tv,controls,owner,sample,codec,wait,cap,popup_playing=popup)
            io=Actual(tv,vod,proof,codec,controls,owner=owner,initial=initial,label=label,key=key,inspect=inspect,
                      ring=ring,remote=remote,release=release,deadline=cut,clock=clock,sleep=sleep)
            need(io.current_window()==owner.window and identity(scope) is True,"DUAL_OWNER_OR_PACKAGE_CHANGED")
            D["journey"](io,steps.append,cut=cut,uid=initial.owner[1],pid=pid,codec=codec,
                          origin=initial,census=owner.window,run_clock=clock)
    finally:
        need(clock()<deadline and tv["adb"]("reverse","--list",timeout=4)==reverse and clock()<deadline,
             "DUAL_SCOPED_REVERSE_RESTORE_FAILED")
        # Keep a truthful witnessed prefix on the normal later-step refusal;
        # the outer case adds completion only after both scoped package retirements.
        need(tuple(steps)==D["STEPS"][:len(steps)],"DUAL_UNEXPECTED_RECEIPT_PREFIX")
        for item in steps:report(item)
    need(tuple(steps)==D["STEPS"],"DUAL_MISSING_NORMAL_RELEASE")
    return True
