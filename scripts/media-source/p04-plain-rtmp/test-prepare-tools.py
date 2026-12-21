"""Exact marker and bounded FFmpeg setup; no package install or network."""
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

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


class Cleanup(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.root=Path(self.work.name)
        self.temp=self.root/"tmp"
        self.temp.mkdir()
        self.current = None

    def preload(self, mode="empty", failure=None):
        def load():
            def ensure(root, deadline, run):
                self.current = root
                apt=root/"tv-fixture-apt-ab7d_342"
                apt.mkdir()
                for d in ("lists","archives"):
                    folder=apt/d
                    folder.mkdir()
                    leaf=folder/"partial"
                    leaf.mkdir()
                    if mode=="nonempty":
                        (leaf/"authored-private-fixture").write_bytes(b"simulated staging left only")
                    leaf.chmod(0)
                if failure: raise failure
            return {"INSTALL_BUDGET":150,"ToolError":PackageError,"ensure":ensure}
        return load

    def probe(self, P, mode="empty", failure=None):
        return P["prepare"](self.root, dict(P["HOSTED"],RUNNER_TEMP=str(self.temp)),os.getuid(),
                            marker=lambda _:True,read_helper=self.preload(mode,failure),
                            run=lambda *_: (_ for _ in ()).throw(AssertionError("no privileged command")))

    def repair(self):
        if self.current is None: return
        for s in ("lists","archives"):
            private=self.current/"tv-fixture-apt-ab7d_342"/s/"partial"
            if private.is_dir():
                private.chmod(0o700)

    def deny_leaf_chmod(self):
        # Directory read fails via real Linux mode 000. Reproduce APT's
        # foreign ownership by denying CPython's usual chmod-to-retry.
        native = tempfile._resetperms_at
        def safe(base, dir_fd, fallback):
            if Path(base).name=="partial" or Path(fallback).name=="partial":
                raise PermissionError("simulated foreign _apt owner")
            return native(base,dir_fd,fallback)
        return patch.object(tempfile,"_resetperms_at",side_effect=safe)

    def test_verified_empty_foreign_partial_removed_without_chmod(self):
        with self.deny_leaf_chmod() as chmod:
            self.assertEqual(self.probe(P),"P04_FIXTURE_TOOLS_READY")
            self.assertFalse(chmod.called)
            self.assertEqual(list(self.temp.iterdir()),[])

    def test_preflight_error_preserved_with_empty_partials(self):
        with self.deny_leaf_chmod() as chmod:
            with self.assertRaisesRegex(P["Refused"], "^MEDIA_STAGE_FIXTURE_APT_CLOSURE_REFUSED$"):
                self.probe(P,failure=PackageError("MEDIA_STAGE_FIXTURE_APT_CLOSURE_REFUSED"))
            self.assertFalse(chmod.called)
            self.assertEqual(list(self.temp.iterdir()),[])

    def test_recoverable_owned_nonempty_uses_normal_cleanup(self):
        self.assertEqual(self.probe(P,mode="nonempty"),"P04_FIXTURE_TOOLS_READY")
        self.assertEqual(list(self.temp.iterdir()),[])

    def test_nonempty_foreign_leaf_stays_a_cleanup_failure(self):
        with self.deny_leaf_chmod() as chmod:
            with self.assertRaisesRegex(P["Refused"], "^P04_FIXTURE_CLEANUP_FAILED_AFTER_VERIFIED$"):
                self.probe(P,mode="nonempty")
            self.assertTrue(chmod.called)
        self.repair()

    def test_no_follow_unknown_or_named_symlinks(self):
        target=self.root/"unrelated"
        target.mkdir()
        (target/"partial").mkdir()
        selected=self.temp/"tv-fixture-apt-ab7d_342"
        selected.symlink_to(target,target_is_directory=True)
        P["empty_partial_dirs"](self.temp,os.getuid())
        self.assertTrue((target/"partial").exists())
        selected.unlink()
        selected.mkdir()
        (selected/"archives").symlink_to(target, target_is_directory=True)
        (selected/"lists").mkdir()
        (selected/"lists"/"partial").symlink_to(target/"partial",target_is_directory=True)
        P["empty_partial_dirs"](self.temp,os.getuid())
        self.assertTrue((target/"partial").exists())
        self.assertTrue((selected/"lists"/"partial").is_symlink())


if __name__ == "__main__":
    unittest.main()
