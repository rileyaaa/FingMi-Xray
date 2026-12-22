from contextlib import redirect_stdout
import io
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import types

HERE=Path(__file__).resolve().parent
MS=HERE.parent
CI=runpy.run_path(str(MS/"tv-ci-receipt.py"))
B=runpy.run_path(str(HERE/"batch.py"))
S=runpy.run_path(str(HERE/"stock_sidecar.py"))
PIN="1"*64
WHO={"run":"5190346","attempt":"1","source":"2"*40,"job":"android-test"}
ABI="arm64-v8a"
a=CI["GUIDE_SAME_STATION_VERSION"]
assert a==103 and CI["GUIDE_LATE_ONLY_VERSION"]==59
class Stop(ValueError):pass
def need(flag,code):
    if not flag:raise Stop(code)
class Trial:
    def __init__(self,kind):
        self.kind=kind;self.calls=[];self.installed=kind=="foreign"
    def packaging(self,abi,path,digest):
        need(abi==ABI and path.name=="arm64-v8a.apk" and digest==PIN,"FAKE_WRONG_APK")
        self.calls.append("install")
        self.installed=True
    def sh(self,*args,**kw):
        assert args==("pm","list","packages",B["APP"])
        return "package:"+B["APP"] if self.installed else ""
    def adb(self,*args,**kw):
        assert args==("uninstall",B["APP"]);self.calls.append("uninstall")
        if self.kind=="uninstall-refused":return "Failure"
        self.installed=False
        return "Success"
    def load(self,path):
        if Path(path).name=="stock_sidecar.py":
            return {"run":self.side}
        assert Path(path).name=="tv-ci-local-sources.py"
        return {"same_install":lambda sh,sha:sha==PIN and self.kind!="foreign"}
    def side(self,*args,**kwargs):
        self.calls.append("stock")
        if self.kind=="incomplete":return "GUIDE_LATE_STOCK_ROWS_UNWITNESSED"
        if self.kind=="invalid-reason":return "raw-not-a-protocol"
        return "L06_SAME_CHANNEL_OLD_DISCONNECTED" if self.kind=="closed" else "L06_SAME_CHANNEL_OLD_SENT"
    def execute(self,r,deadline,expected,abi,loopback):
        return B["batch"](CI,{},{"require":need,"shell":self.sh,"adb":self.adb,
            "package_info":self.packaging},r,MS/"arm64-v8a.apk",abi,expected,MS,deadline,
            run=self.load,if_names=lambda:[(1,"lo")] if loopback else [(1,"lo"),(2,"eth0")],clock=lambda:1000.)
def checkpoint(root,old=False,ready=True):
    r=CI["Receipt"](root,WHO)
    r.start(regression=True,guide_late_only=old,guide_same_station=not old)
    if ready:
        for p in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(p)
    return r
for kind in ("complete","closed","incomplete","invalid-reason","low","wrong-abi","wrong-hash","v59","not-ready",
             "foreign","uninstall-refused","open-network"):
    with TemporaryDirectory() as td,redirect_stdout(io.StringIO()) as out:
        folder=Path(td);r=checkpoint(folder/"raw",old=kind=="v59",ready=kind!="not-ready")
        t=Trial(kind)
        expect_ok=kind in ("complete","closed")
        if kind in {"wrong-abi","wrong-hash","v59","not-ready","foreign","uninstall-refused","open-network"}:
            try:t.execute(r,1900.,("-" if kind=="wrong-hash" else PIN),("armeabi-v7a" if kind=="wrong-abi" else ABI),kind!="open-network")
            except Stop:pass
            else:raise AssertionError(f"invalid batch accepted: {kind}")
            assert not r.load()["tests"][ABI].get("proof") and " VERIFIED" not in out.getvalue()
            if kind!="uninstall-refused":assert t.calls==[]
            continue
        got=t.execute(r,1100. if kind=="low" else 1900.,PIN,ABI,True)
        assert (not got)==expect_ok
        r.finish()
        b=r.export(folder/"export","success" if expect_ok else "failure")
        assert set(x.name for x in (folder/"export").iterdir())=={"receipt.json"}
        assert (folder/"export"/"receipt.json").stat().st_size<=8192
        assert (b["final"]=="VERIFIED_TV_ARM64_GUIDE_SAME_STATION")==expect_ok
        if kind=="low":
            assert t.calls==[] and b["tests"][ABI]["install"]=="NOT_RUN"
        else:
            assert t.calls==["install","stock","uninstall"] and not t.installed
            assert b["tests"][ABI]["apk_sha256"]==PIN
        if expect_ok:
            name=B["ACCEPTED"][int(kind=="closed")]
            assert ("OBSERVATION "+name) in out.getvalue() and b["tests"][ABI]["proof"]=={B["CASE"]:[B["STEP"]]}
        else:
            assert b["tests"][ABI]["proof"]=={}
            assert "raw-not-a-protocol" not in out.getvalue()
print("L06_SAME_STATION_RECEIPT_AND_OWNER 12/12; existing v59 archive preserved, v103 only current cases")
mapping="tcp:15888"
class Fake:
    def __init__(self,kind):
        self.kind=kind;self.ports=[];self.calls=[]
        if kind=="existing":self.ports=["test tcp:19000 tcp:19000"]
    def __call__(self,*a,timeout):
        if a==("reverse","--list"):return "\n".join(self.ports)
        self.calls.append(a)
        if a==("reverse","--no-rebind",mapping,mapping):
            if self.kind=="refused":raise ValueError("refused")
            self.ports=[f"test {mapping} {mapping}"]
            if self.kind=="late-owned":raise ValueError("L04_LINE_DEADLINE")
            if self.kind=="external":self.ports.append("different tcp:18341 tcp:18341")
            return ""
        assert a==("reverse","--remove",mapping) and self.ports==[f"test {mapping} {mapping}"]
        self.ports=[];return ""
for kind in ("normal","manual-cleanup","late-owned","refused","external","existing"):
    f=Fake(kind)
    try:
        with S["own_reverse"](f,mapping) as done:
            if kind=="manual-cleanup":assert done() is True
    except ValueError:
        assert kind not in ("normal","manual-cleanup"),kind
    else:
        assert kind in ("normal","manual-cleanup"),kind
    if kind in ("normal","manual-cleanup","late-owned"):
        assert f.calls.count(("reverse","--remove",mapping))==1 and not f.ports
    else:assert ("reverse","--remove",mapping) not in f.calls
shape=types.SimpleNamespace
assert S["same_normal_helper"](True,shape)
assert S["same_normal_helper"](shape(verified=True,reason="VERIFIED"),shape)
assert not S["same_normal_helper"](shape(verified=True,reason="WRONG"),shape)
assert not S["same_normal_helper"](shape(verified=True,reason="VERIFIED"),tuple)
print("L06_SAME_STATION_REVERSE_AND_EXISTING_HELPER 10/10; no cross-route removal, no truthy decoys")
