import pathlib
import runpy
import types

D=pathlib.Path(__file__).resolve().parent
S=runpy.run_path(str(D/"owned_navigation.py"))
G=runpy.run_path(str(D/"same_channel_journey.py"))
R=runpy.run_path(str(D/"owned_range.py"))
E=runpy.run_path(str(D/"same_channel_proof.py"))
engine=R["old"]()
routes={"A_MEDIA_1":("/one",89),"B_MEDIA_1":("/two",112),"A_MEDIA_2":("/one",89)}

class Fake:
    def __init__(self,issue=""):
        self.issue=issue;self.t=22.;self.keys=[];self.state="Fixture0";self.win="owned-live"
        self.pane=None;self.expires=0.;self.clears=0;self.started_old=None;self.done=None
        self.requests=set();self.spans=[];self.rows=[]
        self.actor=S["Actor"](self.owner,self.read,self.query,self.key,(93,"owned-live"),clock=self.clock,cut=204.,evidence=E)
    def clock(self):return self.t
    def tick(self,seconds=.07):self.t+=seconds
    def owner(self):self.tick(.021);return 93,self.win
    def read(self,title,*,timeout):
        self.tick(.078)
        return types.SimpleNamespace(title="TITLE_MATCH" if title==self.state else "TITLE_OTHER",
            status="PLAYING",active=True,owner=(93,10076,0),position=int(self.t*1000),
            updated=int(self.t*1000),record_tag="same-stock-record")
    def key(self,name):
        self.tick()
        self.keys.append(name)
        if name=="DPAD_DOWN":self.state="Fixture1" if self.issue!="wrong-B" else "Fixture0"
        elif name=="DPAD_UP":self.state="Fixture0"
        elif name=="DPAD_CENTER":self.pane="LIST"
        elif name=="DPAD_RIGHT":self.pane="ROWS";self.expires=self.t+5.
        elif name=="BACK":self.win="owned-home"
        else:raise AssertionError("unrecognized key")
    def query(self,name,*,timeout):
        self.tick(.10)
        if self.pane=="ROWS" and self.t>=self.expires:self.pane=None
        if name in ("LG_PLAYER","LNAV"):return self.pane is None
        if name in ("LG_LIST","LG_SECOND_LIST"):return self.pane=="LIST"
        if self.issue=="missing-rows" and name=="LG_SECOND_ROWS":return False
        return self.pane=="ROWS" and self.state==("Fixture0" if name=="LG_ROWS" else "Fixture1")
    def enter(self):
        self.tick();self.started_old=self.t
        return self.issue!="bad-entry"
    def no_b_or_returned_a(self):return self.issue!="early-b"
    def full(self,phase,cut):
        if phase=="A_GUIDE_2" and self.issue=="no-second-guide":
            self.tick(.04);return False
        assert phase not in self.requests
        self.requests.add(phase)
        if phase in routes:
            path,n=routes[phase]
            self.tick(.019); start=self.clock();self.tick(.032)
            self.spans.append(engine["WholeBody"](path,start,self.clock(),0,n,n))
        else:
            self.tick(.015);start=self.clock();self.tick(.031)
            route,n=("B_GUIDE",1) if phase=="B_GUIDE_1" else ("A_GUIDE",2)
            self.rows.append(E["Transfer"](route,n,start,self.clock(),"COMPLETE",18,18))
        return True
    def old_pending(self):return self.done is None
    def release_old(self):
        self.tick(.023)
        delete=self.issue=="disconnected"
        self.done=E["Transfer"]("A_GUIDE",1,self.started_old,self.t,
               "DISCONNECTED" if delete else "COMPLETE",0 if delete else 13,13)
        return True
    def old_outcome(self):return self.done if self.issue!="late-old-outcome" else None
    def ranges(self):return tuple(self.spans)
    def guides(self):return (*self.rows,self.done)
    def released(self,pid,cut):
        assert pid==93 and self.win=="owned-home" and cut-self.t<=18.
        self.tick(.02);a=E["Exit"](pid,self.t,True,True,True)
        self.tick(.34);b=E["Exit"](pid,self.t,True,True,self.issue!="stale-service")
        return a,b
    def cleanup(self):
        self.clears+=1
        return self.issue!="not-clean"
    def run(self):
        return G["execute"](actor_for=lambda:self.actor,cut=self.actor.cut,ledger=self,evidence=E,engine=engine,
            coverage=R["aggregate"],clips=(("/one",89),("/two",112)),enter=self.enter,
            released=self.released,cleanup=self.cleanup,clock=self.clock,sleep=self.tick)

want=("DPAD_DOWN","DPAD_CENTER","DPAD_RIGHT","DPAD_UP","DPAD_CENTER","DPAD_RIGHT","BACK")
exp=(
 ("","OLD_SENT",want),("disconnected","OLD_DISCONNECTED",want),("early-b","BEFORE_B_INTENDED",()),
 ("bad-entry","INITIAL_LIVE_ENTRY",()),("wrong-B","CURRENT_STATION",want[:1]),
 ("missing-rows","STOCK_CONTROL_UNWITNESSED",want[:3]),("no-second-guide","RETURNED_A_GUIDE",want[:4]),
 ("late-old-outcome","OLD_OUTCOME_UNWITNESSED",want[:6]),("stale-service","EXIT_UNWITNESSED",want),
 ("not-clean","CLEANUP_UNWITNESSED",want),
)
for variant,result,keys in exp:
    f=Fake(variant)
    actual=f.run()
    assert actual=="L06_SAME_CHANNEL_"+result,(variant,actual,f.keys)
    assert tuple(f.keys)==keys and f.clears==1,(variant,f.keys,f.clears)
print(f"L06_SAME_CHANNEL_STOCK_JOURNEY {len(exp)}/{len(exp)}; exact actor + per-epoch coverage, fake Android")
