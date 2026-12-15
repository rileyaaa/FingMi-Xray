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
            T["private"]("isolated", self.tmp, self.tmp, self.tmp)
            args = run.call_args.args[0]
            for flag in ("PrivateNetwork=yes", "NoNewPrivileges=yes", "SupplementaryGroups=kvm",
                         "--uid=" + str(os.getuid()), "RuntimeMaxSec=1500"):
                self.assertIn(flag, args)

    def test_receipts(self):
        app = self.tmp / "fake.apk"
        app.write_bytes(b"synthetic")
        sig = hashlib.sha256(app.read_bytes()).hexdigest()
        version = "  versionCode=593 SDK=30\n  versionName=5.9.3\n  primaryCpuAbi=arm64-v8a\n"
        path = "package:/data/app/~~abc==/test-Df_14=/base.apk"
        for inventory, digest, code, success in (("", sig, version, True), ("package:" + PKG, sig, version, False),
                ("", "0"*64, version, False), ("", sig, version.replace("593", "5930"), False),
                ("", sig, version.replace("arm64-v8a", "x86"), False), ("", sig, version + "android.permission.RECEIVE_BOOT_COMPLETED", False)):
            with patch.dict(G, shell=Mock(side_effect=[inventory, path, digest, code]),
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

    def test_batch_continue(self):
        events = []
        def fail(abi):
            events.append("B")
            raise Stop("SYNTHETIC_INCOMPLETE")
        with patch.dict(G, package_info=Mock(), manifest=Mock(), adb=Mock(return_value="Success"),
                        shell=Mock(return_value=""), resume_suite=Mock(), clean_activity=Mock(),
                        draft_suite=fail, qr_suite=Mock(), media_suite=Mock()) as mocked:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(T["batch"]("a", self.tmp, self.tmp))
            self.assertEqual(mocked["media_suite"].call_count, 2)
            self.assertEqual(mocked["adb"].call_args.args, ("uninstall", PKG))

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
