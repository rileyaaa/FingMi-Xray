"""Build and sign only the same job's media fixture; no device or diagnostic programs."""
import os
import re
from pathlib import Path
import runpy
import shutil
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CI = runpy.run_path(str(HERE / "tv-ci-receipt.py"))
LANES = runpy.run_path(str(HERE / "tv-ci-lane.py"))
FIXTURE = runpy.run_path(str(HERE / "tv-ci-fixture-tools.py"))
# The 95-minute job also needs its existing SDK downloads, Android isolation and receipt export.
BUILD_SECONDS = 2880
PRODUCERS = ("tv-compiler-inputs", "test-inputs", "open-media", "fingmi593-owned")
# Remove signing/installation data before the deliberately larger build trees.
PRIVATE_DIRS = ("tv-hls-work", "tv-media-work", "media-pair", *PRODUCERS, "phone-avd", "tv-synth-media")
PRIVATE_LEASE = "tv-media-stage-owned"


def steps(tmp, sdk, *, hls_only=False):
    def py(script, *args):
        return (sys.executable, "-I", "-B", "-u", str(HERE / script), *map(str, args))

    guava = tmp / "test-inputs/m2/com/google/guava/guava/33.4.0-jre/guava-33.4.0-jre.jar"
    return (
        ("LOCKED_COMPILER_INPUTS", py("tv-preflight.py", tmp / "tv-compiler-inputs"), 720),
        ("OFFLINE_APP_MODULES", py("tv-test-apk.py", "prepare"), 1500),
        ("MEDIA_ARCHIVES_BUILD_ONLY", py("build-mpv.py", tmp / "open-media", "--fetch", "--package-only",
                                           "--package-guava", guava), 2400),
        ("ANDROID_RESOURCES", py("../fingmi593-tv-resources.py", sdk / "build-tools/37.0.0"), 90),
        ("PASSIVE_APP_DEPENDENCY", ("/bin/bash", str(HERE.parent / "xray-android-repro/check-tv.sh"),
                                    "--stage-package"), 900),
        ("SOURCE_TYPECHECK", py("tv-compile.py", tmp / "open-media", "--extras", tmp / "tv-compiler-inputs"), 600),
        ("SIGN_ARM64_ONLY", py("tv-test-apk.py", "assemble-hls" if hls_only else "assemble-media"), 1500),
    )


def run_stage(cmd, env, timeout, stdout=None):
    # A timeout must not leave a compiler/linker holding resources in the runner.
    with subprocess.Popen(cmd, env=env, stdout=stdout, start_new_session=True) as child:
        try:
            rc = child.wait(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.wait()
            raise
        if rc:
            raise subprocess.CalledProcessError(rc, cmd)


def clean_folders(tmp, names, *, optional=False):
    # Refuse any mounted producer (including same-device Linux bind mounts)
    # without scanning the filesystem. fd-based rmtree does not follow links.
    CI["require"](shutil.rmtree.avoids_symlink_attacks, "MEDIA_STAGE_UNSAFE_CLEANUP")
    folders = tuple(tmp / name for name in names if not optional or os.path.lexists(tmp / name))
    for folder in folders:
        CI["exact_dir"](folder)
    with Path("/proc/self/mountinfo").open("r", encoding="utf-8", errors="surrogateescape") as mounts:
        for line in mounts:
            mount = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), line.split()[4]))
            CI["require"](not any(mount.is_relative_to(folder) for folder in folders),
                          "MEDIA_STAGE_CLEANUP_MOUNT")
    for folder in folders:
        shutil.rmtree(folder)


def clean_producers(tmp):
    clean_folders(tmp, PRODUCERS)


def claim_private_outputs(tmp, who):
    # Claim only absent outputs in this job's isolated RUNNER_TEMP. A refused
    # stage must never let the always-cleanup step remove pre-existing data.
    for name in (*PRIVATE_DIRS, PRIVATE_LEASE):
        CI["require"](not os.path.lexists(tmp / name), "MEDIA_STAGE_REUSED_INPUT")
    path = tmp / PRIVATE_LEASE
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            os.fchmod(out.fileno(), 0o600)
            out.write(CI["canonical"](who))
            out.flush()
            os.fsync(out.fileno())
    except OSError:
        path.unlink(missing_ok=True)
        raise


def clean_private_outputs(tmp, who):
    lease = tmp / PRIVATE_LEASE
    if not os.path.lexists(lease):
        CI["require"](not any(os.path.lexists(tmp / name) for name in PRIVATE_DIRS),
                      "MEDIA_STAGE_CLEANUP_UNOWNED")
        return
    CI["require"](CI["read_fixed"](lease, 256) == CI["canonical"](who), "MEDIA_STAGE_CLEANUP_UNOWNED")
    # Include producer directories if termination happened during signing.
    # The attested text receipt/report is separate and may still be exported.
    clean_folders(tmp, PRIVATE_DIRS, optional=True)
    lease.unlink()


def checkout_fixture_pins():
    return runpy.run_path(str(HERE / "tv-ci-pinned-media.py"))


def stage(tmp, sdk, java, who, *, hls_only=False, checkout_fixtures=False, mkv_only=False):
    # Existing locks and HTTPS-only download rules remain inside the producers.
    head = subprocess.check_output(["/usr/bin/git", "-C", ROOT, "rev-parse", "--verify", "HEAD"], text=True,
                                   timeout=20).strip()
    CI["require"](head == who["source"], "CI_SOURCE_MISMATCH")
    report = CI["Receipt"](tmp / "tv-synth-receipt", who)
    state = report.load()
    CI["require"](not mkv_only or (checkout_fixtures and not hls_only), "TV_TEST_MODE_REQUIRED")
    mode = "synthetic-mkv" if mkv_only else "synthetic-hls" if hls_only else "synthetic-media"
    CI["require"](state["v"] == CI["version_for_mode"](mode) and state["phase"] == "RUNNER_READY" and state["final"] is None,
                  "MEDIA_STAGE_PREFLIGHT_REQUIRED")
    CI["require"]((java / "bin/java").is_file() and (sdk / "build-tools/37.0.0/aapt2").is_file(),
                  "MEDIA_STAGE_SDK_OR_JDK")
    deadline = time.monotonic() + BUILD_SECONDS
    claim_private_outputs(tmp, who)
    if checkout_fixtures:
        CI["require"](not hls_only, "TV_TEST_MODE_REQUIRED")
        pinned = checkout_fixture_pins()
        try:
            pinned["check_assets"]()
            if mkv_only:runpy.run_path(str(HERE / "tv-ci-cue.py"))["locked_fixture"]()
        except ValueError:
            report.finish(pinned["REJECTED"])
            raise
        print("TV_PINNED_CHECKOUT_FIXTURE_PREFLIGHT NO_APT", flush=True)
    else:
        try:
            FIXTURE["ensure"](tmp, deadline, run_stage)
        except FIXTURE["ToolError"] as error:
            report.finish(str(error))
            raise
    env = dict(os.environ, JAVA_HOME=str(java), ANDROID_HOME=str(sdk), PATH=str(java / "bin") + ":" + os.environ["PATH"],
               FINGMI_AAR=str(tmp / "fingmi593-owned/bridge.aar"), JOBS_PER_TARGET="2")
    for name, cmd, limit in steps(tmp, sdk, hls_only=hls_only):
        limit = min(limit, deadline - time.monotonic())
        CI["require"](limit > 0, "MEDIA_STAGE_BUILD_BUDGET")
        print("TV_MEDIA_STAGE", name, "START", flush=True)
        try:
            if name == "SOURCE_TYPECHECK":
                with (tmp / "test-inputs/attribution").open("xb") as out:
                    run_stage(cmd, env, limit, stdout=out)
            else:
                run_stage(cmd, env, limit)
        except subprocess.TimeoutExpired:
            raise ValueError("MEDIA_STAGE_TIMEOUT_" + name) from None
        except (subprocess.SubprocessError, OSError):
            raise ValueError("MEDIA_STAGE_FAILED_" + name) from None
        print("TV_MEDIA_STAGE", name, "OK", flush=True)
    CI["require"](time.monotonic() < deadline, "MEDIA_STAGE_BUILD_BUDGET")
    CI["staged_media"](tmp / "media-pair", who, hls_only=hls_only)
    CI["require"](time.monotonic() < deadline, "MEDIA_STAGE_BUILD_BUDGET")
    # AVD needs 10 GiB before a cold SDK installation and does not read these.
    clean_producers(tmp)
    CI["require"](time.monotonic() < deadline, "MEDIA_STAGE_BUILD_BUDGET")


def main():
    CI["require"](sys.argv[1:] in ([], ["cleanup-media"]) and os.getuid() != 0 and os.environ.get("GITHUB_ACTIONS") == "true"
                  and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
                  and os.environ.get("RUNNER_OS") == "Linux", "MEDIA_STAGE_HOSTED_ONLY")
    tmp = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    CI["require"](not tmp.is_relative_to(ROOT), "MEDIA_STAGE_EXT_SCRATCH")
    who = CI["identity"](os.environ)
    mode = LANES["select_mode"](ROOT)
    hls = mode == "synthetic-hls"
    CI["require"](mode in LANES["MEDIA_MODES"] and who["attempt"] == "1", "MEDIA_STAGE_AUTHORIZATION")
    if len(sys.argv) == 2:
        clean_private_outputs(tmp, who)
        print("TV_HLS_PRIVATE_TEST_FILES_REMOVED" if hls else "TV_MEDIA_PRIVATE_TEST_FILES_REMOVED", flush=True)
        return
    sdk, java = (Path(os.environ[key]).resolve(strict=True) for key in ("ANDROID_HOME", "JAVA_HOME_21_X64"))
    stage(tmp, sdk, java, who, hls_only=hls, checkout_fixtures=mode in LANES["CHECKOUT_MEDIA_MODES"],
          mkv_only=mode == LANES["MKV_MODE"])


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as err:
        # Do not print filenames, environment or child tool output in a summary.
        label = str(err)
        sys.exit(label if label.startswith(("MEDIA_STAGE_", "CI_")) and label.replace("_", "").isalnum()
                 else "MEDIA_STAGE_INPUT_REFUSED")
