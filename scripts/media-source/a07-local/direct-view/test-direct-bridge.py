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
    def get(self,key,default=None):
        assert key=="Stop"
        return default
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
            return self.case not in ("revocation","revocation-both")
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
    def exercise(self,root,*,picker=False,compact=False):
        D["enter"]=self.enter;W["watch"]=self.captured;J["shelf"]=self.shelf
        def tested_api(*a):return (a[1]==PIN)
        original=B["exercise"].__globals__["run_path"]
        def seed(d,storage,active,checked,released,clock,cut):
            assert checked() and released() and not d.grant_possible
            self.events.append("FIRST_NORMAL_GRANT")
            d.grant_possible=True
            if self.case=="picker-refused":raise ValueError("A07_VISIBLE_PICKER_ORIGINAL_VALUE")
            return "owned-grant"
        def enter(d,active,nonce,location,grant,check,release,clock,cut):
            assert grant=="owned-grant" and d.grant_possible and check() and release()
            self.events.append("AFTER_PICKER_VIEW")
            if self.case=="entry-refused":raise ValueError("A07_GRANTED_DIRECT_VIDEO_OWNER")
            return ("home","video",100)
        def inject(path):
            assert Path(path).name=="picker-grant.py"
            return {"seed":seed,"enter":enter}
        def observe(d,a,proof,location,entry,valid,*,clock,cut,emit):
            assert valid() and entry==("home","video",100)
            self.events.append("NO_INPUT_CLOCK")
            if self.case in ("not-playing","revocation-both"):raise ValueError("A07_DIRECT_EARLY_FRAME")
            emit(B["COMPACT"][0])
            return True
        def leave(d,a,release,entry,valid,*,clock,cut):
            assert valid() and entry==("home","video",100) and release()
            self.events.append("ONE_BACK_AND_RELEASE")
            if self.case=="no-back":raise ValueError("A07_DIRECT_RELEASE_NOT_WITNESSED")
            return B["COMPACT"][-1]
        if compact:
            B["X"]["observation"]=observe
            B["X"]["ordinary_exit"]=leave
        if picker or compact:B["exercise"].__globals__["run_path"]=inject
        try:return B["exercise"](self,{"helper":self.helper},N(who={"run":"offline"}),root/"arm64-v8a.apk",
             PIN,self.phase,350.,460.,self.cleanup,self.now,lambda _:None,picker_grant=picker,compact=compact,reserved_test=(
                 {"Bound":self.bound,"driver":self.driver},{"same_install":tested_api},{},{},
                 {"complete_stack_absent":lambda a,v:a=="clean" and v==0},{"service_status":lambda a:"RELEASED"}))
        finally:B["exercise"].__globals__["run_path"]=original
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

with TemporaryDirectory(prefix="a07-actually-wired-picker-") as tmp:
    for mode,n,attempted in (("good",3,True),("picker-refused",0,False),("entry-refused",1,True),
                            ("partial",3,True),("revocation",3,True),("file-cleanup",3,True)):
        d=Double(mode)
        try:got=d.exercise(Path(tmp),picker=True)
        except ValueError as e:got=str(e)
        assert (got==B["GRANTED"][-1])==(mode=="good"),(mode,got,d.events)
        assert d.seen==list(B["GRANTED"][:n]),(mode,d.events,d.seen)
        assert ("AFTER_PICKER_VIEW" in d.events)==attempted
        assert "ENTRY" not in d.events and "REVOKE" in d.events
        assert d.events[-2:]==["FILES_CLEAN","HELPER_CLEAN"]
print("A07_WARM_PICKER_BRIDGE_HOST_6_OF_6; separate seed, no final on revoke or media cleanup failure")


with TemporaryDirectory(prefix="a07-compact-no-helper-") as t:
    for mode,n,back in (("good",1,True),("not-playing",0,False),("no-back",1,True),
                        ("entry-refused",0,False),("revocation",1,True),("revocation-both",0,False),
                        ("file-cleanup",1,True)):
        d=Double(mode)
        try:got=d.exercise(Path(t),compact=True)
        except ValueError as e:got=str(e)
        assert (got==B["COMPACT"][-1])==(mode=="good"),(mode,got,d.events)
        assert d.seen==list(B["COMPACT"][:n]) and "REVOKE" in d.events,(mode,d.events,d.seen)
        assert ("ONE_BACK_AND_RELEASE" in d.events) is back,(mode,d.events)
        assert "HELPER" not in d.events and "HELPER_CLEAN" not in d.events and d.events[-1]=="FILES_CLEAN"
        assert d.events.index("REVOKE")<d.events.index("FILES_CLEAN")
print("A07_V113_ACTUAL_COMPACT_BRIDGE_NO_HELPER 7/7; stock window/clock callbacks only, final after all teardown")
