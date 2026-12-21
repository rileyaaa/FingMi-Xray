"""Stock normal VOD menu/audio/release entry for a disposable already-attested Android 11 job."""
from pathlib import Path
import runpy,time

D=Path(__file__).resolve().parent
J=runpy.run_path(str(D/"journey.py"))
A=runpy.run_path(str(D/"asset.py"))
W=J["W"]
MODULE="org.fingmi593.wholeproof"
INST=MODULE+"/.WholeProof"
PKG="com.fongmi.android.tv"

def stock_once(tv,vod,fmt,proof,codec,engine,release,controls,emit,*,mp4,media,size,sha,deadline,
               expected_app_sha,expected_helper_sha,observe):
    require=tv["require"]; wait=tv["wait"]; raw=tv["shell"]
    require(observe["only_loopback"]() and type(deadline) is float and deadline-time.monotonic()>=175
            and A["validate"](media,size,sha) and type(mp4) is bytes and mp4[4:8]==b"ftyp"
            and type(expected_app_sha) is str and type(expected_helper_sha) is str
            and observe["installed"](raw,PKG)==expected_app_sha and observe["installed"](raw,MODULE)==expected_helper_sha,
            "P06_NORMAL_AUDIO_STOCK_SCOPE")
    require(tuple(raw("getprop",x,timeout=3) for x in ("ro.build.version.sdk","ro.kernel.qemu",
                                                    "ro.dalvik.vm.native.bridge","sys.boot_completed"))
            ==("30","1","libndk_translation.so","1"),"P06_NORMAL_AUDIO_STOCK_ABI")
    require(raw("pm","list","instrumentation",MODULE,timeout=3) in (
        f"instrumentation:{INST} (target={MODULE})",f"instrumentation:{MODULE}/{MODULE}.WholeProof (target={MODULE})"),
        "P06_NORMAL_AUDIO_HELPER_ATTESTATION")
    require(engine["choose"](tv,vod,controls,"EXO")=="EXO","P06_NORMAL_AUDIO_EXO_PREFERENCE_UNWITNESSED")
    with fmt["catalog"](tv,vod,mp4,media,A["InitialCoverage"]) as (origin,coverage):
        owner=vod["show_catalog"](tv,origin,coverage,lambda _:None)
        pid=int(owner.pid); label=vod["EPISODES"][1]
        require(vod["SHOW"]==J["LABEL"] and label==J["EPISODE"],"P06_AUDIO_CANONICAL_EPISODE")
        inspect,key=vod["direct_detail"](tv,owner,controls)
        first=wait(inspect,"P06_AUDIO_INITIAL_DETAIL_UNWITNESSED",12)
        vod["prime_detail"](tv,first,inspect,key,lambda _:None)
        v={**tv,"key":key}
        vod["choose_dpad"](v,inspect,"episode",{label})
        coverage.arm()
        key("DPAD_CENTER")
        def player():
            owner.verify(tv,"P06_AUDIO_VIDEO_OWNER")
            actual=vod["observed_episode"](raw("dumpsys","media_session",timeout=4),label,proof)
            owner.verify(tv,"P06_AUDIO_VIDEO_OWNER")
            return actual if codec["scope"](actual,pid) else None
        started=wait(lambda:player() if coverage.proved_initial_body() else None,"P06_AUDIO_KNOWN_INITIAL_MEDIA_UNWITNESSED",18)
        vod["choose_dpad"](v,inspect,"episode",{label})
        key("DPAD_CENTER")
        require(controls("OWNED_FULLSCREEN",timeout=5),"P06_AUDIO_INITIAL_FULLSCREEN_UNWITNESSED")
        require(engine["active"]("EXO",controls,player,codec["same"],require),"P06_AUDIO_ACTUAL_EXO_UNWITNESSED")
        require(codec["same"](started,player()),"P06_AUDIO_SAME_SEEDED_MEDIA")
        anchor=J["Owner"](pid,"VideoActivity",owner.window,started.record_tag)
        class Device:
            now=staticmethod(time.monotonic); sleep=staticmethod(time.sleep)
            def current(self):
                if raw("pidof",PKG,timeout=2)!=owner.pid:return None
                return vod["current_window"](tv,"VideoActivity")
            def player(self):
                return anchor if self.current()==owner.window else None
            def playback(self):
                item=player()
                if item is None or not codec["same"](started,item):return None
                return J["Media"](anchor,J["LABEL"],label,"EXO",True,item.speed,item.updated,item.position)
            def exact_synthetic_initial_body(self):return coverage.proved_initial_body()
            def modal_owner(self):
                w=self.current()
                return (pid,"VideoActivity",w) if w and w!=owner.window else None
            def open_normal_audio_menu(self):
                return bool(self.player()==anchor and controls("AUDIO",timeout=9))
            def instrument(self,mode):
                require(mode in (*J["CHOICES"],J["READ"]) and self.modal_owner() is not None,
                        "P06_AUDIO_INSTRUMENT_SCOPE")
                return raw("am","instrument","-w","-r","-e","mode",mode,INST,timeout=4,check=False)
            def close_normal_audio_menu(self):
                seen=self.modal_owner()
                require(seen is not None,"P06_AUDIO_CLOSE_WRONG_WINDOW")
                reply=self.instrument(J["READ"])
                try:W["frame"](reply.stdout,reply.returncode,J["READ"])
                except ValueError:return False
                if self.modal_owner()!=seen:return False
                vod["dpad_key"](tv,"BACK","P06_AUDIO_MENU_BACK_ACK")
                return bool(wait(self.player,"P06_AUDIO_NORMAL_MENU_BACK_UNWITNESSED",5))
            def release_by_normal_back(self,pin,end):
                if self.player()!=pin or time.monotonic()+20>=end:return False
                if not controls("OWNED_FULLSCREEN",timeout=5):return False
                key("BACK")
                detail=wait(inspect,"P06_AUDIO_NORMAL_DETAIL_BACK_UNWITNESSED",7)
                if label not in detail.order or inspect()!=detail:return False
                key("BACK")
                return observe["strict_release"](tv,vod,release,pid,min(end,time.monotonic()+13))
        return J["run"](Device(),emit,asset_time_ms=155000,deadline=deadline)
