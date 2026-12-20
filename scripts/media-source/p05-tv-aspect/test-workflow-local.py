"""Execute existing workflow shell routing over inert local stubs; no checkout, downloads, SDK or external run."""
from pathlib import Path
import os,runpy,subprocess as sp,sys,tempfile,yaml
repo=Path(sys.argv[1]).resolve()
file=repo/".github/workflows/fingmi593-tv-test.yml"
doc=yaml.safe_load(file.read_text())
assert doc["on"]=={"push":{"branches":["FingMi-Xray_5.9.3-clean"],"paths":[".ac/fingmi593-tv-test"]}}
assert doc["permissions"]=={"contents":"read"}
steps=doc["jobs"]["android-test"]["steps"]
# Exact indexed output choices within one routed workflow.
data={x["name"]:x for x in steps if "name" in x}
pick={
  "choose":"Select exactly one lane from the existing marker",
  "host":"Check the Android batch harness with synthetic local media",
  "producer":"Verify paired open session and decoder AARs (no Gradle / APK / signing)",
  "compile":"Type-check all TV App sources against the same open pair (no Gradle, no signing)",
  "stage":"Assemble both TV test ABIs offline, verify native inputs and apply a disposable signature",
  "guest":"Exercise only the selected lane on the disposable Android emulator",
  "cleanup":"Remove only this run's owned stock TV test package and signing workspace",
  "export":"Verify and export the bounded synthetic receipt",
}
with tempfile.TemporaryDirectory() as temp:
    d=Path(temp)
    bins=d/"bin";bins.mkdir()
    for sub in (".ac","scripts/xray-android-repro","tmp/test-inputs","tmp/open-media/audio","tmp/fingmi593-owned"):
        (d/sub).mkdir(parents=True,exist_ok=True)
    for f in ("tmp/open-media/audio/fingmi593-ffmpeg-audio-open.aar","tmp/open-media/fingmi593-mpv-session-open.aar"):
        (d/f).write_bytes(b"stage-stub")
    marker=d/".ac/fingmi593-tv-test"
    marker.write_text("mode=full\nscope=tv-p05-aspect-present\nrun=20261220t172803z-01\n")
    trace=d/"trace"
    stubs={
      "python3":'''#!/bin/bash
if [[ "$*" == *"scripts/media-source/tv-ci-lane.py ." ]]; then
  exec "$REAL_PY" -I -B "$REAL_SELECTOR" "$PWD"
fi
printf '%s\n' "$*" >> "$TRACE"
[[ "$*" != *" --runner"* ]] || exit 10
if [[ "$*" == "-I -B -" ]]; then cat >/dev/null; fi
exit 0
''',
      "sudo":"#!/bin/bash\nexit 17\n",
      "bash":'''#!/bin/bash
if [[ "$1" == scripts/media-source/p05-tv-aspect/check-hosted.sh || "$1" == scripts/xray-android-repro/check-tv.sh ]]; then
    printf 'bash %s\n' "$*" >> "$TRACE"; exit 0
fi
exit 77
''',
    }
    for k,v in stubs.items():
        q=bins/k
        q.write_text(v);q.chmod(0o700)
    env=dict(PATH=str(bins)+":/usr/bin:/bin",
             JAVA_HOME_21_X64=str(d),REAL_PY=sys.executable,TRACE=str(trace),
             REAL_SELECTOR=str(repo/"scripts/media-source/tv-ci-lane.py"),
             GITHUB_RUN_ATTEMPT="1",GITHUB_OUTPUT=str(d/"out"),TV_TEST_MODE="full",
             RUNNER_TEMP=str(d/"tmp"),ANDROID_HOME=str(d/"android"))
    for mode,label in pick.items():
        s=data[label]["run"]
        p=sp.run(["/bin/bash","-c",s],cwd=d,env=env,timeout=6,capture_output=True,text=True)
        assert p.returncode==0,(mode,p.returncode,p.stderr[-250:])
    assert (d/"out").read_text()=="local_sources=true\nmode=full\n"
    x=trace.read_text()
    for value in ("bash scripts/media-source/p05-tv-aspect/check-hosted.sh",
                  "build-mpv.py", "--package-only", "--package-guava",
                  "bash scripts/xray-android-repro/check-tv.sh --stage-package",
                  "tv-test-apk.py assemble-l04","tv-local-sources-work/pair","tv-ci-local-sources-stage.py cleanup",
                  "tv-emulator-test.py export-receipt"):
        assert value in x,value
    assert "--runner" not in x and "xray-call" not in x and "assemble-import" not in x
    b=sp.run(["/bin/bash","-c",data[pick["choose"]]["run"]],cwd=d,env={**env,"GITHUB_RUN_ATTEMPT":"2"},
             timeout=6,capture_output=True,text=True)
    assert b.returncode!=0
print("P05_ASPECT_TRUE_WORKFLOW_BASH 9/9; exact single scout / normal package-only / cleanup and attempt2 refusal")
