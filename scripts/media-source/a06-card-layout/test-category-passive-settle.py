"""API30 official WMS text fixture and production parser. No Android stimulus."""
from pathlib import Path
from runpy import run_path

D=Path(__file__).resolve().parent
M=run_path(str(D/"test-default-window-metrics.py"))
P=run_path(str(D/"category-passive-settle.py"))
PKG=M["PKG"];WND=("c463",PKG,".ui.activity.VodActivity")
OK=M["packet"](focus=WND)
PENDING=OK.replace("mLayoutNeeded=false","mLayoutNeeded=true")
DEFERRED=OK.replace("deferred=false","deferred=true")
LOST=OK.replace("mLayoutNeeded=false","mUnknownState=false")
R="    deferred=false mLayoutNeeded=false mTouchExcludeRegion=SkRegion((0,0,1280,640))\n"
DUP=OK.replace(R,R+R)
OTHER=OK.replace("mCurrentFocus=Window{c463 ","mCurrentFocus=Window{c464 ")
CHANGED=M["packet"](focus=WND,dpi=320,base_dpi=280)
assert all(len(x)>250 for x in (OK,PENDING,DEFERRED,LOST,DUP,OTHER,CHANGED))

class Host:
    def __init__(self,seq,flaw=""):
        self.seq=iter(seq);self.flaw=flaw;self.n=0;self.captures=0;self.t=10.;self.sleeps=[];self.accepted=[]
    def now(self):return self.t
    def seen(self):
        if self.flaw=="late-body" and self.n>1:return False
        if self.flaw=="before-packet" and self.n==0:return False
        return True
    def pause(self,n):self.sleeps.append(n);self.t+=n
    def sh(self,*a,timeout):
        assert a==("sh","-c",M["G"]["COMMAND"]) and 0<timeout<=4
        self.n+=1
        self.t+=14. if self.flaw=="late-clock" and self.n==2 else .12
        return next(self.seq)
    def capture(self):self.captures+=1;return self.captures
    def inspect(self,d,w,t):
        assert w.screen==(1280,720)
        self.accepted.append(d)
        return d

for args,counts,wanted in (
 ((OK,OK,OK,OK),(4,2,[]),(1,2,False)),
 ((PENDING,OK,OK,OK,OK),(5,2,[.45]),(1,2,True)),
 ((OK,PENDING,OK,OK,OK,OK,OK),(7,3,[.45]),(2,3,True)),
 ((OK,OK,OK,PENDING,OK,OK,OK,OK,OK),(9,4,[.45]),(3,4,True)),
 ((PENDING,PENDING),(2,0,[.45]),"A06_CATEGORY_SIZE_WMS_PENDING_UNWITNESSED"),
 ((PENDING,OK,PENDING),(3,1,[.45]),"A06_CATEGORY_SIZE_WMS_PENDING_UNWITNESSED"),
 ((PENDING,CHANGED),(2,0,[.45]),"A06_CATEGORY_SIZE_WMS_PASSIVE_DISPLAY_CHANGED"),
 ((PENDING,OTHER),(2,0,[.45]),"A06_LAYOUT_WMS_FOCUS_CHANGED"),
 ((LOST,),(1,0,[]),"A06_LAYOUT_WMS_LAYOUT_FIELDS_UNWITNESSED"),
 ((DUP,),(1,0,[]),"A06_LAYOUT_WMS_LAYOUT_FIELDS_UNWITNESSED"),
 ((DEFERRED,),(1,0,[]),"A06_CATEGORY_SIZE_WMS_WINDOW_DEFERRED"),
):
    v=Host(args)
    try:ans=P["packet_pair"](v.sh,WND,v.seen,v.capture,v.inspect,40.,clock=v.now,sleep=v.pause)
    except ValueError as e:ans=str(e)
    assert ans==wanted and (v.n,v.captures,[s for s in v.sleeps if s==.45])==counts,(ans,v.n,v.captures,v.sleeps)
    if isinstance(ans,tuple) and v.captures>2:
        assert ans[0]>1 and v.accepted[-2:]==list(ans[:2])
for flaw,expected,n in (("before-packet","A06_CATEGORY_SIZE_WMS_PASSIVE_OWNER_OR_CUT",0),
                        ("late-body","A06_CATEGORY_SIZE_WMS_PASSIVE_OWNER_OR_CUT",2),
                        ("late-clock","A06_LAYOUT_WMS_DEADLINE",2)):
    v=Host((OK,OK,OK,OK),flaw)
    try:P["packet_pair"](v.sh,WND,v.seen,v.capture,v.inspect,40.,clock=v.now,sleep=v.pause)
    except ValueError as e:assert str(e)==expected,(flaw,e)
    else:raise AssertionError(flaw)
    assert v.n==n and not v.accepted
print("A06_CATEGORY_API30_PASSIVE_LAYOUT_TRANSITION 14/14; original evidence gates, no window mutation or input")

# The original public default decoder never accepts a pending state.
new=P["M"];assert new["decode_state"](PENDING,WND).state=="LAYOUT_PENDING"
for packet in (PENDING,DEFERRED,LOST,DUP):
    try:new["decode"](packet,WND)
    except ValueError as e:assert str(e)=="A06_LAYOUT_WMS_LAYOUT_NOT_SETTLED"
    else:raise AssertionError("unsafe legacy acceptance")
assert new["decode"](OK,WND)==new["decode_state"](OK,WND).metrics
print("A06_LEGACY_DISPLAY_METRICS_RETURN_CONTRACT 6/6; no upgrade from transient packet")
