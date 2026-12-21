"""Local fake controls through the real four-wave stock proof adapter."""
from pathlib import Path
import runpy
s=runpy.run_path(str(Path(__file__).with_name("stock-line-order.py")))
Owner,Clock,Flag=(s[n] for n in ("Owner","Clock","Flag"))
old=Owner(321,"VideoActivity","window-a","com.fongmi.android.tv")
foreign=Owner(432,"VideoActivity","window-a","com.fongmi.android.tv")
paths=("A","B","FAULT","C")
class Fake:
    def __init__(self,bad):
        self.bad=bad;self.pending=False;self.move=0;self.real=0
        self.keys=[];self.arms=[];self.empty=True;self.wide=False;self.phase=0;self.mark=0;self.photos=0
        self.period=10000;self.start=20.0
        self.who=old
    def isolated(self):return self.bad!="nonisolated"
    def signed_identity(self):return self.bad!="signature"
    def now(self):return self.start
    def owner(self):return self.who
    def arm(self,k):
        assert k==paths[len(self.arms)]
        self.arms.append(k)
        self.pending=k
    def covered(self,k):
        if k=="B" and self.bad=="incomplete":return False
        return k in (("A",),("A","B"),("A","B","C"))[self.real]
    def fallback(self):return self.real==2 and self.pending=="FAULT" and self.bad!="no-fault"
    def open_catalog(self):return old if self.pending=="A" else foreign
    def wait(self,f,td,msg):
        if not f():raise s["Stop"](msg)
    def full(self):return self.wide
    def clock(self):
        stamp=self.period+(self.phase//9)*3000
        pos=4950+(stamp-self.period)
        got=Clock(self.who,s["LABEL"],"session",stamp,stamp+120,pos,1.,True)
        if self.wide:
            self.phase+=1
            if self.bad=="frozen":got=got.__class__(got.owner,got.title,got.session,self.period,self.period+120,4950,1.,True)
            if self.bad=="wrong-title":got=got.__class__(got.owner,"wrong",got.session,got.published,got.observed,got.media,1.,True)
        return got
    def pause(self,secs):self.start+=secs
    def photo(self):
        self.photos+=1
        section=(self.phase-1)//9
        ts=self.period+section*3000+155
        role=self.real if self.bad!="wrong-line" else (self.real+1)%3
        if self.bad=="new-owner" and self.photos==2:self.who=foreign
        return f"V04_LINE_PICTURE_PRIVATE;{role};{(4950+section*3000)//6000%2};{ts};{ts+23}"
    def require_key_scope(self,owner,label):assert owner==self.who and not self.wide and label==s["LABEL"]
    def full_episode(self,owner,label):
        self.wide=True;self.phase=0;self.period+=24000
        return True
    def engine(self,owner):return "EXO" if self.bad!="wrong-engine" else "MPV"
    def normal_back_to_detail(self,owner):self.wide=False;return owner==self.who
    def focus_current_flag(self,owner,expected):return owner==self.who and expected==self.move
    def flag(self):
        if self.bad=="missing-alternate-selection" and self.move==1:return None
        return Flag(self.who,self.move,self.move if self.bad!="wrong-focus" else -1)
    def key_right(self,owner):
        self.keys.append(owner);assert len(self.keys)<=2
        self.real+=1;self.move=(1,3)[self.real-1]
        return True
    def normal_release(self,owner):return self.bad!="no-release" and owner==self.who

for mode,want,keys in [
  ("",3,2),("nonisolated",0,0),("signature",0,0),("wrong-line",0,0),("wrong-title",0,0),
  ("frozen",0,0),("wrong-engine",0,0),("new-owner",0,0),("wrong-focus",1,0),
  ("incomplete",1,1),("missing-alternate-selection",1,1),("no-fault",2,2),("no-release",3,2),
]:
    device=Fake(mode);marks=[]
    if not mode:assert s["trial"](device,device,paths,marks.append,deadline=900.)==s["STEPS"][-1]
    else:
        try:s["trial"](device,device,paths,marks.append,deadline=900.)
        except s["Stop"]:pass
        else:raise AssertionError((mode,"false pass"))
    assert marks==list(s["STEPS"][:want]),(mode,marks)
    assert len(device.keys)==keys,(mode,device.keys)
print("V04_FOCUSED_LINE_ORDER_ADAPTER 13/13; real proof logic with fake ordered IO; cleanup final held for stock wrapper")

# Model the documented 3,000 ms legacy publication cadence end to end.
# Capture and publication clocks are independent; do not infer device timings.
from itertools import product
class TimedOptics:
    def __init__(self, offset, latency, kind="normal"):
        self.u=112_000+offset; self.latency=latency; self.kind=kind
        self.t0=100_000; self.sample=0
        self.o=s["Owner"](1,"VideoActivity","fixture-frame","com.fongmi.android.tv")
    def now(self):return self.u/1000
    def owner(self):return self.o
    def full(self):return True
    def clock(self):
        self.u+=120; self.sample+=1
        pub=self.t0+((self.u-self.t0)//3000)*3000
        if self.kind=="stale":pub=self.t0
        tag=("even" if self.sample%2 else "odd") if self.kind=="other-record" else "owned"
        return s["Clock"](self.o,s["LABEL"],tag,pub,self.u,pub-self.t0,1.,True)
    def photo(self):
        self.u+=self.latency; a=self.u; self.u+=85; b=self.u
        if (a-self.t0)//6000 != (b-self.t0)//6000:return None
        self.u+=45
        if self.kind=="previous-frame":a-=6900; b-=6900
        line=1 if self.kind=="other-line" else 0
        return f"V04_LINE_PICTURE_PRIVATE;{line};{((a-self.t0)//6000)%2};{a};{b}"
    def pause(self, seconds):self.u+=round(seconds*1000)

planned=list(product(range(0,6000,250),(235,600,950,1360,1670)))
for offset, latency in planned:
    f=TimedOptics(offset,latency)
    assert s["show_picture"](f,f.o,0,160.),(offset,latency)
for kind in ("stale","other-record","previous-frame","other-line"):
    f=TimedOptics(0,600,kind)
    # Two samples of a distinct record could theoretically be paired after a
    # gap; force each stale identity distinct in the deliberately wrong case.
    if kind=="other-record":
        from dataclasses import replace as changed
        old_clock=f.clock
        def replaced():
            mark=old_clock()
            return changed(mark,session=f"foreign-{f.sample}")
        f.clock=replaced
    assert not s["show_picture"](f,f.o,0,160.),kind
print(f"V04_3S_CLOCK_MODEL {len(planned)}/{len(planned)}, 4 strong rejects; synthetic only")
