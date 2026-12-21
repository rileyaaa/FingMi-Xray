"""Real stock staging/receipt and loopback TLS behind a simulated disposable ADB."""
from contextlib import contextmanager,redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase,main
from unittest.mock import patch

D=Path(__file__).resolve().parent
BASE=D.parent
H=runpy.run_path(str(D/"hosted.py"))
T=runpy.run_path(str(D/"test-driver.py"),run_name="driver_fixture")
C=runpy.run_path(str(BASE/"tv-ci-receipt.py"))
ST=runpy.run_path(str(BASE/"tv-ci-local-sources-stage.py"))
PKG=H["PKG"]; ABI=H["ABI"]; CASE=H["CASE"]
BYTES=b"PK\x03\x04synthetic assembler control, never deployable"
PIN=hashlib.sha256(BYTES).hexdigest()
WHO={"run":"92","attempt":"1","source":"7"*40,"job":"android-test"}
PM="package:/data/app/~~abc/com.fongmi.android.tv-abc/base.apk"
class Guest:
    def __init__(self,bad=""):
        self.bad=bad;self.routes=[];self.app=False;self.ready=False;self.device=None;self.tries=0
        self.shell_calls=[];self.uninstalls=0;self.reads=0;self.stub_clock=21.
    def now(self):return self.stub_clock if self.device is None else self.device.now()
    def sleep(self,d):
        if self.device is None:self.stub_clock+=d
        else:self.device.sleep(d)
    @contextmanager
    def serve(self,real,*a,**kw):
        with real(*a,**kw) as (url,audit):
            self.device=T["Guest"](url,audit,self.bad)
            self.device.t=self.stub_clock
            yield url,audit
    def out(self,x="",rc=0,check=True):
        assert not check or rc==0
        return x if check else SimpleNamespace(returncode=rc,stdout=x)
    def adb(self,*a,timeout=3,check=True):
        assert timeout>0
        if a==("reverse","--list"):
            values="" if not self.routes else self.routes[0]+" "+self.routes[0]+"\n"
            return self.out(values,check=check)
        if a[:2]==("reverse","--no-rebind"):
            assert not self.routes and a[2]==a[3] and self.app and self.ready
            self.routes.append(a[2])
            return self.out("",check=check)
        if a[:2]==("reverse","--remove"):
            assert a[2:]==tuple(self.routes)
            self.routes=[]
            return self.out("",check=check)
        if a==("uninstall",PKG):
            assert self.app and not self.routes
            self.uninstalls+=1; self.app=False
            return self.out("Success",check=check)
        raise AssertionError(a)
    def shell(self,*a,timeout=3,check=True):
        assert timeout>0
        self.shell_calls.append(a)
        if a==("pm","list","packages",PKG):
            return self.out("package:"+PKG if self.app else "",check=check)
        if a==("pm","path",PKG):
            assert self.app
            return self.out(PM,check=check)
        if a==("sha256sum",PM.removeprefix("package:")):
            kind="9"*64 if self.bad=="changed_install" and self.device else PIN
            return self.out(kind+"  "+a[1],check=check)
        if a[0]=="getprop":
            ok={"ro.build.version.sdk":"30","ro.kernel.qemu":"1","ro.dalvik.vm.native.bridge":"libndk_translation.so","sys.boot_completed":"1"}
            return self.out(ok[a[1]],check=check)
        if a==("pm","clear",PKG):
            assert self.app and self.device is None
            return self.out("Success",check=check)
        if a[:5]==("am","start","-W","-a","android.intent.action.MAIN"):
            assert self.app and not self.ready and a[-1]==H["HOME"]
            self.ready=True;return self.out("Status: ok",check=check)
        if not self.device:
            if a==("pidof",PKG):return self.out("42" if self.ready else "",check=check)
            if a==("dumpsys","window") and self.ready:
                return self.out("mCurrentFocus=Window{abcdef u0 "+H["HOME"]+"}",check=check)
        assert self.device is not None and self.ready
        return self.device.sh(*a,timeout=timeout,check=check)
    def package(self,abi,apk,pin,*,install_timeout):
        assert install_timeout==55 and not self.app and abi==ABI and apk.name==ABI+".apk"
        assert apk.read_bytes()==BYTES and pin==PIN
        self.app=True;self.tries+=1

def prepared(tmp,attempt="1"):
    who={**WHO,"attempt":attempt}
    r=C["Receipt"](tmp/"run",who)
    r.start(regression=True,n02_tls_rejection=True)
    for step in C["PHASES"][1:]:r.advance(step)
    if attempt!="1":return r,tmp/"unused.apk"
    d=ST["scratch"](C,tmp,who)
    path=d/"pair";path.mkdir(mode=0o700)
    arm=path/(ABI+".apk");arm.write_bytes(BYTES);arm.chmod(0o600)
    stamp=path/"signed-pair.json";stamp.write_bytes(C["canonical"]({"identity":who,"sha256":{ABI:PIN}}));stamp.chmod(0o600)
    checked,seen=ST["verify"](C,path,who,stock_only=True)
    assert checked==arm and seen==PIN
    return r,arm

def execute(g,folder,*,attempt="1",deadline=900.,iface=None):
    p,apk=prepared(folder,attempt)
    runtime={"shell":g.shell,"adb":g.adb,"package_info":g.package,"HOME":H["HOME"],"Stop":RuntimeError}
    real=H["R"]["serve"]
    def serve(*a,**k):return g.serve(real,*a,**k)
    with patch.dict(H["R"],serve=serve):
        fails=H["batch"](C,None,runtime,p,apk,ABI,PIN,BASE,deadline,clock=g.now,sleep=g.sleep,
                          ifaces=lambda:iface or ((1,"lo"),))
    return fails,p
class Test(TestCase):
    def test_stock_only_same_apk_exact_tls_error_and_clean_receipt(self):
        g=Guest()
        with TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
            res,r=execute(g,Path(tmp))
            self.assertEqual(res,[]);r.finish()
            raw=C["encode"](r.load())
            self.assertLess(len(raw),8192)
            b=C["decode"](raw,WHO)
            self.assertEqual((b["v"],tuple(b["tests"][ABI]["proof"][CASE]),b["final"]),
                             (C[H["VERSION"]],H["STEPS"],"VERIFIED_TV_ARM64_CERTIFICATE_REJECTION"))
            self.assertEqual(b["tests"][ABI]["apk_sha256"],PIN)
        self.assertEqual((g.tries,g.uninstalls,g.routes,g.device.keys),(1,1,[],["VIEW","BACK"]))
    def test_unbound_peer_or_uncertain_playback_no_score_but_uninstall(self):
        for bad in ("no_peer","unknown_state"):
            with self.subTest(bad=bad),TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
                g=Guest(bad);res,r=execute(g,Path(tmp))
                self.assertEqual(res,[CASE])
                self.assertEqual((g.uninstalls,g.routes,g.device.keys),(1,[],["VIEW"]))
                self.assertEqual(r.load()["tests"][ABI]["proof"],{})
    def test_no_run_under_short_budget_or_wrong_namespace_or_attempt(self):
        with TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
            g=Guest();f,r=execute(g,Path(tmp),deadline=345.)
            self.assertEqual((f,g.tries,g.shell_calls),([CASE],0,[]))
        for args in (dict(attempt="2"),dict(iface=((1,"lo"),(2,"eth0")))):
            with self.subTest(case=args),TemporaryDirectory() as tmp:
                g=Guest()
                with self.assertRaisesRegex(ValueError,"N02_HOSTED_SCOPE"):execute(g,Path(tmp),**args)
                self.assertEqual(g.shell_calls,[])
    def test_replaced_apk_is_not_uninstalled_or_counted_complete(self):
        with TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
            g=Guest("changed_install")
            with self.assertRaisesRegex(ValueError,"N02_STOCK_CLEAN_OWNER"):execute(g,Path(tmp))
            self.assertEqual((g.uninstalls,g.routes),(0,[]))
if __name__=="__main__":main(verbosity=2)
