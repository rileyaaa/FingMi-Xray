"""Stock-only A07 direct FILE scope, actual report and prepared package state, synthetic ADB."""
import ast
from contextlib import contextmanager, redirect_stdout
from io import StringIO
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as N

H=Path(__file__).resolve().parent; M=H.parent.parent; ROOT=M.parent.parent
R=run_path(str(H/"hosted.py")); C=run_path(str(M/"tv-ci-receipt.py")); L=run_path(str(M/"tv-ci-lane.py"))
ABI=R["ABI"];APP=R["APP"];CASE=R["CASE"];F=R["FACTS"];PIN="3"*64
class Stop(Exception):pass
def need(ok,reason):
    if not ok:raise AssertionError(reason)
class Device:
    def __init__(self,mode):
        self.mode=mode;self.time=100.;self.app=mode=="prior";self.actions=[];self.released=0
    def now(self):return self.time
    def wait(self):raise AssertionError("not a device wait")
    def shell(self,*a,timeout):
        assert a==("pm","list","packages",APP)
        return "package:"+APP if self.app else ""
    def adb(self,*a,timeout,check):
        assert a==("uninstall",APP) and self.app and check is False
        self.actions.append("UNINSTALL")
        if self.mode=="uninstall":return N(returncode=1,stdout="Failure\n")
        self.app=False
        return N(returncode=0,stdout="Success\n")
    def handoff(self,*a):
        self.released+=1
        return self.mode!="helper-live" or self.released==1
    def may_install(self,abi,apk,expected,install_timeout):
        assert abi==ABI and apk.name==ABI+".apk" and expected==PIN and 90<=install_timeout<=155
        assert not self.app
        self.actions.append("INSTALL")
        self.app=True
    def fresh(self,*a):
        assert self.app and self.actions==["INSTALL"]
        return self.mode!="home"
    @contextmanager
    def gate(self,runner,helper,staged,cut,stop,clock):
        assert self.app and self.actions==["INSTALL"] and helper=="org.example.synthetic"
        assert staged.name=="media-helper.apk" and clock()+170<cut()<stop
        self.actions.append("GATE")
        try:yield {"STUB_TV":True}
        finally:self.actions.append("GATE_CLOSED")
    def exercise(self,t,m,r,apk,expected,phase,active,files,next_cut,clock,sleep):
        assert expected==PIN and t=={"STUB_TV":True} and active+35<files
        assert self.actions[-1]=="GATE"
        self.actions.append("DIRECT")
        phase(F[0] if self.mode!="wrong-fact" else "A07_LOCAL_PICKED_SOURCE")
        if self.mode=="first-only":raise ValueError("A07_DIRECT_SECOND_FRAME")
        phase(F[1])
        if self.mode=="wrong-terminal":return "A07_LOCAL_EXITED_AND_CLEANED"
        return F[2]
    def load(self,k):
        path=Path(k).name
        if path=="tv-ci-source-storage.py":return {}
        if path=="direct-bridge.py":return {"exercise":self.exercise}
        assert path=="tv-ci-local-sources.py"
        return {"same_install":lambda sh,pin:self.app and pin==PIN,"clean_handoff":self.handoff,
                "line_gateway":self.gate,"fresh":self.fresh}
    def run(self,obj,root,deadline):
        return R["batch"](C,{"PACKAGE":"org.example.synthetic"},
                {"shell":self.shell,"adb":self.adb,"Stop":Stop,"package_info":self.may_install},obj,
                root/(ABI+".apk"),ABI,PIN,M,deadline,clock=self.now,sleep=lambda _:None,load=self.load,
                interfaces=lambda:[(1,"lo"),(2,"test-interface")] if self.mode=="network" else [(1,"lo")])

def selection(root):
    raw="mode=full\nscope=tv-local-file-picker\nrun=20261223t000001z-01\n"
    (root/".ac").mkdir();(root/".ac/fingmi593-tv-test").write_text(raw)
    assert L["select_mode"](root)=="full" and L["tv_local_file_picker"](root) and L["tv_stock_with_helper_pack"](root)
    assert not L["tv_stock_only_pack"](root) and not L["tv_local_file_recovery"](root)
    source=(M/"tv-emulator-test.py").read_text()
    nodes=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in ("tv_regression_mode","regression_version")]
    assert len(nodes)==2
    namespace={"LANES":L,"CI":C,"Path":Path,"__file__":str(root/"scripts/media-source/tv-emulator-test.py")}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"regression_version","exec"),namespace)
    assert namespace["regression_version"]("full")==113
    assert CASE in C["case_order"](107) and C["case_order"](75)==("A07_LOCAL_PICKER",)

def scenario(root,key,count):
    obj=C["Receipt"](root/key,{"run":"18","attempt":"1","job":"android-test","source":"4"*40})
    obj.start(regression=True,**({"a07_local":True} if key=="old-receipt" else {"a07_direct":True}))
    for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):obj.advance(step)
    device=Device(key)
    with redirect_stdout(StringIO()):
        try:out=device.run(obj,root,885. if key=="too-short" else 1050.)
        except (ValueError,Stop) as e:out=str(e)
    assert (out==[])==(key=="ok"),(key,out,device.actions)
    s=obj.load();row=s["tests"][ABI]
    assert tuple(row["proof"].get(CASE,()))==F[:count],(key,row,device.actions)
    if key in ("prior","network","old-receipt","too-short"):assert device.actions==[],(key,device.actions)
    if key=="ok":assert device.actions==["INSTALL","GATE","DIRECT","GATE_CLOSED","UNINSTALL"] and not device.app
    obj.finish()
    doc=C["decode"](C["encode"](obj.load()),obj.who)
    assert (doc["final"]=="VERIFIED_TV_ARM64_DIRECT_FILE_VIEW")==(key=="ok"),(key,doc)
    assert 0<len(C["encode"](doc))<=8192 and not any(c.startswith("A07_LOCAL_PICKER") for c in row["cases"]),(key,row)

with TemporaryDirectory(prefix="a07-v107-synthetic-no-device-") as temp:
    root=Path(temp);selection(root)
    for mode,n in (("ok",3),("too-short",0),("network",0),("old-receipt",0),("prior",0),("home",0),
                   ("wrong-fact",0),("first-only",1),("wrong-terminal",2),("helper-live",2),("uninstall",2)):
        scenario(root,mode,n)
print("A07_DIRECT_STOCK_V107 12/12: old receipt/runner fixed, final fact after uninstall only")

class Granted(Device):
    def exercise(self,t,m,r,apk,expected,phase,active,files,next_cut,clock,sleep,*,picker_grant=False):
        assert picker_grant is True and expected==PIN and t=={"STUB_TV":True} and active+35<files
        assert self.actions[-1]=="GATE"
        self.actions.append("NORMAL_PICKER_GRANT_AND_CANCEL")
        steps=R["GRANTED_FACTS"]
        phase(steps[0] if self.mode!="wrong-fact" else F[0])
        if self.mode=="first-only":raise ValueError("A07_DIRECT_FILE_OWNER")
        self.actions.append("DIRECT_AFTER_PICKER")
        phase(steps[1])
        if self.mode=="before-frames":raise ValueError("A07_DIRECT_FRAME_UNWITNESSED")
        phase(steps[2])
        return F[-1] if self.mode=="wrong-terminal" else steps[-1]

with TemporaryDirectory(prefix="a07-v110-normal-picker-") as t:
    root=Path(t)
    for mode,n in (("ok",4),("too-short",0),("network",0),("prior",0),("home",0),("wrong-fact",0),
                   ("first-only",1),("before-frames",2),("wrong-terminal",3),("helper-live",3),("uninstall",3)):
        who={"run":"11000","attempt":"1","source":"7"*40,"job":"android-test"}
        o=C["Receipt"](root/mode,who)
        o.start(regression=True,a07_direct_granted=True)
        for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):o.advance(stage)
        d=Granted(mode)
        with redirect_stdout(StringIO()):
            try:ret=d.run(o,root,885. if mode=="too-short" else 1050.)
            except (ValueError,Stop) as e:ret=str(e)
        assert (ret==[])==(mode=="ok"),(mode,ret)
        o.finish();a=o.export(root/(mode+"-out"),"success" if mode=="ok" else "failure")
        row=a["tests"][ABI]
        assert a["v"]==110 and CASE not in row["cases"] and "A07_LOCAL_PICKER" not in row["cases"]
        assert tuple(row["proof"].get(R["GRANTED_CASE"],()))==R["GRANTED_FACTS"][:n],(mode,row,d.actions)
        assert (a["final"]=="VERIFIED_TV_ARM64_DIRECT_GRANTED")==(mode=="ok")
        if mode=="ok":
            assert d.actions==["INSTALL","GATE","NORMAL_PICKER_GRANT_AND_CANCEL","DIRECT_AFTER_PICKER","GATE_CLOSED","UNINSTALL"]
            assert not d.app
        if mode in ("too-short","prior","network"):assert d.actions==[]
        z=root/(mode+"-out")/"receipt.json"
        assert list(z.parent.iterdir())==[z] and z.stat().st_size<=8192 and b"http" not in z.read_bytes()
print("A07_WARM_PICKER_V110_STOCK_HOSTED_11_OF_11; same admitted helper, new stage requires ordinary grant/cancel, final after cleanup only")


class Compact(Device):
    def exercise(self,t,m,r,apk,expected,phase,active,files,next_cut,clock,sleep,*,compact=False):
        assert compact is True and expected==PIN and t=={"STUB_TV":True} and active+35<files
        assert self.actions[-1]=="GATE"
        self.actions.append("COMPACT_CLOCK")
        steps=R["COMPACT_FACTS"]
        if self.mode=="no-clock":raise ValueError("A07_DIRECT_COMPACT_POSITION_UNWITNESSED")
        phase(steps[0] if self.mode!="wrong-fact" else R["GRANTED_FACTS"][0])
        if self.mode=="wrong-terminal":return R["GRANTED_FACTS"][-1]
        return steps[-1]

with TemporaryDirectory(prefix="a07-v113-same-signer-") as t:
    root=Path(t)
    for mode,n in (("ok",2),("too-short",0),("network",0),("prior",0),("home",0),
                   ("wrong-fact",0),("no-clock",0),("wrong-terminal",1),("helper-live",1),("uninstall",1)):
        who={"run":"11300","attempt":"1","job":"android-test","source":"7"*40}
        o=C["Receipt"](root/mode,who)
        o.start(regression=True,a07_compact_file=True)
        for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):o.advance(stage)
        d=Compact(mode)
        with redirect_stdout(StringIO()):
            try:ret=d.run(o,root,885. if mode=="too-short" else 1050.)
            except (ValueError,Stop) as e:ret=str(e)
        assert (ret==[])==(mode=="ok"),(mode,ret)
        o.finish();a=o.export(root/(mode+"-out"),"success" if mode=="ok" else "failure")
        row=a["tests"][ABI]
        assert a["v"]==113 and not set(row["cases"])&{CASE,"A07_LOCAL_PICKER",R["GRANTED_CASE"]}
        assert tuple(row["proof"].get(R["COMPACT_CASE"],()))==R["COMPACT_FACTS"][:n],(mode,row,d.actions)
        assert (a["final"]=="VERIFIED_TV_ARM64_A07_COMPACT_FILE_CLOCK")==(mode=="ok")
        if mode=="ok":
            assert d.actions==["INSTALL","GATE","COMPACT_CLOCK","GATE_CLOSED","UNINSTALL"] and not d.app
            print("A07_FAKE_V113_SINGLE_RECEIPT_BYTES",(root/(mode+"-out")/"receipt.json").stat().st_size)
        if mode in ("too-short","prior","network"):assert d.actions==[]
        z=root/(mode+"-out")/"receipt.json"
        assert list(z.parent.iterdir())==[z] and z.stat().st_size<=8192 and b"http" not in z.read_bytes()
    for flags in ({"a07_compact_file":True},{"regression":True,"a07_compact_file":True,"a07_direct_granted":True},
                  {"regression":True,"a07_compact_file":True,"a06_category_size":True}):
        r=C["Receipt"](root/"mixed",{"run":"11301","attempt":"1","job":"android-test","source":"8"*40})
        try:r.start(**flags)
        except ValueError:pass
        else:raise AssertionError(flags)
print("A07_V113_STOCK_HOSTED_10_OF_10; signature untouched, three cross-scope negatives, single receipt after teardown")
