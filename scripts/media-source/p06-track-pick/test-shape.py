"""Actual same workflow Bash and private selector/version paths. No actions are dispatched."""
from pathlib import Path
from tempfile import TemporaryDirectory
import ast,os,re,runpy,subprocess,textwrap

D=Path(__file__).resolve().parent
ROOT=D.parent
W=ROOT.parent.parent/".github/workflows/fingmi593-tv-test.yml"
t=W.read_text()
assert t.split("jobs:",1)[0]=='name: TV 593 isolated Android test (no release)\n"on":\n  push:\n    branches: [FingMi-Xray_5.9.3-clean]\n    paths: [\'.ac/fingmi593-tv-test\']\npermissions:\n  contents: read\n'
assert t.count("uses: actions/upload-artifact@")==1
assert t.count("path: ${{ runner.temp }}/tv-synth-export/receipt.json")==1
routes=re.findall(r"grep -Eqx '([^']*p06-track-pick[^']*)'",t)
assert len(routes)==6
for path in routes:
    for marker,rc in (("scope=tv-p06-track-pick",0),("scope=tv-exo-audio-focus",0),
                      ("scope=tv-p05-aspect-exit",0),("scope=tv-p06-track-pick-typo",1)):
        assert subprocess.run(["/usr/bin/grep","-Eqx",path],input=marker+"\n",check=False,text=True,timeout=2).returncode==rc
blocks=re.findall(r"(?m)^        run: \|\n((?:^          [^\n]*\n|^\n)+)",t)
assert len(blocks)==9
for block in blocks:
    check=subprocess.run(["/usr/bin/bash","-n"],input=textwrap.dedent(block),text=True,check=True,capture_output=True,timeout=2)
    assert not check.stderr,check.stderr
assert t.count("bash scripts/media-source/p06-track-pick/check-hosted.sh")==1
assert t.count("bash scripts/media-source/p05-aspect-exit/check-hosted.sh")==1
lane=runpy.run_path(str(ROOT/"tv-ci-lane.py"))
ci=runpy.run_path(str(ROOT/"tv-ci-receipt.py"))
host=runpy.run_path(str(D/"hosted_audio.py"))
assert ci["P06_TRACK_PICK_VERSION"]==80 and ci["P06_TRACK_PICK_STEPS"]=={host["CASE"]:host["STEPS"]}
ta=ast.parse((ROOT/"tv-emulator-test.py").read_text())
fn=[n for n in ta.body if type(n) is ast.FunctionDef and n.name in ("tv_regression_mode","regression_version")]
with TemporaryDirectory() as tmp:
    p=Path(tmp);env={"CI":ci,"LANES":lane,"Path":Path,"__file__":str(p/"scripts/media-source/tv-emulator-test.py")}
    exec(compile(ast.Module(body=fn,type_ignores=[]),"<normal-track-only-regression-guard>","exec"),env)
    b=p/".ac/fingmi593-tv-test";b.parent.mkdir()
    for name,v in (("tv-p06-track-pick",80),("tv-exo-audio-focus",61),("tv-p05-aspect-present",68),("tv-p05-aspect-exit",79)):
        b.write_text(f"mode=full\nscope={name}\nrun=20261221t112900z-01\n")
        assert lane["select_mode"](p)=="full" and lane["tv_stock_with_helper_pack"](p)
        assert lane["tv_p06_track_pick"](p) is (v==80) and env["regression_version"]("full")==v
    for value in (b"mode=full\nscope=tv-p06-track-pick\n",b"mode=synthetic-media\nscope=tv-p06-track-pick\n"):
        b.write_bytes(value)
        assert not lane["tv_p06_track_pick"](p)
print("P06 NORMAL SCOPE: nine Bash blocks, six route guards, exact v80, prior v61/v68/v79 remain separate")
