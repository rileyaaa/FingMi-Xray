"""Rehearse the ARM64 TV-wide runner without invoking Android or a network."""
import ast
import contextlib
import hashlib
import io
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent
RUNNER = runpy.run_path(str(SCRIPTS / "tv-emulator-test.py"))
CI = RUNNER["CI"]
L = RUNNER["LANES"]
V = CI["ACCEPTANCE_VERSION"]
CASES = CI["ACCEPTANCE_CASES"]
WHO = dict(run="193",attempt="1",source="a"*40,job=CI["JOB"])
APK = "2"*64


class Acceptance(unittest.TestCase):
    def test_exact_marker_is_not_legacy(self):
        prefix = b"mode=full\nscope=tv-acceptance\n"
        stamp = b"run=20261218t020304z-01\n"
        self.assertTrue(L["tv_regression_marker"](prefix+stamp))
        self.assertFalse(L["xray_probe_marker"](prefix+stamp))
        for bad in (prefix, prefix+stamp+b"\n", prefix+stamp.replace(b"1218",b"1232"),
                    prefix.replace(b"full",b"synthetic-media")+stamp, prefix.replace(b"acceptance",b"absolute")+stamp):
            self.assertFalse(L["tv_regression_marker"](bad))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); (p/".ac").mkdir()
            (p/".ac/fingmi593-tv-test").write_bytes(prefix+stamp)
            self.assertTrue(L["tv_acceptance"](p))
            self.assertFalse(L["tv_engine"](p))
            self.assertEqual(L["select_mode"](p),"full")

    def prepare(self,dest,*,profile=V):
        r=CI["Receipt"](dest,WHO)
        r.start(regression=True,acceptance=profile==V,guide_sweep=profile==CI["GUIDE_SWEEP_VERSION"])
        self.assertEqual(r.load()["v"],profile)
        for step in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(step)
        return r

    def test_receipt_separates_partial_and_attests_apk(self):
        self.assertEqual(CI["expected_abis"](V),("arm64-v8a",))
        self.assertEqual(CI["expected_abis"](CI["ENGINE_VERSION"]),("arm64-v8a","armeabi-v7a"))
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            r=self.prepare(root/"case")
            with self.assertRaises(KeyError):r.install("armeabi-v7a","STARTED")
            r.install("arm64-v8a","STARTED")
            with self.assertRaises(ValueError):r.install("arm64-v8a","VERIFIED")
            with self.assertRaises(ValueError):r.install("arm64-v8a","VERIFIED",apk_sha256="incorrect")
            r.install("arm64-v8a","VERIFIED",apk_sha256=APK)
            body=r.load();body["final"]=CI["completed_label"](body)
            with self.assertRaises(ValueError):CI["encode"](body)
            for case in CASES:
                r.case("arm64-v8a",case,"STARTED")
                r.case("arm64-v8a",case,"VERIFIED")
            r.finish()
            self.assertEqual(r.load()["tests"]["arm64-v8a"]["apk_sha256"],APK)
            self.assertEqual(r.load()["final"],"VERIFIED_TV_ARM64_ACCEPTANCE")
            raw=(root/"case/receipt.json").read_bytes()
            self.assertLessEqual(len(raw),8192)
            with self.assertRaises(ValueError):CI["decode"](raw,dict(WHO,run="194"))
            failed=r.export(root/"failed-export","failure")
            self.assertEqual(failed["final"],"INCOMPLETE")

    def rehearse(self, *, fails="", budget=900, profile=V, guide_skips=False, number_skips=False, elapsed=None, backup_error=None, capture=None, clock_start=1000.0):
        # Keep real run logic; substitute only the monotonic clock and
        # external synthetic operation durations when rehearsing elapsed time.
        tick=[clock_start]
        def now():return tick[0] if elapsed is not None else time.monotonic()
        start_time=now()
        g=RUNNER["batch"].__globals__
        calls=[]
        names={}
        def operation(label):
            def run(*a,**k):
                calls.append(label)
                if elapsed is not None:tick[0]+=elapsed.get(label,0)
                if fails==label:raise g["Stop"]("TV_ENGINE_PLAY_POSITION_REWOUND")
                return not (label=="L06_GUIDE" and guide_skips)
            return run
        def adb(*a,**k):
            if a[:2]==("uninstall",RUNNER["PKG"]):
                calls.append("UNINSTALL")
                return "Success"
            if a[0]=="logcat":
                return ""
            raise AssertionError(a)
        def shell(*a,**k):
            if tuple(a)==("pm","clear",RUNNER["PKG"]):
                calls.append("FRESH")
                return "Success"
            if tuple(a)==("dumpsys","activity","lastanr"):
                # An archived ANR from a previous case isn't a new event.
                return "ANR in "+RUNNER["PKG"]+" prior-case"
            raise AssertionError(a)
        def chosen(path):
            path=Path(path)
            if (path.parent.name,path.name)==("source-handoff","profile-batch.py"):
                assert profile in (CI["SOURCE_PROFILE_VERSION"],CI["NORMAL_DELIVERY_VERSION"])
                def source(tv,abi,pin,folder,report,observe,*,deadline):
                    assert (abi,pin)==("arm64-v8a",APK)
                    current=now()
                    assert current<deadline<=current+430
                    operation("VOD_SOURCE_SWITCH")()
                    for fact in CI["SOURCE_PROFILE_STEPS"]["VOD_SOURCE_SWITCH"][:2]:report(fact)
                    observe(CI["SOURCE_PROFILE_OUTCOMES"][2])
                    report(CI["SOURCE_PROFILE_STEPS"]["VOD_SOURCE_SWITCH"][-1])
                    return True
                def backup(tv,root,apk,who,abi,stage,*,deadline):
                    assert (apk.name,who,abi)==("arm64-v8a.apk",WHO,"arm64-v8a")
                    if deadline-now()<660:return False
                    operation("A05_SOURCE_BACKUP")()
                    facts=CI["SOURCE_PROFILE_STEPS"]["A05_SOURCE_BACKUP"]
                    for fact in (facts if backup_error is None else facts[:3]):stage(fact)
                    if backup_error is not None:raise g["Stop"](backup_error)
                    return True
                m=runpy.run_path(str(path))
                return dict(m,run_source=source,run_backup=backup)
            if (path.parent.name,path.name)==("source-handoff","hosted.py"):
                def source(tv,abi,pin,folder,report,*,deadline):
                    assert profile==CI["SOURCE_RETURN_VERSION"] and (abi,pin)==("arm64-v8a",APK)
                    assert 480<=deadline-now()<=630
                    operation("VOD_SOURCE_HANDOFF")()
                    for fact in CI["SOURCE_RETURN_STEPS"]["VOD_SOURCE_HANDOFF"]:report(fact)
                    return True
                return {"run":source}
            if path.name=="tv-ci-vod.py":return {"run":operation("VOD_DETAIL")}
            if path.name=="tv-ci-engine.py":
                def engine(*a,**kw):
                    # Use the bounded, read-only return observation only in the
                    # final existing guide sweep and the accepted post-sweep.
                    expected=names["REPORT"].load()["v"] in (CI["GUIDE_SWEEP_VERSION"],CI["POST_SWEEP_VERSION"],CI["NORMAL_DELIVERY_VERSION"])
                    assert (kw.get("return_witness") is True)==expected
                    assert not expected or callable(kw.get("note"))
                    return operation("P03_ENGINE")()
                return {"run":engine}
            if path.name=="tv-ci-live-guide.py":
                def overlap(*a,**kw):
                    assert profile==CI["NORMAL_DELIVERY_VERSION"]
                    assert kw.get("abi")=="arm64-v8a"
                    assert 0<kw["deadline"]-now()<=225
                    return operation("L06_GUIDE_OVERLAP")()
                return {"run":operation("L06_GUIDE"),"run_overlap":overlap}
            if path.name=="tv-ci-history.py":return {"run":operation("V06_HISTORY")}
            if path.name=="tv-ci-keep.py":return {"run":operation("V06_KEEP")}
            if path.name=="tv-ci-recovery.py":return {"cancel_buffer":operation("P13"),
                "wifi_home":operation("N01_HOME"),
                "wifi_player":lambda *a,external=False,**kw:operation("N01_EXTERNAL" if external else "N01_PLAYER")()}
            if path.name=="tv-ci-remote-seek.py":return {"run":operation("P07_SEEK")}
            if path.name=="tv-ci-live-number.py":
                return {"make_target":lambda:b"only a fake test-source witness",
                        "run":lambda *a,**kw:operation("L05_NUMBER")() and not number_skips}
            if path.name=="tv-ci-background.py":
                def bg(*a,enabled,**kw):
                    if profile==CI["STOCK_REMOTE_VERSION"]:
                        assert not enabled and callable(kw.get("x14_note"))
                    if profile==CI["SOURCE_RETURN_VERSION"]:
                        assert not enabled and kw.get("bundled_off_return") is True and callable(a[4])
                        operation("X14_OFF")()
                        for fact in CI["SOURCE_RETURN_STEPS"]["X14_OFF"]:a[4](fact)
                        return True
                    bundle=(not enabled and names["REPORT"].load()["v"] in (CI["GUIDE_SWEEP_VERSION"],CI["POST_SWEEP_VERSION"],CI["NORMAL_DELIVERY_VERSION"]))
                    assert (kw.get("bundled_off_return") is True)==bundle
                    assert callable(kw.get("x14_gap_note"))==(not enabled and profile in (CI["GUIDE_SWEEP_VERSION"],CI["NORMAL_DELIVERY_VERSION"]))
                    manual=(not enabled and profile==CI["NORMAL_DELIVERY_VERSION"])
                    assert callable(kw.get("manual_recovery_note"))==manual
                    assert ("manual_recovery_deadline" in kw)==manual
                    if manual:
                        assert not kw.get("x14_note")
                        assert abs(kw["manual_recovery_deadline"]-(start_time+budget-1120-680))<0.05
                    return operation("X14_ON" if enabled else "X14_OFF")()
                return {"run":bg}
            raise AssertionError(path.name)
        def media(_abi, _pair, _assets, family, _deadline, *, tracks_only, **kw):
            return operation("MEDIA_"+family if family!="MKV" else "MKV_VISUAL" if tracks_only else "MKV_TRANSPORT")()
        def package(abi,path,expected):
            self.assertEqual((abi,path.name,expected),("arm64-v8a","arm64-v8a.apk",APK))
            calls.append("INSTALL")
        names.update(package_info=package,manifest=operation("A02"),resume_suite=operation("A03-A07"),
            direct_live_suite=operation("D07"),media_suite=operation("D08"),run_media_case=media,
            adb=adb,shell=shell,start=operation("START"),runpy=SimpleNamespace(run_path=chosen),
            MEDIA={"helper":lambda *a,**kw:contextlib.nullcontext(object()),"MEDIA":{}},
            clean_activity=lambda: (_ for _ in ()).throw(AssertionError("unisolated legacy route")),
            draft_suite=lambda: (_ for _ in ()).throw(AssertionError("unexpected draft")),
            qr_suite=lambda: (_ for _ in ()).throw(AssertionError("unexpected QR")))
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            r=self.prepare(root/"result") if profile==V else self.prepare(root/"result",profile=profile)
            names["REPORT"]=r
            (root/"sample.mp4").write_bytes(b"fixture sample (not real media)")
            assets={"MKV":{"/tracks.mkv":b"fixture tracks"},"HLS":{}}
            if elapsed is not None:names["time"]=SimpleNamespace(monotonic=now)
            output=io.StringIO() if capture is not None else None
            with patch.dict(g,names),contextlib.redirect_stdout(output):
                returned=g["batch"]("arm64-v8a",root/"arm64-v8a.apk",root,APK,
                                    regression=(assets,start_time+budget))
            if capture is not None:capture.append(output.getvalue())
            r.finish()
            return returned,r.load(),calls

    def test_candidate_invokes_exact_synthetic_entry_points(self):
        failed,body,trace=self.rehearse()
        self.assertEqual(failed,[])
        self.assertEqual([i for i in trace if i not in {"INSTALL","UNINSTALL","FRESH","START"}],list(CASES))
        self.assertEqual((trace[0],trace[-1],trace.count("FRESH")),("INSTALL","UNINSTALL",len(CASES)-2))
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_ACCEPTANCE")

    def test_failed_external_never_passes_but_preserves_later_results(self):
        failed,body,trace=self.rehearse(fails="N01_EXTERNAL")
        self.assertEqual(failed,["N01_EXTERNAL"])
        self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["N01_EXTERNAL"],"ASSERTION_NOT_MET")
        self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["X14_ON"],"VERIFIED")
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertEqual(trace[-1],"UNINSTALL")

    def test_no_time_remains_unrun(self):
        failed,body,trace=self.rehearse(budget=5)
        self.assertEqual(failed,list(CASES[2:]))
        self.assertEqual(trace,["INSTALL","A02","A03-A07","UNINSTALL"])
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertTrue(all(body["tests"]["arm64-v8a"]["cases"][x]=="NOT_RUN" for x in CASES[2:]))


    def test_guide_sweep_extends_existing_screen_profile_without_legacy_calls(self):
        version=CI["GUIDE_SWEEP_VERSION"]
        order=(*CASES[:-1],"L06_GUIDE",CASES[-1])
        failed,body,trace=self.rehearse(profile=version)
        self.assertEqual(failed,[])
        self.assertEqual(CI["case_order"](version),order)
        self.assertEqual([i for i in trace if i not in {"INSTALL","UNINSTALL","FRESH","START"}],list(order))
        self.assertEqual((trace[0],trace[-1],trace.count("FRESH")),("INSTALL","UNINSTALL",len(order)-2))
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_GUIDE_SWEEP")
        self.assertLessEqual(len(CI["encode"](body)),8192)
        self.assertEqual(body["tests"]["arm64-v8a"]["apk_sha256"],APK)
        self.assertEqual(CI["case_order"](V),CASES)

    def test_guide_failure_or_skip_remains_incomplete_with_separate_engine_result(self):
        for kwargs,result in (({"fails":"L06_GUIDE"},"ASSERTION_NOT_MET"),({"guide_skips":True},"NOT_RUN")):
            with self.subTest(result=result):
                failed,body,trace=self.rehearse(profile=CI["GUIDE_SWEEP_VERSION"],**kwargs)
                self.assertEqual(failed,["L06_GUIDE"])
                self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["L06_GUIDE"],result)
                self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["P03_ENGINE"],"VERIFIED")
                self.assertEqual(body["final"],"INCOMPLETE")
                self.assertEqual(trace[-1],"UNINSTALL")


class NormalDelivery(unittest.TestCase):
    version=CI["NORMAL_DELIVERY_VERSION"]
    order=(*CI["GUIDE_SWEEP_CASES"],*CI["SOURCE_PROFILE_CASES"][1:])
    def prepare(self,path,*,profile):
        self.assertEqual(profile,self.version)
        r=CI["Receipt"](path,WHO)
        r.start(regression=True,guide_sweep=True,normal_delivery=True)
        for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
        return r

    def run_cohort(self,**kwargs):
        t=Acceptance();t.prepare=self.prepare
        return t.rehearse(profile=self.version,**kwargs)

    def test_source_profile_generator_matches_actual_checkout(self):
        # The real profile-batch computes this Git blob before any source
        # switching operation. Rehearse it against actual checkout bytes,
        # instead of just the synthetic run_source substitute above.
        tree = ast.parse((SCRIPTS / "source-handoff/entry.py").read_text())
        pins = [node.value for node in tree.body if isinstance(node, ast.Assign)
                and any(isinstance(name, ast.Name) and name.id == "GENERATOR"
                        for name in node.targets)]
        self.assertEqual(len(pins), 1)
        pin = ast.literal_eval(pins[0])
        self.assertRegex(pin, r"^[a-f0-9]{40}$")
        source = (SCRIPTS / "tv-source.py").read_bytes()
        actual = hashlib.sha1(f"blob {len(source)}\0".encode() + source,
                              usedforsecurity=False).hexdigest()
        self.assertEqual(pin, actual, "TV_ORDINARY_SOURCE_PROFILE_GENERATOR")

    def test_ordinary_tv_playback_search_request_and_service_owner(self):
        for test in ("check.py", "danmaku.py", "danmaku-offset.py", "danmaku-panel.py"):
            subprocess.run([sys.executable, "-I", "-B",
                            str(SCRIPTS / "subtitle-search-owner" / test)],
                           check=True, timeout=45)
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "font-owner/check.py")],
                       check=True, timeout=45)

    def test_ordinary_tv_source_settings_and_wallpaper_owner(self):
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "source-settings-owner/check.py")],
                       check=True, timeout=45)
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "test-tv-ci-source-storage.py")],
                       check=True, timeout=45)

    def test_ordinary_tv_config_history_row_and_store_owner(self):
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "config-history-owner/check.py")],
                       check=True, timeout=45)

    def test_normal_live_guide_has_one_current_airing_and_safe_replay_position(self):
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "test-tv-l06-overlap.py")],
                       check=True, timeout=60)

    def test_ordinary_library_card_input_owner(self):
        for name in ("test-tv-library-card-input-owner.py", "test-tv-file-card-owner.py"):
            with self.subTest(name=name):
                subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / name)],
                               check=True, timeout=45)

    def test_ordinary_collect_catalog_journey(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "collect-catalog-journey/check.py")],
                       check=True, timeout=45)

    def test_ordinary_category_home_refresh(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "category-home-refresh/check.py")],
                       check=True, timeout=45)

    def test_ordinary_playback_category_keyboard_input_owner(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-selector-input-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_remote_input_owner(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-normal-remote-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_live_and_resolver_dialog_owner(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-choice-dialog-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_preference_dialog_lifetime(self):
        for name in ("test-tv-preference-lifetime.py", "test-tv-preload-lifetime.py",
                     "test-tv-advanced-settings-resume.py"):
            with self.subTest(name=name):
                subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / name)],
                               check=True, timeout=45)

    def test_ordinary_translation_initial_focus(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-translation-initial-focus.py")],
                       check=True, timeout=45)

    def test_ordinary_translation_service_row_owner(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-translation-row-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_resolver_effective_selection(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-doh-choice-display.py")],
                       check=True, timeout=45)

    def test_ordinary_browse_menu_owner(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-browse-menu-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_cast_transport_complete(self):
        # Actual ordinary cast launch and binding methods, with synthetic
        # framework and player doubles. No LAN, native or Android operation.
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "cast-binding-owner/check.py"), str(SCRIPTS.parents[1])],
                       check=True, timeout=45)

    def test_ordinary_forwarded_ingress_owner(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-forwarded-ingress-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_external_result_owner(self):
        subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / "test-tv-external-return-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_direct_resume_content_owner(self):
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "test-tv-direct-resume-content-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_restored_detail_catalog_owner(self):
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "detail-catalog-owner/check.py")],
                       check=True, timeout=45)

    def test_ordinary_home_function_dispatch_owner(self):
        subprocess.run([sys.executable, "-I", "-B",
                        str(SCRIPTS / "test-tv-home-function-owner.py")],
                       check=True, timeout=45)

    def test_ordinary_leanback_guide_layout_and_row_owner(self):
        # Normal product regression; not an Android UI observer or another
        # acceptance protocol. The existing L06 and X14 device cases retain
        # their original evidence requirements.
        for name in ("test-tv-guide-layout-owner.py", "test-tv-guide-row-owner.py"):
            with self.subTest(name=name):
                subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / name)],
                               check=True, timeout=45)

    def test_normal_user_foreground_recovery_and_new_guide_readback(self):
        for name in ("test-tv-ci-manual-return-recovery.py",
                     "test-tv-ci-guide-overlap-device.py",
                     "test-tv-ci-ordinary-return-and-guide.py"):
            with self.subTest(name=name):
                subprocess.run([sys.executable, "-I", "-B", str(SCRIPTS / name)],
                               check=True, timeout=40)

    def test_existing_19_core_then_two_approved_source_cases_same_install(self):
        failed,body,trace=self.run_cohort(budget=2500)
        self.assertEqual(failed,[])
        self.assertEqual(CI["case_order"](self.version),self.order)
        position=self.order.index("L06_GUIDE")+1
        expected=(*self.order[:position],"L06_GUIDE_OVERLAP",*self.order[position:])
        self.assertEqual(tuple(i for i in trace if i not in {"INSTALL","UNINSTALL","FRESH","START"}),expected)
        self.assertEqual(trace.count("L06_GUIDE_OVERLAP"),1)
        self.assertEqual((trace.count("INSTALL"),trace.count("UNINSTALL"),trace.count("FRESH")),(1,1,19))
        self.assertEqual(body["tests"]["arm64-v8a"]["apk_sha256"],APK)
        self.assertEqual(body["tests"]["arm64-v8a"]["proof"],{k:list(v) for k,v in CI["SOURCE_PROFILE_STEPS"].items()})
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_NORMAL_DELIVERY")
        self.assertLessEqual(len(CI["encode"](body)),8192)
        self.assertEqual(CI["case_order"](CI["GUIDE_SWEEP_VERSION"]),self.order[:-2])

    def test_core_fail_or_time_limit_never_implies_delivery(self):
        for case in ("P03_ENGINE","X14_OFF","VOD_SOURCE_SWITCH","A05_SOURCE_BACKUP"):
            with self.subTest(case=case):
                failed,body,trace=self.run_cohort(budget=2500,fails=case)
                self.assertEqual(failed,[case])
                self.assertEqual(body["final"],"INCOMPLETE")
                self.assertEqual(body["tests"]["arm64-v8a"]["cases"][case],"ASSERTION_NOT_MET")
                self.assertEqual(trace[-1],"UNINSTALL")
        for kwargs,result in (({"fails":"L06_GUIDE_OVERLAP"},"ASSERTION_NOT_MET"),
                              ({"fails":"L06_GUIDE"},"ASSERTION_NOT_MET"),
                              ({"guide_skips":True},"NOT_RUN")):
            with self.subTest(guide=kwargs):
                failed,body,trace=self.run_cohort(budget=2500,**kwargs)
                self.assertEqual(failed,["L06_GUIDE"])
                self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["L06_GUIDE"],result)
                self.assertEqual(trace.count("L06_GUIDE_OVERLAP"),int("L06_GUIDE_OVERLAP"==kwargs.get("fails")))
                self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["A05_SOURCE_BACKUP"],"VERIFIED")
                self.assertEqual(body["final"],"INCOMPLETE")
                self.assertEqual(trace[-1],"UNINSTALL")
        failed,body,trace=self.run_cohort(budget=1125)
        self.assertEqual(failed,list(self.order[2:-2]))
        self.assertEqual(body["final"],"INCOMPLETE")
        self.assertEqual(body["tests"]["arm64-v8a"]["cases"]["A05_SOURCE_BACKUP"],"VERIFIED")
        self.assertEqual(trace[-1],"UNINSTALL")

    def test_fractional_clock_preserves_source_partition_and_failure(self):
        # Linux runner uptime can straddle a floating-point exponent boundary:
        # the exact capped end is now+1120, but subtracting now rounds above.
        # Run the actual scheduler and verify the original incomplete receipt.
        for now in (928.051094890511,82.04379562043796):
            with self.subTest(now=now):
                failed,body,trace=self.run_cohort(budget=2500,fails="X14_OFF",
                                                elapsed={},clock_start=now)
                self.assertEqual(failed,["X14_OFF"])
                self.assertEqual(body["final"],"INCOMPLETE")
                row=body["tests"]["arm64-v8a"]["cases"]
                self.assertEqual(row["X14_OFF"],"ASSERTION_NOT_MET")
                self.assertEqual(row["VOD_SOURCE_SWITCH"],"VERIFIED")
                self.assertEqual(row["A05_SOURCE_BACKUP"],"VERIFIED")
                self.assertEqual(trace[-1],"UNINSTALL")

    def test_backup_partial_retains_only_evidence_and_fixed_safe_reason(self):
        for cause,finite in (("ADB_SHELL_TIMEOUT","STORAGE_A05_ADB_SHELL_TIMEOUT"),
                             ("ADB_SHELL_RC1","STORAGE_A05_ADB_SHELL_EXIT_REFUSED"),
                             ("HOME_FOCUS","STORAGE_A05_HOME_FOCUS_REFUSED"),
                             ("opaque unexpected fixture string","SOURCE_PROFILE_BACKUP_EVIDENCE_REFUSED")):
            with self.subTest(finite=finite):
                observed=[]
                failed,body,trace=self.run_cohort(budget=2860,backup_error=cause,capture=observed)
                self.assertEqual(failed,["A05_SOURCE_BACKUP"])
                row=body["tests"]["arm64-v8a"]
                self.assertEqual(row["cases"]["A05_SOURCE_BACKUP"],"ASSERTION_NOT_MET")
                self.assertEqual(row["proof"]["A05_SOURCE_BACKUP"],list(CI["SOURCE_PROFILE_STEPS"]["A05_SOURCE_BACKUP"][:3]))
                self.assertEqual(trace[-1],"UNINSTALL")
                self.assertIn("A05_SOURCE_BACKUP INCOMPLETE "+finite,observed[0])
                if finite=="SOURCE_PROFILE_BACKUP_EVIDENCE_REFUSED":self.assertNotIn(cause,observed[0])

    def test_measured_full_core_allocates_overlap_once_without_stealing_source_time(self):
        # Rounded-up elapsed intervals observed in run #51643254254 from
        # case start to next start. The new ordinary overlap is budgeted
        # near its maximum (220 s), backup at 520 s, not the failed 280 s.
        elapsed=dict(zip(self.order,(1,78,80,26,46,27,13,12,22,72,94,110,12,62,82,129,128,47,114,212,520)))
        elapsed["L06_GUIDE_OVERLAP"]=220
        old,partial,trace=self.run_cohort(budget=2500,elapsed=elapsed)
        self.assertEqual(old,["L06_GUIDE"])
        self.assertNotIn("L06_GUIDE_OVERLAP",trace)
        self.assertEqual(partial["tests"]["arm64-v8a"]["cases"]["P03_ENGINE"],"VERIFIED")
        self.assertEqual(partial["tests"]["arm64-v8a"]["cases"]["A05_SOURCE_BACKUP"],"VERIFIED")
        good,body,trace=self.run_cohort(budget=2860,elapsed=elapsed)
        self.assertEqual(good,[])
        self.assertEqual(trace.count("L06_GUIDE_OVERLAP"),1)
        self.assertEqual(body["final"],"VERIFIED_TV_ARM64_NORMAL_DELIVERY")
        # A full 90 s manual recovery is optional evidence only when the
        # original automatic return fails. Budget it without upgrading OFF.
        more=dict(elapsed,X14_OFF=219)
        failed,body,trace=self.run_cohort(budget=2860,elapsed=more,fails="X14_OFF")
        self.assertEqual(failed,["X14_OFF"])
        row=body["tests"]["arm64-v8a"]
        self.assertEqual(row["cases"]["X14_OFF"],"ASSERTION_NOT_MET")
        self.assertEqual(row["cases"]["L06_GUIDE"],"VERIFIED")
        self.assertEqual(row["cases"]["P03_ENGINE"],"VERIFIED")
        self.assertEqual(row["cases"]["A05_SOURCE_BACKUP"],"VERIFIED")
        self.assertEqual(body["final"],"INCOMPLETE")

    def test_fixed_time_partitions_and_no_new_abi_or_marker(self):
        self.assertEqual(RUNNER["hosted_limits"]("isolated","full",self.version),(3100,2860))
        self.assertEqual(RUNNER["hosted_limits"]("isolated","full",CI["GUIDE_SWEEP_VERSION"]),(1620,1380))
        self.assertEqual(RUNNER["hosted_limits"]("isolated","full",CI["SOURCE_PROFILE_VERSION"]),(1500,1120))
        self.assertEqual(CI["expected_abis"](self.version),("arm64-v8a",))
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):CI["Receipt"](Path(d)/"denied",WHO).start(regression=True,normal_delivery=True)


if __name__=="__main__":
    unittest.main()
