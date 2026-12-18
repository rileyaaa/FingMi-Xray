"""Host-only fake Android action channel; real clock/ownership parsers and sidecar ledger."""
from pathlib import Path
import runpy
from types import SimpleNamespace

H=Path(__file__).resolve().parent
Q=H
V=runpy.run_path(str(Q/"tv-ci-vod.py"))
P=runpy.run_path(str(Q/"tv-ci-media-proof.py"))
CO=runpy.run_path(str(Q/"tv-ci-vod-codec.py"))
C=runpy.run_path(str(Q/"tv-ci-cue.py"))
F=runpy.run_path(str(H/"tv-ci-subtitle-sidecar.py"))
X=runpy.run_path(str(H/"tv-ci-subtitle-episode.py"))
TITLE=V["EPISODES"]


class Stop(Exception):pass
def req(b,reason):
    if not b:raise Stop(reason)


class Device:
    def __init__(self,case):
        self.case=case
        self.now=0.
        self.owner=SimpleNamespace(pid="4242",verify=lambda *_:req(self.surface in ("detail","full"),"OWNER"))
        self.gate=F["EpisodeGate"]()
        self.surface="detail";self.episode=None;self.start=None;self.target=None
        self.keys=[];self.notes=[];self.published=0
        self.full_checks=0

    def shell(self,*a,timeout):
        if a==("pidof",V["PKG"]):
            return "4242"
        if a==("cat","/proc/uptime"):
            shifted=12.0 if self.case=="stale-clock" else 0.
            return f"{10.+self.now+shifted:.2f} 11.00"
        if a!=("dumpsys","media_session"):
            raise AssertionError(a)
        if self.episode is None:
            return "MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:\n"
        matched=TITLE[self.episode]
        if self.case=="wrong-title" and self.episode==1:matched=TITLE[0]
        t=max(0.,self.now-self.start)
        at=int(t//3)*3
        p=(0 if self.case=="stuck" and self.episode==1 else at*1000)
        pid=4242
        if self.case=="new-owner" and self.episode==1 and t>35:pid=8585
        return f"""MEDIA SESSION SERVICE (dumpsys media_session)
User Records:
Sessions Stack - have 1 sessions:
    holder com.fongmi.android.tv/holder (userId=0)
    ownerPid={pid}, ownerUid=10119, userId=0
    package=com.fongmi.android.tv
    active=true
    state=PlaybackState {{state=3, position={p}, buffered position=50000, speed=1.0, updated={10000+round(self.start*1000)+at*1000}, actions=0}}
    metadata: size=2, description={V["SHOW"]}, {matched}, null
"""

    def chosen(self,nav,inspect,row,names):
        self.target=TITLE.index(next(iter(names)))
        found=self.inspect()
        return found,found

    def inspect(self):
        if self.surface!="detail":return None
        t=TITLE[0 if self.target is None else self.target]
        return V["Detail"](TITLE,"→",("episode",t,(1,1,2,2)),())

    def key(self,key):
        self.keys.append(key)
        if key=="BACK":
            if self.surface=="full":self.surface="detail"
            elif self.surface=="detail":
                self.surface="home"
                if self.case!="not-stopped":self.episode=None
            else:raise AssertionError("unowned back")
        elif key=="DPAD_CENTER":
            if self.target==self.episode:
                req(self.surface=="detail","WRONG_PLAY_SHAPE")
                self.surface="full";return
            self.episode=self.target; self.start=self.now
            n=self.episode
            if n==0 and self.case in ("first-fullscreen","unverified-first-fullscreen","one-fullscreen-proof"):
                self.surface="full"
            order=("play"+str(n+1),F["MEDIA"][n],F["SRT"][n])
            for phase in order:
                if not (self.case=="no-sidecar" and n==1 and phase==F["SRT"][1]):
                    self.gate.completed(self.gate.started(phase),full=True)
        else:
            raise AssertionError(key)

    def controls(self,key,*,timeout):
        if key=="OWNED_FULLSCREEN":
            self.full_checks+=1
            if self.episode==0 and (self.case=="unverified-first-fullscreen" or
                                    self.case=="one-fullscreen-proof" and self.full_checks!=1):
                return False
            return self.surface=="full"
        self.now+=.25
        if self.surface!="full" or self.episode!=1 or self.case=="missing-pixels":return False
        elapsed=self.now-self.start
        show=43<=elapsed<=65 or self.case=="stale-first-cue" and 13<=elapsed<=26
        return key==("CUEOVERLAY" if show else "CUEEMPTY")

    def wait(self,fn,reason,s):
        end=self.now+s
        while self.now<end:
            result=fn()
            if result:return result
            self.now+=.4
        raise Stop(reason)

    def report(self,k,v):
        self.notes.append((k,v))

    def delay(self,s):self.now+=s

    def test(self):
        v={**V,"choose_dpad":self.chosen,"current_window":lambda _,name:self.surface=="home" and name=="HomeActivity"}
        tv={"require":req,"wait":self.wait,"shell":self.shell,"Stop":Stop}
        try:
            return X["run"](tv,v,P,CO,C,F,self.owner,self.inspect,self.key,self.controls,self.gate,self.report,
                            deadline=155,preload_off=self.case!="preload",engine_exo=self.case!="engine",
                            now=lambda:self.now,sleep=self.delay)
        except Stop as why:
            return str(why)


ok=Device("good")
result=ok.test()
assert result is True,(result,ok.notes)
assert ok.keys==["DPAD_CENTER","DPAD_CENTER","DPAD_CENTER","BACK","BACK"],ok.keys
assert [p for p,ver in ok.notes if ver=="VERIFIED"]==[
    "SRT_E01_BASELINE","SRT_E02_WIRE_AND_TITLE","SRT_E02_POSITION_ADVANCES","SRT_E02_LEAD",
    "SRT_E02_ACTIVE","SRT_E02_TAIL","SRT_NORMAL_BACK_RELEASE"],ok.notes
for case in ("preload","engine","wrong-title","no-sidecar","stuck","new-owner","missing-pixels","stale-first-cue","stale-clock","not-stopped"):
    item=Device(case)
    result=item.test()
    assert result is not True and ("SRT_NORMAL_BACK_RELEASE","VERIFIED") not in item.notes,(case,result,item.notes)
    if case in ("preload","engine"):assert not item.keys, (case,item.keys)
    if case in ("wrong-title","no-sidecar"):assert item.keys==["DPAD_CENTER","DPAD_CENTER"],(case,item.keys)
    print("P08_NEGATIVE",case,str(result))
full=Device("first-fullscreen")
assert full.test() is True,full.notes
assert full.keys==["DPAD_CENTER","BACK","DPAD_CENTER","DPAD_CENTER","BACK","BACK"],full.keys
for why in ("unverified-first-fullscreen","one-fullscreen-proof"):
    no=Device(why)
    assert no.test()=="SRT_E01_RETURN_DETAIL_FOCUS_UNWITNESSED",no.notes
    assert no.keys==["DPAD_CENTER"] and [p for p,_ in no.notes]==["SRT_E01_BASELINE"]
print("P08_FAKE_ANDROID_EXERCISE=14/14; two same-episode fullscreen reads needed for Back; NOT Android")
