from contextlib import contextmanager
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N

P=Path(__file__).resolve().parent
B=run_path(str(P/"direct-bridge.py"));D=B["D"];W=B["W"];J=B["J"];F=B["F"]
PIN="4"*64

class Double:
    def __init__(self,c):
        self.time=100.;self.case=c;self.events=[];self.seen=[];self.staged=None
    def now(self):return self.time
    def bound(self,t,cut,now,sleep):
        need=self
        def sh(*a,timeout):
            if a==("pidof",B["APP"]):return "69321"
            if a==("dumpsys","media_session"):return "clean"
            if a==("dumpsys","activity","services",J["SERVICE"]):return "clean"
            raise AssertionError(a[0])
        assert t is self and cut in (350.,460.) and now==self.now
        return N(sh=sh)
    def driver(self,*a,existing_edit):
        assert existing_edit is True
        def revoke():
            assert len(a[4])==20 and self.events[-1]=="POST_VIEW_BUDGET"
            self.events.append("REVOKE")
            return self.case!="revocation"
        return N(revoke=revoke,grant_possible=False)
    def cleanup(self):self.events.append("POST_VIEW_BUDGET")
    @contextmanager
    def helper(self,t,parent,identity):
        assert t is self and identity=={"run":"offline"}
        self.events.append("HELPER")
        try:yield lambda a,timeout:True
        finally:self.events.append("HELPER_CLEAN")
    @contextmanager
    def shelf(self,a,c,nonce,file,digest,closure):
        assert closure==self.cleanup
        self.staged=file.parent
        assert file.read_bytes()==F["pinned_bytes"]() and digest==F["PIN"]
        self.events.append("FILES")
        try:yield ("shelf",nonce)
        finally:
            self.events.append("FILES_CLEAN")
            if self.case=="file-cleanup":raise ValueError("shelf failed")
    def enter(self,d,active,nonce,location,**opts):
        assert location==("shelf",nonce) and opts["checked_package"]() and opts["no_player"]()
        self.events.append("ENTRY")
        if self.case=="early":raise ValueError("device was not ready")
        d.grant_possible=True
        if self.case=="post-grant":raise ValueError("ordinary player window not witnessed")
        return ("home","video",100)
    def captured(self,d,active,p,c,r,l,entry,v,*,clock,cut,emit):
        assert entry==("home","video",100) and v() and r()
        self.events.append("WATCH")
        if self.case=="wrong-phase":emit(B["FACTS"][2])
        emit(B["FACTS"][1])
        if self.case=="partial":raise ValueError("normal Back not witnessed")
        if self.case=="wrong-result":return B["FACTS"][0]
        return B["FACTS"][2]
    def phase(self,value):
        assert value!=B["FACTS"][2],"terminal is not allowed here"
        self.seen.append(value)
    def exercise(self,root):
        D["enter"]=self.enter;W["watch"]=self.captured;J["shelf"]=self.shelf
        def tested_api(*a):return (a[1]==PIN)
        return B["exercise"](self,{"helper":self.helper},N(who={"run":"offline"}),root/"arm64-v8a.apk",
             PIN,self.phase,350.,460.,self.cleanup,self.now,lambda _:None,reserved_test=(
                 {"Bound":self.bound,"driver":self.driver},{"same_install":tested_api},{},{},
                 {"complete_stack_absent":lambda a,v:a=="clean" and v==0},{"service_status":lambda a:"RELEASED"}))
with TemporaryDirectory(prefix="a07-direct-bridge-test-") as tmp:
    for mode,count,revoked in (
        ("good",2,True),("early",0,False),("post-grant",0,True),("wrong-phase",1,True),
        ("partial",2,True),("wrong-result",2,True),("revocation",2,True),("file-cleanup",2,True)
    ):
        t=Double(mode)
        try:got=t.exercise(Path(tmp))
        except ValueError as x:got=str(x)
        assert (got==B["FACTS"][2])==(mode=="good"),(mode,got)
        assert len(t.seen)==count and ("REVOKE" in t.events)==revoked,t.events
        if revoked:assert t.events.index("REVOKE")<t.events.index("FILES_CLEAN")
        assert t.events[-2:]==["FILES_CLEAN","HELPER_CLEAN"] and t.staged is not None and not t.staged.exists(),t.events
print("A07_DIRECT_BRIDGE_HOST 8/8: real control-file bytes only, doubles at Android boundary; no terminal before external stock cleanup")
