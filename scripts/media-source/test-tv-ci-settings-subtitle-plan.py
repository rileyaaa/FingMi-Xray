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
GROUP=C["SETTINGS_SUBTITLE_CASES"]
STEPS=C["SETTINGS_SUBTITLE_STEPS"]
NARROW=C["COMMENTS_STORAGE_CASES"]
MARK=b"mode=full\nscope=tv-settings-subtitle\nrun=20261218t134000z-01\n"

class Stop(Exception):pass
def req(v,m):
    if not v:raise Stop(m)

class Tests(unittest.TestCase):
    def plan(self,fail=None,*,budget=None,bare=False,narrow=False):
        budget=(1040 if narrow else 800) if budget is None else budget
        seen=[]
        group=NARROW if narrow else GROUP
        exact=C["COMMENTS_STORAGE_STEPS"] if narrow else STEPS
        version=34 if narrow else 33
        with TemporaryDirectory() as loc:
            root=Path(loc);apk=root/"arm64-v8a.apk"
            (root/"sample.mp4").write_bytes(b"synthetic")
            receipt=C["Receipt"](root/"receipt",WHO)
            receipt.start(regression=True,settings_subtitle=not narrow,comments_storage=narrow)
            for phase in C["PHASES"][1:]:receipt.advance(phase)
            def emit(case,report):
                seen.append(case)
                if bare:return True
                for value in exact[case][:2 if case==fail else None]:
                    report(value)
                if case==fail:raise Stop("KNOWN_SYNTHETIC_FAILURE")
                return True
            def mock(path):
                name=Path(path).name
                if name=="tv-ci-subtitle-stock.py":
                    def sidecar(env,vod,proof,codec,cue,pack,trial,setting,tools,ctrl,files,report,**kw):
                        req(not narrow,"ALREADY_CONFIRMED_SRT_MUST_NOT_RUN")
                        req(kw["version"]==33 and files==(b"intro",b"neutral",b"fixture") and
                            257.<=kw["deadline"]-time.monotonic()<=258.,
                            "EXPECTED_STOCK_SRT_AND_WALL_WINDOW")
                        return emit(GROUP[0],lambda phase:report(phase,"VERIFIED"))
                    return {"run":sidecar}
                if name=="tv-ci-subtitle-sidecar.py":
                    return {"attest_video":lambda blob,index:req((blob,index) in ((b"intro",0),(b"neutral",1)),"PIN")}
                if name=="tv-ci-pinned-media.py":
                    return {"checked_file":lambda path,cap: b"intro" if path.name=="synthetic-sidecar-intro.mp4" else b"neutral"}
                if name=="tv-ci-cue.py":
                    return {"locked_fixture":lambda **kw:b"fixture"}
                if name=="tv-ci-comment-catalog.py":
                    def comments(env,vod,proof,codec,controls,store,fixture,settings,trial,data,report,**kw):
                        req(data==b"H264" and kw["version"]==version,"EXPECTED_SYNTHETIC_COMMENTS")
                        req(bool(env.get("p09_compact_optical_diagnostic"))==narrow and
                            bool(env.get("p09_timed_comment_cues"))==narrow,"OPTICAL_SCOPE_MISMATCH")
                        return emit("P09_COMMENTS",report)
                    return {"stock":comments}
                if name=="tv-ci-format-pin.py":return {"load":lambda folder,mode:mode.encode()}
                if name=="tv-ci-source-storage.py":
                    def storage(env,path,report,*,abi,confirmed_isolated,seconds,deadline=None):
                        if narrow:
                            req(seconds==540 and type(deadline) is float and
                                621<=deadline-time.monotonic()<=budget,"A05_AUTHENTIC_OUTER_DEADLINE")
                        else:
                            req(deadline is None and 240<=seconds<=285,"OLDER_STORAGE_BOUND")
                        req(abi==ABI and confirmed_isolated and callable(env.get("storage_empty_editor")),
                            "EXACT_STOCK_SETTING_HINT_REQUIRED")
                        return emit(group[-1],report)
                    return {"run_a05" if narrow else "run":storage}
                if name in ("tv-ci-vod.py","tv-ci-vod-codec.py","tv-ci-comment-fixture.py",
                            "tv-ci-comment-settings.py","tv-ci-comment-trial.py",
                            "tv-ci-subtitle-episode.py","tv-ci-subtitle-preload.py"):return {}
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
            exec(compile(Module(node,[]),"SETTINGS_SUBTITLE_PROJECTION","exec"),env)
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
        self.assertEqual(seen.count("helper-remove"),3)
        self.assertEqual(seen[-1],"stock-removed")
        self.assertFalse(fail)
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_SETTINGS_SUBTITLE")
        self.assertEqual(body["tests"][ABI]["proof"],{k:list(v) for k,v in STEPS.items()})
        self.assertLessEqual(len(C["encode"](body)),8192)

    def test_partial_display_cannot_be_promoted(self):
        for c in GROUP:
            _,fail,body=self.plan(c)
            self.assertEqual(fail,[c])
            self.assertEqual(body["tests"][ABI]["proof"][c],list(STEPS[c][:2]))
            self.assertEqual(body["tests"][ABI]["cases"][c],"ASSERTION_NOT_MET")
            self.assertEqual(body["final"],"INCOMPLETE")

    def test_comments_budget_does_not_steal_last_storage(self):
        seen,fail,body=self.plan(budget=570)
        self.assertEqual(fail,["P09_COMMENTS"])
        self.assertNotIn("P09_COMMENTS",seen)
        self.assertIn("A05_A07_STORAGE",seen)
        self.assertEqual(body["tests"][ABI]["cases"]["P09_COMMENTS"],"NOT_RUN")

    def test_sidecar_does_not_take_unsafe_remaining_window(self):
        seen,fail,body=self.plan(budget=270)
        self.assertNotIn(GROUP[0],seen)
        self.assertIn(GROUP[2],seen)
        self.assertEqual(body["tests"][ABI]["cases"][GROUP[0]],"NOT_RUN")
        self.assertIn(GROUP[0],fail)

    def test_budget_and_unverified_chains(self):
        seen,fail,body=self.plan(budget=150)
        self.assertEqual(fail,list(GROUP))
        self.assertTrue(all(x not in seen for x in GROUP))
        self.assertEqual(body["tests"][ABI]["proof"],{})
        seen,_,body=self.plan(bare=True)
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertEqual(seen[-1],"stock-removed")

    def test_narrow_reserves_both_restores_and_cleanup_before_other_case(self):
        seen,fail,body=self.plan(narrow=True,budget=900)
        self.assertEqual(fail,["P09_COMMENTS"])
        self.assertNotIn("P09_COMMENTS",seen)
        self.assertIn("A05_SOURCE_BACKUP",seen)
        self.assertEqual(body["tests"][ABI]["cases"]["P09_COMMENTS"],"NOT_RUN")
        seen,fail,body=self.plan(narrow=True,budget=619)
        self.assertEqual(fail,list(NARROW))
        self.assertNotIn("helper-open",seen)
        self.assertEqual(body["tests"][ABI]["cases"],{case:"NOT_RUN" for case in NARROW})

    def test_narrow_only_comments_and_a05_distinct_seal(self):
        seen,fail,body=self.plan(narrow=True)
        self.assertEqual([s for s in seen if s in (*GROUP,*NARROW)],list(NARROW))
        self.assertEqual(seen.count("helper-remove"),2)
        self.assertEqual(seen[-1],"stock-removed")
        self.assertFalse(fail)
        self.assertEqual(body["v"],34)
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_COMMENTS_STORAGE")
        row=body["tests"][ABI]["proof"]
        self.assertEqual(row,{k:list(v) for k,v in C["COMMENTS_STORAGE_STEPS"].items()})
        self.assertEqual(len(row["A05_SOURCE_BACKUP"]),5)
        self.assertTrue(all(not x.startswith("A07_") for x in row["A05_SOURCE_BACKUP"]))
        for c in NARROW:
            _,fail,partial=self.plan(c,narrow=True)
            self.assertEqual(fail,[c])
            self.assertEqual(partial["final"],"INCOMPLETE")
            self.assertEqual(partial["tests"][ABI]["proof"][c],list(C["COMMENTS_STORAGE_STEPS"][c][:2]))

    def test_narrow_marker_cannot_target_old_cases_or_raw_native(self):
        mark=MARK.replace(b"settings-subtitle",b"comments-storage")
        with TemporaryDirectory() as td:
            root=Path(td); (root/".ac").mkdir(); door=root/".ac/fingmi593-tv-test"
            for content in (mark,MARK,mark.replace(b"scope=tv-comments-storage",b"probe=xray-call"),mark+b"extra\n"):
                door.write_bytes(content)
                self.assertEqual(bool(L["tv_comments_storage"](root)),content==mark)
                if content==mark:
                    self.assertTrue(L["tv_regression_marker"](content))
                    self.assertFalse(L["tv_settings_subtitle"](root))
                    self.assertFalse(L["xray_probe"](root))
            self.assertEqual(C["expected_abis"](34),(ABI,))
            self.assertEqual(C["case_order"](34),("P09_COMMENTS","A05_SOURCE_BACKUP"))

    def test_narrow_has_own_receipt_route_and_bound(self):
        _,_,body=self.plan(narrow=True)
        raw=C["encode"](body)
        self.assertLessEqual(len(raw),8192)
        self.assertEqual(C["decode"](raw,WHO)["v"],34)
        for faulty in ({"run":"901"},{ "attempt":"2"},{ "source":"a"*40 }):
            with self.assertRaises(ValueError):
                C["decode"](raw,{**WHO,**faulty})

    def test_select_only_explicit_new_and_unchanged_prior(self):
        self.assertTrue(L["tv_regression_marker"](MARK))
        self.assertFalse(L["xray_probe_marker"](MARK))
        self.assertEqual(C["expected_abis"](33),(ABI,))
        with TemporaryDirectory() as td:
            root=Path(td); (root/".ac").mkdir(); (root/".ac/fingmi593-tv-test").write_bytes(MARK)
            self.assertTrue(L["tv_settings_subtitle"](root));self.assertFalse(L["tv_visual_followup"](root))
            (root/".ac/fingmi593-tv-test").write_bytes(MARK.replace(b"tv-settings-subtitle",b"tv-visual-followup"))
            self.assertFalse(L["tv_settings_subtitle"](root));self.assertTrue(L["tv_visual_followup"](root))
        for wrong in (MARK[:-1],MARK+b"extra\n",MARK.replace(b"-01",b"-00")):
            self.assertFalse(L["tv_regression_marker"](wrong))
        self.assertEqual(C["case_order"](31),("L07_REPLAY","A05_A07_STORAGE"))
        self.assertEqual(C["case_order"](32),("L04_LINES","P05_H264_MPV_TEXTURE","P09_COMMENTS","A05_A07_STORAGE"))
        self.assertEqual(C["case_order"](33),GROUP)

if __name__=="__main__":unittest.main(verbosity=2)
