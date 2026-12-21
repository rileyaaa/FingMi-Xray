"""Use exact host parser and same-session playback guard; no Android access."""
from pathlib import Path
from types import SimpleNamespace
import io
import runpy
import sys
from contextlib import redirect_stdout

HERE=Path(__file__).resolve().parent
C=runpy.run_path(str(HERE/"case.py"))
K=runpy.run_path(str(Path(sys.argv[1]) if len(sys.argv)==2 and sys.argv[1]!="preflight" else HERE.parent/"tv-ci-vod-codec.py"))
R=C["R"]
OWNER=("481","ab30")
def state(at=41000,pos=11300,owner=(481,10142,0),record=17,status="PLAYING",title="TITLE_MATCH",rate=1.):
    return SimpleNamespace(updated=at,position=pos,owner=owner,record_tag=record,status=status,
                           title=title,speed=rate,active=True)
BEFORE=state()
AFTER=state(42920,13220)
PAIR="P09_MGMT_PAIR;P09_MGMT_PIXEL_11_FULL,41100,41200;P09_MGMT_PIXEL_13_FULL,42700,42800"
def correlated(raw=PAIR,before=BEFORE,after=AFTER,lo=41010,hi=43000,owner=OWNER,want="FULL"):
    return C["paired_observation"](raw,before,after,lo,hi,owner,want,K)
def msg(payload=PAIR,rc=0,extra="",okay=True):
    return SimpleNamespace(returncode=rc,stdout="INSTRUMENTATION_STATUS: probe="+payload+
      "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal="+("WITNESSED" if okay else "NO_MATCH")+
      "\nINSTRUMENTATION_CODE: "+("-1" if okay else "0")+extra)
win,note=correlated()
assert note=="CORRELATED_PAIR" and win.second==13 and win.kind=="FULL" and win.owner[0]==OWNER
assert C["packet"](R["PIXEL_PAIR"],msg())==PAIR
assert not C["packet"](R["PIXEL"],msg())
assert C["packet"](R["PIXEL_PAIR"],msg(rc=1))==""
assert C["packet"](R["PIXEL_PAIR"],msg(extra="\nandroid raw tree"))==""
assert C["packet"](R["PIXEL_PAIR"],msg(okay=False))==""
assert C["packet"](R["PIXEL_PAIR"],msg(payload=PAIR+","+"1"*260))==""
assert C["packet"](R["PIXEL_PAIR"],msg(payload=PAIR.replace("42700","042700")))==""
assert C["packet"](R["PIXEL_PAIR"],msg(payload=PAIR.replace("42800","99999999999999999")))==""
faults=[
 dict(raw=PAIR.replace("41100","40999")), dict(raw=PAIR.replace("42800","43010")),
 dict(raw=PAIR.replace("42700","41230")),dict(raw=PAIR.replace("42700","41001")),
 dict(raw=PAIR.replace("42800","44950"),hi=45100),
 dict(lo=36000,hi=43000), dict(hi=42400), dict(owner=("482","ab30")),
 dict(owner=("481","outside-opaque")),dict(before=state(status="PAUSED")),
 dict(before=state(title="TITLE_OTHER")),dict(before=state(rate=1.25)),
 dict(before=state(owner=(481,10142,4))),dict(after=state(42920,13220,record=18)),
 dict(after=state(42920,13220,owner=(481,11141,0))),dict(after=state(42920,16320)),
 dict(after=state(43040,13340)),dict(before=state(38000,8300)),
 dict(raw=PAIR.replace("13_FULL","11_FULL")),dict(raw=PAIR.replace("13_FULL","13_TOP_OFF")),
 dict(raw=PAIR.replace("11_FULL","11_CLEAR")),dict(want="ONE"),
 dict(raw="P09_MGMT_PAIR;P09_MGMT_PIXEL_13_FULL,41100,41200;P09_MGMT_PIXEL_16_FULL,43700,43800",
      before=state(41000,13300),after=state(43920,16220),hi=44000)
]
for k in faults:
    assert correlated(**k)[0] is None,k
assert correlated(raw=PAIR.replace("13_FULL","13_TOP_OFF"))[1]=="CORRELATED_SINGLE"
assert correlated(raw=PAIR.replace("11_FULL","11_CLEAR"))[1]=="CORRELATED_SINGLE"
assert correlated(want="ONE")[1]=="OTHER_KIND"
assert correlated(raw=PAIR.replace("42800","43009"))[0] is not None  # post-tick truncation ceiling
# Run actual Stock.see against the exact protocol, t0/t1 and public ADB boundary.
class Sim:
    began=False
    calls=[]
    ticks=iter((41010,43000))
    states=iter((BEFORE,AFTER))
    tv={"shell":lambda *a:None,"Stop":R["Stop"]}
    c={**K,"guest_tick":lambda sh:next(Sim.ticks)}
    def left(self,x):assert 0<x<25
    def owned_read(self,a):return next(Sim.states)
    def signal(self,mode,*,timeout):
        assert mode==R["PIXEL_PAIR"] and timeout==6
        self.calls.append(mode)
        return msg()
    def capped_wait(self,call,reason,seconds):
        assert seconds==21 and reason=="P09_MGMT_OPTICAL_FULL"
        return call()
s=Sim()
with redirect_stdout(io.StringIO()) as log:
    assert C["Stock"].see(s,OWNER,"FULL").second==13
assert not log.getvalue() and s.calls==[R["PIXEL_PAIR"]]
print("P09_ONE_SESSION_TWO_FRAME_HOST",9+len(faults)+5,"checks; actual bounded stock reader replay, no Android")
