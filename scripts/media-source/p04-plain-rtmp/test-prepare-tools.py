"""Exact marker and bounded FFmpeg setup; no package install or network."""
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

P = runpy.run_path(str(Path(__file__).with_name("prepare-tools.py")))
LANE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tv-ci-lane.py"))
MARKER = LANE["tv_p04_plain_rtmp"]
P04 = b"mode=full\nscope=tv-p04-plain-rtmp\nrun=20261221t180701z-01\n"


class PackageError(ValueError):
    pass


class TestTools(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / ".ac").mkdir()
        self.mark = self.root / ".ac/fingmi593-tv-test"
        self.mark.write_bytes(P04)
        self.temp = self.root / "work"
        self.temp.mkdir(mode=0o700)
        self.env = dict(P["HOSTED"], RUNNER_TEMP=str(self.temp))
        self.calls = []
        self.finish = None

    def load(self):
        self.calls.append("load")
        def ensure(tmp, deadline, run):
            self.calls.append("ensure")
            self.assertEqual(tmp.parent, self.temp)
            self.assertTrue(tmp.is_dir())
            self.assertEqual(tmp.stat().st_mode & 0o777, 0o755)
            self.assertEqual(deadline, 170)
            self.assertIs(run, self.fake_command)
            (tmp / "signed-public-cache").write_bytes(b"fixture")
            if self.finish:
                raise self.finish
        return dict(INSTALL_BUDGET=150, ToolError=PackageError, ensure=ensure)

    @staticmethod
    def fake_command(cmd, env, timeout, stdout=None):
        raise AssertionError("Test boundary must not invoke any real package command")

    def prep(self, uid=None):
        return P["prepare"](self.root, self.env, os.getuid() if uid is None else uid,
                            marker=MARKER, read_helper=self.load, clock=lambda:20, run=self.fake_command)

    def refuse(self, why, uid=None, calls=()):
        with self.assertRaisesRegex(P["Refused"], "^" + why + "$"):
            self.prep(uid)
        self.assertEqual(self.calls, list(calls))
        self.assertEqual(list(self.temp.iterdir()), [])

    def test_exact_once_private_cleanup(self):
        self.assertEqual(self.prep(), "P04_FIXTURE_TOOLS_READY")
        self.assertEqual(self.calls, ["load", "ensure"])
        self.assertEqual(list(self.temp.iterdir()), [])

    def test_each_wrong_hosted_identity_stops_before_helper(self):
        for key in P["HOSTED"]:
            self.env[key] = "unexpected"
            with self.subTest(key=key):
                self.refuse("P04_FIXTURE_HOSTED_SCOPE")
            self.env[key] = P["HOSTED"][key]

    def test_root_is_refused(self):
        self.refuse("P04_FIXTURE_HOSTED_SCOPE",uid=0)

    def test_old_or_invalid_marker(self):
        for body in (P04.replace(b"p04-plain-rtmp",b"p06-track-pick"),
                     P04.replace(b"2026",b"zzzz"), P04 + b"\nauth=unexpected"):
            self.mark.write_bytes(body)
            self.refuse("P04_FIXTURE_HOSTED_SCOPE")

    def test_rejected_temp_and_alias(self):
        full=self.temp
        alias=self.root / "alias"
        alias.symlink_to(full, target_is_directory=True)
        for value in ("", "./work", str(full / ".." / "work"), str(alias)):
            self.env["RUNNER_TEMP"] = value
            self.refuse("P04_FIXTURE_TEMP_REFUSED")
        full.chmod(0o777)
        self.env["RUNNER_TEMP"] = str(full)
        self.refuse("P04_FIXTURE_TEMP_REFUSED")

    def test_canonical_closure_denial_removes_partial_files(self):
        self.finish = PackageError("MEDIA_STAGE_FIXTURE_APT_CLOSURE_REFUSED")
        self.refuse(str(self.finish),calls=("load","ensure"))

    def test_unclassified_failure_does_not_echo(self):
        self.finish = OSError("untrusted command output")
        self.refuse("P04_FIXTURE_PREPARATION_FAILED",calls=("load","ensure"))

    def test_unclassified_helper_failure_does_not_echo(self):
        self.finish = PackageError("untrusted command output")
        self.refuse("P04_FIXTURE_PREPARATION_FAILED",calls=("load","ensure"))

    def test_bounded_command_isolated_environment(self):
        with (self.root/"private-output").open("w+b") as f:
            P["execute"](["/usr/bin/printenv","LC_ALL"],{"LC_ALL":"C"},1,stdout=f)
            f.seek(0); self.assertEqual(f.read(), b"C\n")
        with self.assertRaises(subprocess.TimeoutExpired):
            P["execute"](["/usr/bin/sleep","1"],{"LC_ALL":"C"},.04)


if __name__ == "__main__":
    unittest.main()
