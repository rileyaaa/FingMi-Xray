"""Offline exact plan and fail-closed source staging rehearsal; no real build commands here."""
from contextlib import nullcontext
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import tempfile
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
S = runpy.run_path(str(HERE / "tv-ci-media-stage.py"))
M = runpy.run_path(str(HERE / "build-mpv.py"))
F = runpy.run_path(str(HERE / "build-ffmpeg.py"))
C = S["CI"]
WHO = dict(run="401", attempt="1", source="b"*40, job="android-test")


def refused(fun, expected):
    try:
        fun()
    except ValueError as error:
        assert str(error) == expected, str(error)
    else:
        raise AssertionError("Refusal missing: " + expected)


def all_commands(root):
    py = (sys.executable, "-I", "-B", "-u")
    sdk = root / "sdk"
    guava = root / "test-inputs/m2/com/google/guava/guava/33.4.0-jre/guava-33.4.0-jre.jar"
    return [
        (*py, str(HERE / "tv-preflight.py"), str(root / "tv-compiler-inputs")),
        (*py, str(HERE / "tv-test-apk.py"), "prepare"),
        (*py, str(HERE / "build-mpv.py"), str(root / "open-media"), "--fetch", "--package-only",
         "--package-guava", str(guava)),
        (*py, str(HERE / "../fingmi593-tv-resources.py"), str(sdk / "build-tools/37.0.0")),
        ("/bin/bash", str(HERE.parent / "xray-android-repro/check-tv.sh"), "--stage-package"),
        (*py, str(HERE / "tv-compile.py"), str(root / "open-media"), "--extras",
         str(root / "tv-compiler-inputs")),
        (*py, str(HERE / "tv-test-apk.py"), "assemble-media"),
    ]


os.umask(0o077)
for case in ("READY", "LEGACY_RECEIPT", "NO_PREFLIGHT", "STALE_DIR", "WRONG_SOURCE",
             "PRODUCER_FAILURE", "BAD_SIGNED_IDENTITY", "BUILD_BUDGET", "NO_FIXTURE_TOOLS",
             "STAMP_ONLY", "APK_CHANGED", "HELPER_CHANGED", "LAST_ZERO_LATE"):
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        sdk, java = root / "sdk", root / "jbr"
        for tool in (sdk / "build-tools/37.0.0/aapt2", java / "bin/java"):
            tool.parent.mkdir(parents=True)
            tool.touch()
        now = C["Receipt"](root / "tv-synth-receipt", WHO)
        now.start(media=case != "LEGACY_RECEIPT",adaptive_release=case != "LEGACY_RECEIPT")
        if case != "NO_PREFLIGHT":
            now.advance("RUNNER_READY")
        if case == "STALE_DIR":
            (root/"open-media").symlink_to(sdk)
        expected = all_commands(root)
        trace = []

        limits = []
        def execute(args, env, timeout, stdout=None):
            cmd = tuple(map(str, args))
            assert cmd == expected[len(trace)]
            trace.append(cmd)
            assert 0 < timeout <= 2400
            limits.append(timeout)
            assert env["FINGMI_AAR"] == str(root/"fingmi593-owned/bridge.aar")
            for i, folder in ((1,"tv-compiler-inputs"),(2,"test-inputs"),(3,"open-media"),(5,"fingmi593-owned")):
                if len(trace) == i:
                    (root/folder).mkdir()
            if len(trace) == 6:
                stdout.write(b"fixture only; no App claim\n")
            if len(trace) == 7:
                pair = root/"media-pair"
                pair.mkdir(mode=0o700)
                data = b"PK\x03\x04fixture bytes only; not runnable"
                if case != "STAMP_ONLY":
                    (pair/"arm64-v8a.apk").write_bytes(data + (b"changed" if case == "APK_CHANGED" else b""))
                if case == "HELPER_CHANGED":
                    (pair/"media-helper.apk").write_bytes(b"PK\x03\x04changed")
                    (pair/"media-helper.json").write_text(json.dumps(dict(
                        identity=WHO,size=8,sha256="a"*64)))
                (pair/"signed-pair.json").write_text(json.dumps(dict(
                    identity={**WHO,"attempt":"2"} if case=="BAD_SIGNED_IDENTITY" else WHO,
                    sha256={"arm64-v8a":hashlib.sha256(data).hexdigest()})))
            if case == "PRODUCER_FAILURE" and len(trace) == 3:
                raise subprocess.CalledProcessError(1, args)

        got = "c"*40 if case == "WRONG_SOURCE" else WHO["source"]
        real = S["stage"].__globals__
        moment = (iter([0, 2800, 2881]) if case == "BUILD_BUDGET" else
                  iter([0]*8 + [2881]) if case == "LAST_ZERO_LATE" else None)
        def tools_ready(*_):
            if case == "NO_FIXTURE_TOOLS":
                raise real["FIXTURE"]["ToolError"]("MEDIA_STAGE_FIXTURE_BOTH_MISSING")
        with patch.dict(real, run_stage=execute, FIXTURE={**real["FIXTURE"],"ensure":tools_ready}), \
                patch.object(real["time"], "monotonic", side_effect=lambda: next(moment) if moment else 0), \
                patch.object(subprocess,"check_output",return_value=got+"\n"):
            call = lambda: S["stage"](root, sdk, java, WHO)
            if case == "READY":
                call()
                assert trace == expected
                assert not any((root/p).exists() for p in S["PRODUCERS"])
                assert (root/"media-pair/signed-pair.json").is_file()
            else:
                refused(call, {"LEGACY_RECEIPT":"MEDIA_STAGE_PREFLIGHT_REQUIRED",
                               "NO_PREFLIGHT":"MEDIA_STAGE_PREFLIGHT_REQUIRED",
                               "STALE_DIR":"MEDIA_STAGE_REUSED_INPUT",
                               "WRONG_SOURCE":"CI_SOURCE_MISMATCH",
                               "PRODUCER_FAILURE":"MEDIA_STAGE_FAILED_MEDIA_ARCHIVES_BUILD_ONLY",
                               "BAD_SIGNED_IDENTITY":"APK_INPUT_REFUSED",
                               "BUILD_BUDGET":"MEDIA_STAGE_BUILD_BUDGET",
                               "NO_FIXTURE_TOOLS":"MEDIA_STAGE_FIXTURE_BOTH_MISSING",
                               "STAMP_ONLY":"APK_INPUT_REFUSED",
                               "APK_CHANGED":"APK_INPUT_REFUSED",
                               "HELPER_CHANGED":"RECEIPT_FILE",
                               "LAST_ZERO_LATE":"MEDIA_STAGE_BUILD_BUDGET"}[case])
                cap = (7 if case in ("BAD_SIGNED_IDENTITY","STAMP_ONLY","APK_CHANGED","HELPER_CHANGED","LAST_ZERO_LATE") else
                       {"PRODUCER_FAILURE":3,"BUILD_BUDGET":1}.get(case,0))
                assert trace == expected[:cap]
                if case == "BUILD_BUDGET":
                    assert limits == [80] and (root/"tv-compiler-inputs").exists()
        assert now.load()["phase"] != "ANDROID_READY"
        if case == "NO_FIXTURE_TOOLS":
            assert now.load()["cause"] == "MEDIA_STAGE_FIXTURE_BOTH_MISSING" and now.load()["final"] == "NOT_RUN"
        print("EXACT_STAGE_SEQUENCE",case,"calls",len(trace))

# Reap only the process group created by this launcher on a timeout.
with patch.object(subprocess, "Popen") as spawn, patch.object(os,"killpg") as kill:
    child=spawn.return_value.__enter__.return_value
    child.pid=202
    child.wait.side_effect=[subprocess.TimeoutExpired(("fake-compile",),1),-9]
    try:
        S["run_stage"](("fake-compile",),{},1)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError("timed-out subprocess reported success")
    assert spawn.call_args.kwargs["start_new_session"] is True
    kill.assert_called_once_with(202,signal.SIGKILL)
    assert child.wait.call_count == 2
print("PACKAGING_WALL_BUDGET_PROCESS_GROUP_REAP_AND_DISK_RELEASE_OK")

# Test the real dispatch functions, not just constructing a list of script names.
with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve()
    sdk=root/"sdk/platforms/android-37.0/android.jar"
    badjar=root/"guava-33.4.0-jre.jar"
    badjar.write_bytes(b"untrusted compile-only dependency")
    with patch.dict(M["pinned_guava"].__globals__):
        try:
            M["pinned_guava"](badjar)
        except ValueError:
            pass
        else:
            raise AssertionError("Changed Guava accepted")
        refused(lambda:M["pinned_guava"](None),"Missing pinned media-package Guava")
    media=root/"mpv"
    media.mkdir()
    manifest=b'{"profile":"mpegts+spdif"}\n'
    (media/"AV-COHORT.json").write_bytes(manifest)
    (media/"AV-COHORT.sha256").write_text(hashlib.sha256(manifest).hexdigest()+"\n")
    with patch.object(subprocess,"run",return_value=Mock()) as proc, patch.dict(os.environ,JAVA_HOME="/tmp/fake-jdk"):
        M["native"](root,root/"audio",root/"ndk",root/"src",root/"font",package_only=True)
        a=[list(map(str,c.args[0])) for c in proc.call_args_list]
        assert [(Path(line[1]).name,line[2]) for line in a[:2]]==[
            ("fingmi593-ass-open-spike.sh","--package-only"),("fingmi593-mpv-open-spike.sh","--package-only")]
        assert len(a)==3 and Path(a[2][1]).name=="link-owned-android-progressive.sh"
        proc.reset_mock()
        M["native"](root,root/"audio",root/"ndk",root/"src",root/"font")
        names=[Path(c.args[0][1]).name for c in proc.call_args_list]
        assert names == ["fingmi593-ass-open-spike.sh","fingmi593-mpv-open-spike.sh",
                         "fingmi593-mpv-open-video.sh","host.sh","test-session.sh","link-owned-android-progressive.sh"]
        proc.reset_mock()
        M["build_disc"](root,root/"ndk",[],package_only=True)
        assert len(proc.call_args_list)==1 and Path(proc.call_args.args[0][1]).name=="build-disc.sh"
        proc.reset_mock()
        F["producer"](root,sdk,True,package_only=True)
        assert list(proc.call_args.args[0][2:3])==["--package-only"]
        refused(lambda:F["producer"](root,sdk,False,package_only=True),"Use the unchanged paired native profile")
print("EXACT_NATIVE_DISPATCH_PACKAGE_ONLY; LEGACY_HOST_PROBES_RETAINED_ONLY_IN_FULL")
print("THIRTEEN_STAGE_FIXTURES; NO_ADB_SYSTEMD_WORKFLOW_OR_ANDROID_EXECUTED")

# Confirm precise cleanup with a real link and with simulated Linux bind mount
# metadata, with an unrelated sibling tree/pair as sentinels.
with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve()
    outside=root/"shared-cache"
    outside.mkdir()
    keep=outside/"keep"
    keep.write_text("not a disposable producer")
    for name in S["PRODUCERS"]:
        (root/name).mkdir(mode=0o700)
    pair=root/"media-pair"
    pair.mkdir()
    stamp=pair/"keep"
    stamp.write_text("staged bytes must not be removed")
    descendants=root/S["PRODUCERS"][0]/"mapped scope"
    descendants.mkdir()
    link=root/S["PRODUCERS"][1]/"escape-link"
    link.symlink_to(outside, target_is_directory=True)
    baseline_open=Path.open
    escaped=str(descendants).replace(" ",chr(92)+"040")
    def open_(p,*a,**kw):
        if p == Path("/proc/self/mountinfo"):
            return io.StringIO("779 4 0:1 / "+escaped+" rw - tmpfs tmpfs rw\n")
        return baseline_open(p,*a,**kw)
    with patch.object(Path,"open",open_):
        refused(lambda:S["clean_producers"](root),"MEDIA_STAGE_CLEANUP_MOUNT")
    assert keep.read_text() and stamp.read_text() and all((root/name).is_dir() for name in S["PRODUCERS"])
    top=root/S["PRODUCERS"][-1]
    top.rmdir()
    top.symlink_to(outside,target_is_directory=True)
    refused(lambda:S["clean_producers"](root),"RECEIPT_FOLDER")
    assert all((root/name).is_dir() for name in S["PRODUCERS"])
    top.unlink()
    top.mkdir()
    S["clean_producers"](root)
    assert all(not (root/name).exists() for name in S["PRODUCERS"]) and keep.read_text() and stamp.read_text()
print("REAL_OWNED_PRODUCER_ONLY_DELETE; SYMLINK_TARGET_AND_PAIR_UNCHANGED; MOUNT_REFUSES_BEFORE_DELETION")

# Real isolated group timeout. The separately owned sibling is never signalled.
with tempfile.TemporaryDirectory() as td:
    root=Path(td)
    witness=root/"owned"
    script="import os,pathlib,subprocess,sys; c=subprocess.Popen(['/usr/bin/sleep','10']); pathlib.Path(sys.argv[1]).write_text(str(os.getpid())+' '+str(c.pid)); c.wait()"
    with subprocess.Popen(["/usr/bin/sleep","10"],start_new_session=True) as neighbour:
        try:
            try:
                S["run_stage"]((sys.executable,"-I","-B","-c",script,str(witness)),os.environ,0.8)
            except subprocess.TimeoutExpired:
                pass
            else:
                raise AssertionError("Real child's deadline was ignored")
            leader, descendant=map(int,witness.read_text().split())
            assert not Path(f"/proc/{leader}").exists()
            taskstat=Path(f"/proc/{descendant}/stat")
            if taskstat.exists():
                assert taskstat.read_text().split(") ",1)[1][0] in "ZX"
            assert neighbour.poll() is None
        finally:
            neighbour.terminate()
            neighbour.wait(timeout=3)
print("REAL_OWN_PROCESS_GROUP_TIMED_OUT_AND_REAPED; UNRELATED_SIBLING_ALIVE")

# HLS deliberately uses the same build plan up to its single product-only sign.
with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve()
    expected=all_commands(root)
    expected[-1]=(*expected[-1][:-1],"assemble-hls")
    assert [cmd for _,cmd,_ in S["steps"](root,root/"sdk",hls_only=True)]==expected
    elsewhere=root/"outside-test"
    elsewhere.mkdir()
    keep=elsewhere/"owner-data"
    keep.write_text("unchanged")
    names=("tv-hls-work","tv-media-work","media-pair","tv-compiler-inputs","test-inputs",
           "open-media","fingmi593-owned","phone-avd","tv-synth-media")
    assert S["PRIVATE_DIRS"]==names
    proof=root/"tv-synth-receipt"
    proof.mkdir()
    sentinel=proof/"receipt.json"
    sentinel.write_text("safe receipt preserved")
    S["clean_private_outputs"](root,WHO)  # No claimed data; step is still safe before staging.
    foreign=root/"test-inputs"
    foreign.mkdir(mode=0o700)
    (foreign/"unowned").write_text("leave untouched")
    refused(lambda:S["claim_private_outputs"](root,WHO),"MEDIA_STAGE_REUSED_INPUT")
    refused(lambda:S["clean_private_outputs"](root,WHO),"MEDIA_STAGE_CLEANUP_UNOWNED")
    assert (foreign/"unowned").read_text()=="leave untouched"
    (foreign/"unowned").unlink()
    foreign.rmdir()
    S["claim_private_outputs"](root,WHO)
    lease=root/S["PRIVATE_LEASE"]
    assert (lease.stat().st_mode & 0o777)==0o600
    refused(lambda:S["claim_private_outputs"](root,WHO),"MEDIA_STAGE_REUSED_INPUT")
    for name in names:
        (root/name).mkdir(mode=0o700)
        (root/name/"fixture").write_text("synthetic only")
    keys=root/"test-inputs/interrupted-signer"
    keys.mkdir()
    (keys/"key.pem").write_text("synthetic placeholder, not a key")
    (root/"media-pair/arm64-v8a.apk").write_bytes(b"fixture only, not an APK")
    (root/"tv-hls-work/never-follow").symlink_to(elsewhere,target_is_directory=True)
    for wrong in ({**WHO,"attempt":"2"},{**WHO,"run":"123"},{**WHO,"source":"a"*40}):
        refused(lambda:S["clean_private_outputs"](root,wrong),"MEDIA_STAGE_CLEANUP_UNOWNED")
    old_open=Path.open
    def fake_mount(p,*a,**kw):
        if p == Path("/proc/self/mountinfo"):
            return io.StringIO(f"779 4 0:1 / {keys} rw - tmpfs tmpfs rw\n")
        return old_open(p,*a,**kw)
    with patch.object(Path,"open",fake_mount):
        refused(lambda:S["clean_private_outputs"](root,WHO),"MEDIA_STAGE_CLEANUP_MOUNT")
    assert lease.exists() and all((root/name).is_dir() for name in names)
    pair=root/"media-pair"
    pair.rename(root/"pair-original")
    pair.symlink_to(elsewhere,target_is_directory=True)
    refused(lambda:S["clean_private_outputs"](root,WHO),"RECEIPT_FOLDER")
    assert keep.read_text()=="unchanged" and (keys/"key.pem").is_file()
    pair.unlink()
    (root/"pair-original").rename(pair)
    S["clean_private_outputs"](root,WHO)
    assert not any((root/name).exists() for name in names) and not lease.exists()
    assert keep.read_text()=="unchanged" and sentinel.read_text()=="safe receipt preserved"
print("HLS_EXACT_SIGN_PLAN; BOTH_MEDIA_LANES_CLEAN_ONLY_OWNED_PATHS; PARTIAL_SIGN_KEYS_REMOVED")
print("NO_LEASE_UNOWNED_REFUSED; WRONG_RUN_ATTEMPT_SHA_REFUSED; MOUNT_AND_SYMLINK_TARGET_UNCHANGED")

scope=S["main"].__globals__
for mode in S["LANES"]["MEDIA_MODES"]:
    for opt in ([],["cleanup-media"]):
        touched, scrub=Mock(),Mock()
        marker=Mock(return_value=mode)
        with tempfile.TemporaryDirectory() as td, patch.object(sys,"argv",["stage.py",*opt]), \
             patch.dict(scope,LANES={**S["LANES"],"select_mode":marker},stage=touched,clean_private_outputs=scrub), \
             patch.object(os,"getuid",return_value=501),patch.dict(os.environ,{
               "GITHUB_ACTIONS":"true","RUNNER_ENVIRONMENT":"github-hosted","RUNNER_OS":"Linux","RUNNER_TEMP":td,
               "GITHUB_JOB":"android-test","GITHUB_SHA":WHO["source"],"GITHUB_RUN_ID":WHO["run"],
               "GITHUB_RUN_ATTEMPT":"2"},clear=True):
            refused(S["main"],"MEDIA_STAGE_AUTHORIZATION")
            touched.assert_not_called()
            scrub.assert_not_called()
            if opt:
                with patch.dict(os.environ,GITHUB_RUN_ATTEMPT="1"):
                    S["main"]()
                    scrub.assert_called_once_with(Path(td).resolve(),WHO)
                    touched.assert_not_called()
print("BOTH_MEDIA_ATTEMPT_2_REFUSED_BEFORE_SDK_OR_SIGNING; CLEANUP_DOES_NOT_START_BUILD")

# Enter the real assemble() and sign_pair() with inert tool and build boundaries.
# Leave their actual tempfile placements behind as a killed process would.
AP = runpy.run_path(str(HERE / "tv-test-apk.py"))
G = AP["assemble"].__globals__
POLICY = runpy.run_path(str(HERE/"tv-ci-lane.py"))
for media,hls,scratch in ((True,False,"tv-media-work"),(True,True,"tv-hls-work"),(False,False,None)):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td).resolve()
        if media:
            S["claim_private_outputs"](tmp,WHO)
        root=tmp/"test-inputs"
        root.mkdir(mode=0o700)
        (root/"attribution").write_text("OPEN_TV_UNSIGNED_INPUT_SHA256 "+"a"*64+"\n")
        (tmp/".ac").mkdir()
        line=("mode=synthetic-hls" if hls else "mode=synthetic-media") if media else "mode=full"
        (tmp/".ac/fingmi593-tv-test").write_text(line+"\n")
        sdk=tmp/"sdk"
        gate=Mock()
        gate.tools=sdk/"build-tools/37.0.0"
        paths=[]
        def leave_work(*,dir):
            return nullcontext(tempfile.mkdtemp(dir=dir))
        def pause_assemble(_media,_aar,project,*args):
            paths.append(project.parent)
            raise ValueError("FIXTURE_INTERRUPTED_ASSEMBLE")
        def note_signer(*args,cwd,**kw):
            (cwd/"key.pem").write_text("no actual key material")
            paths.append(cwd)
            raise ValueError("FIXTURE_INTERRUPTED_SIGNER")
        with patch.dict(G,TemporaryDirectory=leave_work,M={**G["M"],"toolchain":lambda *_:{"fixture":True}},
                        O={**G["O"],"materialize":pause_assemble},A={**G["A"],"ROOT":tmp,"apks":lambda *_:{}},
                        module=lambda name:POLICY if name=="ci-lane" else {"build":lambda *_:None}), \
                patch.object(runpy,"run_path",return_value={"Sdk":lambda *_:gate}), \
                patch.dict(os.environ,GITHUB_RUN_ATTEMPT="1"):
            refused(lambda:AP["assemble"](root,sdk,media=media,hls_only=hls),"FIXTURE_INTERRUPTED_ASSEMBLE")
            work,=paths
            assert work.parent==(tmp/scratch if scratch else tmp)
            with patch.object(subprocess,"run",side_effect=note_signer) as invoked:
                refused(lambda:AP["sign_pair"](work/"proof",work,gate,{},tmp/"media-pair",
                                                media=media,hls_only=hls),"FIXTURE_INTERRUPTED_SIGNER")
                assert invoked.call_count==1
        assert paths[1].parent==work and (paths[1]/"key.pem").is_file()
        if media:
            S["clean_private_outputs"](tmp,WHO)
            assert not work.exists() and not root.exists() and not (tmp/scratch).exists()
        else:
            # The legacy lane's workspace remains outside media cleanup.
            assert work.exists() and (paths[1]/"key.pem").is_file()
print("REAL_ASSEMBLE_AND_SIGN_DIRECTORY_TRACE: HLS_AND_MEDIA_INTERRUPTED_KEYS_REMOVED; FULL_UNCHANGED")
