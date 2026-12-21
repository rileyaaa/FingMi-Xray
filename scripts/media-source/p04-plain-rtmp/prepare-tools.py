"""Prepare only the authenticated host tools for the disposable P04 RTMP job."""
import os
from pathlib import Path
import re
import runpy
import signal
import stat
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts/media-source"
HOSTED = {"GITHUB_ACTIONS": "true", "GITHUB_JOB": "android-test",
          "GITHUB_REPOSITORY": "rileyaaa/FingMi-Xray",
          "GITHUB_REF": "refs/heads/FingMi-Xray_5.9.3-clean",
          "GITHUB_RUN_ATTEMPT": "1"}
READY = "P04_FIXTURE_TOOLS_READY"


class Refused(ValueError):
    pass


def gate(root, environment, uid, *, marker):
    if (not uid or any(environment.get(key) != value for key, value in HOSTED.items())
            or not marker(root)):
        raise Refused("P04_FIXTURE_HOSTED_SCOPE")
    raw = environment.get("RUNNER_TEMP", "")
    tmp = Path(raw)
    if not tmp.is_absolute() or str(tmp) != raw or ".." in tmp.parts:
        raise Refused("P04_FIXTURE_TEMP_REFUSED")
    try:
        details = tmp.lstat()
        if (tmp.resolve(strict=True) != tmp or not stat.S_ISDIR(details.st_mode)
                or details.st_uid != uid or details.st_mode & 0o022):
            raise Refused("P04_FIXTURE_TEMP_REFUSED")
    except OSError:
        raise Refused("P04_FIXTURE_TEMP_REFUSED") from None
    return tmp


def execute(cmd, env, timeout, stdout=None):
    # Package command output can contain variable host details. The existing
    # helper's fixed stages are logged, not the package commands' raw output.
    with subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL if stdout is None else stdout,
                          stderr=subprocess.DEVNULL, start_new_session=True) as child:
        try:
            rc = child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
            raise
        if rc:
            raise subprocess.CalledProcessError(rc, cmd)


def empty_partial_dirs(tmp, uid):
    """Remove only empty leaves created by the existing APT intake.

    Privileged offline APT may leave an unreadable _apt-owned partial dir,
    even though no download can run at that stage. rmdir needs the owned
    parent, not access to the leaf. Never chmod or recurse through it.
    """
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW

    def own(fd):
        s = os.fstat(fd)
        return s.st_uid == uid and s.st_mode & 0o022 == 0

    try:
        outer = os.open(tmp, flags)
    except OSError:
        return
    try:
        names = os.listdir(outer)
        if not own(outer) or len(names) != 1 or not re.fullmatch(r"tv-fixture-apt-[a-z0-9_]{8}", names[0]):
            return
        apt = os.open(names[0], flags, dir_fd=outer)
        try:
            if not own(apt):
                return
            for subdir in ("archives", "lists"):
                try:
                    home = os.open(subdir, flags, dir_fd=apt)
                except OSError:
                    continue
                try:
                    if own(home):
                        # Refuses nonempty directories, symlinks, and other types.
                        os.rmdir("partial", dir_fd=home)
                except OSError:
                    # A normal owned, nonempty work directory can still be
                    # cleaned by TemporaryDirectory. Otherwise fail closed.
                    pass
                finally:
                    os.close(home)
        finally:
            os.close(apt)
    except OSError:
        return
    finally:
        os.close(outer)


def prepare(root, environment, uid, *, marker, read_helper, clock=time.monotonic, run=execute):
    base = gate(root, environment, uid, marker=marker)
    helper = read_helper()
    deadline = clock() + helper["INSTALL_BUDGET"]
    try:
        scratch = tempfile.TemporaryDirectory(prefix="tv-p04-public-fixture-", dir=base)
    except OSError:
        raise Refused("P04_FIXTURE_PREPARATION_FAILED") from None
    prepared = False
    tmp = Path(scratch.name)
    try:
        # Public signed package metadata only; the _apt worker can traverse.
        tmp.chmod(0o755)
        helper["ensure"](tmp, deadline, run)
        prepared = True
    except helper["ToolError"] as err:
        reason = str(err)
        if not re.fullmatch(r"MEDIA_STAGE_FIXTURE_[A-Z0-9_]{1,64}", reason):
            reason = "P04_FIXTURE_PREPARATION_FAILED"
        raise Refused(reason) from None
    except (OSError, subprocess.SubprocessError):
        raise Refused("P04_FIXTURE_PREPARATION_FAILED") from None
    finally:
        empty_partial_dirs(tmp, uid)
        try:
            scratch.cleanup()
        except OSError:
            stage = "AFTER_VERIFIED" if prepared else "BEFORE_VERIFIED"
            raise Refused("P04_FIXTURE_CLEANUP_FAILED_" + stage) from None
    return READY


def main():
    lane = runpy.run_path(str(SCRIPTS / "tv-ci-lane.py"))
    try:
        print(prepare(ROOT, os.environ, os.getuid(),
                      marker=lane["tv_p04_plain_rtmp"],
                      read_helper=lambda: runpy.run_path(str(SCRIPTS / "tv-ci-fixture-tools.py"))),
              flush=True)
    except Refused as err:
        print("TV_P04_FIXTURE_SETUP", str(err), flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
