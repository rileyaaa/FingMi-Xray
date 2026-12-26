"""Network-free 593 emulator harness tests; never calls an SDK command or starts a VM."""
from pathlib import Path
import contextlib
import hashlib
import http.client
import io
import os
import runpy
import subprocess as sp
import tempfile
import threading
import unittest as ut
from unittest.mock import patch, Mock

SRC = Path(__file__).with_name("tv-emulator-test.py")
T = runpy.run_path(str(SRC))
G = T["main"].__globals__
PKG, Stop = T["PKG"], T["Stop"]


class Test(ut.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        ctx = patch.dict(os.environ, ANDROID_HOME=str(self.tmp))
        ctx.start()
        self.addCleanup(ctx.stop)
        self.root = self.tmp / "avd-root"

    def test_native_probe_selection_survives_private_child_environment(self):
        report=Mock()
        with patch.dict(G["LANES"],xray_probe=Mock(return_value=True)), patch.dict(os.environ,{},clear=True):
            self.assertTrue(T["native_probe_mode"]("full",report,self.tmp))
            self.assertFalse(T["native_probe_mode"]("synthetic-mkv",report,self.tmp))
            self.assertFalse(T["native_probe_mode"]("full",None,self.tmp))
        with patch.dict(G["LANES"],xray_probe=Mock(return_value=False)):
            self.assertFalse(T["native_probe_mode"]("full",report,self.tmp))

    def test_sdk_paths(self):
        self.root.mkdir()
        T["sdk_tools"](self.root, self.tmp)
        self.assertEqual(os.environ["ADB_SERVER_SOCKET"], "tcp:localhost:5037")
        self.assertTrue(Path(os.environ["ANDROID_AVD_HOME"]).is_relative_to(self.root))

    def test_license_gate(self):
        for name in ("cmdline-tools/latest/bin/sdkmanager", "cmdline-tools/latest/bin/avdmanager",
                     "platform-tools/adb", "licenses/android-sdk-license"):
            path = self.tmp / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        with patch.dict(G, private=Mock(), call=Mock()), patch.object(T["shutil"], "disk_usage",
                  return_value=Mock(free=22*T["GIB"])):
            with self.assertRaisesRegex(Stop, "LICENSE_NOT_PREEXISTING"):
                T["prepare"](self.root, self.tmp)
            G["call"].assert_not_called()
            path.write_text("existing")
            G["call"].return_value = Mock(returncode=1, stdout="Accept? [y/N]")
            with self.assertRaisesRegex(Stop, "LICENSE_REQUIRED"):
                T["prepare"](self.tmp / "new", self.tmp)
            self.assertNotIn("stdin", G["call"].call_args.kwargs)
            self.assertEqual(path.read_text(), "existing")

    def test_isolation(self):
        with patch.object(T["socket"], "if_nameindex", return_value=[(1, "lo"), (2, "eth0")]):
            with self.assertRaisesRegex(Stop, "LOOPBACK_ONLY"):
                T["probe"]()
        with patch.object(Path, "is_char_device", return_value=True), patch.object(Path, "group", return_value="kvm"), \
             patch.object(Path, "is_dir", return_value=True), patch.object(sp, "run", return_value=Mock(returncode=0)) as run:
            # Do not inherit the caller's checkout marker; prove each public
            # profile selects the intended bound through the real selector.
            script_dir = self.tmp / "scripts/media-source"
            script_dir.mkdir(parents=True)
            doorbell = self.tmp / ".ac/fingmi593-tv-test"
            doorbell.parent.mkdir()
            scope = "mode=full\nscope=tv-{}\nrun=20261218t044846z-01\n"
            trials = (
                ("regression", "isolated", "full", 1500),
                ("followup", "isolated", "full", 1500),
                ("acceptance", "isolated", "full", 3100),
                ("acceptance", "isolated", "synthetic-mkv", 1230),
                ("acceptance", "preflight-probe", "synthetic-mkv", 90),
            )
            with patch.dict(G, __file__=str(script_dir / "tv-emulator-test.py"), REPORT=None):
                for lane, action, mode, expected in trials:
                    with self.subTest(lane=lane, action=action, mode=mode):
                        doorbell.write_text(scope.format(lane), encoding="ascii")
                        T["private"](action, self.tmp, self.tmp, self.tmp, mode=mode)
                        args = run.call_args.args[0]
                        for flag in ("PrivateNetwork=yes", "NoNewPrivileges=yes", "PrivateTmp=yes",
                                     "SupplementaryGroups=kvm", "--uid=" + str(os.getuid()), "TimeoutStopSec=15"):
                            self.assertIn(flag, args)
                        self.assertEqual([f for f in args if f.startswith("RuntimeMaxSec=")],
                                         [f"RuntimeMaxSec={expected}"])
                self.assertEqual(T["hosted_limits"]("isolated","full",T["CI"]["GUIDE_SWEEP_VERSION"]),
                                 (1620,1380))
                self.assertEqual(T["hosted_limits"]("isolated","full",T["CI"]["NORMAL_DELIVERY_VERSION"]),
                                 (3100,2860))
                self.assertEqual(T["hosted_limits"]("isolated","full",T["CI"]["SOURCE_PROFILE_VERSION"]),
                                 (1500,1120))
                self.assertEqual(T["hosted_limits"]("isolated","full",T["CI"]["FOLLOWUP_VERSION"]),
                                 (1500,1120))

    def test_receipts(self):
        app = self.tmp / "fake.apk"
        app.write_bytes(b"synthetic")
        sig = hashlib.sha256(app.read_bytes()).hexdigest()
        version = "  versionCode=593 SDK=30\n  versionName=5.9.3\n  primaryCpuAbi=arm64-v8a\n"
        path = "package:/data/app/~~abc==/test-Df_14=/base.apk"
        for inventory, digest, code, success in (("", sig, version, True), ("package:" + PKG, sig, version, False),
                ("", "0"*64, version, False), ("", sig, version.replace("593", "5930"), False),
                ("", sig, version.replace("arm64-v8a", "x86"), False), ("", sig, version + "android.permission.RECEIVE_BOOT_COMPLETED", False)):
            with patch.dict(G, shell=Mock(side_effect=[inventory, path, digest + "  " + path[8:], code]),
                            adb=Mock(return_value=Mock(stdout="Success\n", returncode=0))):
                if success:
                    with contextlib.redirect_stdout(io.StringIO()):
                        T["package_info"]("arm64-v8a", app)
                    self.assertEqual(G["adb"].call_args.args[:3], ("install", "--streaming", "--no-incremental"))
                else:
                    with self.assertRaises(Stop):
                        T["package_info"]("arm64-v8a", app)
                    if inventory:
                        G["adb"].assert_not_called()

    def test_manifest(self):
        tree = ('E: manifest\n A: name="android.permission.REQUEST_INSTALL_PACKAGES"\n'
                '   E: service (line=123)\n     A: android:name="com.fingmi593.tv.TvXrayService"\n'
                '     A: android:exported(0x01010010)=false\n')
        for xml in (tree, tree.replace("=false", "=true"), tree + "android.intent.action.BOOT_COMPLETED",
                    tree + ".service.UpdateService", tree.replace("REQUEST_INSTALL_PACKAGES", "OTHER")):
            with patch.dict(G, call=Mock(side_effect=["application-label:'FongMi-Xray'", xml])):
                if xml == tree:
                    with contextlib.redirect_stdout(io.StringIO()):
                        T["manifest"]("test", self.tmp)
                else:
                    with self.assertRaises(Stop):
                        T["manifest"]("test", self.tmp)

    def test_ui_read(self):
        xml = '<hierarchy><node package="' + PKG + '" bounds="[1,2][3,4]" text="Demo"/><node package="other"/></hierarchy>'
        with patch.dict(G, shell=Mock(side_effect=["", Mock(stdout=xml), ""])):
            result = T["ui"]()
            self.assertEqual(len(result), 1)
            self.assertEqual(T["bounds"](result[0]), [1,2,3,4])
            self.assertEqual(G["shell"].call_args.args[0], "rm")
        with self.assertRaises(Stop):
            T["bounds"]({"bounds":"[3,2][3,4]"})

    def test_focus_media(self):
        state = "\n    package=" + PKG + "\n    state=PlaybackState {state=3, position=2304, buffered position=8000}\n"
        with patch.dict(G, shell=Mock(side_effect=["mCurrentFocus=Window{123 u0 " + PKG + "/.ui.activity.HomeActivity}",
                         state, state.replace(PKG, "other"), state.replace("state=3", "state=2")])):
            self.assertTrue(T["focus"]("HomeActivity"))
            self.assertEqual(T["media_state"](), (3, 2304))
            self.assertEqual(T["media_state"](), (0, -1))
            self.assertEqual(T["media_state"](), (2, 2304))

    def test_input_does_not_back_out_of_dialog(self):
        # AOSP can report mInputShown with a hardware keyboard present.
        field = {"class": "android.widget.EditText", "enabled": "true"}
        with patch.dict(G, ui=Mock(return_value=[field]), shell=Mock(return_value="mInputShown=true"),
                        tap=Mock(), key=Mock()):
            T["field"](0, "invalid")
            G["key"].assert_not_called()
            G["shell"].assert_called_once_with("input", "text", "invalid")

    def test_offline_dialog_focus(self):
        close = {"text": "全部清除"}
        button = {"text": "離線檢查草稿(不儲存)"}
        with patch.dict(G, ui=Mock(side_effect=[[close], [close, button]]), key=Mock()) as mocks:
            self.assertIs(T["text"]("OFFLINE", "離線檢查草稿（不儲存）", 4), button)
            mocks["key"].assert_called_once_with("TAB", "TAB")
        with patch.dict(G, ui=Mock(return_value=[{"resource-id":PKG+":id/live"}]), key=Mock()):
            with self.assertRaisesRegex(Stop, "NOT_VISIBLE_OFFLINE_PANEL_SETTINGS"):
                T["text"]("OFFLINE", "離線檢查草稿（不儲存）", 4)
            G["key"].assert_not_called()

    def test_config_dialog_identity(self):
        buttons = [{"resource-id": PKG + ":id/" + n} for n in ("positive", "negative")]
        field = {"class":"android.widget.EditText"}
        exact = dict(field, **{"resource-id": PKG + ":id/text"})
        for entry in (field, exact, dict(exact, **{"class": PKG + ".CustomEditText"})):
            with patch.dict(G, ui=Mock(return_value=buttons + [entry])):
                self.assertIs(T["playlist_entry"]("BEFORE_INPUT"), entry)
        for nodes in ([exact], buttons + [field, field], buttons + [dict(exact, password="true")],
                      buttons + [dict(exact, **{"resource-id":PKG + ":id/name"})]):
            with patch.dict(G, ui=Mock(return_value=nodes)):
                with self.assertRaisesRegex(Stop, "LIVE_AFTER_INPUT_"):
                    T["playlist_entry"]("AFTER_INPUT")

    def test_live_ime_does_not_close_before_confirm(self):
        addr = "http://127.0.0.1:33129"
        entry = {"text": ""}
        done = {"text": addr + "/live.m3u"}
        events = []
        with patch.dict(G, settings=Mock(), open_option=Mock(side_effect=events.append),
                        playlist_entry=Mock(side_effect=[entry, done]),
                        shell=Mock(return_value="mInputShown=true"), tap=Mock(),
                        key=Mock(side_effect=events.append), home_item=Mock(), focus=Mock(return_value=True)), \
                patch.object(T["time"], "sleep"):
            T["select_playlist"](addr, Mock(hits={"/live.m3u"}))
            self.assertEqual(events, ["live", "positive", "BACK"])
            self.assertEqual([call.args[0] for call in G["playlist_entry"].call_args_list],
                             ["BEFORE_INPUT", "AFTER_INPUT"])

    def test_worker_identity(self):
        full = "fingmi-owned-core"
        for comm in (full, full[:15], full[-15:]):
            rows = "  PID    TID CMD\n" + \
                   f"  402    422 {comm}\n  402    402 main\n  702    723 {comm}\n"
            self.assertEqual(T["owned_workers"]("402", rows), {("402", "422")})
            for service in ("TvXrayService", ""):
                with patch.dict(G, shell=Mock(side_effect=[service, Mock(returncode=0, stdout="402\n"), rows])):
                    self.assertEqual(T["one_worker"](), ("402", "422") if service else None)
                    self.assertEqual(G["shell"].call_args.args[-1], "PID,TID,CMD")
            with patch.dict(G, shell=Mock(side_effect=["", Mock(returncode=0, stdout="402\n"), rows])):
                self.assertFalse(T["core_stopped"]())
        absent = Mock(returncode=1, stdout="")
        with patch.dict(G, shell=Mock(side_effect=["", absent, "TvXrayService", absent])):
            self.assertTrue(T["core_stopped"]())
            self.assertFalse(T["core_stopped"]())
        with patch.dict(G, shell=Mock(side_effect=["", Mock(returncode=0, stdout="402\n"),
                                                   "PID TID CMD\n402 402 main\n"])):
            self.assertTrue(T["core_stopped"]())
        with patch.dict(G, shell=Mock(side_effect=["", Mock(returncode=0, stdout="402\n"), "unrecognized"])):
            with self.assertRaisesRegex(Stop, "THREAD_FORMAT"):
                T["core_stopped"]()
        for second, left in ((absent, True), (Mock(returncode=0, stdout="402"), False)):
            with patch.dict(G, shell=Mock(side_effect=["", Mock(returncode=0, stdout="402"),
                                                       "PID TID CMD\n500 500 main\n", second])):
                if left:
                    self.assertTrue(T["core_stopped"]())
                else:
                    with self.assertRaisesRegex(Stop, "THREAD_SAMPLE_EMPTY"):
                        T["core_stopped"]()
        with patch.dict(G, core_state=Mock(return_value=(True, {("402", "422"), ("402", "423")}))):
            with self.assertRaisesRegex(Stop, "DUPLICATE_XRAY_WORKER"):
                T["one_worker"]()

    def test_worker_switch(self):
        worker = ("91", "101")
        for second, third, restored, expected in (
            (worker, worker, True, None), (("91", "102"), worker, True, "CHANGED_OR_RETIRED"),
            (worker, None, True, "CHANGED_OR_RETIRED"), (worker, worker, False, "RETURNED_AFTER_EXIT")):
            with patch.dict(G, one_worker=Mock(side_effect=[worker, second, third]),
                            core_stopped=Mock(side_effect=[True, restored]), key=Mock(),
                            ui=Mock(return_value=[]), confirm_route=Mock(), focus=Mock(side_effect=[False, True, True])), \
                    patch.object(T["time"], "sleep"), contextlib.redirect_stdout(io.StringIO()):
                if expected is None:
                    T["xray_switch"]("fixture")
                    self.assertEqual([c.args[0] for c in G["confirm_route"].call_args_list], ["Route1", "Route0"])
                else:
                    with self.assertRaisesRegex(Stop, expected):
                        T["xray_switch"]("fixture")
                self.assertEqual(G["key"].call_args.args, ("BACK",))
                self.assertEqual(G["core_stopped"].call_count, 2)

    def test_route_label_excludes_drawer(self):
        label = {"text":"Route1", "resource-id":PKG+":id/name"}
        drawer = {"resource-id":PKG+":id/recycler"}
        with patch.dict(G, ui=Mock(side_effect=[[label], [label,drawer], [label]])):
            T["confirm_route"]("Route1")
            with self.assertRaisesRegex(Stop, "DRAWER_NOT_HIDDEN"):
                T["confirm_route"]("Route1")
            with self.assertRaisesRegex(Stop, "CHANNEL_NOT_CONFIRMED"):
                T["confirm_route"]("Route0")

    def test_main_markers_scrubbed(self):
        out=io.StringIO()
        with patch.dict(G, shell=Mock(return_value=Mock(returncode=1,stdout="")),
                        adb=Mock(return_value=Mock(returncode=0,stdout="runtime/cgo fatal error: sentinel-secret-text"))), \
                contextlib.redirect_stdout(out):
            with self.assertRaisesRegex(Stop,"OFFLINE_PROCESS_GONE"):
                T["verify_same_process"]("999","OFFLINE")
            self.assertEqual([x.args for x in G["adb"].call_args_list],
                             [("logcat","-d","-b","main","--pid=999"),
                              ("logcat","-d","-b","crash","-v","threadtime","-t","220")])
        self.assertIn("GO_FATAL",out.getvalue())
        self.assertIn("C_STACK",out.getvalue())
        self.assertNotIn("sentinel",out.getvalue())
        self.assertNotIn("999",out.getvalue())

    def test_refused_second_install_stays_untouched(self):
        with patch.dict(G, package_info=Mock(side_effect=[None, Stop("EXISTING_INSTALL_REFUSED")]),
                        manifest=Mock(), adb=Mock(return_value="Success"), shell=Mock(return_value=""),
                        resume_suite=Mock(), clean_activity=Mock(), start=Mock(),
                        draft_suite=Mock(), qr_suite=Mock(), media_suite=Mock(), direct_live_suite=Mock()) as mocked:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(T["batch"]("a", self.tmp, self.tmp),["D09"])
            self.assertEqual(len([c for c in mocked["adb"].call_args_list if c.args == ("uninstall",PKG)]),1)
            mocked["start"].assert_not_called()

    def test_media_named_state(self):
        state = "\n    package=" + PKG + "\n    state=PlaybackState {state=PLAYING(3), position=2304}\n"
        with patch.dict(G, shell=Mock(side_effect=[state, state.replace("position=", "buffered position=")])):
            self.assertEqual(T["media_state"](), (3, 2304))
            self.assertEqual(T["media_state"](), (0, -1))

    def test_batch_continue(self):
        events = []
        def fail(abi):
            events.append("B")
            raise Stop("SYNTHETIC_INCOMPLETE")
        with patch.dict(G, package_info=Mock(), manifest=Mock(), adb=Mock(return_value="Success"),
                        shell=Mock(return_value=""), resume_suite=Mock(), clean_activity=Mock(), start=Mock(),
                        draft_suite=fail, qr_suite=Mock(), media_suite=Mock(), direct_live_suite=Mock()) as mocked:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(T["batch"]("a", self.tmp, self.tmp))
            self.assertEqual(mocked["media_suite"].call_count, 2)
            mocked["direct_live_suite"].assert_called_once_with("a",self.tmp,self.tmp.parent)
            self.assertTrue(mocked["media_suite"].call_args.kwargs["route"])
            self.assertEqual(mocked["package_info"].call_count, 2)
            self.assertEqual(mocked["start"].call_count, 1)
            self.assertEqual(mocked["adb"].call_args.args, ("uninstall", PKG))

    def test_regression_marker_disjoint_from_native_and_other_modes(self):
        lanes = T["LANES"]
        names = self.tmp/".ac"
        names.mkdir()
        marker = names/"fingmi593-tv-test"
        exact = b"mode=full\nscope=tv-regression\nrun=20261217t175200z-01\n"
        catalog=exact.replace(b"scope=tv-regression",b"scope=tv-regression-vod")
        focused=exact.replace(b"scope=tv-regression",b"scope=tv-vod")
        lifecycle=exact.replace(b"scope=tv-regression",b"scope=tv-lifecycle")
        recovery=exact.replace(b"scope=tv-regression",b"scope=tv-recovery")
        for raw, valid in ((exact,True),(catalog,True),(focused,True),(lifecycle,True),(recovery,True),(lifecycle+b"\n",False),
                           (focused+b"\n",False),(exact.replace(b"20261217",b"20261232"),False),
                           (exact+b"extra",False),(exact.replace(b"-01",b"-00"),False)):
            marker.write_bytes(raw)
            self.assertEqual(lanes["tv_regression"](self.tmp),valid)
            self.assertEqual(lanes["tv_catalog"](self.tmp),raw==catalog)
            self.assertEqual(lanes["tv_catalog_focus"](self.tmp),raw==focused)
            self.assertEqual(lanes["tv_lifecycle"](self.tmp),raw==lifecycle)
            self.assertEqual(lanes["tv_recovery"](self.tmp),raw==recovery)
            self.assertFalse(lanes["xray_probe"](self.tmp))
            if valid:
                self.assertEqual(lanes["select_mode"](self.tmp),"full")
            else:
                with self.assertRaisesRegex(ValueError,"TV_TEST_MODE_REQUIRED"):
                    lanes["select_mode"](self.tmp)

    def test_tv_regression_never_calls_native_or_full_feature_probes(self):
        setup=dict(package_info=Mock(),manifest=Mock(),adb=Mock(return_value="Success"),
                   shell=Mock(return_value=""),resume_suite=Mock(),clean_activity=Mock(),
                   start=Mock(),draft_suite=Mock(),qr_suite=Mock(),media_suite=Mock(),
                   direct_live_suite=Mock(side_effect=Stop("LIVE_SAFE_FAIL")),
                   run_media_case=Mock(side_effect=(True,True,True,False)))
        report=Mock()
        report.load.return_value={"v":T["CI"]["REGRESSION_VERSION"]}
        assets,deadline={},1000
        with patch.dict(G,REPORT=report,**setup),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(T["batch"]("b",self.tmp,self.tmp,"f"*64,regression=(assets,deadline)),
                             ["D07","MKV_VISUAL"])
        report.case.assert_any_call("b","D07","ASSERTION_NOT_MET")
        report.case.assert_any_call("b","MKV_VISUAL","NOT_RUN")
        for banned in ("start","draft_suite","qr_suite"):
            setup[banned].assert_not_called()
        setup["package_info"].assert_called_once()
        setup["media_suite"].assert_called_once_with("b",self.tmp,False)
        self.assertEqual([args[2] for args,_ in setup["run_media_case"].call_args_list],[assets]*4)
        self.assertTrue(setup["run_media_case"].call_args_list[2].kwargs["transport_only"])
        self.assertTrue(setup["run_media_case"].call_args_list[3].kwargs["visual"])
        self.assertEqual(setup["adb"].call_args.args,("uninstall",PKG))

    def test_catalog_only_dispatches_one_catalog_trial_no_other_playback_or_native(self):
        with open(self.tmp/"sample.mp4","wb") as stream:stream.write(b"synthetic MP4")
        setup=dict(package_info=Mock(),manifest=Mock(),adb=Mock(return_value="Success"),
                   shell=Mock(return_value=""),resume_suite=Mock(),clean_activity=Mock(),
                   draft_suite=Mock(),qr_suite=Mock(),media_suite=Mock(),direct_live_suite=Mock(),run_media_case=Mock())
        report=Mock()
        report.load.return_value={"v":T["CI"]["CATALOG_FOCUS_VERSION"]}
        fake=Mock()
        controls=Mock()
        helper=Mock(return_value=contextlib.nullcontext(controls))
        assets={"MKV":{"/tracks.mkv":b"synthetic MKV"}}
        with patch.dict(G,REPORT=report,MEDIA={**T["MEDIA"],"helper":helper},**setup), \
                patch.object(T["runpy"],"run_path",return_value={"run":fake}) as loader,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(T["batch"]("b",self.tmp,self.tmp,"f"*64,regression=(assets,T["time"].monotonic()+150)),[])
        self.assertEqual([args[1:] for args,_ in report.case.call_args_list],
                         [("A02","STARTED"),("A02","VERIFIED"),("VOD_DETAIL","STARTED"),("VOD_DETAIL","VERIFIED")])
        self.assertTrue(loader.call_args.args[0].endswith("/tv-ci-vod.py"))
        self.assertEqual(fake.call_args.args[2:4],(b"synthetic MP4",b"synthetic MKV"))
        self.assertIs(fake.call_args.kwargs["controls"],controls)
        self.assertEqual(helper.call_args.args[1:],(self.tmp.parent,report.who))
        for unused in ("resume_suite","draft_suite","qr_suite","media_suite","direct_live_suite","run_media_case"):
            setup[unused].assert_not_called()
        setup["clean_activity"].assert_called_once_with()
        self.assertEqual(setup["adb"].call_args.args,("uninstall",PKG))

    def test_lifecycle_dispatch_is_scoped_and_fresh_per_independent_synthetic_trial(self):
        (self.tmp/"sample.mp4").write_bytes(b"fixture mp4")
        def guest(*args,**_):
            if args==("pm","clear",PKG):return "Success"
            return ""
        setup=dict(package_info=Mock(),manifest=Mock(),adb=Mock(return_value="Success"),
                   shell=Mock(side_effect=guest),resume_suite=Mock(),clean_activity=Mock(),start=Mock(),
                   draft_suite=Mock(),qr_suite=Mock(),media_suite=Mock(),direct_live_suite=Mock(),run_media_case=Mock())
        report=Mock()
        report.load.return_value={"v":T["CI"]["LIFECYCLE_VERSION"]}
        controls=Mock()
        helper=Mock(side_effect=lambda *_:contextlib.nullcontext(controls))
        cases={"cancel_buffer":Mock(),"wifi_home":Mock(side_effect=Stop("RECOVERY_WIFI_BASELINE_UNAVAILABLE")),"wifi_player":Mock()}
        bg=Mock()
        def load(name):
            if name.endswith("/tv-ci-vod.py"):return {}
            if name.endswith("/tv-ci-recovery.py"):return cases
            if name.endswith("/tv-ci-background.py"):return {"run":bg}
            self.fail("unexpected lane script: "+name)
        assets={"HLS":{ "fixed":"fixture hls"},"MKV":{"/tracks.mkv":b"fixture mkv"}}
        with patch.dict(G,REPORT=report,MEDIA={**T["MEDIA"],"helper":helper},**setup), \
                patch.object(T["runpy"],"run_path",side_effect=load),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(T["batch"]("b",self.tmp,self.tmp,"f"*64,
                                       regression=(assets,T["time"].monotonic()+200)),["N01_HOME"])
        result=[args[1:] for args,_ in report.case.call_args_list if args[-1]!="STARTED"]
        self.assertEqual(result,[("A02","VERIFIED"),("P13","VERIFIED"),("N01_HOME","NOT_RUN"),
                                 ("N01_PLAYER","VERIFIED"),("X14_OFF","VERIFIED"),("X14_ON","VERIFIED")])
        self.assertEqual([call.kwargs for call in bg.call_args_list],
                         [{"controls":controls,"enabled":False},{"controls":controls,"enabled":True}])
        self.assertEqual([x.args for x in setup["shell"].call_args_list if x.args[:2]==("pm","clear")],
                         [("pm","clear",PKG)]*3)
        self.assertEqual(setup["start"].call_count,3)
        for unused in ("resume_suite","draft_suite","qr_suite","media_suite","direct_live_suite","run_media_case"):
            setup[unused].assert_not_called()
        self.assertEqual(setup["adb"].call_args.args,("uninstall",PKG))
        reports=Mock()
        reports.load.return_value={"v":T["CI"]["RECOVERY_VERSION"]}
        cases["cancel_buffer"].reset_mock()
        bg.reset_mock()
        with patch.dict(G,REPORT=reports,MEDIA={**T["MEDIA"],"helper":helper},**setup), \
                patch.object(T["runpy"],"run_path",side_effect=load),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(T["batch"]("b",self.tmp,self.tmp,"f"*64,
                                       regression=(assets,T["time"].monotonic()+200)),["N01_HOME"])
        observed=[args[1:] for args,_ in reports.case.call_args_list if args[-1]!="STARTED"]
        self.assertEqual(observed,[("A02","VERIFIED"),("N01_HOME","NOT_RUN"),("N01_PLAYER","VERIFIED"),("X14_ON","VERIFIED")])
        self.assertEqual([call.kwargs for call in bg.call_args_list],[{"controls":controls,"enabled":True}])
        cases["cancel_buffer"].assert_not_called()

    def test_safe_crash_evidence(self):
        marker = PKG + " FATAL EXCEPTION java.lang.NoSuchMethodError TvXraySettings. " + "sentinel-private-text"
        self.assertEqual(T["failure_codes"](marker, ""), ["PACKAGE_CRASH_BUFFER","JAVA_FATAL","SETTINGS_MARKER","MISSING_METHOD"])
        raw = PKG + " SIGSEGV libgojni.so libndk_translation.so sentinel-private-text"
        self.assertEqual(T["failure_codes"](raw, ""), ["PACKAGE_CRASH_BUFFER","NATIVE_SIGSEGV","GO_MARKER","TRANSLATION_MARKER"])
        self.assertEqual(T["failure_codes"]("other fatal error: libgojni.so", ""), [])
        self.assertEqual(T["failure_codes"]("", "ANR in "+PKG), ["PACKAGE_ANR"])

    def test_frame_identifiers_not_log_content(self):
        crash = (PKG + " SIGILL\n#00 pc 00cafe /private/secret/libndk_translation.so (sensitive)\n"
                 "#01 pc 12345 /private/secret/libgojni.so (private-symbol)\n"
                 "#02 pc 0042 /private/custom-user-key\n")
        labels = T["failure_codes"](crash, "")
        self.assertEqual(labels, ["PACKAGE_CRASH_BUFFER","NATIVE_SIGILL","GO_MARKER","TRANSLATION_MARKER",
                                  "FRAME_0_TRANSLATOR","FRAME_1_GO","FRAME_2_OTHER"])

    def test_full_app_marker_cannot_select_reduced_or_probe_lane(self):
        lanes=T["LANES"]
        path=self.tmp/".ac"/"fingmi593-tv-test"
        path.parent.mkdir()
        valid=b"mode=full\nsuite=stock-app\nrun=20261226t205500z-01\n"
        for marker in (valid,b"mode=full\n"):
            path.write_bytes(marker)
            self.assertEqual(lanes["select_mode"](self.tmp),"full")
            self.assertFalse(lanes["xray_probe"](self.tmp))
            self.assertFalse(lanes["tv_regression"](self.tmp))
        for bad in (valid+b"\n",valid.replace(b"-01",b"-00"),valid.replace(b"1226",b"1232"),
                    valid.replace(b"stock-app",b"tv-acceptance"),valid.replace(b"suite=",b"probe=")):
            path.write_bytes(bad)
            with self.assertRaises(ValueError):lanes["select_mode"](self.tmp)

    def test_independent_minimal_profile(self):
        for rc,after,final_rc,final_pid,failure in (
                (0,"900",0,"900",None),(1,"",0,"900","SAVE_PROCESS_GONE"),(0,"901",0,"900","SAVE_PROCESS_RESTARTED"),
                (0,"900",1,"","SAVE_PROCESS_GONE"),(0,"900",0,"901","SAVE_PROCESS_RESTARTED")):
            with patch.dict(G, settings=Mock(), editor=Mock(), field=Mock(), key=Mock(), find=Mock(),
                            text=Mock(), tap=Mock(), focus=Mock(return_value=True),
                            adb=Mock(return_value=Mock(returncode=1)),
                            shell=Mock(side_effect=["","900",Mock(stdout=after, returncode=rc),
                                                    Mock(stdout=final_pid,returncode=final_rc)])), \
                    patch.object(T["time"],"sleep"), contextlib.redirect_stdout(io.StringIO()):
                if failure:
                    with self.assertRaisesRegex(Stop,failure):T["xray_setup"]()
                else:
                    T["xray_setup"]()
                self.assertEqual(G["shell"].call_count,4 if rc==0 and after=="900" else 3)
                self.assertEqual(G["field"].call_count,1)
                self.assertEqual(G["key"].call_args_list[0].args,("TAB","TAB"))
                self.assertEqual(G["shell"].call_args_list[0].args,("input","text","DemoGroup"))

    def test_station_identity(self):
        base = "\n package="+PKG+"\n metadata: description=Fixture2, channel"
        for text, value in ((base,"2"),(base.replace(PKG, "other"),None),
                            (base.replace("Fixture2", "Fixture21"),None),(base+"\n description=Fixture1, other",None)):
            with patch.dict(G, shell=Mock(return_value=text)):
                self.assertEqual(T["station_number"](),value)

    def test_drawer_row(self):
        item={"resource-id":PKG+":id/name","text":"Fixture1"}
        self.assertTrue(T["list_visible"]([{"resource-id":PKG+":id/channel"}]))
        self.assertFalse(T["list_visible"]([item]))
        self.assertIs(T["selected_row"]([item],"1"),item)
        self.assertIsNone(T["selected_row"]([item],"2"))
        self.assertIsNone(T["selected_row"]([{"text":"Fixture1"}],"1"))

    def test_known_drawer_never_dispatches_d07_key(self):
        with patch.dict(G, focus=Mock(return_value=True), shell=Mock(return_value="9921"),
                        d07_session=Mock(return_value=("0",3,555))):
            controls=Mock(return_value=False)
            with self.assertRaisesRegex(Stop,"LIVE_NAVIGATION_NOT_READY"):
                T["live_switch"]("fixture", None, controls)
            controls.assert_called_once_with("LNAV",timeout=7)
            self.assertEqual([entry.args for entry in G["shell"].call_args_list],[("pidof",PKG)])
            with self.assertRaisesRegex(Stop,"LIVE_HELPER_NOT_STAGED"):
                T["live_switch"]("fixture", None)

    def test_direct_d07_paired_playback(self):
        with contextlib.redirect_stdout(io.StringIO()) as receipt:
            runpy.run_path(str(SRC.with_name("test-tv-ci-d07.py")))
        self.assertIn("D07_DIRECT_PROOF_FIXTURE_CASES 29", receipt.getvalue())
        self.assertIn("INITIAL_CLIP_BROKEN get broken LIVE_NOT_PLAYING KEYS 0", receipt.getvalue())

    def test_p03_exact_clean_tv_control_transfer(self):
        runpy.run_path(str(SRC.with_name("test-tv-ci-engine-transfer.py")))

    def test_p03_actual_tv_resume_input(self):
        runpy.run_path(str(SRC.with_name("test-tv-ci-mpv-resume.py")))

    def test_p03_engine_acceptance_rehearsal(self):
        with contextlib.redirect_stdout(io.StringIO()) as receipt:
            runpy.run_path(str(SRC.with_name("test-tv-ci-engine.py")))
        for proof in ("TV_ENGINE_TRANSITIONS", "TV_ENGINE_RECEIPT", "TV_ENGINE_ORCHESTRATION"):
            self.assertIn(proof, receipt.getvalue())

    def test_v06_history_acceptance_rehearsal(self):
        with contextlib.redirect_stdout(io.StringIO()) as receipt:
            runpy.run_path(str(SRC.with_name("test-tv-ci-history.py")))
        for proof in ("TV_HISTORY_VIEW 8/8", "TV_HISTORY_RECEIPT", "TV_HISTORY_ORCHESTRATION 10/10"):
            self.assertIn(proof, receipt.getvalue())

    def test_synthetic_bytes(self):
        clip = T["make_clip"](self.tmp)
        self.assertIn(b"ftyp", clip[:20])
        self.assertIn(b"avc1", clip)
        self.assertIn(b"mp4a", clip)
        with T["http"].server.ThreadingHTTPServer(("127.0.0.1", 0), T["Clip"]) as server:
            server.files = {"/test.mp4":clip}
            server.hits = set()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                for method, target, headers, code, expected in (
                    ("HEAD", "/test.mp4", {}, 200, b""),
                    ("GET", "/test.mp4", {"Range":"bytes=2-10"}, 206, clip[2:11]),
                    ("GET", "/test.mp4", {"Range":"bytes=3-2"}, 416, None),
                    ("GET", "/wrong", {}, 404, None),
                    ("GET", "/test.mp4", {}, 200, clip)):
                    c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    c.request(method, target, headers=headers)
                    response = c.getresponse()
                    self.assertEqual(response.status, code)
                    data = response.read()
                    if expected is not None:
                        self.assertEqual(data, expected)
                    c.close()
                self.assertEqual(server.hits, {"/test.mp4"})
            finally:
                server.shutdown()


if __name__ == "__main__":
    ut.main(verbosity=2)
