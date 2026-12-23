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

    def test_finite_unavailable_media_requires_owned_metadata_synopsis_and_release(self):
        import subprocess,sys
        t=subprocess.run([sys.executable,"-I","-B",str(D/"test-finite-metadata.py")],
                         text=True,capture_output=True,timeout=45)
        self.assertEqual(t.returncode,0,(t.stdout+t.stderr)[-1800:])
        self.assertIn("V09_FINITE_UNAVAILABLE_FIRST_DETAIL_HOST 15/15",t.stdout)
        variant="V09_FINITE_DETAIL_VIEW"
        phases=CI["V09_FINITE_DETAIL_STEPS"][variant]
        for mode in ("success","wrong-old-fact","wrong-order","partial","cleanup",
                     "bad-hash","bad-network","budget","preexisting"):
            with self.subTest(mode=mode),TemporaryDirectory() as d:
                root=Path(d);dev=Device(mode);r=CI["Receipt"](root/"state",WHO)
                r.start(regression=True,v09_finite_detail=True)
                for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(stage)
                def run_once(app,vod,emit,abi,pin,deadline):
                    dev.run_calls.append("FINITE_DETAIL")
                    self.assertTrue(dev.app)
                    self.assertEqual(abi,ABI)
                    self.assertEqual(pin,PIN)
                    emit(STEPS[0] if mode=="wrong-old-fact" else phases[1] if mode=="wrong-order" else phases[0])
                    return mode!="partial"
                runner={"shell":dev.shell,"adb":dev.adb,"package_info":dev.install,"Stop":Stop,"HOME":HOME}
                action=lambda:S["batch"](CI,runner,r,root/(ABI+".apk"),ABI,PIN,
                            650. if mode=="budget" else 980.,clock=dev.clock,sleep=lambda _:None,
                            run=run_once,isolated=lambda:mode!="bad-network")
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    if mode in ("bad-network","preexisting"):
                        with self.assertRaisesRegex(ValueError,"V09_TAIL_STAGING_PROOF_SCOPE" if mode=="bad-network"
                                                    else "V09_TAIL_APP_PREEXISTING"):
                            action()
                    else:self.assertEqual(action(),[] if mode=="success" else [variant])
                r.finish()
                m=r.export(root/"output","success" if mode=="success" else "failure")
                row=m["tests"][ABI]
                self.assertEqual(m["v"],108)
                self.assertNotIn(CASE,row["cases"])
                self.assertNotIn("V09_FIRST_WATCH",row["cases"])
                self.assertEqual(m["final"]=="VERIFIED_TV_ARM64_V09_FINITE_DETAIL",mode=="success")
                self.assertEqual(tuple(row["proof"].get(variant,())),phases if mode=="success" else
                                 phases[:1] if mode in ("partial","cleanup") else ())
                if mode in ("bad-network","budget","bad-hash","preexisting"):self.assertEqual(dev.run_calls,[])
                if mode=="success":
                    self.assertEqual(dev.events.count(("uninstall",PKG)),1)
                    self.assertFalse(dev.app)
                    self.assertIn(" ".join((variant,phases[-1],"VERIFIED")),out.getvalue())
                elif mode=="cleanup":
                    self.assertTrue(dev.app)
                    self.assertIn("V09_TAIL_OWNED_CLEANUP_FAILED",out.getvalue())
                receipt=root/"output"/"receipt.json"
                self.assertEqual([p.name for p in receipt.parent.iterdir()],["receipt.json"])
                self.assertLessEqual(receipt.stat().st_size,8192)
                self.assertNotIn(b"http",receipt.read_bytes())
        print("V09_V108_STOCK_ONLY_HOSTED_9_OF_9; no playback score; bounded single receipt, no old proof or final before cleanup")

    def test_new_metadata_only_scope_is_exclusive_and_closes_stock_package(self):
        import subprocess,sys
        check=subprocess.run([sys.executable,"-I","-B",str(D/"test-metadata-only-catalogue.py")],
                             text=True,capture_output=True,timeout=35)
        self.assertEqual(check.returncode,0,(check.stdout+check.stderr)[-1600:])
        self.assertIn("V09_METADATA_ONLY_NORMAL_CATALOGUE 17/17",check.stdout)
        print(check.stdout.strip())
        stock=subprocess.run([sys.executable,"-I","-B",str(D/"test-metadata-stock.py")],
                             text=True,capture_output=True,timeout=45)
        self.assertEqual(stock.returncode,0,(stock.stdout+stock.stderr)[-1600:])
        self.assertIn("V09_V112_STOCK_RUNTIME_EXACT_DISPATCH 6/6",stock.stdout)
        print(stock.stdout.strip().splitlines()[-1])
        new="V09_METADATA_ONLY_CATALOGUE"
        parts=CI["V09_METADATA_ONLY_STEPS"][new]
        for mode in ("success","wrong-old-fact","wrong-order","partial","cleanup",
                     "budget","bad-hash","bad-network","preexisting"):
            with self.subTest(mode=mode),TemporaryDirectory() as p:
                root=Path(p);d=Device(mode);r=CI["Receipt"](root/"owned",WHO)
                r.start(regression=True,v09_metadata_only=True)
                for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(step)
                runner={"shell":d.shell,"adb":d.adb,"package_info":d.install,"Stop":Stop,"HOME":HOME}
                def run_once(app,vod,emit,abi,pin,deadline):
                    self.assertTrue(d.app)
                    self.assertEqual((pin,abi),(PIN,ABI))
                    d.run_calls.append("V112_STOCK_ONLY")
                    emit(CI["V09_FINITE_DETAIL_STEPS"]["V09_FINITE_DETAIL_VIEW"][0] if mode=="wrong-old-fact"
                         else parts[1] if mode=="wrong-order" else parts[0])
                    return mode!="partial"
                def action():
                    return S["batch"](CI,runner,r,root/(ABI+".apk"),ABI,PIN,
                        650. if mode=="budget" else 980.,clock=d.clock,sleep=lambda _:None,
                        run=run_once,isolated=lambda:mode!="bad-network")
                with contextlib.redirect_stdout(io.StringIO()):
                    if mode in ("bad-network","preexisting"):
                        with self.assertRaises(ValueError):action()
                    else:self.assertEqual(action(),[] if mode=="success" else [new])
                r.finish()
                m=r.export(root/"public","success" if mode=="success" else "failure")
                self.assertEqual((m["v"],set(m["tests"])),(112,{ABI}))
                row=m["tests"][ABI]
                self.assertFalse(set(row["cases"])&{CASE,"V09_FIRST_WATCH","V09_FINITE_DETAIL_VIEW"})
                self.assertEqual(tuple(row["proof"].get(new,())),parts if mode=="success" else
                                 parts[:1] if mode in ("partial","cleanup") else ())
                self.assertEqual(m["final"]=="VERIFIED_TV_ARM64_V09_METADATA_ONLY",mode=="success")
                if mode in ("bad-network","budget","bad-hash","preexisting"):self.assertEqual(d.run_calls,[])
                if mode=="success":
                    self.assertEqual(d.events.count(("uninstall",PKG)),1)
                    print("V09_FAKE_V112_ONE_RECEIPT_BYTES",(root/"public/receipt.json").stat().st_size)
                leaves=list((root/"public").iterdir())
                self.assertEqual([x.name for x in leaves],["receipt.json"])
                self.assertLessEqual(leaves[0].stat().st_size,8192)
                self.assertNotIn(b"http",leaves[0].read_bytes())
        with TemporaryDirectory() as p:
            for options in ({"v09_metadata_only":True},{"regression":True,"v09_metadata_only":True,"v09_finite_detail":True},
                            {"regression":True,"v09_metadata_only":True,"v09_first_watch":True},
                            {"regression":True,"v09_metadata_only":True,"a06_category_size":True}):
                with self.assertRaises(ValueError):CI["Receipt"](Path(p)/"none",WHO).start(**options)
        print("V09_V112_STOCK_ONLY_HOSTED_9_OF_9; 4 mixed or unscoped receipt negatives")

if __name__=="__main__":unittest.main(verbosity=2)
