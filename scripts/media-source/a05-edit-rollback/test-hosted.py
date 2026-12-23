"""Exact owned pair and receipt wiring with synthetic ZIP and Android command doubles."""
from contextlib import redirect_stdout
import hashlib, io, runpy, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace as Reply
from zipfile import ZipFile

D=Path(__file__).resolve().parent
BASE=D.parent
H=runpy.run_path(str(D/"hosted.py"))
CI=runpy.run_path(str(BASE/"tv-ci-receipt.py"))
LANES=runpy.run_path(str(BASE/"tv-ci-lane.py"))
APP,HELPER,ABI,CASE,STEPS=[H[x] for x in ("APP","HELPER","ABI","CASE","STEPS")]
WHO={"run":"333","attempt":"1","source":"e"*40,"job":"android-test"}
HOME=APP+"/.ui.activity.HomeActivity"
FILE={pkg:f"/data/app/~~audit/{name}/base.apk" for pkg,name in ((APP,"tv"),(HELPER,"helper"))}
CONFIG={"ro.build.version.sdk":"30","ro.kernel.qemu":"1","ro.dalvik.vm.native.bridge":"libndk_translation.so","sys.boot_completed":"1"}
EP="tcp:56871"
MARK=b"mode=full\nscope=tv-a05-edit-rollback\nrun=20261221t170000z-01\n"

def write(p,v):
    p.write_bytes(v)
    p.chmod(0o600)

def input_bytes(root,kind):
    out=io.BytesIO()
    with ZipFile(out,"w") as z:z.writestr("fixture.txt","synthetic "+kind)
    raw=out.getvalue()
    write(root,raw)
    return hashlib.sha256(raw).hexdigest()

def build(root,variant="normal"):
    work=H["ST"]["scratch"](CI,root,WHO);pair=work/"pair";pair.mkdir(mode=0o700)
    apk=pair/(ABI+".apk");helper=pair/"media-helper.apk"
    pin=input_bytes(apk,"apk");hp=input_bytes(helper,"helper")
    ident=dict(WHO)
    if variant=="wrong-owner":ident["job"]="foreign-test"
    write(pair/"signed-pair.json",CI["canonical"]({"identity":WHO,"sha256":{ABI:pin}}))
    write(pair/"media-helper.json",CI["canonical"]({"identity":ident,"size":helper.stat().st_size,"sha256":hp}))
    if variant=="unexpected-leaf":write(pair/"extra.txt",b"unexpected")
    if variant=="bad-digest":write(helper,helper.read_bytes()[:-1]+b"x")
    return H["staged"](CI,pair,WHO,pin)

class Stop(ValueError):pass
class Fake:
    def __init__(self,mode,data,r):
        self.mode,self.data,self.report=mode,data,r
        self.have={APP} if mode=="preexisting" else set()
        self.run_count=0; self.mapping=""; self.active=""; self.events=[]; self.now=100.
    def makecli(self):return {"shell":self.shell,"adb":self.adb,"package_info":self.install,"Stop":Stop,"HOME":HOME}
    def clock(self):return self.now
    def install(self,abi,apk,pin,*,install_timeout):
        assert (abi,apk,pin)==(ABI,self.data.apk,self.data.apk_pin) and install_timeout==54
        assert not self.have
        self.have.add(APP);self.events.append("stock")
    def shell(self,*a,timeout,check=True):
        assert timeout>0
        if a[:1]==("getprop",):
            return "28" if self.mode=="wrong-api" and a[1]=="ro.build.version.sdk" else CONFIG[a[1]]
        if a[:5]==("pm","list","packages","-U","--user"):
            pkg=a[-1]
            return f"package:{pkg} uid:{10631 if pkg==APP else 10632}" if pkg in self.have else ""
        if a[:2]==("pm","path"):
            return "package:"+FILE[a[-1]] if a[-1] in self.have else ""
        if a[0]=="sha256sum":
            if a[1]==FILE[APP]: pin=self.data.apk_pin
            else:pin=("4"*64) if self.mode=="helper-mismatch" else self.data.helper_pin
            return f"{pin}  {a[1]}"
        if a==("pm","list","instrumentation",HELPER):
            return f"instrumentation:{HELPER}/.WholeProof (target={APP if self.mode=='foreign-instrument' else HELPER})"
        if a==("pidof",APP):return self.active if check else Reply(stdout=self.active,returncode=int(not self.active))
        if a==("pm","clear",APP):self.active="";return "Success"
        if a[:2]==("am","start") and a[-1]==HOME:self.active="707";return "Status: ok"
        if a==("dumpsys","window"):return f"mCurrentFocus=Window{{cafee u0 {HOME}}}"
        raise AssertionError(a)
    def adb(self,*a,timeout,check=True):
        assert timeout>0
        if a==("reverse","--list"):return self.mapping
        if a==("reverse","--no-rebind",EP,EP):
            assert not self.mapping;self.mapping=f"emulator-5554 {EP} {EP}\n"
            self.events.append("reverse");return Reply(returncode=0,stdout="")
        if a==("reverse","--remove",EP):
            assert self.mapping
            # The final cold fact must not be present during any cleanup operation.
            assert len(self.report.load()["tests"][ABI]["proof"].get(CASE,()))<len(STEPS)
            self.events.append("remove")
            if self.mode=="reverse-fail":return Reply(returncode=1,stdout="Failure")
            self.mapping="";return Reply(returncode=0,stdout="")
        if a==("install","-t","--streaming","--no-incremental",str(self.data.helper)):
            assert APP in self.have and HELPER not in self.have
            self.have.add(HELPER);self.events.append("helper")
            return Reply(returncode=0,stdout="Performing Streamed Install\nSuccess\n")
        if a[:1]==("uninstall",):
            pkg=a[-1]
            self.events.append(pkg)
            if self.mode=="guest-clean-fail" and pkg==HELPER:return Reply(returncode=1,stdout="Failure")
            assert pkg in self.have;self.have.remove(pkg)
            return Reply(returncode=0,stdout="Success\n")
        raise AssertionError(a)
    def run(self,tv,reverse,data,own,mark,deadline):
        assert deadline-self.clock()>=650 and self.have=={APP,HELPER} and own()
        self.run_count+=1
        reverse("reverse","--no-rebind",EP,EP,timeout=7)
        mark(STEPS[1] if self.mode=="wrong-order" else STEPS[0])
        if self.mode=="partial":return False
        mark(STEPS[1])
        if self.mode=="past-cut":self.now=deadline+.3
        return self.mode!="no-cold"

def play(root,mode):
    data=build(root); r=CI["Receipt"](root/"private",WHO)
    r.start(regression=True,a05_edit_return=True)
    for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(step)
    f=Fake(mode,data,r)
    with redirect_stdout(io.StringIO()):
        if mode in {"wrong-api","preexisting","external-net"}:
            with unittest.TestCase().assertRaisesRegex(ValueError,"^A05_EDIT_(DEVICE_ISOLATION|HOSTED_SCOPE)$"):
                H["batch"](CI,f.makecli(),r,data.apk,ABI,data.apk_pin,data,1100.,clock=f.clock,sleep=lambda _s:None,
                           run=f.run,isolated=lambda:mode!="external-net")
        else:
            summary=H["batch"](CI,f.makecli(),r,data.apk,ABI,data.apk_pin,data,900. if mode=="low-budget" else 1100.,
                               clock=f.clock,sleep=lambda _s:None,run=f.run,isolated=lambda:True)
            assert summary==([] if mode=="normal" else [CASE]),mode
    r.finish()
    export=root/"out"; row=r.export(export,"success")
    artifact=export/"receipt.json"
    assert list(export.iterdir())==[artifact] and 0<artifact.stat().st_size<=8192
    fact=tuple(row["tests"][ABI]["proof"].get(CASE,()))
    assert (row["final"]=="VERIFIED_TV_ARM64_A05_EDIT_RETURN")== (mode=="normal"),mode
    assert f.run_count==int(mode in {"normal","no-cold","partial","wrong-order","reverse-fail","guest-clean-fail","past-cut"}),mode
    assert (STEPS[-1] in fact)==(mode=="normal"),mode
    if mode in {"reverse-fail","guest-clean-fail","past-cut"}:assert fact==STEPS[:-1]
    if mode=="partial":assert fact==STEPS[:1]
    if mode=="normal":assert f.events==["stock","helper","reverse","remove",HELPER,APP] and not f.have and not f.mapping
    if mode=="helper-mismatch":assert HELPER in f.have and APP not in f.have
    return artifact.stat().st_size

class Tests(unittest.TestCase):
    def test_only_own_marker(self):
        for text,ok in ((MARK,True),(MARK+b"\n",False),(MARK.replace(b"-01",b"-00"),False),
                        (MARK.replace(b"rollback",b"blindset"),False)):
            with self.subTest(ok=ok),tempfile.TemporaryDirectory() as t:
                root=Path(t);(root/".ac").mkdir();(root/".ac"/"fingmi593-tv-test").write_bytes(text)
                self.assertEqual(LANES["tv_a05_edit_return"](root),ok)
                self.assertEqual(LANES["tv_stock_with_helper_pack"](root),ok)
                self.assertFalse(LANES["tv_stock_only_pack"](root))
                if ok:self.assertEqual(LANES["select_mode"](root),"full")
    def test_real_pair_bytes(self):
        for mode in ("normal","wrong-owner","unexpected-leaf","bad-digest"):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                if mode=="normal":self.assertEqual(build(Path(t)).helper.name,"media-helper.apk")
                else:
                    with self.assertRaises(ValueError):build(Path(t),mode)
    def test_actual_guard_and_bounded_receipt(self):
        for mode in ("normal","no-cold","partial","wrong-order","reverse-fail","guest-clean-fail","past-cut",
                     "preexisting","external-net","low-budget","wrong-api","helper-mismatch","foreign-instrument"):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as t:
                size=play(Path(t),mode)
                if mode=="normal":print("A05_V87_OWNED_PAIR_FAKE_ANDROID 3/3, bytes",size)

    def test_valid_edit_actual_adapter_on_host_and_own_cleanup_receipt(self):
        import subprocess,sys
        cmd=[sys.executable,"-I","-B",str(D/"test-valid-edit.py")]
        test=subprocess.run(cmd,capture_output=True,text=True,timeout=45)
        self.assertEqual(test.returncode,0,(test.stdout+test.stderr)[-1800:])
        self.assertIn("Ran 6 tests",test.stderr)
        self.assertIn("test_safe_released_window_only_readback_can_prove_valid_edit",test.stderr)
        self.assertIn("test_default_invalid_rollback_keeps_old_no_match_gate",test.stderr)
        case="A05_VALID_EDIT_DEFAULT"
        steps=CI["A05_VALID_EDIT_STEPS"][case]
        for mode in ("normal","partial","wrong-order","old-proof","no-cold","past-cut","reverse-fail",
                     "guest-clean-fail","preexisting","external-net","low-budget","wrong-api","helper-mismatch",
                     "foreign-instrument"):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);data=build(root);r=CI["Receipt"](root/"private",WHO)
                r.start(regression=True,a05_valid_edit=True)
                for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(stage)
                f=Fake(mode,data,r)
                def run(tv,reverse,data,owns,mark,deadline):
                    self.assertTrue(owns())
                    f.run_count+=1
                    reverse("reverse","--no-rebind",EP,EP,timeout=7)
                    mark(STEPS[0] if mode=="old-proof" else steps[1] if mode=="wrong-order" else steps[0])
                    if mode=="partial":return False
                    mark(steps[1])
                    if mode=="past-cut":f.now=deadline+.3
                    return mode!="no-cold"
                def go():
                    return H["batch"](CI,f.makecli(),r,data.apk,ABI,data.apk_pin,data,
                         900. if mode=="low-budget" else 1100.,clock=f.clock,sleep=lambda _:None,run=run,
                         isolated=lambda:mode!="external-net")
                with redirect_stdout(io.StringIO()):
                    if mode in {"wrong-api","preexisting","external-net"}:
                        with self.assertRaisesRegex(ValueError,"^A05_EDIT_(DEVICE_ISOLATION|HOSTED_SCOPE)$"):go()
                    else:self.assertEqual(go(),[] if mode=="normal" else [case])
                r.finish()
                row=r.export(root/"out","success" if mode=="normal" else "failure")
                self.assertEqual(row["v"],109)
                self.assertEqual(row["final"]=="VERIFIED_TV_ARM64_A05_VALID_EDIT",mode=="normal")
                proof=row["tests"][ABI]["proof"]
                self.assertNotIn(CASE,proof)
                expect=steps if mode=="normal" else steps[:1] if mode=="partial" else steps[:2] if mode in (
                    "no-cold","past-cut","reverse-fail","guest-clean-fail") else ()
                self.assertEqual(tuple(proof.get(case,())),expect)
                self.assertEqual(f.run_count,int(mode in {"normal","partial","wrong-order","old-proof","no-cold",
                    "past-cut","reverse-fail","guest-clean-fail"}))
                if mode=="normal":
                    self.assertEqual(f.events,["stock","helper","reverse","remove",HELPER,APP])
                    self.assertFalse(f.have);self.assertFalse(f.mapping)
                output=root/"out"/"receipt.json"
                self.assertEqual(list(output.parent.iterdir()),[output])
                self.assertLessEqual(output.stat().st_size,8192)
                self.assertNotIn(b"http",output.read_bytes())
        print("A05_V109_OWNED_PAIR_FAKE_ANDROID_14_OF_14; unchanged signed-input holder, no final proof before cleanup")

if __name__=="__main__":unittest.main(verbosity=2)
