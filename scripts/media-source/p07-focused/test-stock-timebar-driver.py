"""Run the real stock P07 adapter up to the public Android input and dumpsys boundary using a fake device."""
from pathlib import Path
import runpy
from types import SimpleNamespace as NS
P=Path(__file__).resolve().parent.parent
V=runpy.run_path(str(P/"tv-ci-vod.py"));M=runpy.run_path(str(P/"tv-ci-media-proof.py"))
Q=runpy.run_path("stock-timebar-route.py");X=Q["X"]
label=V["EPISODES"][2];show=V["SHOW"];pkg=Q["PKG"]
token="1ca5a"
class Fake:
    def __init__(self,refuse=None):
        self.refuse=refuse;self.now=401.;self.mark=25001;self.seekstamp=0.;self.record="plain_anchor"
        self.state="PLAYING";self.position=13500;self.rail=False;self.back=0;self.events=[];self.initial=None
    def clock(self):return self.now
    def sleep(self,s):self.now+=s
    def need(self,cond,name):
        if not cond:raise ValueError(name)
    def point(self):
        self.now+=.11
        current=self.position
        if self.state=="PLAYING":
            current+=int((self.now-401.)*1000)
            if self.seekstamp:
                current=self.position+int((self.now-self.seekstamp)*1000)
            self.mark=int(25001+(self.now-401)*1000)
        t="Atlas Episode One" if self.refuse=="wrong episode" and self.events else label
        return (f"MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\n"
          f"    {self.record} {pkg}/{self.record} (userId=0)\n"
          f"      ownerPid=461, ownerUid=10297, userId=0\n      package={pkg}\n      active=true\n"
          f"      metadata: size=3, description={show}, {t}, null\n"
          f"      state=PlaybackState {{state={self.state}({2 if self.state=='PAUSED' else 3}), position={current}, "
          f"buffered position=60000, speed={0.0 if self.state=='PAUSED' else 1.0}, updated={self.mark}}}\n")
    def shell(self,*args,timeout=20,check=True):
        assert 0<timeout<=20,args
        if args==("pidof",pkg):return "461" if self.refuse!="foreign" else "867"
        if args==("dumpsys","window"):
            if self.back>=2:return f"  mCurrentFocus=Window{{11ade u0 {pkg}/.ui.activity.HomeActivity}}"
            return f"  mCurrentFocus=Window{{{token} u0 {pkg}/.ui.activity.VideoActivity}}"
        if args==("dumpsys","media_session"):return self.point()
        if args[:3]==("input","dpad","keyevent"):
            key=args[3];self.events.append(key)
            if key=="KEYCODE_DPAD_CENTER":
                assert self.state=="PLAYING" and not self.rail
                self.position+=int((self.now-401.)*1000);self.state="PAUSED";self.mark+=100
            elif key=="KEYCODE_MENU":
                assert not self.rail and self.state=="PAUSED";self.rail=True
            else:raise AssertionError(args)
            return NS(returncode=0,stdout="")
        if args[:4]==("am","instrument","-w","-r"):
            mode=args[6];assert args[4:6]==("-e","mode") and args[7]==Q["HELPER"] and self.rail
            self.events.append(mode)
            self.now+=.21
            if mode==X["FOCUS"]:tag="P07_FOCUSED_BAR_WITNESSED"
            elif mode==X["CANCEL_MODE"]:
                tag="P07_CANCEL_KEY_ACK"
                self.rail=False
                if self.refuse=="cancel seek":self.position+=10000
            elif mode==X["COMMIT_MODE"]:
                tag="P07_COMMIT_KEY_ACK";self.rail=False;self.state="PLAYING";self.seekstamp=self.now
                if self.refuse!="no seek":self.position+=10000
            else:raise AssertionError(args)
            return NS(returncode=0,stdout=f"INSTRUMENTATION_STATUS: probe={tag}\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
        raise AssertionError(args)
    def controls(self,mode,*,timeout):
        assert mode=="OWNED_FULLSCREEN";return not self.rail
    def key(self,key):
        assert key=="BACK";self.events.append("BACK"); self.back+=1
    def inspect(self):
        return NS(order=(label,)) if self.back==1 else None
    def release(self,tv,vod,pid,deadline):
        self.events.append("RELEASE")
        return pid==461 and self.back==2 and deadline>self.clock() and self.refuse!="release"

def result(fail):
    f=Fake(fail)
    data=V["observed_episode"](f.point(),label,M)
    assert data is not None and data.owner==(461,10297,0)
    tv={"shell":f.shell,"require":f.need}
    driver=Q["Driver"](tv,V,M,f.controls,NS(pid="461",window=token),label,data,f.inspect,f.key,f.release,
                       cut=510.,clock=f.clock,sleep=f.sleep)
    stages=[]
    try:r=X["run"](driver,M,stages.append,cut=510.,clock=f.clock)
    except ValueError as err:r=str(err)
    return f,stages,r

if __name__=="__main__":
    f,steps,done=result(None)
    assert done is True and tuple(steps)==X["STEPS"],(f.events,steps,done)
    assert f.events.count("KEYCODE_MENU")==2 and f.events.count("KEYCODE_DPAD_CENTER")==1 and f.events[-3:]==["BACK","BACK","RELEASE"]
    for fail,p in (("wrong episode",0),("foreign",0),("cancel seek",1),("no seek",2),("release",3)):
        f,steps,done=result(fail)
        assert len(steps)==p and done is not True,(fail,f.events,steps,done)
    print("P07_STOCK_DRIVER_TYPED_ADB 1 full / 5 refusal prefixes; real Android MediaSession formatter parser over fake logs, no Android.")
