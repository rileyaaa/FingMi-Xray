"""Verify exact ordinary first-attempt case selection and phases with fake ADB."""
from ast import FunctionDef,Module,parse
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from pathlib import Path
import re,runpy,subprocess,time,unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace

D=Path(__file__).resolve().parent
RUN=D/"tv-emulator-test.py"
C=runpy.run_path(str(D/"tv-ci-receipt.py"))
L=runpy.run_path(str(D/"tv-ci-lane.py"))
ABI="arm64-v8a"
WHO={"run":"902","attempt":"1","job":"android-test","source":"c"*40}
GROUP=C["VISUAL_FOLLOWUP_CASES"]
STEPS=C["VISUAL_FOLLOWUP_STEPS"]
MARK=b"mode=full\nscope=tv-visual-followup\nrun=20261218t134000z-01\n"

class Stop(Exception):pass
def req(v,m):
    if not v:raise Stop(m)

class Tests(unittest.TestCase):
    def plan(self,fail=None,*,budget=800,bare=False):
        seen=[]
        with TemporaryDirectory() as loc:
            root=Path(loc);apk=root/"arm64-v8a.apk"
            (root/"sample.mp4").write_bytes(b"synthetic")
            receipt=C["Receipt"](root/"receipt",WHO)
            receipt.start(regression=True,visual_followup=True)
            for phase in C["PHASES"][1:]:receipt.advance(phase)
            def emit(case,report):
                seen.append(case)
                if bare:return True
                for value in STEPS[case][:2 if case==fail else None]:
                    report(value)
                if case==fail:raise Stop("KNOWN_SYNTHETIC_FAILURE")
                return True
            def mock(path):
                name=Path(path).name
                if name=="tv-ci-live-line.py":
                    def l04(env,vod,num,guide,primary,alt,controls,report,note,*,deadline,version,dpad):
                        req(dpad and version==32 and tuple((primary,alt))==(b"x",b"y"),"EXPECTED_DPAD_ONLY")
                        return emit(GROUP[0],report)
                    return {"run":l04,"make_alternate":lambda:b"y"}
                if name=="tv-ci-format-pair.py":
                    def texture(env,catalog,proof,codec,engine,case,mp4,controls,report,note,**kw):
                        req(case==GROUP[1] and kw["version"]==32 and kw["fixtures"]==D/"fixtures","EXPECTED_TEXTURE_ONLY")
                        return emit(GROUP[1],report)
                    return {"run":texture}
                if name=="tv-ci-comment-catalog.py":
                    def comments(env,vod,proof,codec,controls,store,fixture,settings,trial,data,report,**kw):
                        req(data==b"H264" and kw["version"]==32,"EXPECTED_SYNTHETIC_COMMENTS")
                        return emit(GROUP[2],report)
                    return {"stock":comments}
                if name=="tv-ci-format-pin.py":return {"load":lambda folder,mode:mode.encode()}
                if name=="tv-ci-speed-capture.py":return {"fixture":lambda path:b"x"}
                if name=="tv-ci-source-storage.py":
                    def storage(env,path,report,*,abi,confirmed_isolated,seconds):
                        req(abi==ABI and confirmed_isolated and callable(env.get("storage_empty_editor")),
                            "EXACT_STOCK_SETTING_HINT_REQUIRED")
                        return emit(GROUP[3],report)
                    return {"run":storage}
                if name in ("tv-ci-vod.py","tv-ci-live-number.py","tv-ci-live-guide.py","tv-ci-av1-engine-ab.py",
                            "tv-ci-vod-codec.py","tv-ci-comment-fixture.py","tv-ci-comment-settings.py",
                            "tv-ci-comment-trial.py"):return {}
                raise AssertionError("unexpected old scope")
            @contextmanager
            def helper(*_):
                seen.append("helper-open")
                try:yield lambda *_:True
                finally:seen.append("helper-remove")
            def shell(*a,**_):
                if a==("dumpsys","activity","lastanr"):return ""
                if a==("pm","clear","com.fongmi.android.tv"):
                    seen.append("fresh-stock");return "Success"
                raise AssertionError(a)
            def adb(*a,**_):
                if a==("uninstall","com.fongmi.android.tv"):
                    seen.append("stock-removed");return "Success"
                if a[:1]==("logcat",):return ""
                raise AssertionError(a)
            def package(abi,path,sha):
                self.assertEqual((abi,path,sha),(ABI,apk,"b"*64))
                seen.append("exact-stock-app")
            def forbidden(*a,**k):raise AssertionError("unexpected standard/old diagnostic invocation")
            env=dict(CI=C,REPORT=receipt,PKG="com.fongmi.android.tv",re=re,MEDIA={"helper":helper,"MEDIA":{}},
                     package_info=package,start=lambda:None,adb=adb,shell=shell,Stop=Stop,sp=subprocess,
                     ET=SimpleNamespace(ParseError=LookupError),require=req,time=time,__file__=str(RUN),
                     runpy=SimpleNamespace(run_path=mock),Path=Path,failure_codes=lambda *_:(),manifest=forbidden,
                     resume_suite=forbidden,draft_suite=forbidden,media_suite=forbidden,clean_activity=forbidden)
            node=[n for n in parse(RUN.read_text()).body if isinstance(n,FunctionDef) and n.name=="batch"]
            exec(compile(Module(node,[]),"VISUAL_FOLLOWUP_PROJECTION","exec"),env)
            with redirect_stdout(StringIO()):
                if bare:
                    with self.assertRaisesRegex(ValueError,"LOCAL_REPLAY_PROOF_ORDER"):
                        env["batch"](ABI,apk,root,"b"*64,regression=({},time.monotonic()+budget))
                    failed=[]
                else:
                    failed=env["batch"](ABI,apk,root,"b"*64,regression=({},time.monotonic()+budget))
            receipt.finish()
            return seen,failed,receipt.load()

    def test_exact_new_three_no_old_scopes(self):
        seen,fail,body=self.plan()
        self.assertEqual([s for s in seen if s in GROUP],list(GROUP))
        self.assertEqual(seen.count("helper-remove"),4)
        self.assertEqual(seen[-1],"stock-removed")
        self.assertFalse(fail)
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_VISUAL_FOLLOWUP")
        self.assertEqual(body["tests"][ABI]["proof"],{k:list(v) for k,v in STEPS.items()})
        self.assertLessEqual(len(C["encode"](body)),8192)

    def test_partial_display_cannot_be_promoted(self):
        for c in GROUP:
            _,fail,body=self.plan(c)
            self.assertEqual(fail,[c])
            self.assertEqual(body["tests"][ABI]["proof"][c],list(STEPS[c][:2]))
            self.assertEqual(body["tests"][ABI]["cases"][c],"ASSERTION_NOT_MET")
            self.assertEqual(body["final"],"INCOMPLETE")

    def test_budget_and_unverified_chains(self):
        seen,fail,body=self.plan(budget=150)
        self.assertEqual(fail,list(GROUP))
        self.assertTrue(all(x not in seen for x in GROUP))
        self.assertEqual(body["tests"][ABI]["proof"],{})
        seen,_,body=self.plan(bare=True)
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertEqual(seen[-1],"stock-removed")

    def test_select_only_explicit_new_and_unchanged_prior(self):
        self.assertTrue(L["tv_regression_marker"](MARK))
        self.assertFalse(L["xray_probe_marker"](MARK))
        for wrong in (MARK[:-1],MARK+b"extra\n",MARK.replace(b"-01",b"-00")):
            self.assertFalse(L["tv_regression_marker"](wrong))
        self.assertEqual(C["case_order"](31),("L07_REPLAY","A05_A07_STORAGE"))
        self.assertEqual(C["case_order"](32),GROUP)

if __name__=="__main__":unittest.main(verbosity=2)
