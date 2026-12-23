"""Run stock-only package/receipt branches against a fake Android transport."""
import contextlib
import io
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest

D=Path(__file__).resolve().parent
BASE=D.parent
S=runpy.run_path(str(D/"hosted.py"))
CI=runpy.run_path(str(BASE/"tv-ci-receipt.py"))
L=runpy.run_path(str(BASE/"tv-ci-lane.py"))
PKG,ABI,CASE,STEPS=S["PKG"],S["ABI"],S["CASE"],S["STEPS"]
WHO={"run":"12000","attempt":"1","source":"c"*40,"job":"android-test"}
PIN="7"*64
HOME=PKG+"/.ui.activity.HomeActivity"
FILE="/data/app/~~test/A01/base.apk"

class Stop(ValueError):
    pass

class Device:
    def __init__(self,variant):
        self.variant=variant;self.app=variant=="preexisting";self.live="";self.events=[];self.run_calls=[]
    def clock(self):return 100.
    def install(self,abi,p,sha,*,install_timeout):
        assert abi==ABI and sha==PIN and p.name==ABI+".apk" and install_timeout==54
        assert not self.app
        self.events.append("install");self.app=True
    def shell(self,*argv,timeout,check=True):
        assert .25<=timeout<=54
        self.events.append(argv)
        if argv==("pm","list","packages",PKG):return "package:"+PKG if self.app else ""
        if argv==("pm","path",PKG):return "package:"+FILE if self.app else ""
        if argv==("sha256sum",FILE):return ("8"*64 if self.variant=="bad-hash" else PIN)+"  "+FILE
        if argv==("pidof",PKG):return self.live if check else NS(stdout=self.live,returncode=int(not self.live))
        if argv==("pm","clear",PKG):self.live="";return "Success"
        if argv[:2]==("am","start") and argv[-1]==HOME:self.live="732";return "Status: ok"
        if argv==("dumpsys","window"):return f"mCurrentFocus=Window{{abb35 u0 {HOME}}}"
        raise AssertionError(argv)
    def adb(self,*argv,timeout,check=True):
        self.events.append(argv)
        if argv==("uninstall",PKG):
            if self.variant=="cleanup":return NS(returncode=1,stdout="Failure")
            self.app=False
            return NS(returncode=0,stdout="Success\n")
        raise AssertionError(argv)
    def run(self,app,vod,emit,abi,pin,deadline):
        assert app["HOME"]==HOME and abi==ABI and pin==PIN
        assert vod["synthetic_poster"]()[:8]==b"\x89PNG\r\n\x1a\n" and deadline-self.clock()>=500
        self.run_calls.append(1)
        data=STEPS[:1] if self.variant=="partial" else STEPS[1:2] if self.variant=="wrong-order" else STEPS
        for p in (data[:-1] if data==STEPS else data):emit(p)
        return self.variant!="false-return"

def perform(mode):
    d=Device(mode)
    runner={"shell":d.shell,"adb":d.adb,"package_info":d.install,"Stop":Stop,"HOME":HOME}
    with TemporaryDirectory() as p:
        root=Path(p)
        report=CI["Receipt"](root/"private",WHO)
        report.start(regression=True,v09_detail_tail=True)
        for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):report.advance(stage)
        end=650. if mode=="budget" else 980.
        def action():
            return S["batch"](CI,runner,report,root/(ABI+".apk"),ABI,PIN,end,clock=d.clock,sleep=lambda _:None,
                              run=d.run,isolated=lambda:mode!="bad-network")
        with contextlib.redirect_stdout(io.StringIO()):
            if mode in ("bad-network","preexisting"):
                try:action()
                except ValueError as e:
                    assert str(e)==("V09_TAIL_STAGING_PROOF_SCOPE" if mode=="bad-network" else "V09_TAIL_APP_PREEXISTING")
                else:raise AssertionError("foreign session allowed")
            else:assert action()==([] if mode=="success" else [CASE])
        report.finish()
        result=report.export(root/"output","success")
        leaves=tuple((root/"output").iterdir())
        assert len(leaves)==1 and leaves[0].name=="receipt.json" and leaves[0].stat().st_size<=8192
        assert (CASE in result["tests"][ABI]["cases"])==(mode not in ("bad-network","preexisting","budget","bad-hash"))
        assert (result["final"]=="VERIFIED_TV_ARM64_V09_DETAIL_TAIL")== (mode=="success")
        done=tuple(result["tests"][ABI]["proof"].get(CASE,()))
        assert (STEPS[-1] in done)==(mode=="success") and d.app==(mode in ("preexisting","cleanup","bad-hash"))
        if mode in ("bad-network","preexisting","budget","bad-hash"):assert not d.run_calls
        if mode=="partial":assert done==STEPS[:1]
        if mode=="cleanup":assert done==STEPS[:-1]
        return leaves[0].stat().st_size

class Cases(unittest.TestCase):
    def test_exact_marker_stock_without_helper_or_old_external_lane(self):
        good=b"mode=full\nscope=tv-v09-detail-tail\nrun=20261221t145100z-01\n"
        for raw,ok in ((good,True),(good+b"\n",False),(good.replace(b"-01",b"-00"),False),
                       (good.replace(b"detail-tail",b"detail-dup"),False)):
            with self.subTest(ok=ok),TemporaryDirectory() as d:
                root=Path(d);(root/".ac").mkdir();(root/".ac/fingmi593-tv-test").write_bytes(raw)
                self.assertEqual(L["tv_v09_detail_tail"](root),ok)
                self.assertEqual(L["tv_stock_only_pack"](root),ok)
                self.assertFalse(L["tv_stock_with_helper_pack"](root))
                self.assertFalse(L["tv_external_search"](root))
                if ok:self.assertEqual(L["select_mode"](root),"full")
    def test_clean_package_and_negative_inputs(self):
        for mode in ("success","partial","wrong-order","false-return","cleanup","budget","preexisting","bad-network","bad-hash"):
            with self.subTest(mode=mode):
                n=perform(mode)
                if mode=="success":print("V09_V85_STOCK_PACKAGING_FAKE_ANDROID",n)

    def test_first_watch_uses_existing_pipeline_and_own_receipt(self):
        import subprocess,sys
        t=subprocess.run([sys.executable,"-I","-B",str(D/"test-playback-only.py")],
                         text=True,capture_output=True,timeout=45)
        self.assertEqual(t.returncode,0,(t.stdout+t.stderr)[-1800:])
        self.assertIn("V09_OWNED_AUTOPLAY_HOST 12/12",t.stdout)
        new_case="V09_FIRST_WATCH"
        new_steps=CI["V09_FIRST_WATCH_STEPS"][new_case]
        for mode in ("success","wrong-old-fact","partial","cleanup","bad-hash","bad-network","budget"):
            with self.subTest(mode=mode),TemporaryDirectory() as d:
                root=Path(d);dev=Device(mode);r=CI["Receipt"](root/"state",WHO)
                r.start(regression=True,v09_first_watch=True)
                for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(stage)
                def run_once(app,vod,emit,abi,pin,deadline):
                    dev.run_calls.append("PLAYBACK_ONLY")
                    emit(STEPS[0] if mode=="wrong-old-fact" else new_steps[0])
                    return mode!="partial"
                run={"shell":dev.shell,"adb":dev.adb,"package_info":dev.install,"Stop":Stop,"HOME":HOME}
                args=(CI,run,r,root/(ABI+".apk"),ABI,PIN,650. if mode=="budget" else 980.)
                with contextlib.redirect_stdout(io.StringIO()):
                    if mode=="bad-network":
                        with self.assertRaisesRegex(ValueError,"V09_TAIL_STAGING_PROOF_SCOPE"):
                            S["batch"](*args,clock=dev.clock,sleep=lambda _:None,run=run_once,isolated=lambda:False)
                    else:self.assertEqual(S["batch"](*args,clock=dev.clock,sleep=lambda _:None,run=run_once,
                        isolated=lambda:True),[] if mode=="success" else [new_case])
                r.finish();m=r.load();row=m["tests"][ABI]
                self.assertEqual(m["v"],106)
                self.assertNotIn(CASE,row["cases"])
                self.assertEqual(m["final"]=="VERIFIED_TV_ARM64_V09_FIRST_WATCH",mode=="success")
                facts=tuple(row["proof"].get(new_case,()))
                self.assertEqual(facts,new_steps if mode=="success" else
                    new_steps[:1] if mode in ("partial","cleanup") else ())
                if mode in ("bad-network","budget","bad-hash"): self.assertEqual(dev.run_calls,[])
                self.assertLessEqual(len(CI["encode"](m)),8192)
        print("V09_V106_STOCK_ONLY_HOSTED_7_OF_7; approval, no old facts, release before final")

if __name__=="__main__":unittest.main(verbosity=2)
