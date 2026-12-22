"""Exact disposable stage and receipt with fake package execution, no Android or repo writes."""
from contextlib import redirect_stdout
import hashlib,io,runpy,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as Reply
from zipfile import ZipFile

D=Path(__file__).resolve().parent
H=runpy.run_path(str(D/"hosted.py"))
CI=runpy.run_path(str(D.parent/"tv-ci-receipt.py"))
LANES=runpy.run_path(str(D.parent/"tv-ci-lane.py"))
ABI,APP,HELPER,CASE,STEPS=[H[x] for x in ("ABI","APP","HELPER","CASE","STEPS")]
HOME=APP+"/.ui.activity.HomeActivity"
WHO={"run":"33330","attempt":"1","source":"a"*40,"job":"android-test"}
FILE={APP:"/data/app/~~audit/app/base.apk",HELPER:"/data/app/~~audit/helper/base.apk"}
RESTORE=dict(zip(H["STOCK"],H["API"]))
MARK=b"mode=full\nscope=tv-p04-plain-rtmp\nrun=20261221t175850z-01\n"

def put(path,data):
    path.write_bytes(data);path.chmod(0o600)
def apk_jar(path,label):
    data=io.BytesIO()
    with ZipFile(data,"w") as z:z.writestr("case",label)
    raw=data.getvalue()
    put(path,raw)
    return hashlib.sha256(raw).hexdigest(),len(raw)
def stage(root,variant="normal"):
    base=H["ST"]["scratch"](CI,root,WHO);pair=base/"pair";pair.mkdir(mode=0o700)
    pin,n=apk_jar(pair/(ABI+".apk"),"synthetic stock bytes")
    helper=pair/"media-helper.apk"; hp,b=apk_jar(helper,"synthetic helper bytes")
    foreign={"identity":dict(WHO,attempt="2") if variant=="foreign" else WHO,"sha256":hp,"size":b}
    put(pair/"signed-pair.json",CI["canonical"]({"identity":WHO,"sha256":{ABI:pin}}))
    put(pair/"media-helper.json",CI["canonical"](foreign))
    if variant=="extra":put(pair/"extra",b"unexpected file")
    if variant=="digest":put(helper,helper.read_bytes()[:-1]+b"!")
    return H["staged"](CI,pair,WHO,pin)

class Stop(ValueError):pass
class Driver:
    def __init__(self,data,mode,report):
        self.data,self.mode,self.report=data,mode,report
        self.now=100.;self.packages={APP} if mode=="foreign-app" else set();self.calls=[];self.runs=0
    def clock(self):return self.now
    def tv(self):
        return dict(shell=self.shell,adb=self.adb,package_info=self.install,Stop=Stop,HOME=HOME)
    def install(self,abi,apk,pin,*,install_timeout):
        assert not self.packages and (abi,apk,pin,install_timeout)==(ABI,self.data.apk,self.data.pin,54)
        self.packages.add(APP);self.calls.append("stock")
    def shell(self,*a,timeout,check=True):
        assert timeout>=.25
        if a[:2]==("pm","path"):return "package:"+FILE[a[-1]] if a[-1] in self.packages else ""
        if a[:5]==("pm","list","packages","-U","--user"):
            p=a[-1]
            return f"package:{p} uid:{10653 if p==APP else 10654}" if p in self.packages else ""
        if a[0]=="sha256sum":
            digest=self.data.pin if a[1]==FILE[APP] else "0"*64 if self.mode=="bad-helper" else self.data.helper_pin
            return digest+"  "+a[1]
        if a==("pm","list","instrumentation",HELPER):
            return f"instrumentation:{HELPER}/.WholeProof (target={APP if self.mode=='foreign-target' else HELPER})"
        if a[0]=="getprop":
            return "28" if self.mode=="wrong-api" and a[-1]==H["STOCK"][0] else RESTORE[a[-1]]
        if a[:2]==("am","start") and a[-1]==HOME:return "Status: ok"
        raise AssertionError(a)
    def adb(self,*a,timeout,check=True):
        assert timeout>=.25
        if a==("reverse","--list"):return ""
        if a==("install","-t","--streaming","--no-incremental",str(self.data.helper)):
            assert self.packages=={APP}
            self.packages.add(HELPER);self.calls.append("helper")
            return Reply(returncode=0,stdout="Performing Streamed Install\nSuccess\n")
        if a[0]=="uninstall":
            pkg=a[1]
            self.calls.append(pkg)
            assert len(self.report.load()["tests"][ABI]["proof"].get(CASE,()))<len(STEPS)
            if self.mode=="cleanup" and pkg==HELPER:return Reply(returncode=1,stdout="Failure")
            self.packages.remove(pkg);return Reply(returncode=0,stdout="Success\n")
        raise AssertionError(a)
    def run(self,tv,raw,media,data,controls,owns,mark,deadline):
        assert deadline-self.clock()>=350 and self.packages=={APP,HELPER} and owns(self.shell)
        self.runs+=1
        mark(STEPS[1] if self.mode=="wrong-order" else STEPS[0])
        if self.mode=="partial":return False
        mark(STEPS[1])
        if self.mode=="late":self.now=deadline+.1
        return self.mode!="no-release"

def proceed(root,mode):
    data=stage(root);record=CI["Receipt"](root/"record",WHO)
    record.start(regression=True,p04_plain_rtmp=True)
    for name in ("RUNNER_READY","AVD_READY","ANDROID_READY"):record.advance(name)
    f=Driver(data,mode,record)
    def run():
        return H["batch"](CI,{},f.tv(),record,data.apk,ABI,data.pin,data,620. if mode=="budget" else 1100.,
                          clock=f.clock,run=f.run,isolated=lambda:mode!="out-of-scope-net")
    with redirect_stdout(io.StringIO()):
        if mode in {"foreign-app","wrong-api","out-of-scope-net"}:
            with unittest.TestCase().assertRaisesRegex(ValueError,"^P04_RTMP_(DEVICE_ISOLATION|HOSTED_SCOPE)$"):run()
        else:assert run()==([] if mode=="normal" else [CASE]),mode
    record.finish()
    out=root/"out";checked=record.export(out,"success")
    leaf=out/"receipt.json"
    assert list(out.iterdir())==[leaf] and 0<leaf.stat().st_size<=8192
    assert (checked["final"]=="VERIFIED_TV_ARM64_P04_RTMP_COMPOSED")== (mode=="normal"),mode
    facts=tuple(checked["tests"][ABI]["proof"].get(CASE,()))
    assert (STEPS[-1] in facts)==(mode=="normal"),mode
    if mode in ("cleanup","late","no-release"):assert facts==STEPS[:2]
    if mode=="partial":assert facts==STEPS[:1]
    if mode in ("foreign-app","wrong-api","out-of-scope-net","budget","bad-helper","foreign-target"):assert f.runs==0
    if mode=="normal":assert f.calls==["stock","helper",HELPER,APP] and not f.packages
    if mode=="bad-helper":assert f.packages=={HELPER}
    return leaf.stat().st_size

class Scope(unittest.TestCase):
    def test_exact_unique_marker_no_older_test_lane(self):
        for m,ok in ((MARK,True),(MARK+b"\n",False),(MARK.replace(b"-01",b"-00"),False),
                      (MARK.replace(b"plain-rtmp",b"test-rtmp"),False)):
            with self.subTest(ok=ok),tempfile.TemporaryDirectory() as t:
                root=Path(t);(root/".ac").mkdir();(root/".ac/fingmi593-tv-test").write_bytes(m)
                self.assertEqual(LANES["tv_p04_plain_rtmp"](root),ok)
                self.assertEqual(LANES["tv_stock_with_helper_pack"](root),ok)
                self.assertFalse(LANES["tv_stock_only_pack"](root))
                if ok:self.assertEqual(LANES["select_mode"](root),"full")
    def test_same_job_pair_checksum(self):
        for mode in ("normal","foreign","digest","extra"):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                if mode=="normal":self.assertEqual(stage(Path(t)).helper.name,"media-helper.apk")
                else:
                    with self.assertRaises(ValueError):stage(Path(t),mode)
    def test_exact_package_bound_receipt(self):
        for mode in ("normal","late","no-release","partial","wrong-order","cleanup","foreign-app","wrong-api",
                     "out-of-scope-net","budget","bad-helper","foreign-target"):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                size=proceed(Path(t),mode)
                if mode=="normal":print("P04_V93_HOSTED_FAKE_ANDROID 3/3",size,"B single bounded JSON")
if __name__=="__main__":unittest.main(verbosity=2)
