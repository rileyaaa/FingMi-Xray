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
assert correlated(raw=PAIR.replace("13_FULL","13_TOP_OFF"))[1]=="CORRELATED_SINGLE_OTHER_KIND"
assert correlated(raw=PAIR.replace("11_FULL","11_CLEAR"))[1]=="CORRELATED_SINGLE_OTHER_KIND"
assert correlated(want="ONE")[1]=="OTHER_KIND"
assert correlated(raw=PAIR.replace("13_FULL","14_FULL"))[1]=="CORRELATED_SINGLE_OUTSIDE_CUE"
assert correlated(raw=PAIR.replace("13_FULL","18_FULL"))[1]=="CORRELATED_SINGLE_MEDIA_CLOCK"
assert correlated(raw="P09_MGMT_PAIR;P09_MGMT_PIXEL_13_FULL,41100,41200;P09_MGMT_PIXEL_16_FULL,43700,43800",
      before=state(41000,13300),after=state(43920,16220),hi=44000)[1]=="PAIR_DIFFERENT_CUE"

assert correlated(raw=PAIR.replace("42800","43009"))[0] is not None  # post-tick truncation ceiling
# Same host packet, clocks and ordinary ADB boundary used by Stock.see.
FRESH=state(41000,10100)
POST=state(43600,12700)
ALIGNED="P09_MGMT_PAIR;P09_MGMT_PIXEL_11_FULL,42200,42300;P09_MGMT_PIXEL_12_FULL,43350,43400"
EARLY="P09_MGMT_PAIR;P09_MGMT_PIXEL_10_FULL,41050,41150;P09_MGMT_PIXEL_11_FULL,42200,42300"
assert correlated(raw=EARLY,before=FRESH,after=POST,lo=41000,hi=43650)[1]=="CORRELATED_SINGLE_OUTSIDE_CUE"
assert correlated(raw=ALIGNED,before=FRESH,after=POST,lo=41000,hi=43650)[1]=="CORRELATED_PAIR"
assert C["plan_cue_slot"](FRESH,41000,"FULL")==C["CueSlot"](42050,42650,1)
assert C["plan_cue_slot"](FRESH,41000,"CLEAR") is None
assert C["plan_cue_slot"](FRESH,44010,"FULL") is None
assert C["plan_cue_slot"](FRESH,40990,"FULL") is None
assert C["plan_cue_slot"](FRESH,None,"FULL") is None
assert C["plan_cue_slot"](state(41000,188000),41000,"FULL") is None
assert C["plan_cue_slot"](state(41000,16800),41000,"TOP_OFF") is None
witness_cases=0
for sec in (5,10,15,29,34,39,53,149,159):
    for expected in ("FULL","ONE","TOP_OFF"):
        for latency in (25,90,170):
            before=state(100000,1000*sec)
            slot=C["plan_cue_slot"](before,100000,expected)
            assert slot is not None and slot.bucket==C["inside_occurrence"](sec+1,expected)
            for a in (slot.first_allowed,slot.last_allowed):
                for gap in (1050,1250):
                    b=a+latency;c=b+gap;d=c+latency
                    x=f"P09_MGMT_PAIR;P09_MGMT_PIXEL_{sec+(a-100000)//1000}_{expected},{a},{b};P09_MGMT_PIXEL_{sec+(c-100000)//1000}_{expected},{c},{d}"
                    after=state(d+60,1000*sec+d+60-100000)
                    assert correlated(raw=x,before=before,after=after,lo=100000,hi=d+100,want=expected)[0] is not None
                    witness_cases+=1
assert witness_cases==324
class Sim:
    def __init__(self,before=FRESH,out=ALIGNED):
        self.calls=[];self.ticks=iter((41000,43650));self.states=iter((before,POST))
        self.tv={"shell":lambda *a:None,"Stop":R["Stop"]}
        self.c={**K,"guest_tick":lambda sh:next(self.ticks)}
        self.out=out
    def left(self,x):assert 0<x<25
    def owned_read(self,a):return next(self.states)
    def signal(self,mode,*,timeout,**opts):
        assert mode==R["PIXEL_PAIR"] and timeout==6
        self.calls.append((mode,opts))
        return msg(payload=self.out,okay=not self.out=="P09_MGMT_PIXEL_SLOT")
    def capped_wait(self,call,reason,seconds):
        assert seconds==28 and reason=="P09_MGMT_OPTICAL_FULL"
        got=call()
        if got is None:raise R["Stop"](reason)
        return got

for before,wire,want,why in (
    (FRESH,ALIGNED,True,""),(FRESH,EARLY,False,"SLOT_OUTSIDE"),
    (state(37000,2000),ALIGNED,False,"NO_CUE_SLOT"),
    (FRESH,ALIGNED.replace("12_FULL","12_TOP_OFF"),False,"CORRELATED_SINGLE_OTHER_KIND"),
    (FRESH,"P09_MGMT_PIXEL_SLOT",False,"SLOT_MISSED")):
    sim=Sim(before,wire)
    with redirect_stdout(io.StringIO()) as log:
        try:result=C["Stock"].see(sim,OWNER,"FULL")
        except R["Stop"] as e:
            assert str(e)=="P09_MGMT_OPTICAL_FULL" and not want
        else:
            assert want and result.second==12
    assert log.getvalue()==("P09_MGMT_OPTICS_OBSERVATION_FULL_"+why+"\n" if why else "")
    assert sim.calls==([] if why=="NO_CUE_SLOT" else [(R["PIXEL_PAIR"],{"slot":(42050,42650)})])

# Publications are not phase-locked to the picture. Sweep offsets of the
# independent 3-second state publication and show a bounded cue is reachable.
cover=0
for shift in range(0,3000,125):
    for source_position in range(4500,28500,500):
        ok=False
        for step in range(29):
            now=200000+step*850
            last=now-((shift+step*850)%3000)
            s=state(last,source_position+last-200000)
            if C["plan_cue_slot"](s,now,"FULL"):
                ok=True;break
        assert ok,(source_position,shift)
        cover+=1
print("P09_CUE_SLOT_HOST",witness_cases,"exact pairs,",cover,"publication-offset paths; 5 scoped Stock paths")
print("P09_CUE_SLOT_ORIGINAL_CLOCK_REJECTIONS",len(faults),"plus packet/owner and distinct broadcast controls")
