#!/usr/bin/env python3
"""593 TV: one temporary Android 11 AVD, two known test APKs, no live data or external network."""
import argparse
import contextlib
import fcntl
import hashlib
import http.server
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET

IMAGE = "system-images;android-30;google_apis;x86_64"
AVD = "fm593"
ABIS = ("arm64-v8a", "armeabi-v7a")
PKG = "com.fongmi.android.tv"
HOME = PKG + "/.ui.activity.HomeActivity"
SERIAL = "emulator-5554"
GIB = 1024**3
CI = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-receipt.py")))
REPORT = None
LANES = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-lane.py")))
MODES = LANES["ANDROID_MODES"]
MEDIA_MODES = LANES["MEDIA_MODES"]
MEDIA = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-media.py")))
CUE = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-cue.py")))
XRAY_TEST = Path(__file__).resolve().parent.parent / "xray-android-repro"
MEDIA_ASSETS = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-media-assets.py")))


class Stop(Exception):
    """Only fixed, non-sensitive labels may be displayed."""


def require(ok, label):
    if not ok:
        raise Stop(label)


def call(label, *argv, timeout=25, stdin="", check=True):
    try:
        result = sp.run(argv, input=stdin, stdout=sp.PIPE, stderr=sp.STDOUT, text=True,
                        errors="replace", timeout=timeout)
    except sp.TimeoutExpired:
        raise Stop(label + "_TIMEOUT") from None
    except OSError:
        raise Stop(label + "_EXEC") from None
    if check:
        require(not result.returncode, label + "_RC" + str(result.returncode))
        return result.stdout.strip()
    return result


def select_mode(folder, *, record=False):
    try:
        mode = LANES["select_mode"](folder, record=record)
    except ValueError:
        raise Stop("TV_TEST_MODE_REQUIRED") from None
    require(mode in MODES, "TV_TEST_MODE_REQUIRED")
    return mode


def tv_regression_mode(mode):
    project = Path(__file__).resolve().parents[2]
    return mode == "full" and LANES["tv_regression"](project)


def regression_version(mode):
    if not tv_regression_mode(mode):
        return None
    project = Path(__file__).resolve().parents[2]
    if LANES["tv_vod_manual_redraw"](project):
        return CI["V10_OWNED_CONTROLS_VERSION"]
    if LANES["tv_vod_playback_tail"](project):
        return CI["V10_PLAYBACK_TAIL_VERSION"]
    if LANES["tv_vod_skip_manual"](project):
        return CI["V10_SKIP_MANUAL_VERSION"]
    if LANES["tv_vod_skip_auto"](project):
        return CI["V10_SKIP_AUTO_VERSION"]
    if LANES["tv_vod_profiles"](project):
        return CI["V06_PROFILES_VERSION"]
    if LANES["tv_category_filters"](project):
        return CI["V02_FILTERS_VERSION"]
    if LANES["tv_home_apps_reentry"](project):
        return CI["A03_HOME_APPS_VERSION"]
    if LANES["tv_home_task_recreate"](project):
        return CI["A03_LAUNCH_INTENT_VERSION"]
    if LANES["tv_local_file_recovery"](project):
        return CI["A07_RECOVERY_TAIL_VERSION"]
    if LANES["tv_local_file_picker"](project):
        return CI["A07_COMPACT_FILE_VERSION"]
    if LANES["tv_settings_cache"](project):
        return CI["A06_CACHE_VERSION"]
    if LANES["tv_n02_tls_rejection"](project):
        return CI["N02_TLS_REJECTION_VERSION"]
    if LANES["tv_sustained_playback"](project):
        return CI["N04_SUSTAINED_VERSION"]
    if LANES["tv_module_readback"](project):
        return CI["A08_MODULE_VERSION"]
    if LANES["tv_settings_prefs"](project):
        return CI["A06_CATEGORY_SIZE_VERSION"]
    if LANES["tv_local_lines"](project):
        return CI["LOCAL_LINES_VERSION"]
    if LANES["tv_live_channel_keep"](project):
        return CI["L05_CHANNEL_KEEP_VERSION"]
    if LANES["tv_live_channel_tail"](project):
        return CI["L05_CHANNEL_TAIL_VERSION"]
    if LANES["tv_live_channel_journey"](project):
        return CI["L05_CHANNEL_VERSION"]
    if LANES["tv_focused_timebar"](project):
        return CI["P07_OWNED_FOREGROUND_VERSION"]
    if LANES["tv_dual_subtitles"](project):
        return CI["P08_DUAL_TRACKS_VERSION"]
    if LANES["tv_p09_management"](project):
        return CI["P09_MANAGEMENT_VERSION"]
    if LANES["tv_v04_vod_lines_tail"](project):
        return CI["V04_VOD_LINES_TAIL_VERSION"]
    if LANES["tv_v04_vod_lines"](project):
        return CI["V04_VOD_LINES_VERSION"]
    if LANES["tv_p03_render_switch"](project):
        return CI["P03_RENDER_SWITCH_VERSION"]
    if LANES["tv_p06_view_audio"](project):
        return CI["P06_VIEW_AUDIO_VERSION"]
    if LANES["tv_p06_track_pick"](project):
        return CI["P06_TRACK_PICK_VERSION"]
    if LANES["tv_p05_aspect_exit"](project):
        return CI["P05_ASPECT_EXIT_VERSION"]
    if LANES["tv_p05_aspect"](project):
        return CI["P05_ASPECT_COLD_VERSION"]
    if LANES["tv_p05_owned_visual"](project):
        return CI["P05_OWNED_VISUAL_VERSION"]
    if LANES["tv_exo_audio_focus"](project):
        return CI["P06_AUDIO_FOCUS_VERSION"]
    if LANES["tv_v09_search_retry"](project):
        return CI["V09_PLAYABLE_RETRY_VERSION"]
    if LANES["tv_v09_detail_tail"](project):
        return CI["V09_METADATA_ONLY_VERSION"]
    if LANES["tv_a05_hist_remove"](project):
        return CI["A05_HIST_REMOVE_VERSION"]
    if LANES["tv_a05_edit_return"](project):
        return CI["A05_VALID_EDIT_VERSION"]
    if LANES["tv_p04_plain_rtmp"](project):
        return CI["P04_PLAIN_RTMP_VERSION"]
    if LANES["tv_a04_single_delete"](project):
        return CI["A04_HISTORY_SINGLE_DELETE_VERSION"]
    if LANES["tv_home_history_view"](project):
        return CI["HOME_HISTORY_VIEW_VERSION"]
    if LANES["tv_live_replay_edges"](project):
        return CI["REPLAY_EDGES_VERSION"]
    if LANES["tv_live_guide_late"](project):
        return CI["GUIDE_SAME_STATION_VERSION"]
    if LANES["tv_live_guide_lifetime"](project):
        return CI["GUIDE_LOGO_RENDER_VERSION"]
    if LANES["tv_live_import"](project):
        return CI["LIVE_DEPOT_COLD_VERSION"]
    if LANES["tv_local_sources"](project):
        return CI["LOCAL_SOURCES_VERSION"]
    if LANES["tv_external_returns"](project):
        return CI["P10_RETURNS_VERSION"]
    if LANES["tv_external_player"](project):
        return CI["P10_ONLY_VERSION"]
    if LANES["tv_external_recent"](project):
        return CI["EXTERNAL_RECENT_VERSION"]
    if LANES["tv_external_search_tail"](project):
        return CI["EXTERNAL_SEARCH_TAIL_VERSION"]
    if LANES["tv_external_search"](project):
        return CI["EXTERNAL_SEARCH_VERSION"]
    if LANES["tv_subtitle_offset"](project):
        return CI["SUBTITLE_OFFSET_VERSION"]
    if LANES["tv_playback_proof"](project):
        return CI["PLAYBACK_PROOF_VERSION"]
    if LANES["tv_comments_storage"](project):
        return CI["COMMENTS_STORAGE_VERSION"]
    if LANES["tv_settings_subtitle"](project):
        return CI["SETTINGS_SUBTITLE_VERSION"]
    if LANES["tv_visual_followup"](project):
        return CI["VISUAL_FOLLOWUP_VERSION"]
    if LANES["tv_local_replay"](project):
        return CI["LOCAL_REPLAY_VERSION"]
    if LANES["tv_format_evidence"](project):
        return CI["FORMAT_EVIDENCE_VERSION"]
    if LANES["tv_continuity"](project):
        return CI["CONTINUITY_VERSION"]
    if LANES["tv_av1_control"](project):
        return CI["AV1_CONTROL_VERSION"]
    if LANES["tv_stock_detail"](project):
        return CI["STOCK_DETAIL_VERSION"]
    if LANES["tv_av1_ab"](project):
        return CI["AV1_AB_VERSION"]
    if LANES["tv_natural"](project):
        return CI["NATURAL_VERSION"]
    if LANES["tv_paging"](project):
        return CI["PAGING_VERSION"]
    if LANES["tv_coverage"](project):
        return CI["COVERAGE_VERSION"]
    if LANES["tv_navigation"](project):
        return CI["NAVIGATION_VERSION"]
    if LANES["tv_remote"](project):
        return CI["STOCK_REMOTE_VERSION"]
    if LANES["tv_return"](project):
        return CI["RETURN_WITNESS_VERSION"]
    if LANES["tv_followup"](project):
        return CI["SOURCE_PROFILE_VERSION"]
    if LANES["tv_acceptance"](project):
        return CI["NORMAL_DELIVERY_VERSION"]
    if LANES["tv_engine"](project):
        return CI["ENGINE_VERSION"]
    if LANES["tv_history"](project):
        return CI["HISTORY_VERSION"]
    if LANES["tv_recovery"](project):
        return CI["RECOVERY_VERSION"]
    if LANES["tv_lifecycle"](project):
        return CI["LIFECYCLE_VERSION"]
    if LANES["tv_catalog_focus"](project):
        return CI["CATALOG_FOCUS_VERSION"]
    return CI["CATALOG_VERSION"] if LANES["tv_catalog"](project) else CI["REGRESSION_VERSION"]


def check_mode(report, mode):
    result = report.load()
    version = regression_version(mode) or CI["version_for_mode"](mode)
    require(result["v"] == version,
            "RECEIPT_LANE_MISMATCH")
    return result


def media_apk(pair, who, *, hls_only=False):
    if not os.path.lexists(pair):
        raise Stop("MEDIA_APK_NOT_STAGED")
    try:
        return CI["staged_media"](pair, who, hls_only=hls_only)
    except (OSError, ValueError):
        raise Stop("APK_INPUT_REFUSED") from None


def sdk_tools(root, sdk):
    for key, name in (("HOME", "home"), ("ANDROID_USER_HOME", "home/.android"),
                      ("ANDROID_EMULATOR_HOME", "home/.android"), ("ANDROID_AVD_HOME", "avd"),
                      ("XDG_RUNTIME_DIR", "runtime"), ("TMPDIR", "tmp")):
        path = root / name
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.environ[key] = str(path)
    os.environ.update(ANDROID_HOME=str(sdk), ANDROID_SDK_ROOT=str(sdk),
                      ADB_SERVER_SOCKET="tcp:localhost:5037")
    os.environ.pop("ANDROID_SERIAL", None)
    os.environ.pop("ANDROID_SDK_HOME", None)


def hosted_limits(action, mode, profile):
    # Full acceptance only. A measured broad round took 1,083 s, then
    # skipped P03 because the 180 s reservation did not fit. ARM64 P03
    # separately took <116 s including installation; keep the cleanup reserve.
    if action=="isolated" and mode=="full" and profile==CI["NORMAL_DELIVERY_VERSION"]:
        # One private installation. Normal delivery now includes the two
        # independently required ordinary EPG and manual-return journeys.
        # Add 360 s to the existing 1380 s core segment (225 + 90 + 45
        # for normal setup/cleanup); retain all 1120 s of source/backup and
        # the existing 240 s outer shutdown margin. No lane or gate change.
        return 3100,2860
    if action=="isolated" and mode=="full" and (profile in CI["FULL_ARM64_TV_VERSIONS"] or profile in (CI["V10_PLAYBACK_TAIL_VERSION"],CI["V10_OWNED_CONTROLS_VERSION"])):
        return 1620,1380  # 240 s strict outer reserve for the existing cleanup
    return ((1230 if action=="isolated" else 90) if mode in MEDIA_MODES else 1500),1120


def private(action, root, sdk, pair=None, *, mode="full"):
    require(Path("/run/systemd/system").is_dir(), "SYSTEMD_REQUIRED")
    require(Path("/dev/kvm").is_char_device(), "KVM_DEVICE_MISSING")
    # Only the unit launcher needs sudo. Emulator and adb run as the unprivileged job user.
    extra = []
    if Path("/dev/kvm").group() == "kvm":
        extra = ["-p", "SupplementaryGroups=kvm"]
    profile=regression_version(mode) if action=="isolated" else None
    runtime,_=hosted_limits(action,mode,profile)
    args = ["sudo", "-n", "/usr/bin/systemd-run", "--quiet", "--wait", "--pipe",
            "--collect", "--service-type=exec", "--uid=" + str(os.getuid()),
            "--gid=" + str(os.getgid()), "--working-directory=" + str(root),
            "-p", "PrivateNetwork=yes", "-p", "NoNewPrivileges=yes", "-p", "PrivateTmp=yes",
            "-p", f"RuntimeMaxSec={runtime}", "-p", "TimeoutStopSec=15", *extra,
            "--", "/usr/bin/python3", "-I", "-B", "-u", str(Path(__file__).resolve()),
            action, str(root), str(sdk)]
    if pair:
        args.append(str(pair))
    args.extend(("--mode", mode))
    if REPORT is not None:
        for key in ("run", "attempt", "source", "job"):
            args.extend(("--ci-" + key, REPORT.who[key]))
    require(sp.run(args).returncode == 0, "ISOLATED_" + action.upper() + "_FAILED")


def probe():
    require([name for _, name in socket.if_nameindex()] == ["lo"], "LOOPBACK_ONLY_REQUIRED")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 5037))
    try:
        with open("/dev/kvm", "r+b", buffering=0) as kvm:
            require(fcntl.ioctl(kvm, 0xAE00, 0) == 12, "KVM_API")
    except OSError:
        raise Stop("KVM_PERMISSION_OR_UNAVAILABLE") from None
    print("PASS private network: loopback only; KVM API 12")


def sdk_download_observation(blob):
    # Known sdkmanager diagnostic forms only; never print command output or
    # add raw headers, paths, addresses, or credentials to public test logs.
    if not isinstance(blob, str) or len(blob) > 256 * 1024:
        return "NO_EXPLICIT_CAUSE"
    status = set(re.findall(r"(?im)(?:\bHTTP(?:/\d+(?:\.\d+)?)?[ \t]+|\bresponse (?:status|code)(?:[ \t]*[:=])?[ \t]+)(429|500|502|503|504)\b", blob))
    if len(status) > 1:
        return "MULTIPLE_HTTP_STATUS"
    if status:
        return "HTTP_" + status.pop()
    known = (
        (r"\bSSLHandshakeException\b|PKIX path building failed|certificate verify failed","TLS_VALIDATION"),
        (r"\bUnknownHostException\b|Name or service not known|Temporary failure in name resolution","DNS"),
        (r"\b(?:SocketTimeoutException|ConnectTimeoutException)\b|(?:read|connect(?:ion)?) timed out","NETWORK_TIMEOUT"),
        (r"\bZipException\b|invalid zip (?:header|file)|checksum (?:does not match|mismatch)","ARCHIVE_OR_DIGEST"),
        (r"(?:Failed to find package|No package matching)\b","PACKAGE_UNAVAILABLE"),
    )
    matched=[code for pattern,code in known if re.search(pattern,blob,re.I)]
    return matched[0] if len(matched)==1 else "NO_EXPLICIT_CAUSE"


def prepare(root, sdk, *, mode="full"):
    observe_sdk = regression_version(mode) in (CI["V04_VOD_LINES_VERSION"],CI["V04_VOD_LINES_TAIL_VERSION"],CI["P09_MANAGEMENT_VERSION"])
    require(not root.exists(), "USE_NEW_AVD_FOLDER")
    root.mkdir(mode=0o700)
    sdk_tools(root, sdk)
    tools = sdk / "cmdline-tools/latest/bin"
    sdkman, avdman = tools / "sdkmanager", tools / "avdmanager"
    require(sdkman.is_file() and avdman.is_file(), "SDKMANAGER_OR_AVDMANAGER_MISSING")
    require((sdk / "platform-tools/adb").is_file(), "ADB_MISSING")
    private("probe", root, sdk, mode=mode)
    image = sdk / "system-images/android-30/google_apis/x86_64"
    emulator = sdk / "emulator/emulator"
    missing = [name for name, path in (("emulator", emulator), (IMAGE, image / "system.img"))
               if not path.is_file()]
    free = shutil.disk_usage(root).free // GIB
    print("Available GiB:", free)
    require(free >= (10 if missing else 5), "AVD_DISK_LOW")
    if missing:
        download_limit = 360 if mode in MEDIA_MODES else 480
        license_file = sdk / "licenses/android-sdk-license"
        require(license_file.is_file() and license_file.read_bytes().strip(),
                "SDK_LICENSE_NOT_PREEXISTING")
        # EOF, never answer an SDK prompt or write/accept license entries.
        old = license_file.read_bytes()
        for package in missing:
            kind = "EMULATOR" if package == "emulator" else "API30_IMAGE"
            try:
                step = call(kind + "_DOWNLOAD", sdkman, "--sdk_root=" + str(sdk),
                            "--install", package, timeout=download_limit, check=False)
            except Stop as e:
                if observe_sdk and str(e) == kind + "_DOWNLOAD_TIMEOUT":
                    print("TV_SDK_INSTALL_OBSERVATION", kind, "COMMAND_TIMEOUT")
                raise
            require(license_file.read_bytes() == old and not re.search(
                r"(?i)accept\?|\[y/N\]|licen[sc]e.*(?:not accepted|not been accepted)", step.stdout),
                    kind + "_LICENSE_REQUIRED")
            if step.returncode and observe_sdk:
                print("TV_SDK_INSTALL_OBSERVATION", kind, sdk_download_observation(step.stdout))
            require(not step.returncode, kind + "_DOWNLOAD_FAILED")
    require(emulator.is_file(), "EMULATOR_MISSING")
    require((image / "system.img").is_file(), "API30_IMAGE_MISSING")
    rev = re.search(r"(?m)^Pkg\.Revision\s*=\s*(\d+)", (image / "source.properties").read_text())
    require(rev and int(rev[1]) >= 16, "API30_IMAGE_REVISION")
    # Only avdmanager's hardware-profile question receives 'no'.
    call("AVD_CREATE", avdman, "create", "avd", "--name", AVD, "--package", IMAGE,
         "--path", root / "avd" / (AVD + ".avd"), stdin="no\n", timeout=90)
    for tool, flags in ((avdman, ["list", "avd", "-c"]), (emulator, ["-list-avds"])):
        require(AVD in call("LIST_AVD", tool, *flags).splitlines(), "AVD_PATH_MISMATCH")
    config = root / "avd" / (AVD + ".avd") / "config.ini"
    display_profile = regression_version(mode)
    if display_profile in (CI.get("P05_ASPECT_COLD_VERSION",-5),CI.get("P05_ASPECT_EXIT_VERSION",-1),CI.get("P06_TRACK_PICK_VERSION",-2),CI.get("P06_VIEW_AUDIO_VERSION",-4),CI.get("P03_RENDER_SWITCH_VERSION",-3)):
        display_profile=CI["P05_ASPECT_VERSION"]
    if display_profile in (CI["P08_DUAL_TRACKS_VERSION"],CI["P05_ASPECT_VERSION"],CI["V04_VOD_LINES_VERSION"],CI["V04_VOD_LINES_TAIL_VERSION"],CI["P09_MANAGEMENT_VERSION"],CI["GUIDE_LOGO_RENDER_VERSION"]):
        display = runpy.run_path(str(Path(__file__).resolve().parent / "p08-dual/display-preflight.py"))
        try:
            owned, original = display["read_owned"](root, AVD)
            require(owned == config, "DUAL_DISPLAY_CONFIG_REFUSED")
            def defaults():
                stock = sdk / "emulator/lib/hardware-properties.ini"
                if not stock.is_file() or stock.stat().st_size > 262144:
                    raise ValueError("DUAL_DISPLAY_DEFAULT_REFUSED")
                return stock.read_text(encoding="utf-8")
            updated, dims = display["configure"](original, defaults)
            body = re.sub(r"(?m)^hw\.keyboard\s*=.*$", "", updated)
            config.write_text(body + "\nhw.keyboard=yes\n")
        except (OSError, ValueError) as exc:
            label = str(exc)
            raise Stop(label if label in display["NAMES"] else "DUAL_DISPLAY_CONFIG_REFUSED") from None
        print("L06_GUIDE_DISPLAY_PLAN" if display_profile==CI["GUIDE_LOGO_RENDER_VERSION"] else
              "P09_DISPLAY_PLAN" if display_profile==CI["P09_MANAGEMENT_VERSION"] else "V04_DISPLAY_PLAN" if display_profile in (CI["V04_VOD_LINES_VERSION"],CI["V04_VOD_LINES_TAIL_VERSION"]) else
              "P05_ASPECT_DISPLAY_PLAN" if display_profile==CI["P05_ASPECT_VERSION"] else "DUAL_DISPLAY_PLAN", *dims)
    else:
        body = re.sub(r"(?m)^hw\.keyboard\s*=.*$", "", config.read_text())
        config.write_text(body + "\nhw.keyboard=yes\n")
    require(shutil.disk_usage(root).free >= 5 * GIB, "AVD_DISK_AFTER_SDK")
    if display_profile in (CI["A06_CARD_LAYOUT_VERSION"],CI["A06_CATEGORY_SIZE_VERSION"]):
        a06=runpy.run_path(str(Path(__file__).resolve().parent/"a06-card-layout/avd-profile.py"))
        try:
            intended=a06["prepare"](root,AVD)
        except (OSError,ValueError):
            raise Stop("A06_AVD_PROFILE_PREPARE_UNWITNESSED") from None
        print("A06_CARD_DISPLAY_PLAN",*intended)
    print("PASS AVD preflight API30 Google APIs x86_64 revision", rev[1])


def adb(*args, timeout=20, check=True):
    return call("ADB_" + args[0].upper(), Path(os.environ["ANDROID_HOME"]) / "platform-tools/adb",
                "-s", SERIAL, *args, timeout=timeout, check=check)


def shell(*args, timeout=20, check=True):
    return adb("shell", shlex.join(map(str, args)), timeout=timeout, check=check)


def wait(predicate, label, seconds=20):
    end = time.monotonic() + seconds
    while True:
        result = predicate()
        if result:
            return result
        require(time.monotonic() < end, label)
        time.sleep(0.7)


def booted(proc):
    require(proc.poll() is None, "EMULATOR_EXITED_DURING_BOOT")
    try:
        status = shell("getprop", "sys.boot_completed", timeout=10, check=False)
    except Stop as error:
        if str(error) == "ADB_SHELL_TIMEOUT":
            return False
        raise
    return not status.returncode and status.stdout.strip() == "1"


def package_info(abi, apk, expected=None, *, install_timeout=240):
    inventory = shell("pm", "list", "packages", PKG)
    require("package:" + PKG not in inventory.splitlines(), "EXISTING_INSTALL_REFUSED")
    with apk.open("rb") as stream:
        sig = hashlib.file_digest(stream, "sha256").hexdigest()
    require(expected is None or sig == expected, "APK_INPUT_REFUSED")
    require(type(install_timeout) is int and 15<=install_timeout<=240,"INSTALL_BUDGET_INVALID")
    result = adb("install", "--streaming", "--no-incremental", str(apk), timeout=install_timeout, check=False)
    error = re.search(r"\bINSTALL_(?:PARSE_)?FAILED_[A-Z0-9_]+", result.stdout)
    require(not result.returncode and "Success" in result.stdout.splitlines(),
            error[0] if error else "INSTALL_NO_RECEIPT")
    path = shell("pm", "path", PKG)
    require(re.fullmatch(r"package:/data/app/[\w+/~.=-]+/base\.apk", path), "BASE_PATH")
    hashed = re.fullmatch(r"([a-f0-9]{64})[ \t]+\*?" + re.escape(path[8:]), shell("sha256sum", path[8:]))
    require(hashed is not None and hashed[1] == sig, "INSTALLED_SHA256")
    info = shell("dumpsys", "package", PKG)
    def field(key):
        return re.findall(r"(?m)^[ \t]*" + key + r"=([^ \t\r\n]+)(?:[ \t]+[^\r\n]*)?\r?$", info)
    require(field("primaryCpuAbi") == [abi] and field("versionCode") == ["593"]
            and field("versionName") == ["5.9.3"], "PACKAGE_VERSION_OR_ABI")
    require("android.permission.RECEIVE_BOOT_COMPLETED" not in info, "BOOT_PERMISSION_PRESENT")
    print(abi, "A01 PASS installed 5.9.3(593) base.apk sha256", sig, "boot permission absent")


def manifest(abi, apk):
    aapt = Path(os.environ["ANDROID_HOME"]) / "build-tools/37.0.0/aapt2"
    meta = call("MANIFEST_BADGING", aapt, "dump", "badging", apk)
    require("application-label:'FongMi-Xray'" in meta, "APP_LABEL")
    tree = call("MANIFEST_TREE", aapt, "dump", "xmltree", apk, "--file", "AndroidManifest.xml")
    require(not re.search(r"BOOT_COMPLETED|QUICKBOOT_POWERON|\.service\.UpdateService", tree),
            "BOOT_OR_APP_UPDATE_SERVICE")
    require("android.permission.REQUEST_INSTALL_PACKAGES" in tree, "MODULE_PERMISSION_MISSING")
    services = [section for section in re.split(r"(?m)^\s*E: ", tree)
                if section.startswith("service ") and "com.fingmi593.tv.TvXrayService" in section]
    require(len(services) == 1 and re.search(r":exported\(0x[0-9a-f]+\)=false\b", services[0]),
            "XRAY_NONEXPORTED")
    print(abi, "A02 PASS TV label, no boot receiver/app updater, user module install permission retained, service not exported")


def key(*keys):
    shell("input", "keyevent", *["KEYCODE_" + name for name in keys])
    time.sleep(0.55)


def focus(activity):
    return any("mCurrentFocus=" in s and PKG + "/" in s and ".activity." + activity in s
               for s in shell("dumpsys", "window").splitlines())


def start():
    out = shell("am", "start", "-W", "-a", "android.intent.action.MAIN", "-c",
                "android.intent.category.LAUNCHER", "-f", "0x10200000", "-n", HOME, timeout=50)
    require("Status: ok" in out, "HOME_START")
    wait(lambda: focus("HomeActivity"), "HOME_FOCUS")
    require(any("ResumedActivity" in s and PKG + "/" in s and "HomeActivity" in s
                for s in shell("dumpsys", "activity", "activities").splitlines()), "HOME_RESUME")
    pid = shell("pidof", PKG)
    require(pid.isdecimal(), "APP_PROCESS")
    return pid


def resume_suite(abi):
    before = time.monotonic()
    pid = start()
    elapsed = round(time.monotonic() - before, 2)
    time.sleep(8)
    require(pid == shell("pidof", PKG) and focus("HomeActivity"), "COLD_HOME_NOT_STABLE")
    services()
    print(abi, "A03 PASS cold home process, foreground and focus after 8s; launch seconds", elapsed)
    key("DPAD_RIGHT", "DPAD_LEFT")
    same = 0
    for _ in range(3):
        key("BACK")
        if focus("HomeActivity"):
            key("BACK")
        wait(lambda: not focus("HomeActivity"), "BACK_NOT_EXITED", 6)
        current = start()
        same += current == pid
        pid = current
    require(same == 3, "UNEXPECTED_PROCESS_RESTART")
    print(abi, "A04 PASS 3 Back-return cycles; retained PID", same, "/3")
    for delay in (5, 30):
        key("HOME")
        require(not focus("HomeActivity"), "BACKGROUND_NOT_OBSERVED")
        time.sleep(delay)
        require(start() == pid, "BACKGROUND_PROCESS_CHANGED")
    key("SLEEP")
    try:
        wait(lambda: re.search(r"mWakefulness=(Asleep|Dozing)", shell("dumpsys", "power")),
             "SLEEP_NOT_OBSERVED", 6)
        time.sleep(3)
    finally:
        key("WAKEUP")
        shell("wm", "dismiss-keyguard")
    wait(lambda: focus("HomeActivity"), "WAKE_HOME_NOT_RESUMED")
    require(shell("pidof", PKG) == pid, "WAKE_PROCESS_CHANGED")
    print(abi, "A05-A06 PASS background 5/30s + screen sleep/wake, same process")
    for _ in range(5):
        key("DPAD_RIGHT")
    key("DPAD_CENTER")
    wait(lambda: focus("SettingActivity"), "SETTINGS_DPAD")
    ident("fingmiXray", 4)
    require(ident("versionText", 2).get("text") == "5.9.3", "SETTINGS_VERSION")
    key("BACK")
    wait(lambda: focus("HomeActivity"), "FROM_SETTINGS")
    print(abi, "A07 PASS DPAD settings, Xray entry and version 5.9.3")


def bounds(node):
    values = list(map(int, re.findall(r"-?\d+", node.get("bounds", ""))))
    require(len(values) == 4 and values[2] > values[0] and values[3] > values[1], "UI_BOUNDS")
    return values


def ui():
    # Dump only to a fresh ephemeral path. Never print or archive it.
    for _ in range(3):
        path = "/data/local/tmp/fm593-" + str(time.monotonic_ns()) + ".xml"
        try:
            shell("uiautomator", "dump", path, timeout=20, check=False)
            out = shell("cat", path, check=False).stdout
        finally:
            shell("rm", "-f", path, check=False)
        begin, end = out.find("<hierarchy"), out.find("</hierarchy>")
        if 0 <= begin < end:
            tree = ET.fromstring(out[begin:end + len("</hierarchy>")])
            nodes = [n for n in tree.iter("node") if n.get("package") == PKG]
            if nodes:
                return nodes
        time.sleep(0.6)
    raise Stop("UI_DUMP_UNAVAILABLE")


def locate(nodes, selector):
    for n in nodes:
        if selector(n):
            return n
    return None


def panel(nodes):
    # Report bounded state only. Never log UI values, QR text, or dumps.
    ids = {n.get("resource-id", "").split(":id/")[-1] for n in nodes}
    if {"positive", "negative"} <= ids:
        return "CONFIG"
    if any(n.get("text") == "全部清除" for n in nodes):
        return "EDITOR"
    if {"fingmiXray", "live", "vod"} & ids:
        return "SETTINGS"
    return "OTHER"


def playlist_entry(stage):
    nodes = ui()
    # Only type into the live configuration dialog. The settings activity
    # also contains TextViews, and Android may report the subclass's name.
    if panel(nodes) != "CONFIG":
        raise Stop("LIVE_" + stage + "_PANEL_" + panel(nodes))
    fields = [n for n in nodes if n.get("password") != "true" and n.get("class", "").endswith("EditText")]
    exact = [n for n in fields if n.get("resource-id") == PKG + ":id/text"]
    if len(exact) == 1:
        return exact[0]
    require(not exact and len(fields) == 1 and not fields[0].get("resource-id"), "LIVE_" + stage + "_FIELD")
    return fields[0]


def find(label, selector, scroll=0):
    for attempt in range(abs(scroll) + 1):
        nodes = ui()
        node = locate(nodes, selector)
        if node is not None:
            return node
        if attempt >= abs(scroll):
            break
        area = locate(nodes, lambda n: n.get("scrollable") == "true" and "ScrollView" in n.get("class", ""))
        if area is None:
            area = locate(nodes, lambda n: n.get("scrollable") == "true")
        if area is None:
            break
        l, t, r, b = bounds(area)
        x, gap = (l+r)//2, (b-t)//4
        a, z = (b-gap, t+gap) if scroll > 0 else (t+gap, b-gap)
        shell("input", "swipe", x, a, x, z, 400)
        time.sleep(0.65)
    # A focused EditText may consume touch scrolling. Move focus only;
    # a control is never activated unless its exact label is visible.
    if label in ("OFFLINE", "OFFLINE_CHECK", "OFFLINE_VALID", "VERIFY_NOT_SAVED", "SAVED",
                 "PIN_RESET", "PIN_REFUSED", "ABSENT") and panel(nodes) == "EDITOR":
        for _ in range(6):
            key("TAB", "TAB")
            nodes = ui()
            node = locate(nodes, selector)
            if node is not None:
                return node
            if panel(nodes) != "EDITOR":
                break
    raise Stop("NOT_VISIBLE_" + label + "_PANEL_" + panel(nodes))


def tap(n):
    require(n.get("enabled") == "true", "UI_DISABLED")
    l, t, r, b = bounds(n)
    shell("input", "tap", (l+r)//2, (t+b)//2)
    time.sleep(0.6)


def text(label, value, scroll=0):
    target = unicodedata.normalize("NFKC", value)
    return find(label, lambda n: unicodedata.normalize("NFKC", n.get("text", "")) == target, scroll)


def ident(label, scroll=0):
    return find(label, lambda n: n.get("resource-id") == PKG + ":id/" + label, scroll)


def field(index, value, replace_last=False):
    fields = [n for n in ui() if n.get("class") == "android.widget.EditText"]
    require(len(fields) > index, "INPUT_FIELD_" + str(index))
    tap(fields[index])
    if replace_last:
        key("MOVE_END", "DEL")
    shell("input", "text", value)
    # Hardware keyboard + show_ime_with_hard_keyboard=0. mInputShown
    # records a request, NOT visibility; Back can dismiss the dialog.


def home_item(names):
    match = lambda n: n.get("text") in names and n.get("resource-id") == PKG + ":id/text"
    tap(find("HOME_ITEM", match))
    if focus("HomeActivity"):
        still_visible = locate(ui(), match)
        if still_visible is not None:
            tap(still_visible)


def open_option(name):
    tap(ident(name, 4))
    # A Leanback item focusable in touch mode may consume a first tap for focus.
    focused = locate(ui(), lambda n: n.get("resource-id") == PKG + ":id/" + name
                     and n.get("focused") == "true")
    if focused is not None:
        key("DPAD_CENTER")


def settings():
    home_item(("Setting", "設定", "设置"))
    wait(lambda: focus("SettingActivity"), "SETTINGS_FOCUS")


def editor():
    open_option("fingmiXray")
    text("XRAY_EDITOR", "Xray 分享連結")


def qr_suite(abi):
    settings()
    editor()
    for label, title in (("SHARE", "手機傳送分享連結"), ("RULES", "手機傳送直播規則"),
                         ("SLEEP", "手機傳送分享連結")):
        tap(text(label, title, -4 if label == "SLEEP" else 4))
        nodes = ui()
        if locate(nodes, lambda n: "3 分鐘內" in n.get("text", "")) is None:
            print(abi, label, "NOT_TESTED QR readiness: requires active Wi-Fi/Ethernet LAN")
            continue
        confirm = locate(nodes, lambda n: n.get("text") == "確認帶入")
        require(confirm is not None and confirm.get("enabled") == "false", "QR_REVIEW_WITHOUT_DRAFT")
        if label == "SHARE":
            key("BACK")
        elif label == "SLEEP":
            key("SLEEP")
            time.sleep(2)
            key("WAKEUP")
            shell("wm", "dismiss-keyguard")
        else:
            key("HOME")
            shell("am", "start", "-W", "-a", "android.intent.action.MAIN",
                  "-c", "android.intent.category.LAUNCHER", "-f", "0x10200000", "-n", HOME)
        text("QR_DISMISSED", "關閉")
        print(abi, "PASS", label, "QR ready, no unconfirmed import, dismissed")


OPTIONS = (("BUILTIN", "使用內建清單"), ("UDP", "支援 UDP"), ("FRAGMENT", "TLS 分段"))


def fill_draft():
    # Synthetic reserved .invalid address; never press the network-test button.
    field(0, "trojan://fake+password@example.invalid:443")
    field(1, "a" * 64)
    for name in ("DemoGroup", "DemoChannel"):
        key("TAB")
        find("RULE_FIELD", lambda n: n.get("class") == "android.widget.EditText"
             and n.get("focused") == "true" and n.get("password") == "false")
        shell("input", "text", name)
    for label, value in OPTIONS:
        tap(text(label, value, 3))


def saved_fields(builtin):
    text("GROUP", "DemoGroup", 3)
    text("CHANNEL", "DemoChannel", 3)
    for label, value in OPTIONS:
        expected = builtin if label == "BUILTIN" else "true"
        require(text(label, value, 3).get("checked") == expected, "LOST_" + label)


def verify_same_process(before, stage):
    now = shell("pidof", PKG, check=False)
    if not now.returncode and now.stdout.strip() == before:
        return
    # Read selected app PID only. Never return arbitrary text, numbers,
    # file paths, or symbols to the runner, even on a failure path.
    labels = []
    if before.isdecimal():
        data = adb("logcat", "-d", "-b", "main", "--pid=" + before, check=False)
        if not data.returncode:
            for code, marker in (
                    ("GO_PANIC", "panic:"), ("GO_FATAL", "fatal error:"), ("GO_STACK", "runtime."),
                    ("C_STACK", "runtime/cgo"), ("GO_CHECK", "runtime.check"),
                    ("GO_SIGNAL", "runtime.sig"), ("JNI", "JNI DETECTED ERROR"),
                    ("LIBRARY_LOAD", "dlopen failed"), ("TRANSLATOR", "libndk_translation.so"),
                    ("GO_LIBRARY", "libgojni.so"), ("JNI_ABORT", "JNI_OnLoad"),
                    ("JAVA_FATAL", "FATAL EXCEPTION"), ("THREAD_FAILURE", "pthread_create failed"),
                    ("GO_MEMORY", "cannot allocate memory"), ("GO_STACK_RANGE", "stack bounds")):
                if marker in data.stdout:
                    labels.append(code)
    print(stage, "OBSERVED app process changed; main-buffer markers", *(labels or ["NONE"]))
    # Only the failed synthetic save/offline call, matched to the last owned PID.
    # The renderer and real-source paths do not invoke this extra reader.
    if stage in ("OFFLINE","SAVE") and re.fullmatch(r"[1-9][0-9]{0,9}",before):
        try:
            tomb=adb("logcat","-d","-b","crash","-v","threadtime","-t","220",timeout=6,check=False)
            info=(runpy.run_path(str(XRAY_TEST / "native-crash-summary.py"))["classify"](tomb.stdout,before)
                  if not tomb.returncode else ())
        except (Stop,OSError,ValueError):
            info=()
        for line in info or ("NATIVE_TOMBSTONE_NOT_MATCHED",):print(stage,line)
    require(not now.returncode and now.stdout.strip(), stage + "_PROCESS_GONE")
    raise Stop(stage + "_PROCESS_RESTARTED")


def draft_crash_buffer():
    # Private emulator only. Never print, persist or return raw data to CI.
    try:
        dump=adb("logcat","-d","-b","crash","-v","threadtime","-t","220",timeout=6,check=False)
        return dump.stdout if not dump.returncode and len(dump.stdout)<=256*1024 else None
    except (Stop,OSError,ValueError):
        return None


def draft_result(before,stage,action,label,expected_status,scroll):
    prior=draft_crash_buffer()
    tap(action)
    time.sleep(3)
    verify_same_process(before,stage)
    try:
        def expected(node):
            value=node.get("text","")
            if value=="原生驗證服務未回應或已中斷；未儲存，請保留草稿。":
                raise Stop(stage+"_VERIFIER_UNAVAILABLE")
            return value==expected_status
        find(label,expected,scroll)
    except Stop:
        verify_same_process(before,stage)
        new=runpy.run_path(str(XRAY_TEST/"native-crash-summary.py"))["new_draft_crash"]
        for line in new(prior,draft_crash_buffer()):
            print(stage,"DRAFT_WORKER",line)
        raise
    verify_same_process(before,stage)


def review_synthetic_pin(approve):
    # Match the exact known test value. Do not consent to a different
    # alert or to a real credential, and never print the hierarchy.
    nodes=ui()
    def unique(value):
        found=[n for n in nodes if n.get("text")==value]
        require(len(found)==1,"DRAFT_PIN_REVIEW_CONTENT")
        return found[0]
    unique("核對憑證 SHA-256")
    unique("請用管理者提供的 SHA-256 核對。此畫面未連線，也未驗證伺服器。\n\n"+"\n".join(["a"*16]*4))
    reject=unique("取消")
    accept=unique("已核對，繼續儲存")
    require(reject.get("enabled")=="true" and accept.get("enabled")=="true","DRAFT_PIN_REVIEW_DISABLED")
    tap(accept if approve else reject)


def draft_suite(abi):
    settings()
    editor()
    field(0, "invalid")
    for label, value in (("OFFLINE", "離線檢查草稿（不儲存）"), ("SAVE", "儲存")):
        tap(text(label, value, 4))
        find("INVALID_REJECTED", lambda n: "舊設定未變更" in n.get("text", ""), 4)
    services()
    tap(text("BUILTIN", "使用內建清單", -4))
    tap(text("CLOSE", "關閉"))
    editor()
    require(text("BUILTIN", "使用內建清單", 3).get("checked") == "false", "CANCEL_DRAFT_CHANGED")
    tap(text("CLOSE", "關閉"))
    editor()
    print(abi, "B02 PASS invalid input rejected; cancel did not persist")
    fill_draft()
    action = text("OFFLINE_CHECK", "離線檢查草稿（不儲存）", 4)
    before = shell("pidof", PKG)
    print(abi, "B03 ENTER offline validation button located")
    draft_result(before,"OFFLINE",action,"OFFLINE_VALID","草稿格式有效；沒有儲存或連線。",4)
    print(abi, "B03 OBSERVED same app process after 3s")
    tap(text("CLOSE", "關閉"))
    editor()
    text("VERIFY_NOT_SAVED", "尚未儲存設定。", 5)
    tap(text("CLOSE", "關閉"))
    editor()
    print(abi, "B03 PASS synthetic edit, offline JNI, no implicit save")
    fill_draft()
    tap(text("SAVE", "儲存"))
    review_synthetic_pin(False)
    text("PIN_REFUSED","未確認指紋；原設定未變更。",5)
    tap(text("CLOSE","關閉"))
    editor()
    text("VERIFY_NOT_SAVED","尚未儲存設定。",5)
    tap(text("CLOSE","關閉"))
    editor()
    fill_draft()
    tap(text("SAVE","儲存"))
    review_synthetic_pin(True)
    time.sleep(2)
    find("SAVED", lambda n: n.get("text", "").startswith("已儲存；"), 5)
    tap(text("CLOSE", "關閉"))
    editor()
    saved_fields("true")
    tap(text("CLOSE", "關閉"))
    key("BACK")
    wait(lambda: focus("HomeActivity"), "DRAFT_BACK_HOME")
    settings()
    editor()
    saved_fields("true")
    print(abi, "B04 PASS persisted options and rules, editor and home roundtrips")
    tap(text("CLOSE", "關閉"))
    editor()
    field(1, "z", replace_last=True)
    tap(text("SAVE", "儲存"))
    find("INVALID_REJECTED", lambda n: "舊設定未變更" in n.get("text", ""), 4)
    tap(text("CLOSE", "關閉"))
    editor()
    saved_fields("true")
    print(abi, "B05 PASS invalid pin input did not replace saved rules")
    tap(text("CLOSE", "關閉"))
    editor()
    for enabled in ("false", "true"):
        tap(text("BUILTIN", "使用內建清單", 3))
        tap(text("SAVE", "儲存"))
        time.sleep(2)
        find("SAVED", lambda n: n.get("text", "").startswith("已儲存；"), 4)
        tap(text("CLOSE", "關閉"))
        editor()
        saved_fields(enabled)
        tap(text("CLOSE", "關閉"))
        editor()
    print(abi, "B06 PASS toggled built-in off and on without changing saved rules")
    tap(text("RESET_PIN", "清除已儲存的憑證指紋", 5))
    tap(text("CANCEL_PIN", "取消"))
    tap(text("RESET_PIN", "清除已儲存的憑證指紋", 5))
    tap(text("CONFIRM_PIN", "清除指紋"))
    time.sleep(1)
    find("PIN_RESET", lambda n: n.get("text", "").startswith("手動指紋已清除"), 2)
    tap(text("CLOSE", "關閉"))
    editor()
    saved_fields("true")
    print(abi, "B07 PASS canceled once and reset fingerprint; rules survived")
    tap(text("CLEAR", "全部清除"))
    tap(text("CANCEL_CLEAR", "取消"))
    require(text("CANCEL_RETAINED", "使用內建清單", 3).get("checked") == "true", "CLEAR_CANCEL_LOST")
    tap(text("CLEAR", "全部清除"))
    tap(text("CONFIRM_CLEAR", "全部清除"))
    time.sleep(1)
    tap(text("CLOSE", "關閉"))
    editor()
    find("ABSENT", lambda n: n.get("text") == "尚未儲存設定。", 5)
    require(text("CLEARED_BUILTIN", "使用內建清單", -5).get("checked") == "false", "CLEAR_LOST")
    print(abi, "B08 PASS canceled once, confirmed full clear and reopened empty")

def make_clip(root):
    path = root / "sample.mp4"
    call("SYNTHETIC_CLIP", "ffmpeg", "-v", "error", "-nostdin", "-n",
         "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=12",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
         "-t", "45", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", path, timeout=60)
    return path.read_bytes()


D07_CLIPS = ("/clip0.mp4", "/clip1.mp4")
D07_PLAYLIST = "/live.m3u"


class D07Requests:
    """First successful body-bearing request per exact, fixed fixture path."""
    def __init__(self):
        self._lock = threading.Lock()
        self._first = {}

    def accept(self, path, started):
        if path not in (*D07_CLIPS, D07_PLAYLIST):
            return
        with self._lock:
            self._first[path] = min(started, self._first.get(path, started))

    def initial_media(self):
        with self._lock:
            return D07_PLAYLIST in self._first and D07_CLIPS[0] in self._first

    def before_key(self):
        with self._lock:
            cut = time.monotonic()
            require(D07_CLIPS[0] in self._first and cut - self._first[D07_CLIPS[0]] < 20,
                    "D07_INITIAL_REQUEST_WINDOW")
            require(D07_CLIPS[1] not in self._first, "D07_TARGET_ALREADY_REQUESTED")
            return cut

    def target_after(self, cut):
        with self._lock:
            seen = self._first.get(D07_CLIPS[1])
            return seen is not None and seen >= cut


class Clip(http.server.BaseHTTPRequestHandler):
    """Serve only generated bytes to the emulator's local loopback bridge."""
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        self.serve(False)

    def do_GET(self):
        self.serve(True)

    def serve(self, body):
        journal = getattr(self.server, "d07_requests", None)
        began = time.monotonic() if body and journal is not None else None
        if self.path not in self.server.files:
            self.send_error(404)
            return
        data = self.server.files[self.path]
        start, end = 0, len(data)-1
        rng = self.headers.get("Range")
        if rng:
            m = re.fullmatch(r"bytes=(\d{1,12})-(\d{0,12})", rng)
            if not m or int(m[1]) > min(end, int(m[2] or end)):
                self.send_error(416)
                return
            start, end = int(m[1]), min(end, int(m[2] or end))
        self.send_response(206 if rng else 200)
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Type", "audio/x-mpegurl" if self.path.endswith(".m3u") else "video/mp4")
        self.send_header("Content-Length", str(end-start+1))
        self.end_headers()
        if body:
            self.server.hits.add(self.path)
            try:
                self.wfile.write(data[start:end+1])
            except (BrokenPipeError, ConnectionResetError):
                pass
            else:
                if end >= start:
                    on_body_sent = getattr(self.server, "on_body_sent", None)
                    if on_body_sent is not None:
                        on_body_sent(self.path, start, end)
                    if began is not None:
                        journal.accept(self.path, began)


def owned_workers(pid, processes):
    # Android may cache the service process; a cached PID alone is not
    # evidence that the HandlerThread is still running. API 30 toybox ps
    # exposes the Linux task name as CMD, not COMM (executable filename).
    name = "fingmi-owned-core"
    workers = set()
    for line in processes.splitlines():
        row = line.split()
        if len(row) == 3 and row[0] == pid and row[1].isdecimal() and row[2] in {
                name, name[:15], name[-15:]}:
            workers.add((pid, row[1]))
    return workers


def core_state():
    service = "TvXrayService" in shell("dumpsys", "activity", "services", PKG)
    result = shell("pidof", PKG + ":fingmi_xray", check=False)
    if result.returncode == 1 and not result.stdout.strip():
        return service, set()
    pid = result.stdout.strip()
    require(not result.returncode and pid.isdecimal(), "XRAY_PROCESS_ID")
    rows = shell("ps", "-A", "-T", "-o", "PID,TID,CMD")
    require(re.search(r"(?m)^\s*PID\s+TID\s+CMD\s*$", rows), "THREAD_FORMAT")
    if not any(row.split()[:1] == [pid] for row in rows.splitlines()):
        gone = shell("pidof", PKG + ":fingmi_xray", check=False)
        require(gone.returncode == 1 and not gone.stdout.strip(), "THREAD_SAMPLE_EMPTY")
    return service, owned_workers(pid, rows)


def one_worker():
    service, workers = core_state()
    require(len(workers) <= 1, "DUPLICATE_XRAY_WORKER")
    return next(iter(workers)) if service and workers else None


def core_stopped():
    service, workers = core_state()
    return not service and not workers


def services():
    require(core_stopped(), "UNEXPECTED_XRAY_SERVICE_OR_WORKER")
    processes = shell("ps", "-A", "-T", "-o", "PID,TID,NAME")
    pid = shell("pidof", PKG)
    total = sum(1 for row in processes.splitlines() if row.split()[:1] == [pid])
    require(total > 0, "THREAD_SAMPLE_EMPTY")
    return total


def media_state():
    # Android 11 MediaSessionService emits package= followed by state=PlaybackState.
    sessions = shell("dumpsys", "media_session")
    for section in re.split(r"(?m)^\s*package=", sessions)[1:]:
        if section.splitlines()[0].strip() == PKG:
            m = re.search(r"PlaybackState \{state=(?:[A-Z_]+\()?(\d+)\)?,\s*position=(-?\d+)", section)
            if m:
                return int(m[1]), int(m[2])
    return 0, -1


def playing(server, file):
    return file in server.hits and media_state()[0] == 3


def exit_player(abi, label):
    for _ in range(5):
        if focus("HomeActivity"):
            break
        key("BACK")
    wait(lambda: focus("HomeActivity"), label + "_EXIT")
    wait(lambda: media_state()[0] != 3, label + "_STILL_PLAYING", 8)
    print(abi, label, "PASS returned to home, session not playing; app threads", services())


def select_playlist(addr, server):
    settings()
    open_option("live")
    entry = playlist_entry("BEFORE_INPUT")
    before = entry.get("text", "")
    tap(entry)
    # Only replace the generated loopback URL in this run's disposable APK.
    if re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]{1,5}/live[.]m3u", before):
        key("MOVE_END", *(["DEL"] * len(before)))
    # ConfigDialog expands the first h to http://.
    shell("input", "text", "h")
    shell("input", "text", addr[7:] + "/live.m3u")
    # Hardware keyboard + show_ime_with_hard_keyboard=0. mInputShown
    # records a request, NOT visibility; Back can dismiss the dialog.
    require(playlist_entry("AFTER_INPUT").get("text") == addr + "/live.m3u", "LIVE_CONFIG_INPUT")
    open_option("positive")
    wait(lambda: "/live.m3u" in server.hits, "LIVE_M3U_NOT_REQUESTED")
    time.sleep(2)
    key("BACK")
    home_item(("Live", "直播"))
    wait(lambda: focus("LiveActivity"), "LIVE_ACTIVITY")


def xray_setup():
    settings()
    editor()
    # D09 always has its own verified fresh install. A label below the
    # fold is not a receipt of stored content, nor a condition of this test.
    # Minimal control for B03: same offline test vector but no manually
    # entered pin, built-in catalogue, UDP or fragmentation. Use the group
    # rule to enable the synthetic two-station playlist.
    field(0, "trojan://fake+password@example.invalid:443")
    key("TAB", "TAB")
    find("LIVE_RULE_FIELD", lambda n: n.get("class") == "android.widget.EditText"
         and n.get("focused") == "true" and n.get("password") == "false")
    shell("input", "text", "DemoGroup")
    action = text("SAVE", "儲存")
    print("D09 ENTER fresh minimal synthetic profile, no optional features")
    before = shell("pidof", PKG)
    draft_result(before,"SAVE",action,"SAVED","已儲存；尚未驗證實際播放。",5)
    tap(text("CLOSE", "關閉"))
    key("BACK")
    wait(lambda: focus("HomeActivity"), "XRAY_BACK_HOME")


def confirm_route(expected):
    nodes = ui()
    require(not list_visible(nodes), "XRAY_DRAWER_NOT_HIDDEN")
    require(locate(nodes, lambda n: n.get("resource-id") == PKG + ":id/name" and
                   n.get("text") == expected) is not None, "XRAY_CHANNEL_NOT_CONFIRMED")


def xray_switch(abi):
    # This deliberately unsuccessful, network-isolated connection measures
    # the Android service worker only, never upstream delivery or Core health.
    worker = wait(one_worker, "XRAY_WORKER_NOT_OBSERVED", 18)
    print(abi, "D09 observed bound service and one owned handler; no external route")
    try:
        wait(lambda: not list_visible(ui()), "XRAY_CONTROLS_VISIBLE", 12)
        key("DPAD_DOWN")
        confirm_route("Route1")
        require(one_worker() == worker, "XRAY_WORKER_CHANGED_OR_RETIRED")
        key("DPAD_UP")
        confirm_route("Route0")
        require(one_worker() == worker, "XRAY_WORKER_CHANGED_OR_RETIRED")
        print(abi, "D09 PASS same owned handler observed across two channel changes")
    finally:
        for _ in range(5):
            if focus("HomeActivity"):
                break
            key("BACK")
        wait(lambda: focus("HomeActivity"), "XRAY_HOME")
        wait(core_stopped, "XRAY_EXIT_DID_NOT_RETIRE_WORKER", 10)
        time.sleep(1)
        require(core_stopped(), "XRAY_WORKER_RETURNED_AFTER_EXIT")
        print(abi, "D09 PASS explicit Back: service and its handler absent twice; "
              "NOT_RUN upstream traffic, native thread count or real playback")


def station_number():
    # Read only this fixture's fixed station identifiers from the exact package.
    for section in re.split(r"(?m)^\s*package=", shell("dumpsys", "media_session"))[1:]:
        if section.splitlines()[0].strip() != PKG:
            continue
        entries = set(re.findall(r"\bdescription=Fixture([012])(?:,|\s*$)", section, re.M))
        if len(entries) == 1:
            return entries.pop()
    return None


def list_visible(nodes):
    return any(n.get("resource-id") in {PKG + ":id/" + x for x in ("recycler", "channel", "control")}
               for n in nodes)


def selected_row(nodes, number):
    return locate(nodes, lambda n: n.get("resource-id") == PKG + ":id/name"
                  and n.get("text") == "Fixture" + number)


def d07_session():
    # State and title must be from the same unique app session and one dump.
    sessions = [part for part in re.split(r"(?m)^\s*package=", shell("dumpsys", "media_session"))[1:]
                if part.splitlines() and part.splitlines()[0].strip() == PKG]
    if len(sessions) != 1:
        return None
    section, = sessions
    titles = re.findall(r"(?m)^[ \t]*metadata:[ \t]*(?:[^\n]*?,[ \t]*)?description=Fixture([01])(?:,|[ \t]*$)", section)
    states = re.findall(r"(?m)^\s*state=PlaybackState \{state=(?:[A-Z_]+\()?(\d+)\)?,\s*position=(-?\d+)", section)
    if len(titles) != 1 or len(states) != 1:
        return None
    state, position = map(int, states[0])
    return titles[0], state, position


class D07Progress:
    def __init__(self, station):
        self.station = station
        self.first = None

    def witnessed(self, sample, now):
        if sample is None or sample[:2] != (self.station, 3) or sample[2] < 0:
            self.first = None
            return False
        position = sample[2]
        if self.first is None or position < self.first[1]:
            self.first = (now, position)
            return False
        return now - self.first[0] >= 0.5 and position - self.first[1] >= 250


def d07_initial(abi, server):
    deadline = time.monotonic() + 30
    progress = D07Progress("0")

    def playing_initial():
        if time.monotonic() >= deadline or not server.d07_requests.initial_media():
            return False
        if not focus("LiveActivity"):
            return progress.witnessed(None, time.monotonic())
        sample = d07_session()
        now = time.monotonic()
        return now < deadline and progress.witnessed(sample, now)

    wait(playing_initial, "LIVE_NOT_PLAYING", 30)
    print(abi, "D07 initial playback witnessed: same fixture title, playlist and clip GET, advancing position; "
          "switching not yet proven")


def live_switch(abi, server, controls=None):
    # Direct UiAutomation snapshots do not wait for an idle video UI. A scoped
    # TAB pair first acquires navigation focus; only one actual channel key follows.
    require(controls is not None, "LIVE_HELPER_NOT_STAGED")
    require(focus("LiveActivity"), "LIVE_ACTIVITY_LOST")
    pid=shell("pidof",PKG)
    require(pid.isdecimal(),"LIVE_PROCESS_UNVERIFIED")
    before=d07_session()
    require(before is not None and before[:2]==("0",3),"D07_INITIAL_STATION_UNPROVEN")
    ready=controls("LNAV",timeout=7)
    if not ready:
        # WholeProof payload is public finite evidence, never dump UI or command output.
        reason=getattr(ready,"reason","NO_MATCH")
        if reason in ("LIVE_NAV_CHANGED","LIVE_NAV_PANEL_CHANGED","LIVE_NAV_KEY_REFUSED",
                      "LIVE_NAV_NOT_READY","LIVE_NAV_UNAVAILABLE","COMMAND_FAILED","PROTOCOL"):
            print(abi,"D07 navigation refused",reason)
        raise Stop("LIVE_NAVIGATION_NOT_READY")
    initial = d07_session()
    require(initial is not None and initial[:2] == ("0", 3) and 0 <= initial[2] < 20_000,
            "D07_INITIAL_STATION_UNPROVEN")
    # Recheck the original owner after reading playback, immediately before the
    # only channel action. Explicitly use Android's D-pad input source.
    require(focus("LiveActivity") and shell("pidof",PKG)==pid,"LIVE_NAVIGATION_TARGET_CHANGED")
    journal = server.d07_requests
    cut = journal.before_key()
    event=shell("input","dpad","keyevent","KEYCODE_DPAD_DOWN",check=False,timeout=6)
    require(event.returncode==0 and not re.search(r"(?im)^\s*(?:error|exception)\b",event.stdout),
            "LIVE_CHANNEL_KEY_REFUSED")
    progress = D07Progress("1")

    def verified():
        if time.monotonic() - cut >= 16 or not journal.target_after(cut):
            return False
        require(focus("LiveActivity") and shell("pidof",PKG)==pid, "LIVE_ACTIVITY_LOST")
        sample = d07_session()
        now = time.monotonic()
        return now - cut < 16 and progress.witnessed(sample, now)

    wait(verified, "LIVE_SWITCH", 16)
    print(abi, "D07 DPAD_DOWN verified: new fixture title, matching post-key clip GET and advancing playback")


def direct_live_suite(abi, root, pair):
    require(REPORT is not None, "LIVE_CI_IDENTITY_REQUIRED")
    with MEDIA["helper"](dict(globals()),pair,REPORT.who) as controls:
        require(controls is not None,"LIVE_HELPER_NOT_STAGED")
        media_suite(abi,root,True,controls=controls)


def media_suite(abi, root, live, route=False, *, controls=None):
    # Android's ADB reverse connects the guest loopback to this isolated namespace only.
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Clip) as server:
        addr = "http://127.0.0.1:" + str(server.server_port)
        clip = (root / "sample.mp4").read_bytes()
        server.hits = set()
        if live and not route:
            server.d07_requests = D07Requests()
        server.files = {f"/clip{i}.mp4": clip for i in range(3)}
        server.files["/live.m3u"] = ("#EXTM3U\n" + "".join(
            f'#EXTINF:-1 group-title="Lab",Fixture{i}\n{addr}/clip{i}.mp4\n'
            for i in range(len(D07_CLIPS) if live and not route else 3))).encode()
        port = "tcp:" + str(server.server_port)
        adb("reverse", "--no-rebind", port, port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            if live:
                if route:
                    # Private network, reserved names, no usable credentials.
                    xray_setup()
                    server.files["/live.m3u"] = ("#EXTM3U\n" + "".join(
                        f'#EXTINF:-1 group-title="DemoGroup",Route{i}\nhttps://media.example.org/route{i}.mp4\n'
                        for i in range(2))).encode()
                select_playlist(addr, server)
                if route:
                    xray_switch(abi)
                    return
                d07_initial(abi, server)
                live_switch(abi, server, controls)
                print(abi, "D07 PASS synthetic channel switch; NOT_RUN rapid switch, catch-up and line switching")
                exit_player(abi, "D07")
            else:
                for i in range(3):
                    target = f"/clip{i}.mp4"
                    shell("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d",
                          addr + target, "-t", "video/mp4", "-n", PKG + "/.ui.activity.ExternalActivity",
                          timeout=50)
                    wait(lambda: focus("VideoActivity"), "VOD_ACTIVITY")
                    wait(lambda: playing(server, target), "VOD_NOT_PLAYING", 30)
                    time.sleep(3)
                    key("MEDIA_PAUSE")
                    wait(lambda: media_state()[0] == 2, "VOD_PAUSE", 8)
                    pos = media_state()[1]
                    require(pos > 500, "VOD_NO_POSITION_PROGRESS")
                    key("MEDIA_PLAY")
                    wait(lambda: media_state()[0] == 3, "VOD_RESUME", 8)
                    print(abi, "D08 PASS synthetic MP4", i+1, "pause position ms", pos, "resumed")
                    exit_player(abi, "D08")
        finally:
            server.shutdown()
            adb("reverse", "--remove", port, check=False)


def clean_activity():
    # Only for recovery BETWEEN test suites, never to make a resume assertion pass.
    shell("am", "force-stop", PKG)
    start()


def failure_codes(crash, anr):
    # Never return text from logcat, ANR or a Throwable. These fixed labels
    # describe observed markers, not a proved faulting library or stack trace.
    labels = []
    if "ANR in " + PKG in anr:
        labels.append("PACKAGE_ANR")
    if PKG in crash:
        labels.append("PACKAGE_CRASH_BUFFER")
        for key, signature in (
                ("NATIVE_SIGABRT", "SIGABRT"), ("NATIVE_SIGILL", "SIGILL"),
                ("NATIVE_SIGBUS", "SIGBUS"), ("NATIVE_SIGSEGV", "SIGSEGV"),
                ("JAVA_FATAL", "FATAL EXCEPTION"), ("GO_FATAL", "fatal error:"),
                ("GO_MARKER", "libgojni.so"), ("BRIDGE_MARKER", "bridge.Bridge"),
                ("TRANSLATION_MARKER", "libndk_translation.so"),
                ("SETTINGS_MARKER", "TvXraySettings."), ("STORE_MARKER", "TvXrayStore."),
                ("LINKAGE", "UnsatisfiedLinkError"), ("MISSING_CLASS", "NoClassDefFoundError"),
                ("MISSING_METHOD", "NoSuchMethodError"), ("INITIALIZER", "ExceptionInInitializerError"),
                ("BAD_STATE", "IllegalStateException"), ("NULL_REFERENCE", "NullPointerException"),
                ("WORKER_THREAD", "CalledFromWrongThreadException"), ("MEMORY", "OutOfMemoryError"),
                ("JAVA_ARGUMENT", "IllegalArgumentException"), ("JAVA_RUNTIME", "RuntimeException"),
                ("JAVA_UNSUPPORTED", "UnsupportedOperationException"), ("JAVA_STACK", "StackOverflowError"),
                ("VERIFY", "VerifyError"), ("JNI_LOAD", "JNI_OnLoad"), ("JNI_ABORT", "JNI DETECTED ERROR"),
                ("NATIVE_SIGSYS", "SIGSYS"), ("GO_PANIC", "panic:"), ("GO_CGO", "runtime/cgo"),
                ("GO_INIT", "runtime.rt0_go"), ("GO_CPU", "runtime.checkASM"), ("GO_SIGNAL", "runtime.sig"),
                ("CONVERSION", "checkOptions"), ("TRUST_QUERY", "needsCertificateTrust")):
            if signature in crash:
                labels.append(key)
        # A stack hit alone does not identify the faulting module. Classify
        # the first frames separately, without returning paths or symbols.
        frames = re.findall(r"(?m)#[0-9]{2}\s+pc\s+[a-fA-F0-9]+\s+([^\s(]+)", crash)
        for index, path in enumerate(frames[:6]):
            name = path.rsplit("/", 1)[-1]
            component = {"libgojni.so":"GO", "libndk_translation.so":"TRANSLATOR",
                         "libc.so":"LIBC", "libart.so":"ART", "libandroid_runtime.so":"ANDROID",
                         "libnativebridge.so":"NATIVE_BRIDGE", "liblog.so":"LOG"}.get(name, "OTHER")
            labels.append("FRAME_" + str(index) + "_" + component)
    return labels


def regression_assets():
    pinned = runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-pinned-media.py")))
    raw = pinned["check_assets"]()
    return {family:{"/"+name:raw[name] for name in names}
            for family,names in MEDIA_ASSETS["SOURCES"].items()}


def batch(abi, apk, root, expected=None, *, regression=None):
    profile = None
    if regression is not None:
        profile=REPORT.load()["v"] if REPORT is not None else None
        require(profile in CI["REGRESSION_VERSIONS"],
                "RECEIPT_LANE_MISMATCH")
    def install_app():
        if expected is None:
            package_info(abi, apk)
        else:
            package_info(abi, apk, expected)
    if REPORT is not None:
        require(expected is not None, "APK_INPUT_REFUSED")
        REPORT.install(abi, "STARTED")
    install_app()
    if REPORT is not None:
        if profile in CI["ARM64_TV_VERSIONS"]:
            # package_info attested this SHA twice, before and after installation.
            REPORT.install(abi, "VERIFIED", apk_sha256=expected)
        else:
            REPORT.install(abi, "VERIFIED")
    isolated_tv = profile in CI["ARM64_TV_VERSIONS"]
    owned = True
    failed = []
    try:
        adb("logcat", "-b", "crash", "-c")
        base = (("A02", lambda: manifest(abi, apk)), ("A03-A07", lambda: resume_suite(abi)))
        if regression is not None:
            assets, deadline = regression
            normal_delivery = profile == CI["NORMAL_DELIVERY_VERSION"]
            delivery_deadline = deadline
            if normal_delivery: deadline -= 1120
            def playback(family, *, visual=False, transport_only=False):
                return run_media_case(abi, apk.parent, assets, family, deadline, tracks_only=visual,
                                      visual=visual, transport_only=transport_only, record=False,
                                      cue_catalog=visual and profile==CI["CATALOG_VERSION"])
            plan = (*base, ("D07", lambda: direct_live_suite(abi, root, apk.parent)),
                    ("D08", lambda: media_suite(abi, root, False)),
                    ("MEDIA_HLS", lambda: playback("HLS")),
                    ("MEDIA_DASH", lambda: playback("DASH")),
                    ("MKV_TRANSPORT", lambda: playback("MKV", transport_only=True)),
                    ("MKV_VISUAL", lambda: playback("MKV", visual=True)))
            acceptance = profile in CI["FULL_ARM64_TV_VERSIONS"]
            followup = profile == CI["FOLLOWUP_VERSION"]
            post_sweep = profile == CI["POST_SWEEP_VERSION"]
            convergence = profile in (CI["GUIDE_SWEEP_VERSION"],CI["NORMAL_DELIVERY_VERSION"])
            source_return = profile == CI["SOURCE_RETURN_VERSION"]
            source_profile = profile == CI["SOURCE_PROFILE_VERSION"]
            return_witness = profile == CI["RETURN_WITNESS_VERSION"]
            stock_remote = profile == CI["STOCK_REMOTE_VERSION"]
            navigation = profile == CI["NAVIGATION_VERSION"]
            coverage = profile == CI["COVERAGE_VERSION"]
            paging = profile == CI["PAGING_VERSION"]
            natural = profile == CI["NATURAL_VERSION"]
            av1_ab = profile == CI["AV1_AB_VERSION"]
            stock_detail = profile == CI["STOCK_DETAIL_VERSION"]
            av1_control = profile == CI["AV1_CONTROL_VERSION"]
            continuity = profile == CI["CONTINUITY_VERSION"]
            format_evidence = profile == CI["FORMAT_EVIDENCE_VERSION"]
            local_replay = profile == CI["LOCAL_REPLAY_VERSION"]
            visual_followup = profile == CI["VISUAL_FOLLOWUP_VERSION"]
            settings_subtitle = profile == CI["SETTINGS_SUBTITLE_VERSION"]
            comments_storage = profile == CI["COMMENTS_STORAGE_VERSION"]
            playback_proof = profile == CI["PLAYBACK_PROOF_VERSION"]
            subtitle_offset = profile == CI["SUBTITLE_OFFSET_VERSION"]
            external_search = profile in (CI["EXTERNAL_SEARCH_VERSION"],CI["EXTERNAL_SEARCH_TAIL_VERSION"],CI["EXTERNAL_RECENT_VERSION"],CI["P10_ONLY_VERSION"],CI["P10_RETURNS_VERSION"])
            def stage(case,p):
                REPORT.local_phase(abi,case,p)
                print(abi,case,p,"VERIFIED")
            if source_profile or source_return or post_sweep or return_witness or stock_remote or navigation or coverage or paging or natural or av1_ab or stock_detail or av1_control:
                plan = base[:1]
            if continuity or format_evidence or local_replay or visual_followup or settings_subtitle or comments_storage or playback_proof or subtitle_offset or external_search:
                plan = ()
            if profile in (CI["CATALOG_VERSION"],CI["CATALOG_FOCUS_VERSION"],*CI["FULL_ARM64_TV_VERSIONS"]):
                def vod_detail():
                    if deadline-time.monotonic()<105:
                        print(abi,"VOD_DETAIL NOT_RUN_TIME")
                        return False
                    candidate=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-vod.py")))
                    try:
                        env=dict(globals())
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"VOD_DETAIL_HELPER_NOT_STAGED")
                            candidate["run"](env,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                             assets["MKV"]["/tracks.mkv"],lambda value:print(abi,"VOD_DETAIL",value,"VERIFIED"),
                                             controls=controls,note=lambda value:print(abi,"VOD_DETAIL OBSERVATION",value))
                    except ValueError as error:
                        finite={"VOD_FIXTURE_SCOPE","VOD_FIXTURE_BYTES","VOD_DETAIL_BASELINE",
                                "VOD_DETAIL_OWNER_UNVERIFIED","VOD_DETAIL_ACTION_UNVERIFIED",
                                "VOD_DETAIL_TRANSITION_DONE","VOD_DETAIL_UNCONFIRMED_TRANSITION",
                                "VOD_MEDIA_ALREADY_REQUESTED"}
                        raise Stop(str(error) if str(error) in finite else "VOD_DETAIL_PROOF_NOT_MET") from None
                    return True
                # The distinct catalog receipt cannot imply other playback trials took place.
                plan=(*(base[:1] if profile==CI["CATALOG_FOCUS_VERSION"] else plan),("VOD_DETAIL",vod_detail))
            if profile in (CI["ENGINE_VERSION"],CI["POST_SWEEP_VERSION"],*CI["FULL_ARM64_TV_VERSIONS"]):
                def engine_switch():
                    if deadline-time.monotonic()<180:
                        print(abi,"P03_ENGINE","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    env=dict(globals())
                    candidate=runpy.run_path(str(folder/"tv-ci-engine.py"))
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_ENGINE_HELPER_NOT_STAGED")
                            candidate["run"](env,catalog,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                             assets["MKV"]["/tracks.mkv"],
                                             controls,lambda phase:print(abi,"P03_ENGINE",phase,"VERIFIED"),
                                             note=lambda phase:print(abi,"P03_ENGINE","OBSERVATION",phase),
                                             **({"return_witness":True} if post_sweep or convergence else {}))
                    except ValueError as error:
                        finite={"VOD_MEDIA_ALREADY_REQUESTED","VOD_FIXTURE_SCOPE","VOD_FIXTURE_BYTES"}
                        raise Stop(str(error) if str(error) in finite else "TV_ENGINE_PROOF_NOT_MET") from None
                    return True
                plan=(*plan[:len(base)],("P03_ENGINE",engine_switch),*plan[len(base):]) if acceptance else (*base[:1],("P03_ENGINE",engine_switch))
            if isolated_tv and not (source_profile or source_return or post_sweep or return_witness or stock_remote or navigation or coverage or paging or natural or av1_ab or stock_detail or av1_control or continuity or format_evidence or local_replay or visual_followup or settings_subtitle or comments_storage or playback_proof or subtitle_offset):
                def vod_keep():
                    if deadline-time.monotonic()<140:
                        print(abi,"V06_KEEP","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    candidate=runpy.run_path(str(folder/"tv-ci-keep.py"))
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    try:
                        env=dict(globals())
                        option=MEDIA["helper"](env,apk.parent,REPORT.who) if convergence else contextlib.nullcontext(None)
                        with option as controls:
                            require(not convergence or controls is not None,"TV_KEEP_HELPER_NOT_STAGED")
                            candidate["run"](env,catalog,(root/"sample.mp4").read_bytes(),
                                             assets["MKV"]["/tracks.mkv"],
                                             lambda phase:print(abi,"V06_KEEP",phase,"VERIFIED"),
                                             note=lambda phase:print(abi,"V06_KEEP","OBSERVATION",phase),controls=controls)
                    except ValueError:
                        raise Stop("TV_KEEP_PROOF_NOT_MET") from None
                    return True
                plan=(*plan[:3],("V06_KEEP",vod_keep),*plan[3:])
            if profile in (CI["HISTORY_VERSION"],*CI["FULL_ARM64_TV_VERSIONS"]):
                def vod_history():
                    if deadline-time.monotonic()<145:
                        print(abi,"V06_HISTORY","NOT_RUN_TIME")
                        return False
                    req={"VOD_MEDIA_ALREADY_REQUESTED","VOD_FIXTURE_SCOPE","VOD_FIXTURE_BYTES"}
                    folder=Path(__file__).resolve().parent
                    env=dict(globals())
                    candidate=runpy.run_path(str(folder/"tv-ci-history.py"))
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_HISTORY_HELPER_NOT_STAGED")
                            candidate["run"](env,catalog,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                             assets["MKV"]["/tracks.mkv"],
                                             controls,lambda phase:print(abi,"V06_HISTORY",phase,"VERIFIED"),
                                             note=lambda phase:print(abi,"V06_HISTORY","OBSERVATION",phase))
                    except ValueError as error:
                        raise Stop(str(error) if str(error) in req else "TV_HISTORY_PROOF_NOT_MET") from None
                    return True
                plan=(*(plan if acceptance else base[:1]),("V06_HISTORY",vod_history))
            if source_return:
                def source_handoff():
                    # Leave the unchanged background journey and cleanup
                    # at least 300 seconds; never extend the existing job.
                    left=deadline-time.monotonic()
                    if left<800:
                        print(abi,"VOD_SOURCE_HANDOFF","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    adapter=runpy.run_path(str(folder/"source-handoff/hosted.py"))
                    try:
                        return adapter["run"](dict(globals()),abi,expected,folder,
                              lambda fact:stage("VOD_SOURCE_HANDOFF",fact),
                              deadline=min(deadline-300,time.monotonic()+630))
                    except (OSError,ValueError,sp.SubprocessError) as problem:
                        code=str(problem)
                        if isinstance(problem,ValueError) and re.fullmatch(r"(?:TV_ORDINARY_SOURCE|V06_PROFILE)_[A-Z0-9_]{3,56}",code):
                            raise Stop(code) from None
                        raise Stop("SOURCE_HANDOFF_EVIDENCE_NOT_MET") from None
                plan=(*base[:1],("VOD_SOURCE_HANDOFF",source_handoff))
            if not (source_profile or navigation or coverage or paging or natural or av1_ab or stock_detail or av1_control or continuity or format_evidence or local_replay or visual_followup or settings_subtitle or comments_storage or playback_proof or subtitle_offset) and profile in (*CI["LIFECYCLE_VERSIONS"],*CI["ARM64_TV_VERSIONS"]):
                def lifecycle_case(label):
                    if deadline-time.monotonic()<125:
                        print(abi,label,"NOT_RUN_TIME")
                        return False
                    env={**globals(),"proof":MEDIA["MEDIA"]}
                    def report(fact):
                        if source_return:
                            if fact in CI["SOURCE_RETURN_STEPS"][label]:
                                stage(label,fact)
                            elif fact=="OFF_RETURN_COALESCED_PUBLICATION_RECOVERED":
                                print(abi,label,"OBSERVATION",fact)
                            else:
                                raise Stop("SOURCE_RETURN_UNRECOGNIZED_STAGE")
                        else:
                            print(abi,label,fact,"VERIFIED")
                    def note(phase):
                        print(abi,label,"OBSERVATION",phase)
                        if (return_witness or stock_remote) and phase in CI["RETURN_TRACE_OUTCOMES"].get(label, ()):
                            try:
                                REPORT.return_trace(abi,label,phase)
                            except (ValueError,OSError):
                                # A diagnostic may be absent, but never replace the
                                # functional result or leak a raw device readback.
                                print(abi,label,"RETURN_DIAGNOSTIC_RECEIPT_UNAVAILABLE")

                    if not isolated_tv and label in ("N01_PLAYER","X14_OFF","X14_ON"):
                        # This is the run-owned, attested installation, never
                        # user state. Independent synthetic scenarios must not
                        # inherit a prior URL or playback setting.
                        require(shell("pm","clear",PKG,timeout=22)=="Success","LIFECYCLE_PROFILE_RESET_FAILED")
                        start()
                    if label in ("P13","N01_HOME","N01_PLAYER","N01_EXTERNAL"):
                        item=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-recovery.py")))
                        env["vod_fixture"]=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-vod.py")))
                        try:
                            if label=="P13":item["cancel_buffer"](env,(root/"sample.mp4").read_bytes(),report)
                            elif label=="N01_HOME":item["wifi_home"](env,report)
                            else:item["wifi_player"](env,assets["HLS"],report,
                                                     note=note,
                                                     **({"external":True} if label=="N01_EXTERNAL" else
                                                        {"synthetic_trace":True} if return_witness and label=="N01_PLAYER" else {}))
                        except Stop as error:
                            if str(error) not in ("RECOVERY_RADIO_PREFLIGHT_UNAVAILABLE","RECOVERY_WIFI_BASELINE_UNAVAILABLE",
                                                  "RECOVERY_ALTERNATE_NETWORK_NOT_DISABLED"):
                                raise
                            print(abi,label,"NOT_RUN_AVD_NETWORK_PREFLIGHT",str(error))
                            return False
                    else:
                        require(label in ("X14_OFF","X14_ON"), "RECEIPT_LANE_MISMATCH")
                        item=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-background.py")))
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"LIFECYCLE_HELPER_NOT_STAGED")
                            foreground_recovery=(
                                {"manual_recovery_note":lambda outcome:print(abi,label,"OBSERVATION",outcome),
                                 "manual_recovery_deadline":deadline-680.0}
                                if normal_delivery and label=="X14_OFF" else {})
                            item["run"](env,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                        assets["MKV"]["/tracks.mkv"],report,controls=controls,enabled=label=="X14_ON",
                                        **({"x14_note":note} if (return_witness or stock_remote) and label=="X14_OFF" else
                                           {"bundled_off_return":True,**({"x14_gap_note":note} if convergence else {})} if (post_sweep or source_return or convergence) and label=="X14_OFF" else {}),
                                        **foreground_recovery)
                    return True
                names = (("P13","N01_HOME","N01_PLAYER","N01_EXTERNAL","X14_OFF","X14_ON") if acceptance else
                         ("N01_EXTERNAL","N01_PLAYER") if followup else ("X14_OFF",) if source_return else ("N01_PLAYER","X14_OFF") if post_sweep or return_witness
                         else ("X14_OFF",) if stock_remote else CI["case_order"](profile)[1:])
                plan=(*(plan if isolated_tv else base[:1]),*((label,lambda label=label:lifecycle_case(label)) for label in names))
            if stock_remote or navigation:
                def numbered():
                    if deadline-time.monotonic()<132:
                        print(abi,"L05_NUMBER","NOT_RUN_TIME")
                        return False
                    module=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-live-number.py")))
                    try:
                        target=module["make_target"]()
                    except (OSError,ValueError,sp.SubprocessError):
                        print(abi,"L05_NUMBER","NOT_RUN_FIXTURE")
                        return False
                    with MEDIA["helper"](dict(globals()),apk.parent,REPORT.who) as controls:
                        require(controls is not None,"NUMERIC_HELPER_NOT_STAGED")
                        return module["run"](dict(globals()),(root/"sample.mp4").read_bytes(),target,
                                  lambda phase:print(abi,"L05_NUMBER",phase,"VERIFIED"),abi=abi,helper=controls,deadline=deadline)
                plan=(*plan,("L05_NUMBER",numbered))
            if navigation:
                def seek_case():
                    if deadline-time.monotonic()<150:
                        print(abi,"P07_SEEK","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    seek=runpy.run_path(str(folder/"tv-ci-remote-seek.py"))
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_SEEK_HELPER_NOT_STAGED")
                            return seek["run"](env,catalog,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                             assets["MKV"]["/tracks.mkv"],controls,
                                             lambda phase:print(abi,"P07_SEEK",phase,"VERIFIED"),deadline=deadline)
                    except ValueError:
                        # Keep this assertion visible and close the case, not
                        # the entire job. Never print an arbitrary traceback.
                        raise Stop("TV_SEEK_EVIDENCE_CONTRACT_REJECTED") from None
                plan=(*plan,("P07_SEEK",seek_case))
            if coverage or paging or natural or av1_ab:
                folder=Path(__file__).resolve().parent
                def queue_case():
                    if deadline-time.monotonic()<150:
                        print(abi,"V10_QUEUE","NOT_RUN_TIME")
                        return False
                    queue=runpy.run_path(str(folder/"tv-ci-vod-queue.py"))
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_QUEUE_HELPER_NOT_STAGED")
                            return queue["tv_queue_case"](env,catalog,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                assets["MKV"]["/tracks.mkv"],controls,
                                lambda phase:print(abi,"V10_QUEUE",phase,"VERIFIED"),deadline=deadline)
                    except ValueError:
                        raise Stop("TV_QUEUE_EVIDENCE_CONTRACT_REJECTED") from None
                def codec_case(case):
                    if deadline-time.monotonic()<(175 if av1_ab else 132):
                        print(abi,case,"NOT_RUN_TIME")
                        return False
                    codec=runpy.run_path(str(folder/"tv-ci-vod-codec.py"))
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_CODEC_HELPER_NOT_STAGED")
                            return codec["run"](env,catalog,MEDIA["MEDIA"],case,
                                (root/"sample.mp4").read_bytes(),controls,
                                lambda phase:print(abi,case,phase,"VERIFIED"),deadline=deadline,
                                note=lambda phase:print(abi,case,"FORMAT_OBSERVATION",phase) if (paging or av1_ab) else None)
                    except ValueError:
                        raise Stop("TV_CODEC_EVIDENCE_CONTRACT_REJECTED") from None
                if coverage:
                    plan=(*plan,("V10_QUEUE",queue_case),
                          *((case,lambda case=case:codec_case(case)) for case in CI["COVERAGE_CASES"][2:]))
                else:
                    def paging_case():
                        if deadline-time.monotonic()<190:
                            print(abi,"V02_CATEGORY","NOT_RUN_TIME")
                            return False
                        catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                        candidate=runpy.run_path(str(folder/"tv-ci-vod-pager.py"))
                        env=dict(globals())
                        try:
                            with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                                require(controls is not None,"TV_PAGING_HELPER_NOT_STAGED")
                                return candidate["run"](env,catalog,controls,
                                    lambda phase:print(abi,"V02_CATEGORY",phase,"VERIFIED"),deadline=deadline)
                        except ValueError:
                            raise Stop("TV_PAGING_EVIDENCE_CONTRACT_REJECTED") from None
                    plan=(*plan,("V02_CATEGORY",paging_case))
                    if paging:
                        plan=(*plan,("P05_AV1",lambda:codec_case("P05_AV1")))
                    elif av1_ab:
                        plan=(*plan,*((case,lambda case=case:codec_case(case)) for case in ("P05_AV1_EXO","P05_AV1_MPV")))
            if natural or av1_ab or stock_detail or av1_control:
                def natural_case():
                    if deadline-time.monotonic()<155:
                        print(abi,"V10_NATURAL","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    candidate=runpy.run_path(str(folder/"tv-ci-vod-natural.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_NATURAL_HELPER_NOT_STAGED")
                            return candidate["run"](env,catalog,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                controls,lambda phase:print(abi,"V10_NATURAL",phase,"VERIFIED"),
                                deadline=deadline,version=CI["NATURAL_VERSION"])
                    except ValueError:
                        raise Stop("TV_NATURAL_EVIDENCE_CONTRACT_REJECTED") from None
                def direct_rtsp(scheme):
                    case="P04_RTSP" if scheme=="rtsp" else "P04_RTSPT"
                    if deadline-time.monotonic()<135:
                        print(abi,case,"NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    candidate=runpy.run_path(str(folder/"tv-ci-vod-rtsp.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_RTSP_HELPER_NOT_STAGED")
                            return candidate["run"](env,catalog,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                assets["MKV"]["/tracks.mkv"],lambda stage:print(abi,case,stage,"VERIFIED"),
                                scheme=scheme,controls=controls,finish_at=min(deadline-16,time.monotonic()+145),
                                version=profile)
                    except ValueError:
                        raise Stop("TV_DIRECT_RTSP_EVIDENCE_CONTRACT_REJECTED") from None
                if natural:
                    plan=(*plan,("V10_NATURAL",natural_case))
                plan=(*plan,("P04_RTSP",lambda:direct_rtsp("rtsp")),("P04_RTSPT",lambda:direct_rtsp("rtspt")))
            if av1_control or format_evidence or visual_followup:
                def format_compare(case):
                    hardware=case=="P05_AV1_MPV_HARDWARE"
                    if deadline-time.monotonic()<(322 if hardware else 247 if visual_followup else 193):
                        print(abi,case,"NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    pack=folder/"fixtures"
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    engine=runpy.run_path(str(folder/"tv-ci-av1-engine-ab.py"))
                    codec=runpy.run_path(str(folder/"tv-ci-vod-codec.py"))
                    candidate=runpy.run_path(str(folder/"tv-ci-format-pair.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"FORMAT_PAIR_HELPER_NOT_STAGED")
                            if deadline-time.monotonic()<(307 if hardware else 230 if visual_followup else 179):
                                print(abi,case,"NOT_RUN_TIME")
                                return False
                            return candidate["run"](env,catalog,MEDIA["MEDIA"],codec,engine,case,
                                (root/"sample.mp4").read_bytes(),controls,
                                lambda phase:stage(case,phase) if visual_followup else print(abi,case,phase,"VERIFIED"),
                                lambda note:print(abi,case,"FORMAT_CONTROL",note),
                                deadline=deadline-2,version=profile,fixtures=pack,
                                advisory=lambda signal:print(abi,case,"OBSERVATION",signal))
                    except ValueError:
                        raise Stop("FORMAT_PAIR_EVIDENCE_CONTRACT_REJECTED") from None
                choices=("P05_H264_MPV_TEXTURE",) if visual_followup else CI["FORMAT_EVIDENCE_CASES"][1:] if format_evidence else CI["AV1_CONTROL_CASES"][3:]
                plan=(*plan,*((case,lambda case=case:format_compare(case)) for case in choices))
            if continuity or format_evidence or visual_followup or playback_proof:
                def live_line():
                    if deadline-time.monotonic()<(565 if playback_proof else 165):
                        print(abi,"L04_LINES","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    numeric=runpy.run_path(str(folder/"tv-ci-live-number.py"))
                    guide=runpy.run_path(str(folder/"tv-ci-live-guide.py"))
                    synthetic=runpy.run_path(str(folder/"tv-ci-speed-capture.py"))
                    candidate=runpy.run_path(str(folder/"tv-ci-live-line.py"))
                    env=dict(globals())
                    try:
                        primary=synthetic["fixture"](folder/"fixtures")
                        alternate=candidate["make_alternate"]()
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"LINE_HELPER_NOT_STAGED")
                            return candidate["run"](env,catalog,numeric,guide,primary,alternate,controls,
                                lambda phase:stage("L04_LINES",phase) if visual_followup or playback_proof else print(abi,"L04_LINES",phase,"VERIFIED"),
                                lambda note:print(abi,"L04_LINES","OBSERVATION",note),
                                deadline=min(deadline-8,time.monotonic()+156),version=profile,dpad=visual_followup or playback_proof)
                    except (ValueError,sp.SubprocessError):
                        raise Stop("LINE_EVIDENCE_CONTRACT_REJECTED") from None
                plan=(("L04_LINES",live_line),*plan)
            if playback_proof:
                def repeated_playback():
                    # Leave room for the existing outer AVD cleanup. The
                    # stock asset, same process and exact real guest are
                    # attested by the same installed package receipt.
                    left=int(deadline-time.monotonic())-30
                    if left<340:
                        print(abi,"N04_PLAYBACK_CHURN","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    candidate=runpy.run_path(str(folder/"tv-ci-resource-runtime.py"))
                    try:
                        verdict=candidate["run"](dict(globals()),lambda p:stage("N04_PLAYBACK_CHURN",p),
                                                 seconds=min(370,left),isolated=True)
                    except (ValueError,sp.SubprocessError):
                        raise Stop("N04_RUNTIME_EVIDENCE_REFUSED") from None
                    if verdict=="N04_BOUNDED_HOSTED_SAMPLE_NO_UPWARD_TREND":
                        stage("N04_PLAYBACK_CHURN","N04_HOSTED_SAMPLE_BOUNDED")
                        return True
                    if verdict in ("N04_SETTLED_HOSTED_TREND_NOT_DISTINGUISHABLE",
                                   "N04_PERSISTENT_HOSTED_UPWARD_TREND","N04_RESOURCE_WITNESS_INCOMPLETE"):
                        raise Stop(verdict)
                    if REPORT.load()["tests"][abi]["proof"].get("N04_PLAYBACK_CHURN"):
                        raise Stop("N04_RUNTIME_WITNESS_INCOMPLETE")
                    return False
                plan=(*plan,("N04_PLAYBACK_CHURN",repeated_playback))
            if stock_detail or continuity:
                folder=Path(__file__).resolve().parent
                def site_case():
                    if deadline-time.monotonic()<250:
                        print(abi,"V06_SITE","NOT_RUN_TIME")
                        return False
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    keep=runpy.run_path(str(folder/"tv-ci-keep.py"))
                    candidate=runpy.run_path(str(folder/"tv-ci-keep-site.py"))
                    try:
                        env=dict(globals())
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_KEEP_SITE_HELPER_NOT_STAGED")
                            if deadline-time.monotonic()<218:
                                print(abi,"V06_SITE","NOT_RUN_TIME")
                                return False
                            return candidate["run"](env,catalog,keep,(root/"sample.mp4").read_bytes(),
                                assets["MKV"]["/tracks.mkv"],lambda phase:print(abi,"V06_SITE",phase,"VERIFIED"),
                                controls=controls,finish_at=min(deadline-16,time.monotonic()+250),version=profile)
                    except ValueError:
                        raise Stop("TV_KEEP_SITE_EVIDENCE_CONTRACT_REJECTED") from None
                def speed_case():
                    if deadline-time.monotonic()<158:
                        print(abi,"P07_SPEED","NOT_RUN_TIME")
                        return False
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    candidate=runpy.run_path(str(folder/"tv-ci-speed-clock.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"TV_SPEED_HELPER_NOT_STAGED")
                            return candidate["run"](env,catalog,MEDIA["MEDIA"],(root/"sample.mp4").read_bytes(),
                                assets["MKV"]["/tracks.mkv"],controls,lambda phase:print(abi,"P07_SPEED",phase,"VERIFIED"),
                                deadline=min(deadline-8,time.monotonic()+165),version=profile,
                                optical=runpy.run_path(str(folder/"tv-ci-speed-capture.py")) if continuity else None,
                                note=lambda result:print(abi,"P07_SPEED","OBSERVATION",result))
                    except ValueError:
                        raise Stop("TV_SPEED_EVIDENCE_CONTRACT_REJECTED") from None
                plan=(*plan,("V06_SITE",site_case),("P07_SPEED",speed_case))
            if convergence or profile==CI["POST_SWEEP_VERSION"]:
                def live_guide():
                    if deadline-time.monotonic()<110:
                        print(abi,"L06_GUIDE","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    candidate=runpy.run_path(str(folder/"tv-ci-live-guide.py"))
                    catalog=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            sample=(root/"sample.mp4").read_bytes()
                            original=candidate["run"](env,catalog,sample,controls,
                                    lambda phase:print(abi,"L06_GUIDE",phase,"VERIFIED"),abi=abi,deadline=deadline)
                            if not original or not normal_delivery:return original
                            # The normal current/next, logo and exit proof stays
                            # intact. The new product behavior gets a different
                            # synthetic guide, without a new signed helper.
                            # deadline is already the core cutoff for normal
                            # delivery; the separate 1120 s is not in it.
                            # Leave the original 180 s P03 admission plus
                            # normal reset/helper removal, not a second source
                            # reservation which made overlap unreachable.
                            overlap_cut=min(deadline-200.0,time.monotonic()+225.0)
                            if overlap_cut-time.monotonic()<195:
                                print(abi,"L06_GUIDE_OVERLAP","NOT_RUN_TIME")
                                return False
                            return candidate["run_overlap"](env,catalog,sample,controls,
                                    lambda phase:print(abi,"L06_GUIDE_OVERLAP",phase,"VERIFIED"),
                                    abi=abi,deadline=overlap_cut)
                    except ValueError as failure:
                        if str(failure)=="GUIDE_PROVIDER_DAY_TRANSITION_NOT_RUN":
                            print(abi,"L06_GUIDE","NOT_RUN_PROVIDER_TIME")
                            return False
                        raise Stop("TV_GUIDE_FIXTURE_NOT_MET") from None
                plan=(*plan,("L06_GUIDE",live_guide))
            if settings_subtitle:
                def sidecar():
                    # v36 actually needed 97 s for normal EXO/preload and
                    # synthetic catalogue/detail; the unchanged playback
                    # proof itself needs at least 125 s after that.
                    proof_window=258
                    if deadline-time.monotonic()<proof_window+20:
                        print(abi,"P08_SRT_SIDECAR","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    load=lambda name:runpy.run_path(str(folder/name))
                    env=dict(globals())
                    case="P08_SRT_SIDECAR"
                    pack=load("tv-ci-subtitle-sidecar.py")
                    try:
                        pin=load("tv-ci-pinned-media.py")
                        cue=load("tv-ci-cue.py")
                        generated=tuple(pin["checked_file"](folder/"fixtures"/name,32768) for name in
                                        ("synthetic-sidecar-intro.mp4","synthetic-sidecar-neutral.mp4"))
                        for index,data in enumerate(generated):
                            pack["attest_video"](data,index)
                        fixtures=(*generated,cue["locked_fixture"](catalog=True))
                        def report(part,status):
                            if status=="VERIFIED":
                                stage(case,part)
                            elif status=="ASSERTION_NOT_MET" and part in CI["SETTINGS_SUBTITLE_STEPS"][case]:
                                print(abi,case,part,status)
                            else:
                                raise Stop("SRT_PHASE_SCOPE")
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(controls is not None,"SRT_HELPER_NOT_STAGED")
                            result=load("tv-ci-subtitle-stock.py")["run"](env,load("tv-ci-vod.py"),MEDIA["MEDIA"],
                                     load("tv-ci-vod-codec.py"),cue,pack,load("tv-ci-subtitle-episode.py"),
                                     load("tv-ci-subtitle-preload.py"),load("tv-ci-source-storage.py"),
                                     controls,fixtures,report,deadline=min(deadline-8,time.monotonic()+proof_window),version=profile)
                            require(result is True,"SRT_PLAYBACK_PHASE_NOT_WITNESSED")
                    except (OSError,ValueError,sp.SubprocessError):
                        raise Stop("SRT_SYNTHETIC_EVIDENCE_REFUSED") from None
                    return True
                plan=(*plan,("P08_SRT_SIDECAR",sidecar))
            if profile==CI["V10_OWNED_CONTROLS_VERSION"]:
                def v10_redraw_manual_one(label):
                    folder=Path(__file__).resolve().parent
                    adapter=runpy.run_path(str(folder/"v10-manual-redraw/acceptance.py"))
                    try:
                        case_deadline=adapter["case_deadline"](time.monotonic(),deadline,label)
                        return adapter["run"](CI,MEDIA,dict(globals()),REPORT,
                                               apk,abi,expected,folder,label,deadline=case_deadline)
                    except (OSError,ValueError,sp.SubprocessError) as failure:
                        code=str(failure)
                        if isinstance(failure,ValueError) and re.fullmatch(r"V10_(?:MANUAL|REDRAW)_[A-Z0-9_]{3,64}",code):
                            raise Stop(code) from None
                        raise Stop("V10_REDRAW_MANUAL_EVIDENCE_REFUSED") from None
                plan=tuple((label,lambda label=label:v10_redraw_manual_one(label)) for label in CI["V10_OWNED_CONTROLS_CASES"])
            if profile==CI["V10_PLAYBACK_TAIL_VERSION"]:
                def v10_playback_tail_one(label):
                    folder=Path(__file__).resolve().parent
                    adapter=runpy.run_path(str(folder/"v10-playback-tail/acceptance.py"))
                    try:
                        case_deadline=min(deadline-45,time.monotonic()+640)
                        # Fence the first case if the measured post-reset budget can
                        # still reserve a complete second journey and restore.
                        if label=="V10_PRELOAD" and time.monotonic()+1240<=deadline:
                            case_deadline=min(case_deadline,deadline-640)
                        return adapter["run"](CI,MEDIA,dict(globals()),REPORT,
                                              apk,abi,expected,folder,label,deadline=case_deadline)
                    except (OSError,ValueError,sp.SubprocessError) as failure:
                        code=str(failure)
                        if isinstance(failure,ValueError) and re.fullmatch(r"V10_(?:PRELOAD|REPEAT|PLAYBACK_TAIL)_[A-Z0-9_]{3,64}",code):
                            raise Stop(code) from None
                        raise Stop("V10_PLAYBACK_TAIL_EVIDENCE_REFUSED") from None
                plan=tuple((label,lambda label=label:v10_playback_tail_one(label)) for label in CI["V10_PLAYBACK_TAIL_CASES"])
            if profile==CI["V10_SKIP_MANUAL_VERSION"]:
                def v10_skip_manual():
                    folder=Path(__file__).resolve().parent
                    adapter=runpy.run_path(str(folder/"v10-manual/acceptance.py"))
                    try:
                        return adapter["run"](CI,MEDIA,dict(globals()),REPORT,
                                              apk,abi,expected,folder,deadline=deadline)
                    except (OSError,ValueError,sp.SubprocessError) as failure:
                        code=str(failure)
                        if isinstance(failure,ValueError) and re.fullmatch(r"V10_MANUAL_[A-Z0-9_]{3,64}",code):
                            raise Stop(code) from None
                        raise Stop("V10_MANUAL_EVIDENCE_REFUSED") from None
                plan=(("V10_SKIP_MANUAL",v10_skip_manual),)
            if profile==CI["V10_SKIP_AUTO_VERSION"]:
                def v10_skip_auto():
                    folder=Path(__file__).resolve().parent
                    adapter=runpy.run_path(str(folder/"v10-auto/acceptance.py"))
                    try:
                        return adapter["run"](CI,MEDIA,dict(globals()),REPORT,
                                              apk,abi,expected,folder,deadline=deadline)
                    except (OSError,ValueError,sp.SubprocessError) as failure:
                        code=str(failure)
                        if isinstance(failure,ValueError) and re.fullmatch(r"V10_AUTO_[A-Z0-9_]{3,60}",code):
                            raise Stop(code) from None
                        raise Stop("V10_AUTO_EVIDENCE_REFUSED") from None
                plan=(("V10_SKIP_AUTO",v10_skip_auto),)
            if profile==CI["V06_PROFILES_VERSION"]:
                def v06_profiles():
                    folder=Path(__file__).resolve().parent
                    adapter=runpy.run_path(str(folder/"v06-profile/acceptance.py"))
                    try:
                        return adapter["run"](CI,MEDIA,dict(globals()),REPORT,
                                              apk,abi,expected,folder,deadline=deadline)
                    except (OSError,ValueError,sp.SubprocessError) as failure:
                        code=str(failure)
                        if isinstance(failure,ValueError) and re.fullmatch(r"V06_PROFILE_[A-Z0-9_]{3,60}",code):
                            raise Stop(code) from None
                        raise Stop("V06_PROFILE_EVIDENCE_REFUSED") from None
                plan=(("V06_PROFILE",v06_profiles),)
            if profile==CI["V02_FILTERS_VERSION"]:
                def v02_filters():
                    try:
                        adapter=runpy.run_path(str(Path(__file__).resolve().parent/"v02-filter/acceptance.py"))
                        storage=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-source-storage.py")))
                        vod=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-vod.py")))
                        return adapter["plan"](CI,dict(globals()),storage,vod,REPORT,abi=abi,
                                               expected=expected,deadline=deadline-7)
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        label=str(cause)
                        if isinstance(cause,ValueError) and re.fullmatch(r"V02_LOCAL_[A-Z_]{3,56}",label):
                            raise Stop(label) from None
                        raise Stop("V02_LOCAL_EVIDENCE_REFUSED") from None
                plan=(("V02_FILTER",v02_filters),)
            if profile==CI["N04_SUSTAINED_VERSION"]:
                def sustained_playback():
                    targets=runpy.run_path(str(Path(__file__).resolve().parent/"n04-sustained/long-play.py"))
                    cut=deadline-8
                    if cut-time.monotonic()<targets["MINIMUM"]:
                        return False
                    try:
                        return targets["run"](dict(globals()),REPORT,lambda tag:stage(targets["CASE"],tag),
                                              sha=expected,version=profile,deadline=cut,
                                              memory_observation=targets["show_memory_observation"])
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        why=str(cause)
                        if isinstance(cause,ValueError) and re.fullmatch(r"N04_SUSTAINED_[A-Z_]{3,46}",why):
                            raise Stop(why) from None
                        reverse_scope=("V06_PROFILE_REVERSE_ALREADY_USED","V06_PROFILE_REVERSE_UNWITNESSED",
                                       "V06_PROFILE_REVERSE_CLEANUP")
                        if isinstance(cause,ValueError) and why in reverse_scope:
                            raise Stop("N04_SUSTAINED_"+why.removeprefix("V06_PROFILE_")) from None
                        raise Stop("N04_SUSTAINED_EVIDENCE_REFUSED") from None
                plan=(("N04_SUSTAINED_PLAY",sustained_playback),)
            if profile==CI["A08_MODULE_VERSION"]:
                def module_admission():
                    folder=Path(__file__).resolve().parent
                    t=runpy.run_path(str(folder/"a08-module/module-readback.py"))
                    settings=runpy.run_path(str(folder/"a06-settings/settings-persistence.py"))
                    storage=runpy.run_path(str(folder/"tv-ci-source-storage.py"))
                    cut=deadline-8
                    if cut-time.monotonic()<t["ACTIVE"]+t["CLEAN"]:
                        return False
                    try:
                        return t["run"](dict(globals()),settings,storage,
                                         lambda tag:stage(t["CASE"],tag),sha=expected,
                                         version=profile,deadline=cut)
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        label=str(cause)
                        if isinstance(cause,ValueError) and re.fullmatch(r"A08_MODULE_[A-Z_]{3,46}",label):
                            raise Stop(label) from None
                        raise Stop("A08_MODULE_EVIDENCE_REFUSED") from None
                plan=(("A08_MODULE_ADMISSION",module_admission),)
            if profile==CI["A06_SETTINGS_VERSION"]:
                def settings_prefs():
                    try:
                        targets=runpy.run_path(str(Path(__file__).resolve().parent/"a06-settings/acceptance.py"))
                        storage=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-source-storage.py")))
                        return targets["plan"](CI,dict(globals()),storage,REPORT,abi=abi,
                                              expected=expected,deadline=deadline-6)
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        label=str(cause)
                        if isinstance(cause,ValueError) and re.fullmatch(r"A06_[A-Z_]{3,60}",label):
                            raise Stop(label) from None
                        raise Stop("A06_SETTINGS_EVIDENCE_REFUSED") from None
                plan=(("A06_PREFS",settings_prefs),)
            if profile==CI["A06_UA_VERSION"]:
                def user_agent_preferences():
                    try:
                        media_dir=Path(__file__).resolve().parent
                        targets=runpy.run_path(str(media_dir/"a06-ua/acceptance.py"))
                        storage=runpy.run_path(str(media_dir/"tv-ci-source-storage.py"))
                        old_reader=runpy.run_path(str(media_dir/"a06-settings/settings-persistence.py"))
                        return targets["plan"](CI,dict(globals()),storage,old_reader,REPORT,
                                               abi=abi,expected=expected,deadline=deadline-6.)
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        code=str(cause)
                        raise Stop(code if isinstance(cause,ValueError) and
                                   re.fullmatch(r"A06_UA_[A-Z_]{3,60}",code) else "A06_UA_HOSTED_EVIDENCE_REFUSED") from None
                plan=(("A06_USER_AGENT",user_agent_preferences),)
            if profile==CI["A06_UA_OUTBOUND_VERSION"]:
                def user_agent_outbound():
                    try:
                        folder=Path(__file__).resolve().parent
                        targets=runpy.run_path(str(folder/"a06-ua-outbound/bridge-stock-only.py"))
                        storage=runpy.run_path(str(folder/"tv-ci-source-storage.py"))
                        settings=runpy.run_path(str(folder/"a06-settings/settings-persistence.py"))
                        sealed=runpy.run_path(str(folder/"n04-sustained/long-play.py"))
                        outcome=targets["registered"](CI,dict(globals()),storage,settings,REPORT,
                            abi=abi,apk_sha=expected,version=profile,deadline=deadline-6.,media=sealed["sealed"](),
                            observer=lambda label:print(abi,"A06_UA_OUTBOUND_VIEW",label,"VERIFIED",flush=True))
                        if outcome is not True:
                            raise ValueError("A06_UA_OUTBOUND_INCOMPLETE")
                        return True
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        label=str(cause)
                        raise Stop(label if isinstance(cause,ValueError) and
                               re.fullmatch(r"A06_UA_[A-Z_]{3,60}",label) else "A06_UA_OUTBOUND_REFUSED") from None
                plan=(("A06_UA_OUTBOUND_VIEW",user_agent_outbound),)
            if profile in (CI["P07_DEDICATED_VERSION"],CI["P07_OWNED_FOREGROUND_VERSION"]):
                owned_foreground=profile==CI["P07_OWNED_FOREGROUND_VERSION"]
                dedicated_case="P07_OWNED_FOREGROUND_KEYS" if owned_foreground else "P07_DEDICATED_MEDIA_KEYS"
                def dedicated_media_keys():
                    try:
                        folder=Path(__file__).resolve().parent/"p07-dedicated"
                        target=runpy.run_path(str(folder/("stock-center.py" if owned_foreground else "stock-driver.py")))
                        if target["run"](CI,dict(globals()),REPORT,abi=abi,apk_sha=expected,
                                version=profile,deadline=deadline-6.,
                                emit=lambda fact:print(abi,dedicated_case,fact,"VERIFIED",flush=True)) is True:
                            return True
                        raise ValueError("P07_DEDICATED_INCOMPLETE")
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        fixed=str(cause)
                        raise Stop(fixed if isinstance(cause,ValueError) and
                                   re.fullmatch(r"P07_DEDICATED_[A-Z0-9_]{3,60}",fixed) else "P07_DEDICATED_EVIDENCE_REFUSED") from None
                plan=((dedicated_case,dedicated_media_keys),)
            if profile==CI["A06_INCOGNITO_VERSION"]:
                def incognito_history():
                    try:
                        folder=Path(__file__).resolve().parent
                        targets=runpy.run_path(str(folder/"a06-incognito/bridge.py"))
                        sealed=runpy.run_path(str(folder/"n04-sustained/long-play.py"))
                        outcome=targets["run"](CI,dict(globals()),REPORT,
                            abi=abi,apk_sha=expected,version=profile,deadline=deadline-6.,media=sealed["sealed"](),
                            observer=lambda label:print(abi,"A06_INCOGNITO_HISTORY",label,"VERIFIED",flush=True))
                        if outcome is not True:
                            raise ValueError("A06_INCOGNITO_INCOMPLETE")
                        return True
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        label=str(cause)
                        raise Stop(label if isinstance(cause,ValueError) and
                                   re.fullmatch(r"A06_INCOGNITO_[A-Z0-9_]{3,60}",label) else "A06_INCOGNITO_REFUSED") from None
                plan=(("A06_INCOGNITO_HISTORY",incognito_history),)
            if profile==CI["A06_CARD_LAYOUT_VERSION"]:
                def card_layout():
                    case="A06_TWO_SAME_CARDS_ACTUAL_SIZE"
                    try:
                        who=REPORT.who
                        require(who["attempt"]=="1" and who["job"]=="android-test"
                                and REPORT.load()["phase"]=="ANDROID_READY" and abi=="arm64-v8a"
                                and REPORT.load()["tests"]=={abi:{"install":"VERIFIED","apk_sha256":expected,
                                   "cases":{case:"STARTED"},"proof":{}}},"A06_LAYOUT_RECEIPT_ADMISSION")
                        folder=Path(__file__).resolve().parent
                        qa=runpy.run_path(str(folder/"a06-card-layout/bridge.py"))
                        steps=CI["A06_CARD_LAYOUT_STEPS"][case]
                        require(qa["CASE"]==case and qa["PHASES"]==steps,"A06_LAYOUT_RECEIPT_SCOPE")
                        def emit(fact):
                            REPORT.local_phase(abi,case,fact)
                            print(abi,case,fact,"VERIFIED",flush=True)
                        last=qa["run"](folder,dict(globals()),(case,abi,30,who["attempt"],who["source"],True),
                                    pin=expected,report=emit,deadline=deadline-10.,warm_offline=True)
                        require(last==steps[-1],"A06_LAYOUT_FINAL_FACT_SCOPE")
                        emit(last)
                        return True
                    except (OSError,ValueError,sp.SubprocessError) as issue:
                        reason=str(issue)
                        raise Stop(reason if isinstance(issue,ValueError) and
                                   re.fullmatch(r"(?:A06_(?:LAYOUT|CARD|HOME|PREFERENCE|SETTINGS|COLD|OWN|SYSTEM|RESTART|OLD_PID|NEW_PID)|V02_LOCAL_(?:CONFIG|SETUP)|STORAGE)_[A-Z0-9_]{3,58}",reason)
                                   else "A06_LAYOUT_STOCK_EVIDENCE_REFUSED") from None
                plan=(("A06_TWO_SAME_CARDS_ACTUAL_SIZE",card_layout),)
            if profile==CI["A06_CATEGORY_SIZE_VERSION"]:
                def category_size():
                    case="A06_NORMAL_CATEGORY_CARD_SIZE"
                    try:
                        who=REPORT.who
                        state=REPORT.load()
                        require(who["attempt"]=="1" and who["job"]=="android-test"
                                and state["v"]==profile and state["phase"]=="ANDROID_READY" and abi=="arm64-v8a"
                                and state["tests"]=={abi:{"install":"VERIFIED","apk_sha256":expected,
                                   "cases":{case:"STARTED"},"proof":{}}},"A06_CATEGORY_SIZE_RECEIPT_ADMISSION")
                        folder=Path(__file__).resolve().parent
                        qa=runpy.run_path(str(folder/"a06-card-layout/category-hosted.py"))
                        steps=CI["A06_CATEGORY_SIZE_STEPS"][case]
                        require(qa["CASE"]==case and qa["PHASES"]==steps,"A06_CATEGORY_SIZE_RECEIPT_SCOPE")
                        def emit(fact):
                            REPORT.local_phase(abi,case,fact)
                            print(abi,case,fact,"VERIFIED",flush=True)
                        last=qa["run"](folder,dict(globals()),(case,abi,30,who["attempt"],who["source"],True),
                                    pin=expected,report=emit,deadline=deadline-10.,passive=True)
                        require(last==steps[-1],"A06_CATEGORY_SIZE_FINAL_FACT_SCOPE")
                        emit(last)
                        return True
                    except (OSError,ValueError,sp.SubprocessError) as issue:
                        reason=str(issue)
                        raise Stop(reason if isinstance(issue,ValueError) and
                                   re.fullmatch(r"(?:A06_(?:CATEGORY_SIZE|LAYOUT_WMS|HOME|PREFERENCE|SETTINGS|COLD|OWN|SYSTEM|RESTART|OLD_PID|NEW_PID)|V02_LOCAL_(?:ACTIVE|VIEW|CONFIG|SETUP)|STORAGE)_[A-Z0-9_]{3,58}",reason)
                                   else "A06_CATEGORY_SIZE_EVIDENCE_REFUSED") from None
                plan=(("A06_NORMAL_CATEGORY_CARD_SIZE",category_size),)
            if profile==CI["A06_WALL_VERSION"]:
                def wallpaper():
                    try:
                        folder=Path(__file__).resolve().parent
                        qa=runpy.run_path(str(folder/"a06-wallpaper/wall-hosted.py"))
                        if qa["run_ready"](CI,dict(globals()),REPORT,abi=abi,sha=expected,
                                version=profile,deadline=deadline-10.,root=folder,
                                emit=lambda fact:print(abi,qa["CASE"],fact,"VERIFIED",flush=True)) is True:
                            return True
                        raise ValueError("A06_WALL_INCOMPLETE")
                    except (OSError,ValueError,sp.SubprocessError) as cause:
                        fixed=str(cause)
                        raise Stop(fixed if isinstance(cause,ValueError) and
                                   re.fullmatch(r"A06_WALL_[A-Z0-9_]{3,60}",fixed) else "A06_WALL_EVIDENCE_REFUSED") from None
                plan=(("A06_WALLPAPER_ROLLBACK",wallpaper),)
            if external_search:
                external_cases=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-external-search.py")))
                def guarded(action):
                    def one_case():
                        try:
                            return action()
                        except (ValueError,sp.SubprocessError) as cause:
                            label=str(cause)
                            if isinstance(cause,ValueError) and re.fullmatch(r"(?:P10|V09|TV_EXTERNAL_SEARCH)_[A-Z_]{3,70}",label):
                                raise Stop(label) from None
                            raise Stop("TV_EXTERNAL_SEARCH_EVIDENCE_REFUSED") from None
                    return one_case
                plan=tuple((label,guarded(action)) for label,action in external_cases["plan"](
                    CI,MEDIA,dict(globals()),REPORT,apk,abi,expected,deadline,stage,
                    tail=profile==CI["EXTERNAL_SEARCH_TAIL_VERSION"],recent=profile==CI["EXTERNAL_RECENT_VERSION"],p10_only=profile==CI["P10_ONLY_VERSION"],
                    p10_returns=profile==CI["P10_RETURNS_VERSION"]))
            if subtitle_offset:
                def offset_only():
                    if deadline-time.monotonic()<655:
                        print(abi,"P08_OFFSET","NOT_RUN_TIME")
                        return False
                    attested=REPORT.load()
                    row=attested["tests"].get(abi,{})
                    require(attested["v"]==CI["SUBTITLE_OFFSET_VERSION"] and
                            attested["identity"]==REPORT.who and REPORT.who["attempt"]=="1" and
                            attested["phase"]=="ANDROID_READY" and abi=="arm64-v8a" and
                            row.get("install")=="VERIFIED" and row.get("apk_sha256")==expected and
                            row.get("cases",{}).get("P08_OFFSET")=="STARTED","OFFSET_INSTALL_IDENTITY")
                    folder=Path(__file__).resolve().parent
                    candidate=runpy.run_path(str(folder/"p08-offset/offset-case.py"))
                    vod=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    frame=runpy.run_path(str(folder/"tv-ci-vod-codec.py"))
                    env=dict(globals())
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            require(callable(controls),"OFFSET_HELPER_NOT_STAGED")
                            if deadline-time.monotonic()<630:
                                print(abi,"P08_OFFSET","NOT_RUN_TIME")
                                return False
                            owned=candidate["Scope"](abi,30,"P08_OFFSET","1",True,True)
                            return candidate["run"](env,vod,MEDIA["MEDIA"],frame,controls,owned,
                                folder/"fixtures/synthetic-sidecar-intro.mp4",lambda p:stage("P08_OFFSET",p),
                                deadline=deadline-5)
                    except (OSError,ValueError,sp.SubprocessError) as failure:
                        code=str(failure)
                        if isinstance(failure,ValueError) and re.fullmatch(r"OFFSET_[A-Z_]{3,59}",code):
                            if code in {"OFFSET_SCOPE_NOT_RUN","OFFSET_ENVIRONMENT_NOT_RUN"} and not REPORT.load()["tests"][abi]["proof"].get("P08_OFFSET"):
                                print(abi,"P08_OFFSET",code)
                                return False
                            raise Stop(code) from None
                        raise Stop("OFFSET_EVIDENCE_CONTRACT_REFUSED") from None
                plan=(*plan,("P08_OFFSET",offset_only))
            if visual_followup or settings_subtitle or comments_storage:
                def comments():
                    remaining=deadline-time.monotonic()
                    # Actual v35 normal setup took roughly 130 s. Preserve
                    # the 95 s minimum playback window and reserve the
                    # separate last storage case plus existing cleanup.
                    quota=270 if settings_subtitle or comments_storage else 208
                    # The narrow successor reserves 540s active + 80s
                    # combined cleanup/overhead for the subsequent A05.
                    minimum=(quota+635 if comments_storage else
                             quota+320 if settings_subtitle else 214)
                    if remaining<minimum:
                        print(abi,"P09_COMMENTS","NOT_RUN_TIME")
                        return False
                    folder=Path(__file__).resolve().parent
                    load=lambda name:runpy.run_path(str(folder/name))
                    env=dict(globals())
                    if settings_subtitle or comments_storage:
                        known={"P09_NATURAL_E01_PLAYING_BASELINE"}
                        if comments_storage:
                            known.update(("P09_WIRE_NO_OLD_XML_AT_SAMPLE","P09_WIRE_OLD_XML_REQUESTED",
                                          "P09_WIRE_OLD_XML_COMPLETED"))
                            env["p09_compact_optical_diagnostic"]=True
                            env["p09_timed_comment_cues"]=True
                        env["p09_natural_note"]=lambda code:(
                            print(abi,"P09_COMMENTS",code) if code in known else None)
                    candidate=load("tv-ci-comment-catalog.py")
                    fixture=load("tv-ci-comment-fixture.py")
                    settings=load("tv-ci-comment-settings.py")
                    trial=load("tv-ci-comment-trial.py")
                    storage=load("tv-ci-source-storage.py")
                    vod=load("tv-ci-vod.py")
                    codec=load("tv-ci-vod-codec.py")
                    pin=load("tv-ci-format-pin.py")
                    try:
                        data=pin["load"](folder/"fixtures","H264")
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            return candidate["stock"](env,vod,MEDIA["MEDIA"],codec,controls,storage,fixture,settings,
                                      trial,data,lambda step:stage("P09_COMMENTS",step),
                                      deadline=min(deadline-8,time.monotonic()+quota),version=profile)
                    except (OSError,ValueError,sp.SubprocessError):
                        raise Stop("P09_SYNTHETIC_EVIDENCE_REFUSED") from None
                plan=(*plan,("P09_COMMENTS",comments))
            if local_replay or visual_followup or settings_subtitle or comments_storage:
                folder=Path(__file__).resolve().parent
                def replay():
                    if deadline-time.monotonic()<200:
                        print(abi,"L07_REPLAY","NOT_RUN_TIME")
                        return False
                    env=dict(globals())
                    player=runpy.run_path(str(folder/"tv-ci-live-replay.py"))
                    guide=runpy.run_path(str(folder/"tv-ci-live-guide.py"))
                    vod=runpy.run_path(str(folder/"tv-ci-vod.py"))
                    numeric=runpy.run_path(str(folder/"tv-ci-live-number.py"))
                    try:
                        with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                            return player["stock_run"](env,guide,vod,numeric,controls,lambda p:stage("L07_REPLAY",p),
                                    (root/"sample.mp4").read_bytes(),deadline=min(deadline-12,time.monotonic()+187),version=profile)
                    except (OSError,ValueError,sp.SubprocessError) as problem:
                        if str(problem)=="CATCHUP_NEAR_PROVIDER_MIDNIGHT_NOT_RUN":
                            print(abi,"L07_REPLAY","NOT_RUN_PROVIDER_DAY")
                            return False
                        raise Stop("L07_FIXTURE_OR_EVIDENCE_REFUSED") from None
                storage_case="A05_SOURCE_BACKUP" if comments_storage else "A05_A07_STORAGE"
                def storage():
                    enough=int(deadline-time.monotonic())-25
                    if enough<(605 if comments_storage else 240):
                        print(abi,storage_case,"NOT_RUN_TIME")
                        return False
                    env=dict(globals())
                    env["storage_cleanup_note"]=lambda code:print(abi,storage_case,"OBSERVATION",code)
                    candidate=runpy.run_path(str(folder/"tv-ci-source-storage.py"))
                    try:
                        if visual_followup or settings_subtitle or comments_storage:
                            with MEDIA["helper"](env,apk.parent,REPORT.who) as controls:
                                require(controls is not None,"STORAGE_EMPTY_EDITOR_NOT_STAGED")
                                env["storage_empty_editor"]=controls
                                if comments_storage:
                                    if deadline-time.monotonic()<621:
                                        print(abi,storage_case,"NOT_RUN_TIME")
                                        return False
                                    return candidate["run_a05"](env,root,lambda p:stage(storage_case,p),
                                                abi=abi,confirmed_isolated=True,seconds=540,deadline=deadline)
                                return candidate["run"](env,root,lambda p:stage(storage_case,p),
                                            abi=abi,confirmed_isolated=True,seconds=min(285,enough))
                        return candidate["run"](env,root,lambda p:stage(storage_case,p),
                                    abi=abi,confirmed_isolated=True,seconds=min(285,enough))
                    except (Stop,ValueError) as problem:
                        code=str(problem)
                        if code in {"STORAGE_PERMISSION_SURFACE_NOT_RUN","STORAGE_PERMISSION_TARGET_NOT_RUN",
                                    "STORAGE_PERMISSION_SWITCH_NOT_RUN",
                                    "STORAGE_A05_START_BUDGET_NOT_RUN"} and not REPORT.load()["tests"][abi]["proof"].get(storage_case):
                            print(abi,storage_case,code)
                            return False
                        raise Stop(code if re.fullmatch(r"STORAGE_[A-Z_]{4,56}",code) else "STORAGE_EVIDENCE_REFUSED") from None
                # Storage is last, so any granted permission is scoped to its
                # disposable package and removed by the immediate uninstall.
                plan=((*plan,(storage_case,storage)) if (visual_followup or settings_subtitle or comments_storage) else
                      (("L07_REPLAY",replay),(storage_case,storage)))
            if source_profile or normal_delivery:
                folder=Path(__file__).resolve().parent
                source_segment_deadline=None
                def source_switch():
                    nonlocal source_segment_deadline
                    adapter=runpy.run_path(str(folder/"source-handoff/profile-batch.py"))
                    now=time.monotonic()
                    source_segment_deadline=min(delivery_deadline,now+1120.)
                    cut=adapter["source_deadline"](now,source_segment_deadline)
                    if cut is None:
                        print(abi,"VOD_SOURCE_SWITCH","NOT_RUN_TIME")
                        return False
                    try:
                        return adapter["run_source"](dict(globals()),abi,expected,folder,
                            lambda p:stage("VOD_SOURCE_SWITCH",p),
                            lambda value:REPORT.source_settlement(abi,value),deadline=cut)
                    except (OSError,ValueError,sp.SubprocessError) as problem:
                        code=str(problem)
                        raise Stop(code if re.fullmatch(r"TV_ORDINARY_SOURCE_[A-Z0-9_]{3,56}",code)
                                   else "SOURCE_PROFILE_SWITCH_EVIDENCE_REFUSED") from None
                def source_backup():
                    nonlocal source_segment_deadline
                    if source_segment_deadline is None:
                        source_segment_deadline=min(delivery_deadline,time.monotonic()+1120.)
                    adapter=runpy.run_path(str(folder/"source-handoff/profile-batch.py"))
                    try:
                        return adapter["run_backup"](dict(globals()),root,apk,REPORT.who,abi,
                            lambda p:stage("A05_SOURCE_BACKUP",p),deadline=source_segment_deadline)
                    except (Stop,ValueError,OSError,sp.SubprocessError) as problem:
                        code=str(problem)
                        if code in {"STORAGE_PERMISSION_SURFACE_NOT_RUN","STORAGE_PERMISSION_TARGET_NOT_RUN",
                                    "STORAGE_PERMISSION_SWITCH_NOT_RUN","STORAGE_A05_START_BUDGET_NOT_RUN"} and not REPORT.load()["tests"][abi]["proof"].get("A05_SOURCE_BACKUP"):
                            print(abi,"A05_SOURCE_BACKUP",code)
                            return False
                        # Map only this runner's fixed ordinary transport or
                        # launch labels. Never emit an unexpected exception.
                        ordinary_failure={"ADB_SHELL_TIMEOUT":"STORAGE_A05_ADB_SHELL_TIMEOUT",
                                          "ADB_SHELL_EXEC":"STORAGE_A05_ADB_SHELL_EXEC",
                                          "HOME_START":"STORAGE_A05_HOME_START_REFUSED",
                                          "HOME_FOCUS":"STORAGE_A05_HOME_FOCUS_REFUSED",
                                          "HOME_RESUME":"STORAGE_A05_HOME_RESUME_REFUSED",
                                          "APP_PROCESS":"STORAGE_A05_HOME_PID_REFUSED"}
                        if isinstance(problem,Stop):
                            if re.fullmatch(r"ADB_SHELL_RC-?[0-9]{1,3}",code):
                                raise Stop("STORAGE_A05_ADB_SHELL_EXIT_REFUSED") from None
                            if code in ordinary_failure:
                                raise Stop(ordinary_failure[code]) from None
                        raise Stop(code if re.fullmatch(r"(?:STORAGE|TV_ORDINARY_SOURCE)_[A-Z0-9_]{3,56}",code)
                                   else "SOURCE_PROFILE_BACKUP_EVIDENCE_REFUSED") from None
                plan=(*(plan if normal_delivery else base[:1]),("VOD_SOURCE_SWITCH",source_switch),("A05_SOURCE_BACKUP",source_backup))
            order=CI["case_order"](profile)
            if isolated_tv:
                by_case=dict(plan)
                require(len(by_case)==len(plan) and set(order)<=set(by_case)
                        and (followup or set(by_case)==set(order)),"RECEIPT_LANE_MISMATCH")
                plan=tuple((label,by_case[label]) for label in order)
            require(tuple(label for label, _ in plan) == order, "RECEIPT_LANE_MISMATCH")
            print(abi, "TV_REGRESSION_ONLY Xray save/check/runtime NOT_RUN")
        else:
            plan = (*base, ("B01-B08", lambda: draft_suite(abi)),
                    ("C01-C02", lambda: qr_suite(abi)),
                    ("D08", lambda: media_suite(abi, root, False)),
                    ("D07", lambda: direct_live_suite(abi, root, apk.parent)),
                    ("D09", lambda: media_suite(abi, root, True, route=True)))
        if profile==CI["SOURCE_RETURN_VERSION"]:
            require(tuple(label for label,_ in plan)==CI["SOURCE_RETURN_CASES"],"SOURCE_RETURN_UNEXPECTED_PLAN")
        if profile==CI["SOURCE_PROFILE_VERSION"]:
            require(tuple(label for label,_ in plan)==CI["SOURCE_PROFILE_CASES"],"SOURCE_PROFILE_UNEXPECTED_PLAN")
        if profile==CI["NORMAL_DELIVERY_VERSION"]:
            require(tuple(label for label,_ in plan)==CI["NORMAL_DELIVERY_CASES"],"NORMAL_DELIVERY_UNEXPECTED_PLAN")
        for label, task in plan:
            result = "VERIFIED"
            if REPORT is not None:
                REPORT.case(abi, label, "STARTED")
            if profile in (*CI["FULL_ARM64_TV_VERSIONS"], CI["POST_SWEEP_VERSION"], CI["SOURCE_RETURN_VERSION"], CI["SOURCE_PROFILE_VERSION"], CI["RETURN_WITNESS_VERSION"], CI["STOCK_REMOTE_VERSION"], CI["NAVIGATION_VERSION"], CI["COVERAGE_VERSION"],CI["PAGING_VERSION"],CI["NATURAL_VERSION"],CI["AV1_AB_VERSION"],CI["STOCK_DETAIL_VERSION"],CI["AV1_CONTROL_VERSION"],CI["CONTINUITY_VERSION"],CI["FORMAT_EVIDENCE_VERSION"],CI["LOCAL_REPLAY_VERSION"],CI["VISUAL_FOLLOWUP_VERSION"],CI["SETTINGS_SUBTITLE_VERSION"],CI["COMMENTS_STORAGE_VERSION"],CI["PLAYBACK_PROOF_VERSION"],CI["SUBTITLE_OFFSET_VERSION"],CI["EXTERNAL_SEARCH_VERSION"],CI["EXTERNAL_SEARCH_TAIL_VERSION"],CI["EXTERNAL_RECENT_VERSION"],CI["P10_ONLY_VERSION"],CI["P10_RETURNS_VERSION"],CI["A06_SETTINGS_VERSION"],CI["A06_UA_VERSION"],CI["A06_UA_OUTBOUND_VERSION"],CI["V02_FILTERS_VERSION"],CI["V06_PROFILES_VERSION"],CI["V10_SKIP_AUTO_VERSION"],CI["V10_SKIP_MANUAL_VERSION"],CI["V10_PLAYBACK_TAIL_VERSION"],CI["V10_OWNED_CONTROLS_VERSION"]):
                print(abi,"TV_ACCEPTANCE_CASE_START",label)
            reserved_deadline=delivery_deadline if profile==CI["NORMAL_DELIVERY_VERSION"] and label in CI["SOURCE_PROFILE_CASES"][1:] else deadline if regression is not None else 0
            if isolated_tv and label not in ("A02", "A03-A07") and (
                    reserved_deadline-time.monotonic()<36 or profile==CI["A06_SETTINGS_VERSION"] and deadline-time.monotonic()<480
                    or profile==CI["A06_UA_VERSION"] and deadline-time.monotonic()<690
                    or profile==CI["A06_UA_OUTBOUND_VERSION"] and deadline-time.monotonic()<715
                    or profile==CI["P07_DEDICATED_VERSION"] and deadline-time.monotonic()<245
                    or profile==CI["P07_OWNED_FOREGROUND_VERSION"] and deadline-time.monotonic()<445
                    or profile==CI["A06_INCOGNITO_VERSION"] and deadline-time.monotonic()<845
                    or profile==CI["A06_CARD_LAYOUT_VERSION"] and deadline-time.monotonic()<900
                    or profile==CI["A06_CATEGORY_SIZE_VERSION"] and deadline-time.monotonic()<910
                    or profile==CI["A06_WALL_VERSION"] and deadline-time.monotonic()<530
                    or profile==CI["A08_MODULE_VERSION"] and deadline-time.monotonic()<440
                    or profile==CI["N04_SUSTAINED_VERSION"] and deadline-time.monotonic()<515
                    or profile==CI["V02_FILTERS_VERSION"] and deadline-time.monotonic()<850
                    or profile==CI["V06_PROFILES_VERSION"] and deadline-time.monotonic()<985
                    or profile==CI["V10_SKIP_AUTO_VERSION"] and deadline-time.monotonic()<385
                    or profile==CI["V10_SKIP_MANUAL_VERSION"] and deadline-time.monotonic()<475
                    or profile==CI["V10_PLAYBACK_TAIL_VERSION"] and deadline-time.monotonic()<625
                    or profile==CI["V10_OWNED_CONTROLS_VERSION"] and deadline-time.monotonic()<{"V10_SKIP_MANUAL":475,"V10_EPISODE_REDRAW":650}[label]
                    or profile in (CI["EXTERNAL_SEARCH_VERSION"],CI["EXTERNAL_SEARCH_TAIL_VERSION"],CI["EXTERNAL_RECENT_VERSION"],CI["P10_ONLY_VERSION"],CI["P10_RETURNS_VERSION"])
                    and not external_cases["admit_before_reset"](label,deadline,p10_only=profile in (CI["P10_ONLY_VERSION"],CI["P10_RETURNS_VERSION"]))):
                REPORT.case(abi, label, "NOT_RUN")
                print(abi, "TV_REGRESSION_CASE", label, "NOT_RUN")
                failed.append(label)
                continue
            prior_anr = ""
            try:
                if isolated_tv:
                    prior_anr = shell("dumpsys", "activity", "lastanr")
                if label == "D09":
                    # The initial install was accepted only after confirming the
                    # package was absent and reading its exact SHA on this isolated
                    # disposable AVD. Do not reuse partial B03/D07 test state.
                    require("Success" in adb("uninstall", PKG), "FIXTURE_UNINSTALL_FAILED")
                    owned = False
                    install_app()
                    owned = True
                    print(abi, "D09 verified fresh test installation")
                    start()
                elif isolated_tv and label not in ("A02", "A03-A07"):
                    if profile in (CI["EXTERNAL_SEARCH_VERSION"],CI["EXTERNAL_SEARCH_TAIL_VERSION"],CI["EXTERNAL_RECENT_VERSION"],CI["P10_ONLY_VERSION"],CI["P10_RETURNS_VERSION"]):
                        external_cases["fresh_home"](dict(globals()),deadline-5)
                    else:
                        require(shell("pm","clear",PKG,timeout=15)=="Success","TV_ACCEPTANCE_PROFILE_RESET_FAILED")
                        start()
                elif label not in ("A02", "A03-A07"):
                    clean_activity()
                outcome = task()
                if ((profile==CI["SOURCE_RETURN_VERSION"] and label in CI["SOURCE_RETURN_STEPS"]) or (profile in (CI["SOURCE_PROFILE_VERSION"],CI["NORMAL_DELIVERY_VERSION"]) and label=="VOD_SOURCE_SWITCH")) and outcome is not True:
                    failed.append(label)
                    result = "NOT_RUN"
                if regression is not None and label in ("MEDIA_HLS", "MEDIA_DASH", "MKV_TRANSPORT", "MKV_VISUAL", "VOD_DETAIL", "V06_HISTORY", "V06_KEEP", "P03_ENGINE", "L06_GUIDE", "N01_EXTERNAL", "L05_NUMBER", "P07_SEEK", "V02_CATEGORY", *CI["NATURAL_CASES"][1:], *CI["AV1_AB_CASES"][1:], *CI["STOCK_DETAIL_CASES"][1:], *CI["AV1_CONTROL_CASES"][1:], *CI["CONTINUITY_CASES"], *CI["FORMAT_EVIDENCE_CASES"], *CI["LOCAL_REPLAY_CASES"], *CI["VISUAL_FOLLOWUP_CASES"], *CI["SETTINGS_SUBTITLE_CASES"], *CI["COMMENTS_STORAGE_CASES"], *CI["PLAYBACK_PROOF_CASES"],*CI["SUBTITLE_OFFSET_CASES"],*CI["EXTERNAL_SEARCH_CASES"],*CI["EXTERNAL_SEARCH_TAIL_CASES"], *CI["EXTERNAL_RECENT_CASES"],*CI["P10_ONLY_CASES"],*CI["A06_SETTINGS_CASES"],*CI["A06_UA_CASES"],*CI["A06_UA_OUTBOUND_CASES"],*CI["A06_INCOGNITO_CASES"],*CI["A06_WALL_CASES"],*CI["A06_CARD_LAYOUT_CASES"], *CI["A06_CATEGORY_SIZE_CASES"], *CI["A08_MODULE_CASES"],*CI["N04_SUSTAINED_CASES"],*CI["V02_FILTERS_CASES"],*CI["V06_PROFILES_CASES"],*CI["V10_SKIP_AUTO_CASES"],*CI["V10_SKIP_MANUAL_CASES"], *CI["V10_PLAYBACK_TAIL_CASES"], *CI["V10_OWNED_CONTROLS_CASES"], *CI["COVERAGE_CASES"][1:], *CI["LIFECYCLE_CASES"][1:]) and outcome is not True:
                    failed.append(label)
                    result = "NOT_RUN"
                    print(abi, label, "NOT_RUN no completed preference evidence" if label in (*CI["A06_SETTINGS_CASES"],*CI["A06_UA_CASES"],*CI["A06_UA_OUTBOUND_CASES"],*CI["A06_INCOGNITO_CASES"],*CI["A06_WALL_CASES"],*CI["A06_CARD_LAYOUT_CASES"],*CI["A06_CATEGORY_SIZE_CASES"])
                          else "NOT_RUN no completed playback control evidence")
            except (Stop, ET.ParseError, OSError) as failure:
                print(abi, label, "INCOMPLETE", failure if isinstance(failure, Stop) else type(failure).__name__)
                failed.append(label)
                result = "ASSERTION_NOT_MET"
            crash = adb("logcat", "-d", "-b", "crash")
            anr = shell("dumpsys", "activity", "lastanr")
            failure = failure_codes(crash, "" if isolated_tv and anr == prior_anr else anr)
            if failure:
                print(abi, label, "FAIL", *failure, "raw logs withheld")
                failed.append(label)
                adb("logcat", "-b", "crash", "-c")
                result = "APP_CRASH_OR_ANR"
            if REPORT is not None:
                REPORT.case(abi, label, result)
            if regression is not None:
                print(abi, "TV_REGRESSION_CASE", label, result)
        print(abi, "NOT_RUN real sources, real Xray routes, LAN phone submission, "
              "long playback, physical TV/network standby, real sound, B01 full DPAD traversal, "
              "full channel/time-shift and manual route toggle")
    finally:
        # Only this run's hash-verified package, on the newly provisioned isolated AVD.
        if owned:
            require("Success" in adb("uninstall", PKG), "TEST_UNINSTALL_FAILED")
    return failed


def observe_stock_hls_picture(env, reader, eligible, *, pin, deadline):
    source=Path(__file__).resolve().parent / "hls-picture/stock-camera.py"
    return runpy.run_path(str(source))["observe"](env,reader,eligible,pin=pin,deadline=deadline,
             exe=Path(os.environ["ANDROID_HOME"]) / "platform-tools/adb",clock=time.monotonic,sleep=time.sleep)


def run_media_case(abi, pair, assets, family, deadline, *, tracks_only=False, visual=None, transport_only=False, record=True, cue_catalog=False, hls_picture=None, adaptive_exit=None, mkv_exit=None):
    require(hls_picture is None or (record and family=="HLS" and REPORT.load()["v"]==CI["HLS_PICTURE_VERSION"]),
            "HLS_PICTURE_TEST_SCOPE")
    require(adaptive_exit is None or (record and family in ("HLS","DASH")
            and hls_picture is None and REPORT.load()["v"]==CI["ADAPTIVE_RELEASE_VERSION"]),
            "ADAPTIVE_EXIT_SCOPE")
    require(mkv_exit is None or (record and family=="MKV" and transport_only and not tracks_only
            and adaptive_exit is None and hls_picture is None and REPORT.load()["v"]==CI["MKV_OWNED_CONTROL_VERSION"]),
            "MKV_EXIT_SCOPE")
    env=dict(globals())
    prefix="MEDIA_"+family
    if visual is None:
        visual=tracks_only and REPORT.load()["v"]==CI["MKV_VISUAL_VERSION"]
    if assets is None or deadline-time.monotonic()<(210 if family=="MKV" else 122 if adaptive_exit is not None else 90):
        skipped = "NOT_RUN_INPUTS" if assets is None else "NOT_RUN_TIME"
        if record:
            REPORT.observe(abi, prefix+"_SKIP", skipped)
        print(abi, prefix, skipped)
        return False
    limit=min(deadline,time.monotonic()+(200 if family=="MKV" else 112 if adaptive_exit is not None else 85))
    def remaining():
        budget=limit-time.monotonic()
        require(budget>=1,"MEDIA_TIME_WINDOW")
        return budget
    def scoped_shell(*args,timeout=20,check=True):
        return shell(*args,timeout=min(timeout,remaining()),check=check)
    def scoped_wait(fn,label,seconds=20):
        return wait(fn,label,min(seconds,remaining()))
    def foreground():
        return any("mCurrentFocus=" in line and PKG + "/" in line and
                   re.search(r"/[^ ]*\.activity\.VideoActivity(?:[ }]|$)", line)
                   for line in scoped_shell("dumpsys", "window").splitlines())
    env.update(shell=scoped_shell, wait=scoped_wait, foreground=foreground, cleanup_shell=shell, remaining=remaining)
    def report(kind, field, value):
        if record and (field in CI["MEDIA_PHASES"] or field in CI["MEDIA_CONTROLS"] or field in CI["MKV_TRANSPORT"]
                       or (tracks_only and field in CI["MKV_TRACK_STEPS"]) or
                       (visual and field in CI["MKV_CUE_STEPS"])
               or (hls_picture is not None and field=="PICTURE_PAIR")
               or ((adaptive_exit is not None or mkv_exit is not None) and field=="BACK_RELEASE")):
            # Keep the broad-media receipt vocabulary. The precise finite
            # position reason is still printed; the HLS-only lane stores it.
            receipt_value = ("POSITION_NOT_CONFIRMED" if field == "POSITION"
                             and REPORT.load()["v"] in (CI["MEDIA_VERSION"], *CI["MEDIA_TRANSPORT_VERSIONS"], *CI["MKV_VERSIONS"])
                             and value in CI["HLS_PUBLICATION_OUTCOMES"] else value)
            REPORT.observe(abi,prefix+"_"+field,receipt_value)
        print(abi,"MEDIA",kind,field,value)
    if hls_picture is not None:
        env["hls_picture"]=lambda reader,hit:observe_stock_hls_picture(
            env,reader,hit,pin=hls_picture,deadline=limit)
    if adaptive_exit is not None:
        tool=runpy.run_path(str(Path(__file__).resolve().parent/"adaptive-release/adaptive-release.py"))
        release=tool["Probe"](env,limit,now=time.monotonic,nap=time.sleep)
        env["adaptive_seed"]=lambda:release.normal_home(adaptive_exit)
        env["adaptive_release"]=release.back
        env["adaptive_codes"]=tool["RESULTS"]
    if mkv_exit is not None:
        src=Path(__file__).resolve().parent
        tools=runpy.run_path(str(src/"mkv-controls/tail.py"))
        probe=tools["A"]["Probe"](env,limit,now=time.monotonic,nap=time.sleep)
        tail=tools["Tail"](probe,shell)
        env.update(adaptive_seed=lambda:probe.normal_home(mkv_exit),adaptive_codes=tools["A"]["RESULTS"],
                   foreground=tail.foreground, mkv_release=tail.back, mkv_release_codes=tools["RESULTS"])
    with contextlib.ExitStack() as stack:
        controls=None
        # The dual-ABI trial enters TV's normal fullscreen Center path;
        # archived generic lanes continue to require global key routing.
        transport_dpad=transport_only and (not record or mkv_exit is not None)
        if family=="MKV" and (not transport_only or transport_dpad):
            try:
                controls=stack.enter_context(MEDIA["helper"](env,pair,REPORT.who))
                if mkv_exit is not None and controls is not None:
                    companion=controls
                    def controls(mode,*,timeout=13):
                        if mode not in ("FULL","OWNED_FULLSCREEN") or not tail.foreground():
                            return MEDIA["ControlEvidence"](False,"TARGET_CHANGED")
                        result=companion(mode,timeout=timeout)
                        return result if tail.foreground() else MEDIA["ControlEvidence"](False,"TARGET_CHANGED")
            except (Stop,OSError,ValueError):
                print(abi,"MEDIA MKV HELPER NOT_RUN")
        try:
            answer=MEDIA["one"](env,family,assets[family],MEDIA["loopback"],controls,report,
                                time.sleep,time.monotonic,tracks_only=tracks_only,visual=visual,transport_only=transport_only,
                                transport_dpad=transport_dpad)
        except ValueError:
            raise Stop("MEDIA_ASSERTION_NOT_MET") from None
        if visual:
            cue = (CUE["run"](env,MEDIA["loopback"],controls,lambda field,value:report(family,field,value),
                              time.sleep,time.monotonic,explain=lambda reason:report(family,"CUE_GATE",reason),
                              catalog=cue_catalog)
                   if answer and controls is not None else None)
            report(family,"SUBTITLE_CUE","VERIFIED" if cue else "NOT_RUN" if cue is None else "ASSERTION_NOT_MET")
            if answer and not cue:
                require(False,"MEDIA_CUE_NOT_WITNESSED")
        if answer is None:  # Playback still has its own positive evidence.
            return False
        require(answer,"MEDIA_CONTROL_NOT_WITNESSED")
    return True


def media_batch(abi, apk, pin, assets, deadline, *, mode="synthetic-media"):
    # Intentionally separate from batch(): no feature or native diagnostics can
    # enter this call graph, even when a media case fails or needs cleanup.
    require((abi,) == CI["MEDIA_ABIS"] and REPORT is not None and
            check_mode(REPORT, mode)["phase"] == "ANDROID_READY",
            "ANDROID_RECEIPT_INCOMPLETE")
    REPORT.install(abi, "STARTED")
    package_info(abi, apk, pin)
    try:
        REPORT.install(abi, "VERIFIED")
        REPORT.case(abi, "MEDIA_HOME", "STARTED")
        try:
            start()  # one cold start/focus check, not the legacy resume/settings suite
        except (Stop, OSError):
            REPORT.case(abi, "MEDIA_HOME", "ASSERTION_NOT_MET")
            return ["MEDIA_HOME"]
        REPORT.case(abi, "MEDIA_HOME", "VERIFIED")
        failed = []
        for case in CI["case_order"](CI["version_for_mode"](mode))[1:]:
            family = case.removeprefix("MEDIA_")
            REPORT.case(abi, case, "STARTED")
            try:
                owned_mkv=mode==LANES["MKV_MODE"] and REPORT.load()["v"]==CI["MKV_OWNED_CONTROL_VERSION"]
                ok = run_media_case(abi, apk.parent, assets, family, deadline,
                                    tracks_only=mode==LANES["MKV_MODE"] and not owned_mkv,
                                    transport_only=owned_mkv,mkv_exit=pin if owned_mkv else None,
                                    hls_picture=pin if mode=="synthetic-hls" else None,
                                    adaptive_exit=pin if mode=="synthetic-media"
                                        and REPORT.load()["v"]==CI["ADAPTIVE_RELEASE_VERSION"]
                                        and family in ("HLS","DASH") else None)
                result = "VERIFIED" if ok else "NOT_RUN"
            except (Stop, OSError, ValueError):
                print(abi, case, "ASSERTION_NOT_MET")
                result = "ASSERTION_NOT_MET"
            REPORT.case(abi, case, result)
            if result != "VERIFIED":
                failed.append(case)
        return failed
    finally:
        require("Success" in adb("uninstall", PKG), "TEST_UNINSTALL_FAILED")


def attest_media_checkout(assets, *, mkv_only=False):
    runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-pinned-media.py")))["attest_staged"](assets,mkv_only=mkv_only)


def stop_media_runner(proc):
    """Clean only this private ADB server and the child spawned by this run."""
    emulator_stopped = True
    adb_stopped = False
    try:
        if proc is not None and proc.poll() is None:
            try:
                adb("emu", "kill", timeout=10, check=False)
            except (Stop, OSError):
                pass  # A lost ADB connection cannot prevent owned-child teardown.
            try:
                proc.wait(timeout=18)
            except sp.TimeoutExpired:
                try:
                    proc.terminate()
                except ProcessLookupError:
                    pass
                try:
                    proc.wait(timeout=10)
                except sp.TimeoutExpired:
                    try:
                        proc.kill()
                    except ProcessLookupError:
                        pass
                    proc.wait(timeout=4)
    except (OSError, sp.TimeoutExpired):
        emulator_stopped = False
    finally:
        try:
            adb_stopped = adb("kill-server", timeout=6, check=False).returncode == 0
        except (Stop, OSError):
            pass
    return emulator_stopped and adb_stopped


def native_probe_mode(mode, report, project):
    # The private systemd child does not inherit GitHub's process environment.
    # Its identity was already verified from explicit --ci-* arguments above.
    return mode=="full" and report is not None and LANES["xray_probe"](project)


def isolated(root, sdk, pair, *, mode="full"):
    require(mode in MODES, "TV_TEST_MODE_REQUIRED")
    media = mode in MEDIA_MODES
    # Read the existing explicit, path-filtered doorbell. Only the first
    # hosted full-builder attempt may enter the alternate diagnostic batch.
    project=Path(__file__).resolve().parents[2]
    native=native_probe_mode(mode,REPORT,project)
    regression=tv_regression_mode(mode)
    if regression:
        require(not native and REPORT is not None and REPORT.who["attempt"]=="1" and
                check_mode(REPORT, mode)["phase"] == "AVD_READY", "AVD_NOT_PREPARED")
    if native:
        require(REPORT.who["attempt"]=="1","XRAY_CALL_PROBE_SCOPE")
        xray=runpy.run_path(str(XRAY_TEST / "call-probe/probe-runner.py"))
    profile=REPORT.load()["v"] if regression else None
    depot_typed=profile in (CI["LIVE_TYPED_DEPOT_VERSION"],CI["LIVE_DEPOT_COLD_VERSION"])
    live_import=depot_typed or profile in (CI["LIVE_IMPORT_VERSION"],CI["LIVE_M3U_VERSION"],CI["LIVE_SOURCE_RECOVERY_VERSION"],CI["LIVE_EXISTING_EDIT_VERSION"])
    home_apps=profile==CI["A03_HOME_APPS_VERSION"]
    home_launch_intent=profile==CI["A03_LAUNCH_INTENT_VERSION"]
    home_task=home_apps or home_launch_intent or profile==CI["A03_HOME_TASK_VERSION"]
    n02_tls_rejection=profile==CI["N02_TLS_REJECTION_VERSION"]
    prefs_only=profile in (CI["A06_SETTINGS_VERSION"],CI["A06_UA_VERSION"],CI["A06_UA_OUTBOUND_VERSION"],CI["A06_INCOGNITO_VERSION"],CI["A06_WALL_VERSION"],CI["A06_CARD_LAYOUT_VERSION"],CI["A06_CATEGORY_SIZE_VERSION"],CI["A08_MODULE_VERSION"],CI["N04_SUSTAINED_VERSION"])
    filters_only=profile==CI["V02_FILTERS_VERSION"]
    profiles_only=profile in (CI["V06_PROFILES_VERSION"],CI["V10_SKIP_AUTO_VERSION"],CI["V10_SKIP_MANUAL_VERSION"],CI["V10_PLAYBACK_TAIL_VERSION"],CI["V10_OWNED_CONTROLS_VERSION"])
    a07_recovery=profile==CI["A07_RECOVERY_TAIL_VERSION"]
    a07_local=profile in (CI["A07_LOCAL_VERSION"],CI["A07_DIRECT_FILE_VERSION"],CI["A07_DIRECT_GRANTED_VERSION"],CI["A07_COMPACT_FILE_VERSION"])
    a06_cache=profile==CI["A06_CACHE_VERSION"]
    guide_late_only=profile==CI["GUIDE_LATE_ONLY_VERSION"]
    guide_same_station=profile==CI["GUIDE_SAME_STATION_VERSION"]
    guide_lifetime=profile==CI["GUIDE_LIFETIME_VERSION"]
    guide_logo_render=profile==CI["GUIDE_LOGO_RENDER_VERSION"]
    replay_edges=profile==CI["REPLAY_EDGES_VERSION"]
    v09_search_retry=profile==CI["V09_PLAYABLE_RETRY_VERSION"]

    v09_detail_tail=profile in (CI["V09_DETAIL_TAIL_VERSION"], CI["V09_FIRST_WATCH_VERSION"], CI["V09_FINITE_DETAIL_VERSION"], CI["V09_METADATA_ONLY_VERSION"])
    a05_hist_remove=profile==CI["A05_HIST_REMOVE_VERSION"]

    a05_edit_return=profile in (CI["A05_EDIT_RETURN_VERSION"],CI["A05_VALID_EDIT_VERSION"])
    p04_plain_rtmp=profile==CI["P04_PLAIN_RTMP_VERSION"]
    a04_single_delete=profile==CI["A04_HISTORY_SINGLE_DELETE_VERSION"]
    home_history_view=a04_single_delete or profile==CI["HOME_HISTORY_VIEW_VERSION"]
    p06_audio_focus=profile==CI["P06_AUDIO_FOCUS_VERSION"]
    p09_management=profile==CI["P09_MANAGEMENT_VERSION"]
    v04_tail=profile==CI["V04_VOD_LINES_TAIL_VERSION"]
    v04_lines=v04_tail or profile==CI["V04_VOD_LINES_VERSION"]
    p05_exit_tail=profile==CI["P05_ASPECT_EXIT_VERSION"]
    p06_view_audio=profile==CI["P06_VIEW_AUDIO_VERSION"]
    p06_track_pick=profile==CI["P06_TRACK_PICK_VERSION"]
    p03_render_switch=profile==CI["P03_RENDER_SWITCH_VERSION"]
    p05_aspect_cold=profile==CI["P05_ASPECT_COLD_VERSION"]
    p05_aspect=p05_aspect_cold or p03_render_switch or p05_exit_tail or p06_track_pick or p06_view_audio or profile==CI["P05_ASPECT_VERSION"]
    p05_visual=p05_aspect or profile==CI["P05_OWNED_VISUAL_VERSION"]
    p08_dual=profile==CI["P08_DUAL_TRACKS_VERSION"]
    p07_timebar=profile==CI["P07_FOCUSED_TIMEBAR_VERSION"]
    p07_dedicated=profile in (CI["P07_DEDICATED_VERSION"],CI["P07_OWNED_FOREGROUND_VERSION"])
    l05_keep=profile==CI["L05_CHANNEL_KEEP_VERSION"]
    l05_tail=l05_keep or profile==CI["L05_CHANNEL_TAIL_VERSION"]
    l05_channel=l05_tail or profile==CI["L05_CHANNEL_VERSION"]
    local_sources=p04_plain_rtmp or a05_edit_return or a05_hist_remove or v09_detail_tail or v09_search_retry or a07_recovery or a07_local or a06_cache or p09_management or v04_lines or l05_channel or p06_audio_focus or p05_visual or p08_dual or p07_timebar or p07_dedicated or home_history_view or guide_late_only or guide_same_station or guide_lifetime or guide_logo_render or replay_edges or profile in (CI["LOCAL_SOURCES_VERSION"],CI["LOCAL_LINES_VERSION"],CI["V06_PROFILES_VERSION"],CI["V10_SKIP_AUTO_VERSION"],CI["V10_SKIP_MANUAL_VERSION"],CI["V10_PLAYBACK_TAIL_VERSION"],CI["V10_OWNED_CONTROLS_VERSION"])
    _,work_seconds=hosted_limits("isolated",mode,profile)
    deadline = time.monotonic() + work_seconds
    probe()
    sdk_tools(root, sdk)
    if media:
        require(REPORT is not None and check_mode(REPORT, mode)["phase"] == "AVD_READY",
                "AVD_NOT_PREPARED")
        media_file, media_pin = media_apk(pair, REPORT.who, hls_only=mode == "synthetic-hls")
        try:
            options = ({"mkv_only": True} if mode==LANES["MKV_MODE"] else
                       {"hls_only": True} if mode=="synthetic-hls" else {})
            assets = MEDIA_ASSETS["load_assets"](root.parent / "tv-synth-media", REPORT.who, **options)
            if mode==LANES["MKV_MODE"]:
                attest_media_checkout(assets,mkv_only=True)
            elif mode=="synthetic-media":
                attest_media_checkout(assets)
        except (OSError, ValueError, ET.ParseError):
            raise Stop("MEDIA_FIXTURES_NOT_STAGED") from None
    elif a05_hist_remove or v09_detail_tail or v09_search_retry or home_task or live_import or prefs_only or filters_only or n02_tls_rejection or p07_dedicated:
        try:
            local_stage=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-local-sources-stage.py")))
            local_apk,local_pin=local_stage["verify"](CI,pair,REPORT.who,stock_only=True)
        except (OSError,ValueError):
            raise Stop("APK_INPUT_REFUSED") from None
    elif local_sources:
        try:
            local_stage=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-local-sources-stage.py")))
            local_apk,local_pin=local_stage["verify"](CI,pair,REPORT.who)
        except (OSError,ValueError):
            raise Stop("APK_INPUT_REFUSED") from None
    else:
        try:
            pins = CI["signed_pair"](pair, REPORT.who) if REPORT is not None else None
            if native:helper,helper_pin=xray["artifact"](CI,pair,REPORT.who)
            if regression:
                assets = regression_assets()
        except (OSError, ValueError):
            raise Stop("APK_INPUT_REFUSED") from None
        for abi in ABIS:
            file = pair / (abi + ".apk")
            require(file.is_file() and not file.is_symlink(), "MISSING_" + abi)
    if p04_plain_rtmp:
        try:
            p04=runpy.run_path(str(Path(__file__).resolve().parent/"p04-plain-rtmp/hosted.py"))
            p04_input=p04["staged"](CI,pair,REPORT.who,local_pin)
        except (OSError,ValueError):
            raise Stop("P04_RTMP_STAGE_REFUSED") from None
    if a05_edit_return:
        try:
            edits=runpy.run_path(str(Path(__file__).resolve().parent/"a05-edit-rollback/hosted.py"))
            edit_input=edits["staged"](CI,pair,REPORT.who,local_pin)
        except (OSError,ValueError):
            raise Stop("A05_EDIT_STAGE_REFUSED") from None
    emulator = sdk / "emulator/emulator"
    call("KVM_ACCEL", emulator, "-accel-check")
    acceptance = profile in CI["ARM64_TV_VERSIONS"]
    if p07_timebar:
        preview_root=Path(__file__).resolve().parent
        preview=runpy.run_path(str(preview_root/"p07-focused/hosted-timebar.py"))
        try:
            preview_input=preview["staged"](CI,pair,REPORT.who,local_pin,preview_root)
        except (OSError,ValueError,sp.SubprocessError):
            raise Stop("P07_TIMEBAR_STAGE_REFUSED") from None
    if p08_dual:
        dual_root=Path(__file__).resolve().parent
        dual=runpy.run_path(str(dual_root/"p08-dual/hosted.py"))
        try:
            dual_input=dual["staged"](CI,pair,REPORT.who,local_pin,dual_root)
        except (OSError,ValueError,sp.SubprocessError):
            raise Stop("DUAL_STAGE_REFUSED") from None
    if p09_management:
        comments_base=Path(__file__).resolve().parent
        try:
            comments=runpy.run_path(str(comments_base/"p09-management/hosted.py"))
            comments_input=comments["staged"](CI,pair,REPORT.who,local_pin,comments_base)
        except (OSError,ValueError,sp.SubprocessError) as exc:
            code=str(exc)
            raise Stop(code if re.fullmatch(r"P09_MGMT_[A-Z0-9_]{1,72}",code) else "P09_MGMT_STAGE_REFUSED") from None
    if v04_lines:
        media_source=Path(__file__).resolve().parent
        try:
            lines=runpy.run_path(str(media_source/"v04-vod-lines/hosted-wrapper.py"))["load"](media_source,tail=v04_tail)
            lines_input=lines["staged"](CI,pair,REPORT.who,local_pin,media_source)
        except (OSError,ValueError,sp.SubprocessError) as exc:
            code=str(exc)
            raise Stop(code if re.fullmatch(r"V04_[A-Z0-9_]{1,72}",code) else "V04_STAGE_REFUSED") from None
    if p05_visual:
        media_source=Path(__file__).resolve().parent
        try:
            visual=(runpy.run_path(str(media_source/"p05-aspect-cold/hosted.py"))["load"](media_source)
                    if p05_aspect_cold else runpy.run_path(str(media_source/"p03-render-switch/hosted.py"))["load"](media_source)
                    if p03_render_switch else runpy.run_path(str(media_source/"p06-track-pick/hosted_view.py"))["load"](media_source)
                    if p06_view_audio else runpy.run_path(str(media_source/"p06-track-pick/hosted_audio.py"))["load"](media_source)
                    if p06_track_pick else runpy.run_path(str(media_source/"p05-aspect-exit/hosted_exit.py"))["load"](media_source)
                    if p05_exit_tail else runpy.run_path(str(media_source/"p05-tv-aspect/hosted-aspect.py"))["load"](media_source)
                    if p05_aspect else runpy.run_path(str(media_source/"p05-visual/hosted.py")))
            visual_input=visual["staged"](CI,pair,REPORT.who,local_pin,media_source)
        except (OSError,ValueError,sp.SubprocessError) as exc:
            code=str(exc)
            raise Stop(code if re.fullmatch(r"P05_[A-Z0-9_]{1,72}",code) else "P05_STAGE_REFUSED") from None
    if l05_channel or p06_audio_focus:
        media_source=Path(__file__).resolve().parent
        lane_folder="l05-channel" if l05_channel else "p06-audio-focus"
        channel=runpy.run_path(str(media_source/lane_folder/"hosted.py"))
        try:
            channel_input=channel["staged"](CI,pair,REPORT.who,local_pin)
        except (OSError,ValueError):
            raise Stop("APK_INPUT_REFUSED") from None
    if home_task or live_import or prefs_only or filters_only or n02_tls_rejection:
        # Import and the TLS case own their fixtures; preferences need no media.
        pass
    elif not media and not native and not local_sources:
        make_clip(root)
        if not acceptance:
            adb("start-server")
    proc = None
    failures = []
    try:
        if media or native or acceptance:
            # Starting can time out after actually spawning the daemon.
            adb("start-server")
        proc = sp.Popen([emulator, "-avd", AVD, "-port", "5554", "-no-window", "-no-audio",
                         "-no-boot-anim", "-no-snapshot", "-gpu", "swiftshader", "-accel", "on",
                         "-memory", "2048", "-cores", "2"],
                        stdout=sp.DEVNULL, stderr=sp.DEVNULL)
        wait(lambda: booted(proc), "ANDROID_BOOT_INCOMPLETE", 240)
        require(adb("get-state") == "device" and shell("getprop", "ro.build.version.sdk") == "30",
                "API30_ADB")
        abis = shell("getprop", "ro.product.cpu.abilist").split(",")
        require("x86_64" in abis and shell("getprop", "ro.dalvik.vm.native.bridge") ==
                "libndk_translation.so", "OFFICIAL_NATIVE_BRIDGE_REQUIRED")
        print("PASS API 30 boot_completed=1 ADB device x86_64 libndk_translation; NOT physical TV")
        if p08_dual or p05_aspect or v04_lines or p09_management or guide_logo_render:
            display = runpy.run_path(str(Path(__file__).resolve().parent/"p08-dual/display-preflight.py"))
            try:
                _, intended = display["read_owned"](root, AVD)
                physical = display["verify"](intended, shell("wm", "size", timeout=6),
                                            shell("wm", "density", timeout=6))
            except (OSError, ValueError) as exc:
                label = str(exc)
                raise Stop(label if label in display["NAMES"] else "DUAL_DISPLAY_CONFIG_REFUSED") from None
            print("L06_GUIDE_DISPLAY_PHYSICAL" if guide_logo_render else "P09_DISPLAY_PHYSICAL" if p09_management else "V04_DISPLAY_PHYSICAL" if v04_lines else "P05_ASPECT_DISPLAY_PHYSICAL" if p05_aspect else "DUAL_DISPLAY_PHYSICAL", *physical)
        if profile in (CI["A06_CARD_LAYOUT_VERSION"],CI["A06_CATEGORY_SIZE_VERSION"]):
            a06=runpy.run_path(str(Path(__file__).resolve().parent/"a06-card-layout/avd-profile.py"))
            try:
                actual=a06["readback"](root,AVD,shell)
            except (OSError,ValueError):
                raise Stop("A06_AVD_PROFILE_PHYSICAL_UNWITNESSED") from None
            print("A06_CARD_DISPLAY_PHYSICAL",*actual)
        if REPORT is not None:
            REPORT.advance("ANDROID_READY")
        shell("wm", "dismiss-keyguard")
        shell("settings", "put", "secure", "show_ime_with_hard_keyboard", "0")
        require(shell("settings", "get", "secure", "show_ime_with_hard_keyboard") == "0",
                "HARDWARE_IME_SETTING")
        shell("settings", "put", "system", "screen_off_timeout", "1800000")
        selected_abis = CI["expected_abis"](REPORT.load()["v"]) if REPORT is not None else ABIS
        for abi in selected_abis:
            if abi not in abis:
                print(abi, "NOT_RUN ABI not advertised by official image")
                failures.append(abi)
                if REPORT is not None:
                    REPORT.install(abi, "UNADVERTISED")
                continue
            if media:
                failures.extend(media_batch(abi, media_file, media_pin, assets, deadline, mode=mode))
            elif depot_typed:
                folder=Path(__file__).resolve().parent
                typed=runpy.run_path(str(folder/"l04-depot-typed/hosted.py"))
                failures.extend(typed["batch"](CI,dict(globals()),REPORT,local_apk,abi,local_pin,folder,root,deadline))
            elif live_import:
                import_batch=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-import-batch.py")))
                failures.extend(import_batch["batch"](CI,dict(globals()),REPORT,
                                                      local_apk,abi,local_pin,root,deadline))
            elif n02_tls_rejection:
                base=Path(__file__).resolve().parent
                tls=runpy.run_path(str(base/"n02-stock-tls/hosted.py"))
                failures.extend(tls["batch"](CI,MEDIA,dict(globals()),REPORT,local_apk,abi,local_pin,base,deadline))
            elif home_task:
                path=Path(__file__).resolve().parent/"a03-home-task/hosted.py"
                task=runpy.run_path(str(path))
                failures.extend(task["batch"](CI,dict(globals()),REPORT,local_apk,abi,local_pin,deadline,apps=home_apps,launcher_intent=home_launch_intent))
            elif p04_plain_rtmp:
                failures.extend(p04["batch"](CI,MEDIA,dict(globals()),REPORT,local_apk,abi,local_pin,p04_input,deadline))
            elif a05_edit_return:
                failures.extend(edits["batch"](CI,dict(globals()),REPORT,local_apk,abi,local_pin,edit_input,deadline))
            elif a05_hist_remove:
                removal=runpy.run_path(str(Path(__file__).resolve().parent/"a05-selective-history/hosted.py"))
                failures.extend(removal["batch"](CI,dict(globals()),REPORT,local_apk,abi,local_pin,deadline))
            elif v09_detail_tail:
                tail_batch=runpy.run_path(str(Path(__file__).resolve().parent/"v09-detail-tail/hosted.py"))
                failures.extend(tail_batch["batch"](CI,dict(globals()),REPORT,local_apk,abi,local_pin,deadline))
            elif v09_search_retry:
                search_batch=runpy.run_path(str(Path(__file__).resolve().parent/"v09-retry/hosted.py"))
                failures.extend(search_batch["batch"](CI,dict(globals()),REPORT,local_apk,abi,local_pin,deadline))
            elif prefs_only or filters_only or profiles_only:
                failures.extend(batch(abi,local_apk,root,local_pin,regression=(None,deadline)))
            elif p07_dedicated:
                failures.extend(batch(abi,local_apk,root,local_pin,regression=(None,deadline)))
            elif p07_timebar:
                failures.extend(preview["batch"](CI,MEDIA,dict(globals()),REPORT,local_apk,abi,local_pin,
                                                  preview_input,deadline,media_root=preview_root))
            elif p08_dual:
                failures.extend(dual["batch"](CI,MEDIA,dict(globals()),REPORT,local_apk,abi,local_pin,
                                               dual_input,deadline,media_root=dual_root))
            elif p09_management:
                failures.extend(comments["batch"](CI,MEDIA,dict(globals()),REPORT,local_apk,abi,local_pin,
                                                   comments_input,comments_base,deadline))
            elif v04_lines:
                failures.extend(lines["batch"](CI,MEDIA,dict(globals()),REPORT,local_apk,abi,local_pin,
                                               lines_input,media_source,deadline))
            elif p05_visual:
                failures.extend(visual["batch"](CI,MEDIA,dict(globals()),REPORT,local_apk,abi,local_pin,
                                                 visual_input,media_source,deadline))
            elif l05_channel or p06_audio_focus:
                failures.extend(channel["batch"](CI,dict(globals()),REPORT,local_apk,abi,local_pin,
                                                 channel_input,deadline,**({"tail":True,"keep_only":True} if l05_keep
                                                 else {"tail":True} if l05_tail else {})))
            elif home_history_view:
                media_source=Path(__file__).resolve().parent
                home_batch=(runpy.run_path(str(media_source/"a04-short-delete/hosted-delete.py"))["load"](media_source/"a04-home")
                            if a04_single_delete else runpy.run_path(str(media_source/"a04-home/home-history-acceptance.py")))
                failures.extend(home_batch["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                    local_apk,abi,local_pin,media_source,deadline))
            elif replay_edges:
                media_source=Path(__file__).resolve().parent
                replay_batch=runpy.run_path(str(media_source/"l07-replay/l07-edge-acceptance.py"))
                failures.extend(replay_batch["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                      local_apk,abi,local_pin,media_source,deadline))
            elif a07_recovery:
                media_source=Path(__file__).resolve().parent
                recovery=runpy.run_path(str(media_source/"a07-recovery/hosted.py"))
                failures.extend(recovery["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                   local_apk,abi,local_pin,media_source,deadline))
            elif a07_local:
                media_source=Path(__file__).resolve().parent
                entry="a07-local/direct-view/hosted.py" if profile in (CI["A07_DIRECT_FILE_VERSION"],CI["A07_DIRECT_GRANTED_VERSION"],CI["A07_COMPACT_FILE_VERSION"]) else "a07-local/hosted.py"
                picker=runpy.run_path(str(media_source/entry))
                failures.extend(picker["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                 local_apk,abi,local_pin,media_source,deadline))
            elif a06_cache:
                media_source=Path(__file__).resolve().parent
                cache_batch=runpy.run_path(str(media_source/"a06-cache/hosted.py"))
                failures.extend(cache_batch["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                     local_apk,abi,local_pin,media_source,deadline))
            elif guide_same_station:
                media_source=Path(__file__).resolve().parent
                guide_case=runpy.run_path(str(media_source/"l06-guide-same-station/batch.py"))
                failures.extend(guide_case["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                     local_apk,abi,local_pin,media_source,deadline))
            elif guide_late_only:
                media_source=Path(__file__).resolve().parent
                guide_batch=runpy.run_path(str(media_source/"l06-guide/guide-acceptance.py"))
                failures.extend(guide_batch["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                     local_apk,abi,local_pin,media_source,deadline,late_only=True))
            elif guide_logo_render:
                media_source=Path(__file__).resolve().parent
                logo_dir=media_source/"l06-logo-visible"
                logo=runpy.run_path(str(logo_dir/"l06-ordinary-logo-stage.py"))
                display=runpy.run_path(str(logo_dir/"l06-logical-display.py"))
                failures.extend(logo["driver"](CI,MEDIA,dict(globals()),REPORT,local_apk,abi,local_pin,
                    media_source,sdk,deadline=deadline,logical_display=display["read"]))
            elif guide_lifetime:
                media_source=Path(__file__).resolve().parent
                guide_batch=runpy.run_path(str(media_source/"l06-guide/guide-acceptance.py"))
                failures.extend(guide_batch["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                     local_apk,abi,local_pin,media_source,deadline))
            elif local_sources:
                local_batch=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-local-sources.py")))
                failures.extend(local_batch["batch"](CI,MEDIA,dict(globals()),REPORT,
                                                    local_apk,abi,local_pin,root,deadline))
            elif native:
                xray["run"](dict(globals()),abi,pair/(abi+".apk"),pins[abi],helper,helper_pin,REPORT)
            else:
                apk = pair / (abi + ".apk")
                if regression:
                    failures.extend(batch(abi, apk, root, pins[abi], regression=(assets, deadline)))
                else:
                    failures.extend(batch(abi, apk, root, pins[abi]) if pins else batch(abi, apk, root))
    finally:
        if media or native or acceptance:
            primary_failed = sys.exc_info()[0] is not None
            if not stop_media_runner(proc):
                print("MEDIA_RUNNER_CLEANUP_UNVERIFIED")
                require(primary_failed, "CLEANUP_FAILED")
        else:
            if proc and proc.poll() is None:
                adb("emu", "kill", timeout=10, check=False)
                try:
                    proc.wait(timeout=18)
                except sp.TimeoutExpired:
                    proc.terminate()
                    proc.wait(timeout=10)
            adb("kill-server", check=False)
    require(not failures, "INCOMPLETE_BATCH")


def main():
    global REPORT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("select-mode", "preflight", "preflight-probe", "prepare", "run", "probe", "isolated", "export-receipt"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("args", nargs="*", type=Path)
    parser.add_argument("--mode", choices=MODES)
    for key in ("run", "attempt", "source", "job"):
        parser.add_argument("--ci-" + key)
    opt = parser.parse_args()
    if opt.action == "select-mode":
        require(not opt.args and opt.mode is None, "UNEXPECTED_ARGUMENT")
        print(select_mode(opt.folder, record=True))
        return
    require(opt.mode in MODES, "TV_TEST_MODE_REQUIRED")
    media = opt.mode in MEDIA_MODES
    require(os.getuid() != 0, "UNPRIVILEGED_ONLY")
    root = opt.folder.resolve()
    if opt.action in ("probe", "isolated", "preflight-probe"):
        require(all((opt.ci_run, opt.ci_attempt, opt.ci_source, opt.ci_job)), "CI_RUN_REQUIRED")
        report = CI["Receipt"](root.parent / "tv-synth-receipt",
                               dict(run=opt.ci_run, attempt=opt.ci_attempt, source=opt.ci_source, job=opt.ci_job))
        check_mode(report, opt.mode)
        REPORT = report
    if opt.action == "preflight-probe":
        require(len(opt.args) == 1, "UNEXPECTED_ARGUMENT")
        probe()
        return
    if opt.action == "probe":
        require(len(opt.args) == 1, "UNEXPECTED_ARGUMENT")
        probe()
        sdk_tools(root, opt.args[0])
        adb("start-server")
        try:
            require(adb("devices").strip() == "List of devices attached", "ADB_DIRTY_NAMESPACE")
            print("PASS isolated ADB start and empty device list")
        finally:
            adb("kill-server")
    elif opt.action == "isolated":
        require(len(opt.args) == 2, "UNEXPECTED_ARGUMENT")
        isolated(root, *opt.args, mode=opt.mode)
    else:
        tmp = Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
        require(root == tmp / "phone-avd" and not opt.folder.is_symlink(), "AVD_TEMP_PATH")
        report = CI["Receipt"](tmp / "tv-synth-receipt", CI["identity"](os.environ))
        if opt.action == "preflight":
            profile=regression_version(opt.mode)
            require(profile is None or report.who["attempt"]=="1","TV_REGRESSION_FIRST_ATTEMPT")
            report.start(media=media, adaptive_release=opt.mode=="synthetic-media",
                         hls_only=opt.mode=="synthetic-hls", mkv_only=opt.mode==LANES["MKV_MODE"],
                         mkv_owned=opt.mode==LANES["MKV_MODE"], regression=profile is not None,
                         catalog=profile==CI["CATALOG_VERSION"], catalog_focus=profile==CI["CATALOG_FOCUS_VERSION"],
                         lifecycle=profile==CI["LIFECYCLE_VERSION"], recovery=profile==CI["RECOVERY_VERSION"],
                         history=profile==CI["HISTORY_VERSION"], engine=profile==CI["ENGINE_VERSION"],
                         acceptance=profile==CI["ACCEPTANCE_VERSION"], followup=profile==CI["FOLLOWUP_VERSION"],
                         guide_sweep=profile in (CI["GUIDE_SWEEP_VERSION"],CI["NORMAL_DELIVERY_VERSION"]),normal_delivery=profile==CI["NORMAL_DELIVERY_VERSION"],post_sweep=profile in (CI["POST_SWEEP_VERSION"],CI["SOURCE_RETURN_VERSION"],CI["SOURCE_PROFILE_VERSION"]),
                         source_return=profile in (CI["SOURCE_RETURN_VERSION"],CI["SOURCE_PROFILE_VERSION"]),source_profile=profile==CI["SOURCE_PROFILE_VERSION"],
                         return_witness=profile==CI["RETURN_WITNESS_VERSION"],stock_remote=profile==CI["STOCK_REMOTE_VERSION"],navigation=profile==CI["NAVIGATION_VERSION"],
                         coverage=profile==CI["COVERAGE_VERSION"],paging=profile==CI["PAGING_VERSION"],natural=profile==CI["NATURAL_VERSION"],av1_ab=profile==CI["AV1_AB_VERSION"],stock_detail=profile==CI["STOCK_DETAIL_VERSION"],av1_control=profile==CI["AV1_CONTROL_VERSION"],continuity=profile==CI["CONTINUITY_VERSION"],format_evidence=profile==CI["FORMAT_EVIDENCE_VERSION"],local_replay=profile==CI["LOCAL_REPLAY_VERSION"],visual_followup=profile==CI["VISUAL_FOLLOWUP_VERSION"],settings_subtitle=profile==CI["SETTINGS_SUBTITLE_VERSION"],comments_storage=profile==CI["COMMENTS_STORAGE_VERSION"],playback_proof=profile==CI["PLAYBACK_PROOF_VERSION"],subtitle_offset=profile==CI["SUBTITLE_OFFSET_VERSION"],external_search=profile==CI["EXTERNAL_SEARCH_VERSION"],
                         external_search_tail=profile==CI["EXTERNAL_SEARCH_TAIL_VERSION"],external_recent=profile==CI["EXTERNAL_RECENT_VERSION"],p10_only=profile==CI["P10_ONLY_VERSION"],p10_returns=profile==CI["P10_RETURNS_VERSION"],a06_settings=profile==CI["A06_SETTINGS_VERSION"],a06_ua=profile==CI["A06_UA_VERSION"],a06_ua_outbound=profile==CI["A06_UA_OUTBOUND_VERSION"],a06_incognito=profile==CI["A06_INCOGNITO_VERSION"],a06_wall=profile==CI["A06_WALL_VERSION"],a06_card_layout=profile==CI["A06_CARD_LAYOUT_VERSION"],a06_category_size=profile==CI["A06_CATEGORY_SIZE_VERSION"],v02_filters=profile==CI["V02_FILTERS_VERSION"],v06_profiles=profile==CI["V06_PROFILES_VERSION"],
                         v10_skip_auto=profile==CI["V10_SKIP_AUTO_VERSION"],
                         v10_skip_manual=profile==CI["V10_SKIP_MANUAL_VERSION"],
                         v10_playback_tail=profile==CI["V10_PLAYBACK_TAIL_VERSION"],
                         v10_owned_controls=profile==CI["V10_OWNED_CONTROLS_VERSION"],
                         local_sources=profile==CI["LOCAL_SOURCES_VERSION"],
                         live_import=profile==CI["LIVE_IMPORT_VERSION"],
                         live_m3u=profile==CI["LIVE_M3U_VERSION"],
                         live_source_recovery=profile==CI["LIVE_SOURCE_RECOVERY_VERSION"],
                         live_existing_edit=profile==CI["LIVE_EXISTING_EDIT_VERSION"],
                         live_typed_depot=profile==CI["LIVE_TYPED_DEPOT_VERSION"],
                         live_depot_cold=profile==CI["LIVE_DEPOT_COLD_VERSION"],
                         local_lines=profile==CI["LOCAL_LINES_VERSION"],
                         guide_late_only=profile==CI["GUIDE_LATE_ONLY_VERSION"],
                         guide_same_station=profile==CI["GUIDE_SAME_STATION_VERSION"],
                         guide_lifetime=profile==CI["GUIDE_LIFETIME_VERSION"],
                         guide_logo_render=profile==CI["GUIDE_LOGO_RENDER_VERSION"],
                         replay_edges=profile==CI["REPLAY_EDGES_VERSION"],
                         home_history_view=profile==CI["HOME_HISTORY_VIEW_VERSION"],
                         a04_single_delete=profile==CI["A04_HISTORY_SINGLE_DELETE_VERSION"],
                         v09_playable_retry=profile==CI["V09_PLAYABLE_RETRY_VERSION"],
                         v09_detail_tail=profile==CI["V09_DETAIL_TAIL_VERSION"],
                         v09_first_watch=profile==CI["V09_FIRST_WATCH_VERSION"],
                         v09_finite_detail=profile==CI["V09_FINITE_DETAIL_VERSION"],v09_metadata_only=profile==CI["V09_METADATA_ONLY_VERSION"],
                         a05_hist_remove=profile==CI["A05_HIST_REMOVE_VERSION"],
                         a05_edit_return=profile==CI["A05_EDIT_RETURN_VERSION"],
                         a05_valid_edit=profile==CI["A05_VALID_EDIT_VERSION"],
                         p04_plain_rtmp=profile==CI["P04_PLAIN_RTMP_VERSION"],
                         l05_channel=profile==CI["L05_CHANNEL_VERSION"],
                         p06_audio_focus=profile==CI["P06_AUDIO_FOCUS_VERSION"],
                         l05_channel_tail=profile==CI["L05_CHANNEL_TAIL_VERSION"],
                         l05_channel_keep=profile==CI["L05_CHANNEL_KEEP_VERSION"],
                         p05_owned_visual=profile==CI["P05_OWNED_VISUAL_VERSION"],
                         p05_aspect=profile==CI["P05_ASPECT_VERSION"],
                         p05_aspect_cold=profile==CI["P05_ASPECT_COLD_VERSION"],
                         p05_aspect_exit=profile==CI["P05_ASPECT_EXIT_VERSION"],
                         p06_track_pick=profile==CI["P06_TRACK_PICK_VERSION"],
                         p06_view_audio=profile==CI["P06_VIEW_AUDIO_VERSION"],
                         p03_render_switch=profile==CI["P03_RENDER_SWITCH_VERSION"],
                         v04_vod_lines=profile==CI["V04_VOD_LINES_VERSION"],
                         p09_management=profile==CI["P09_MANAGEMENT_VERSION"],
                         a08_module=profile==CI["A08_MODULE_VERSION"],
                         n04_sustained=profile==CI["N04_SUSTAINED_VERSION"],
                         n02_tls_rejection=profile==CI["N02_TLS_REJECTION_VERSION"],
                         a06_cache=profile==CI["A06_CACHE_VERSION"],
                         a07_local=profile==CI["A07_LOCAL_VERSION"],
                         a07_direct=profile==CI["A07_DIRECT_FILE_VERSION"],
                         a07_direct_granted=profile==CI["A07_DIRECT_GRANTED_VERSION"],a07_compact_file=profile==CI["A07_COMPACT_FILE_VERSION"],
                         a07_recovery=profile==CI["A07_RECOVERY_TAIL_VERSION"],
                         a03_home_task=profile==CI["A03_HOME_TASK_VERSION"],
                         a03_launch_intent=profile==CI["A03_LAUNCH_INTENT_VERSION"],
                         a03_home_apps=profile==CI["A03_HOME_APPS_VERSION"],
                         v04_vod_lines_tail=profile==CI["V04_VOD_LINES_TAIL_VERSION"],
                         p08_dual_tracks=profile==CI["P08_DUAL_TRACKS_VERSION"],
                         p07_focused_timebar=profile==CI["P07_FOCUSED_TIMEBAR_VERSION"],
                         p07_dedicated=profile in (CI["P07_DEDICATED_VERSION"],CI["P07_OWNED_FOREGROUND_VERSION"]),
                         p07_owned_foreground=profile==CI["P07_OWNED_FOREGROUND_VERSION"])
        elif opt.action == "export-receipt" and not report.folder.exists():
            print("TV_CI_RECEIPT_NONE")
            return
        check_mode(report, opt.mode)
        REPORT = report
        require(os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
                and os.environ.get("RUNNER_OS") == "Linux", "HOSTED_LINUX_RUNNER_ONLY")
        if opt.action == "export-receipt":
            require(not opt.args, "UNEXPECTED_ARGUMENT")
            out = REPORT.export(tmp / "tv-synth-export", os.environ.get("TV_CI_JOB_STATUS", ""))
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="ascii") as f:
                f.write("checked=true\n")
            if media:
                print("TV_CI_RECEIPT_MEDIA", out["final"] or "NOT_FINAL", out["phase"], out["cause"] or "NONE")
            else:
                print("TV_CI_RECEIPT", out["final"] or "NOT_FINAL", out["phase"], out["cause"] or "NONE")
            return
        project = Path(__file__).resolve().parents[2]
        require(call("CI_HEAD", "/usr/bin/git", "-C", project, "rev-parse", "--verify", "HEAD")
                == REPORT.who["source"], "CI_SOURCE_MISMATCH")
        local_sources=regression_version(opt.mode) in (CI["A03_HOME_TASK_VERSION"],CI["A03_LAUNCH_INTENT_VERSION"],CI["A03_HOME_APPS_VERSION"],CI["A07_RECOVERY_TAIL_VERSION"],CI["A07_LOCAL_VERSION"],CI["A07_DIRECT_FILE_VERSION"],CI["A07_DIRECT_GRANTED_VERSION"],CI["A07_COMPACT_FILE_VERSION"],CI["A06_CACHE_VERSION"],CI["P09_MANAGEMENT_VERSION"],CI["L05_CHANNEL_VERSION"],CI["L05_CHANNEL_TAIL_VERSION"],CI["L05_CHANNEL_KEEP_VERSION"],CI["P06_AUDIO_FOCUS_VERSION"],CI["P05_OWNED_VISUAL_VERSION"],CI["P05_ASPECT_COLD_VERSION"],CI["P05_ASPECT_VERSION"],CI["P05_ASPECT_EXIT_VERSION"],CI["P06_TRACK_PICK_VERSION"],CI["P06_VIEW_AUDIO_VERSION"],CI["P03_RENDER_SWITCH_VERSION"],CI["V04_VOD_LINES_VERSION"],CI["V04_VOD_LINES_TAIL_VERSION"],CI["P08_DUAL_TRACKS_VERSION"],CI["P07_FOCUSED_TIMEBAR_VERSION"],CI["P07_DEDICATED_VERSION"],CI["P07_OWNED_FOREGROUND_VERSION"],CI["HOME_HISTORY_VIEW_VERSION"],CI["A04_HISTORY_SINGLE_DELETE_VERSION"],CI["V09_PLAYABLE_RETRY_VERSION"],CI["V09_DETAIL_TAIL_VERSION"],CI["V09_FIRST_WATCH_VERSION"],CI["V09_FINITE_DETAIL_VERSION"],CI["V09_METADATA_ONLY_VERSION"],CI["A05_HIST_REMOVE_VERSION"],CI["A05_EDIT_RETURN_VERSION"],CI["A05_VALID_EDIT_VERSION"],CI["P04_PLAIN_RTMP_VERSION"],CI["REPLAY_EDGES_VERSION"],CI["GUIDE_LATE_ONLY_VERSION"],CI["GUIDE_SAME_STATION_VERSION"],CI["GUIDE_LIFETIME_VERSION"],CI["GUIDE_LOGO_RENDER_VERSION"],CI["LOCAL_SOURCES_VERSION"],CI["LIVE_TYPED_DEPOT_VERSION"],CI["LIVE_DEPOT_COLD_VERSION"],CI["LIVE_IMPORT_VERSION"],CI["LIVE_M3U_VERSION"],CI["LIVE_SOURCE_RECOVERY_VERSION"],CI["LIVE_EXISTING_EDIT_VERSION"],CI["LOCAL_LINES_VERSION"],CI["A06_SETTINGS_VERSION"],CI["A06_UA_VERSION"],CI["A06_UA_OUTBOUND_VERSION"],CI["A06_INCOGNITO_VERSION"],CI["A06_WALL_VERSION"],CI["A06_CARD_LAYOUT_VERSION"],CI["A06_CATEGORY_SIZE_VERSION"],CI["A08_MODULE_VERSION"],CI["N04_SUSTAINED_VERSION"],CI["N02_TLS_REJECTION_VERSION"],CI["V02_FILTERS_VERSION"],CI["V06_PROFILES_VERSION"],CI["V10_SKIP_AUTO_VERSION"],CI["V10_SKIP_MANUAL_VERSION"],CI["V10_PLAYBACK_TAIL_VERSION"],CI["V10_OWNED_CONTROLS_VERSION"])
        pair_folder = tmp / ("tv-local-sources-work/pair" if local_sources else "media-pair" if media else "test-pair")
        if media and opt.action in ("prepare", "run"):
            media_apk(pair_folder, REPORT.who, hls_only=opt.mode == "synthetic-hls")
        require(bool(os.environ.get("ANDROID_HOME")), "SDK_REQUIRED")
        sdk = Path(os.environ["ANDROID_HOME"]).resolve(strict=True)
        if opt.action == "preflight":
            require(not opt.args, "UNEXPECTED_ARGUMENT")
            # PrivateTmp must not hide the shared checkpoint or SDK from the isolated child.
            require(all(not p.is_relative_to(d) for p in (tmp, sdk) for d in ("/tmp", "/var/tmp")),
                    "ISOLATION_PATH_UNSUPPORTED")
            with tempfile.TemporaryDirectory(prefix="tv-probe-", dir=tmp) as scratch:
                private("preflight-probe", Path(scratch).resolve(), sdk, mode=opt.mode)
            REPORT.advance("RUNNER_READY")
        elif opt.action == "prepare":
            state = REPORT.load()
            require(state["phase"] == "RUNNER_READY" and state["final"] is None, "RUNNER_PREFLIGHT_REQUIRED")
            prepare(root, sdk, mode=opt.mode)
            REPORT.advance("AVD_READY")
        else:
            state = REPORT.load()
            require(state["phase"] == "AVD_READY" and state["final"] is None, "AVD_NOT_PREPARED")
            require(root.is_dir() and len(opt.args) == 1 and opt.args[0] == pair_folder and not pair_folder.is_symlink(),
                    "PAIR_TEMP_PATH")
            native=not media and LANES["xray_probe"](project)
            try:
                private("isolated", root, sdk, pair_folder, mode=opt.mode)
            finally:
                if native or (tv_regression_mode(opt.mode) and not local_sources):
                    # Disposable test pair only; receipts are stored separately.
                    require(shutil.rmtree.avoids_symlink_attacks,"TEST_PAIR_CLEANUP")
                    CI["exact_dir"](pair_folder)
                    shutil.rmtree(pair_folder)
                    print("TV_TEST_PAIR_REMOVED")
            if native:
                print("XRAY_CALL_DIAGNOSTIC_ONLY; full_app_cases=NOT_RUN")
                REPORT.finish()
                return
            # The child provides facts, never a successful final verdict. Only accept
            # completion after systemd-run observed a zero exit (including cleanup).
            state = REPORT.load()
            require(state["final"] is None and CI["complete"](state), "ANDROID_RECEIPT_INCOMPLETE")
            REPORT.finish()


def entry():
    try:
        main()
    except Exception as error:
        code = CI["failure"](str(error)) if isinstance(error, Stop) else "RUNTIME_FAILURE"
        if REPORT is not None and len(sys.argv) > 1 and sys.argv[1] != "export-receipt":
            try:
                REPORT.finish(code)
            except (ValueError, OSError):
                print("TV_CI_RECEIPT_NOT_UPDATED")
        if isinstance(error, Stop):
            sys.exit("593 emulator check: " + str(error))
        sys.exit("593 emulator check: " + type(error).__name__ + "; raw data withheld")


if __name__ == "__main__":
    entry()
