"""Same-run, small private proof join. Does not invoke any ADB or publish logs."""
from dataclasses import dataclass
from pathlib import Path
from itertools import product
import re, runpy

J=runpy.run_path(str(Path(__file__).with_name("scale-travel.py")))
MODE=("Original","Fill","Zoom","Original")
BEFORE=("","Original","Fill","Zoom")
OWNER=J["Anchor"]
Poll=J["Sample"]
Picture=J["Picture"]
Press=J["Press"]
PREFIX="INSTRUMENTATION_STATUS: probe=P05_MODE_BATCH_PRIVATE;"
ACCEPT="INSTRUMENTATION_CODE: -1"
STATUS="INSTRUMENTATION_STATUS_CODE: 1"
RESULT="INSTRUMENTATION_RESULT: signal=WITNESSED"
INTEGER=r"(?:0|[1-9][0-9]{0,12})"
ROW=re.compile(INTEGER+r",[01],"+INTEGER+","+INTEGER+r",[01],"+INTEGER+","+INTEGER)
PHASES=("P05_ORIGINAL_PRESENTED","P05_FILL_PRESENTED","P05_ZOOM_PRESENTED","P05_ORIGINAL_RESTORED")
UNWITNESSED="P05_SCALE_MODE_OR_CLOCK_UNWITNESSED"

@dataclass(frozen=True)
class Record:
    sent:int
    p1:int
    t1:int
    e1:int
    p2:int
    t2:int
    e2:int

def parse(reply):
    raw=getattr(reply,"stdout",None)
    if getattr(reply,"returncode",None)!=0 or type(raw) is not str or not raw.isascii() or len(raw)>950:return None
    rows=tuple(x.strip() for x in raw.splitlines() if x.strip())
    if len(rows)!=4 or not rows[0].startswith(PREFIX) or rows[1:]!=(STATUS,RESULT,ACCEPT):return None
    seg=rows[0][len(PREFIX):].split(";")
    if len(seg)!=4 or any(not ROW.fullmatch(s) for s in seg):return None
    decoded=tuple(Record(*map(int,s.split(","))) for s in seg)
    for i,z in enumerate(decoded):
        if (z.p1==z.p2 or not 0<z.t1<z.e1<z.t2<z.e2 or z.e1-z.t1>900 or z.e2-z.t2>900 or
            not 2250<=z.t2-z.e1<=14500 or (i==0 and z.sent!=0) or
            (i!=0 and not 0<decoded[i-1].e2<z.sent<z.t1)):
            return None
    return decoded

def join(records, owner, sequence, deadline, *, advice=lambda _code:None):
    def missing(stage,reason):
        # Indices and suffixes are fixed here; never expose observations,
        # publication/guest times, screenshots, owner identity or wire bytes.
        advice(f"P05_SCALE_CLOCK_{stage}_{reason}")
        return UNWITNESSED,()

    if (records is None or len(records)!=4 or type(owner) is not OWNER
        or not 10000<=owner.uid<=19999 or owner.pid<1 or not owner.wms or not owner.session
        or not 12<=len(sequence)<=300 or any(type(x) is not Poll or x.owner!=owner for x in sequence)
        or any(x.observed>=y.observed for x,y in zip(sequence,sequence[1:]))):
        return missing(0,"INVALID_SAMPLE_SET")
    candidates={None:()}
    for i,(r,mode,prior) in enumerate(zip(records,MODE,BEFORE)):
        ack=None if i==0 else Press(owner,r.sent,prior,mode,True,1)
        images=(Picture(owner,r.t1,r.e1,mode,r.p1),Picture(owner,r.t2,r.e2,mode,r.p2))
        left=[x for x in sequence if 0<r.t1-x.observed<=1600 and x.observed>=(r.sent if i else 0)]
        middle=[x for x in sequence if x.observed>=r.e1 and 0<r.t2-x.observed<=1600]
        right=[x for x in sequence if 0<=x.observed-r.e2<=3300]
        if not all(1<=len(items)<=16 for items in (left,middle,right)):
            return missing(i+1,"BRACKET_UNWITNESSED")
        next_states={}
        matched_local=False
        for m,n,p in product(reversed(left),reversed(middle),right):
            if p in next_states:continue
            if not J["after_press"](mode,owner,ack,images,(m,n,p),deadline=deadline):
                continue
            matched_local=True
            matches=next((path for prior,path in candidates.items()
                          if prior is None or J["continued"](prior,m,ack)),None)
            if matches is not None:
                next_states[p]=(*matches,(mode,ack,images,(m,n,p)))
        # A late legal local match can obscure an earlier coherent four-mode
        # path. Keep at most one validated path for each final observed sample;
        # later compatibility depends only on that final sample. No evidence
        # from a rejected partial path gets a proof receipt.
        if not next_states:
            return missing(i+1,"CONTINUITY_UNWITNESSED" if matched_local else "MOTION_OR_PHASE_UNWITNESSED")
        candidates=next_states
    if not any(J["complete"](owner,verified,deadline=deadline) for verified in candidates.values()):
        return missing(0,"ORDER_UNWITNESSED")
    return "P05_SCALE_PHOTOS_AND_CLOCKS_WITNESSED",PHASES
