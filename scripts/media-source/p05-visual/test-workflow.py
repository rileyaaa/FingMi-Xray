from pathlib import Path
import ast
import os
import subprocess as sp
import sys
import tempfile
import yaml

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
WORKFLOW=".github/workflows/fingmi593-tv-test.yml"
BASE="2fa9715aefadcab140239de78a0995043e215c23"
baseline=sp.check_output(["git","show",f"{BASE}:{WORKFLOW}"],cwd=ROOT)
a,b=[yaml.safe_load(d) for d in (baseline,(ROOT/WORKFLOW).read_bytes())]
assert a.keys()==b.keys() and all(a[k]==b[k] for k in a if k!="jobs")
assert a["jobs"].keys()==b["jobs"].keys()=={"android-test"}
old,new=a["jobs"]["android-test"],b["jobs"]["android-test"]
assert old.keys()==new.keys() and all(old[k]==new[k] for k in old if k!="steps")
assert len(old["steps"])==len(new["steps"])
changed={}
for i,(x,y) in enumerate(zip(old["steps"],new["steps"])):
    assert {k:v for k,v in x.items() if k!="run"}=={k:v for k,v in y.items() if k!="run"}
    for m in (x,y):
        if "run" in m:sp.run(["/bin/bash","-n"],input=m["run"],text=True,check=True)
    if x!=y:changed[i]=(x["run"],y["run"])
assert len(changed)==7
only=[s for s in new["steps"] if "upload-artifact@" in s.get("uses","")]
assert len(only)==1 and only[0]["with"]["path"]=="${{ runner.temp }}/tv-synth-export/receipt.json"

with tempfile.TemporaryDirectory() as t:
    d=Path(t)
    for name in ("bin","tmp","tmp/test-inputs",".ac"): (d/name).mkdir()
    (d/"scripts").symlink_to(ROOT/"scripts",target_is_directory=True)
    out=d/"selected"
    trace=d/"trace"
    exe=Path(sys.executable).resolve()
    bindir=d/"bin"
    for name in ("python3","bash","sha256sum"):
        p=bindir/name
        p.write_text(f"#!/bin/bash\nprintf '%s\\n' \"{name} $*\" >> \"$TRACE\"\n"+
                     (f'case "$*" in *tv-ci-lane.py*) exec "{exe}" "$@";; esac\n'
                      'if [ "${@: -1}" = "-" ]; then cat >/dev/null; fi\n' if name=="python3" else "")+"exit 0\n")
        p.chmod(0o700)
    env={"PATH":f"{bindir}:/usr/bin:/bin","JAVA_HOME_21_X64":str(d),"GITHUB_OUTPUT":str(out),
         "GITHUB_RUN_ATTEMPT":"1","RUNNER_TEMP":str(d/"tmp"),"TV_TEST_MODE":"full","TRACE":str(trace),
         "ANDROID_HOME":str(d/"sdk")}
    def marker(scope):
        return f"mode=full\nscope={scope}\nrun=20261220t070200z-01\n" if scope else "mode=full\n"
    def execute(cmd,mark,*,attempt="1"):
        (d/".ac/fingmi593-tv-test").write_text(mark)
        trace.write_text("");out.write_text("")
        r=sp.run(["/bin/bash","-s"],cwd=d,env=env|{"GITHUB_RUN_ATTEMPT":attempt},
                 input=cmd,text=True,capture_output=True,timeout=10)
        return r.returncode,trace.read_text(),out.read_text()
    # Old modes and old scripts retain the same positive or negative routing.
    for scope in ("tv-exo-audio-focus","tv-live-channel-journey","tv-live-channel-tail","tv-local-lines","tv-vod",None):
        for x,y in changed.values():assert execute(x,marker(scope))==execute(y,marker(scope)),scope
    traces=[]
    for i,(x,y) in changed.items():
        if "apt-get" in y:continue  # Already pinned existing timeout/flags; no real package install here.
        rc,log,output=execute(y,marker("tv-p05-mpv-visual"))
        assert rc==0,(i,rc,log)
        traces.append(log.replace(str(d),"<tmp>"))
        if "Select exactly one lane"==new["steps"][i]["name"]:
            assert output=="local_sources=true\nmode=full\n"
            assert execute(x,marker("tv-p05-mpv-visual"))[0]!=0
            assert execute(y,marker("tv-p05-mpv-visual"),attempt="2")[0]!=0
            assert execute(y,marker("tv-p05-mpv-visual")+"\n")[0]!=0
    total="".join(traces)
    for token in ("p05-visual/check-hosted.sh","build-mpv.py <tmp>/tmp/open-media --fetch --package-only --package-guava",
                  "check-tv.sh --stage-package","tv-test-apk.py assemble-l04",
                  "tv-emulator-test.py run <tmp>/tmp/phone-avd <tmp>/tmp/tv-local-sources-work/pair --mode full"):
        assert total.count(token)==1,token
    for token in ("--runner","diagnose","D09","assemble-import","assemble\n","l05-channel/check","p06-audio-focus/check"):
        assert token not in total,token
    print("P05_WORKFLOW_OLD_ROUTE_PARITY 42/42; Bash steps, exact P05/attempt rejection, zero broad/host-probe calls")
    for line in total.splitlines():
        if any(k in line for k in ("--package-only","--stage-package","assemble-l04","check-hosted.sh","tv-emulator-test.py run")):
            print(line)

for path in ("tv-ci-lane.py","tv-ci-receipt.py","tv-emulator-test.py","tv-test-apk.py"):
    ast.parse((HERE.parent/path).read_bytes())
print("P05_TRIGGER_ACL_JOB_STEP_ARTIFACT_UNCHANGED; 7 scoped Bash blocks; no actual compiler/signing/ADB")
