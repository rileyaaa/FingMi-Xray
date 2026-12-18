from pathlib import Path
import runpy
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parent
R=runpy.run_path(str(ROOT/"tv-ci-subtitle-stock.py"))
T=runpy.run_path(str(ROOT/"test-tv-ci-subtitle-sidecar.py"),run_name="p08_fixtures")
V,F=T["V"],T["S"]
case=R["CASE"]
PACK=(*T["MP"],T["OLD"].read_bytes())


class Fixture:
    def __init__(self,error,*,setup=0.,budget=None):
        self.error=error
        self.links=[]
        self.log=[]
        self.who={"attempt":"1","run":"7"};self.sdk="30"
        self.namespace=((1,"lo"),)
        self.deadline=205.
        self.elapsed=0.
        self.setup=setup
        self.record={"v":33,"identity":self.who.copy(),"phase":"ANDROID_READY","tests":{
                     "arm64-v8a":{"install":"VERIFIED","cases":{case:"STARTED"},"apk_sha256":"a"*64}}}
        if error=="wrong_identity":self.record["identity"]={"run":"9","attempt":"1"}
        if error=="wrong_apk":self.record["tests"]["arm64-v8a"]["apk_sha256"]="bad"
        if error=="wrong_case":self.record["tests"]["arm64-v8a"]["cases"]={"P09_COMMENTS":"STARTED"}
        if error=="pending_install":self.record["tests"]["arm64-v8a"]["install"]="NOT_RUN"
        if error=="wrong_sdk":self.sdk="28"
        if error=="uplink":self.namespace=((1,"lo"),(2,"eth0"))
        if error=="budget":self.deadline=155.
        if budget is not None:self.deadline=budget

    def sh(self,*command,timeout):
        assert command==("getprop","ro.build.version.sdk")
        self.log.append("sdk")
        return self.sdk

    def adb(self,*cmd,**kw):
        self.log.append(cmd[1])
        if cmd==("reverse","--list"):
            if self.error=="collision":return "synthetic tcp:1 tcp:1\n"
            return "".join("synthetic "+a+" "+b+"\n" for a,b in self.links)
        if cmd[:2]==("reverse","--no-rebind") and len(cmd)==4:
            self.links.append((cmd[2],cmd[3] if self.error!="mismatch" else "tcp:1"))
            return ""
        if cmd[:2]==("reverse","--remove") and len(cmd)==3:
            self.links[:]=[t for t in self.links if t[0]!=cmd[2]]
            return ""
        raise AssertionError(cmd)

    def requires(self,condition,error):
        if not condition:raise ValueError(error)

    def stop(self):
        return False

    def show(self,tv,origin,journal,report):
        self.log.append("normal-catalog")
        self.elapsed+=self.setup
        assert T["request"](origin+V["CONFIG"])[0]==200
        return "owned"

    def read(self,*args,report):
        self.log.append("normal-settings-read")
        return (True,False) if self.error=="unread_settings" else (True,True)

    def proof(self,*args,**kwargs):
        assert kwargs["preload_off"] is True and kwargs["engine_exo"] is True
        self.log.append("episode")
        assert 125<=kwargs["deadline"]-self.elapsed<=170
        if self.error=="case_raised":raise ValueError("MEDIA")
        return True

    def run(self):
        tv={"require":self.requires,"shell":self.sh,"adb":self.adb,
            "REPORT":SimpleNamespace(who=self.who,load=lambda:self.record)}
        v={**V,"show_catalog":self.show,"direct_detail":lambda *_:(lambda:None,lambda _:None)}
        try:return R["run"](tv,v,{}, {},{},F,{"run":self.proof},{"read":self.read},{"Driver":lambda *_:None},
                          self.stop,PACK,lambda *_:None,deadline=self.deadline,version=33,
                          clock=lambda:self.elapsed,network=lambda:self.namespace)
        except ValueError as problem:return str(problem)


good=Fixture("positive")
assert good.run() is True and not good.links and good.log==[
    "sdk","normal-settings-read","--list","--no-rebind","--list","normal-catalog","episode",
    "--list","--remove","--list"],good.log
for name in ("pending_install","wrong_identity","wrong_apk","wrong_sdk","uplink","budget",
             "wrong_case","unread_settings","case_raised"):
    t=Fixture(name)
    out=t.run()
    assert isinstance(out,str) and not t.links,(name,out,t.log,t.links)
    leaves_before_setup=name!="case_raised"
    assert ("--no-rebind" not in t.log)==leaves_before_setup,(name,out,t.log)
    assert ("episode" in t.log)==(name=="case_raised")
# Exact 97-second observed v36 setup bound: its former 216-second
# allocation cannot start the existing 125-second proof. Newly reserved
# wall budget neither weakens playback nor preserves a late fake success.
old=Fixture("positive",setup=97.,budget=216.)
assert old.run()=="SRT_POST_SETUP_PLAYBACK_WINDOW_SHORT" and "episode" not in old.log and not old.links
new=Fixture("positive",setup=97.,budget=258.)
assert new.run() is True and "episode" in new.log and not new.links
late=Fixture("positive",setup=131.,budget=258.)
assert late.run()=="SRT_POST_SETUP_PLAYBACK_WINDOW_SHORT" and "episode" not in late.log and not late.links
print("P08_STOCK_SCOPE_AND_CLEANUP=13/13; 97-second predecessor reproduced offline, device playback unverified")
