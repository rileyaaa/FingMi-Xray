"""Original vs current complete display parser, and fixed positive/negative brackets."""
from pathlib import Path
from runpy import run_path

D=Path(__file__).resolve().parent
S=run_path(str(D/"category-ready-epoch.py"))
OLD=run_path(str(D/"category-passive-settle.py"))
M=run_path(str(D/"test-default-window-metrics.py"))
FOCUS=("c463",M["PKG"],".ui.activity.VodActivity")
RAW=M["packet"](focus=FOCUS)

def pkt(seq,pending=False):
    return RAW.replace("mLayoutSeq=57",f"mLayoutSeq={seq}").replace(
        "mLayoutNeeded=false","mLayoutNeeded="+str(pending).lower())

class Guest:
    def __init__(self, packets,*,elapsed=.04, lost_on=0):
        self.packets=iter(packets);self.elapsed=elapsed;self.lost_on=lost_on
        self.frames=0;self.checked=[];self.t=10.;self.n=0
    def sh(self,*a,timeout):
        assert a==("sh","-c",S["M"]["COMMAND"]) and 0<timeout<=4
        self.n+=1;self.t+=self.elapsed
        return next(self.packets)
    def seen(self):return self.n!=self.lost_on or not self.lost_on
    def now(self):return self.t
    def sleep(self,x):self.t+=x
    def xml(self):self.frames+=1;return self.frames
    def inspect(self,a,m,t):
        assert m.screen==(1280,720) and t==self.t
        self.checked.append(a);return a
    def run(self,module=S,cut=44.25):
        try:return module["packet_pair"](self.sh,FOCUS,self.seen,self.xml,self.inspect,cut,clock=self.now,sleep=self.sleep)
        except ValueError as e:return str(e)

p0,p1,p2=map(pkt,(57,58,59))
wait57= pkt(57,True)
wait58= pkt(58,True)
late=((wait57,wait57,p1,p1,p1,p1), (1,2,True),2)
old=Guest(late[0]);assert old.run(OLD)=="A06_CATEGORY_SIZE_WMS_PENDING_UNWITNESSED" and old.frames==0
# Both ready snapshots can be numerically equal across separate epochs: v111
# previously counted them. The new bracket must discard the mixed pair.
cross=(p0,p0,p1,p1,p1,p1)
old=Guest(cross);assert old.run(OLD)==(1,2,False)
cases=(
    ((p0,p0,p0,p0),(1,2,False),2),
    late,
    ((p0,wait57,p1,p1,p1,p1),(2,3,True),3),
    (cross,(2,3,True),3),
    ((p0,p1,p1,p1,p1),(2,3,True),3),
    ((wait57,p0,p0,p0,p0),"A06_CATEGORY_SIZE_WMS_EPOCH_NO_COMPLETED_LAYOUT",0),
    ((wait57,wait58,wait58,wait58,wait58),"A06_CATEGORY_SIZE_WMS_EPOCH_NO_COMPLETED_LAYOUT",0),
    ((p1,p0),"A06_CATEGORY_SIZE_WMS_EPOCH_MOVED_BACK",1),
    ((p0,p1,p2,pkt(60),pkt(61)),"A06_CATEGORY_SIZE_WMS_EPOCH_RESTABLE_UNWITNESSED",4),
    ((wait57,p1.replace("deferred=false","deferred=true")),"A06_CATEGORY_SIZE_WMS_EPOCH_WINDOW_DEFERRED",0),
    ((wait57,p1.replace("Window{c463 ","Window{c464 ")),"A06_LAYOUT_WMS_FOCUS_CHANGED",0),
    ((wait57,M["packet"](focus=FOCUS,dpi=320,base_dpi=280)),"A06_CATEGORY_SIZE_WMS_EPOCH_DISPLAY_CHANGED",0),
    ((p0.replace("mLayoutSeq=57","mUnknownState=false"),),"A06_CATEGORY_SIZE_WMS_DISPLAY_LAYOUT_EPOCH_UNWITNESSED",0),
    ((p0.replace("mLayoutSeq=57","mLayoutSeq=57\n  mLayoutSeq=58"),),"A06_CATEGORY_SIZE_WMS_DISPLAY_LAYOUT_EPOCH_UNWITNESSED",0),
    ((pkt(2_147_483_648),),"A06_CATEGORY_SIZE_WMS_DISPLAY_LAYOUT_EPOCH_UNWITNESSED",0),
    ((p0+"\n    mLayoutSeq=302\n",p0,p0,p0),(1,2,False),2),
)
for supplied,answer,frames in cases:
    g=Guest(supplied)
    assert (g.run(),g.frames)==(answer,frames),(answer,g.checked,g.n)
g=Guest((p0,p0),lost_on=2)
assert g.run()=="A06_CATEGORY_SIZE_WMS_EPOCH_OWNER_OR_CUT" and g.frames==1 and not g.checked
g=Guest((wait57,),elapsed=2.36)
assert g.run()=="A06_LAYOUT_WMS_DEADLINE" and g.frames==0 and not g.checked
print("A06_CATEGORY_LAYOUT_EPOCH_CONTRAST 18/18; double pending settles, same-sequence clear and stale pair cannot pass; fake Android")
