import ast,hashlib,runpy,re,subprocess,sys,textwrap
from pathlib import Path
from tempfile import TemporaryDirectory
p=Path(__file__).resolve().parent.parent
path=p.parent.parent/".github/workflows/fingmi593-tv-test.yml"
workflow=path.read_text()
head=workflow.split("jobs:",1)[0]
assert head=='name: TV 593 isolated Android test (no release)\n"on":\n  push:\n    branches: [FingMi-Xray_5.9.3-clean]\n    paths: [\'.ac/fingmi593-tv-test\']\npermissions:\n  contents: read\n'
assert workflow.count("uses: actions/upload-artifact@")==1
assert workflow.count("path: ${{ runner.temp }}/tv-synth-export/receipt.json")==1
assert workflow.count("p05-aspect-(present|exit)")==6
guards=re.findall(r"grep -Eqx '([^']*p05-aspect-\(present\|exit\)[^']*)'",workflow)
assert len(guards)==6
for guard in guards:
    for marker,rc in (("scope=tv-p05-aspect-exit",0),("scope=tv-p05-aspect-present",0),
                      ("scope=tv-p05-aspect-exit-typo",1),("scope=tv-unknown",1)):
        assert subprocess.run(["/usr/bin/grep","-Eqx",guard],input=marker+"\n",text=True,timeout=2).returncode==rc
assert workflow.count("bash scripts/media-source/p05-aspect-exit/check-hosted.sh")==1
assert workflow.count("bash scripts/media-source/p05-tv-aspect/check-hosted.sh")==1
assert "bash scripts/xray-android-repro/check-tv.sh --stage-package" in workflow
blocks=re.findall(r"(?m)^        run: \|\n((?:^          [^\n]*\n|^\n)+)",workflow)
assert len(blocks)==9
for block in blocks:
    cmd=subprocess.run(["/usr/bin/bash","-n"],input=textwrap.dedent(block),text=True,check=True,timeout=2,capture_output=True)
    assert not cmd.stderr,cmd.stderr
lane=runpy.run_path(str(p/"tv-ci-lane.py"))
ci=runpy.run_path(str(p/"tv-ci-receipt.py"))
assert ci["P05_ASPECT_EXIT_VERSION"]==79 and ci["P05_ASPECT_VERSION"]==68
assert ci["P05_ASPECT_EXIT_STEPS"]=={"P05_H264_ASPECT_EXIT":("NORMAL_BACK_AND_RELEASE",)}
assert len(ci["P05_ASPECT_STEPS"]["P05_H264_TV_ASPECT"])==7
test=ast.parse((p/"tv-test-apk.py").read_text())
method=ast.parse((p/"tv-emulator-test.py").read_text())
owner=[n for n in method.body if isinstance(n,ast.FunctionDef) and n.name in ("tv_regression_mode","regression_version")]
assert len(owner)==2
compiled=compile(ast.Module(body=owner,type_ignores=[]),"<existing-version-hook>","exec")
with TemporaryDirectory() as tmp:
    root=Path(tmp);env={"LANES":lane,"CI":ci,"__file__":str(root/"scripts/media-source/tv-emulator-test.py"),"Path":Path}
    exec(compiled,env)
    marker=root/".ac/fingmi593-tv-test"
    marker.parent.mkdir()
    for scope,flag,old,v in (("tv-p05-aspect-exit",True,False,79),("tv-p05-aspect-present",False,True,68),
                           ("tv-p05-mpv-visual",False,False,64),("tv-vod-line-fallback",False,False,69)):
        marker.write_text(f"mode=full\nscope={scope}\nrun=20261221t110900z-01\n")
        assert lane["select_mode"](root)=="full" and lane["tv_stock_with_helper_pack"](root)
        assert lane["tv_p05_aspect_exit"](root) is flag and lane["tv_p05_aspect"](root) is old
        assert env["regression_version"]("full")==v
    marker.write_text("mode=full\nscope=tv-p05-aspect-exit\nrun=20261221t110900z-01\n")
    assert not lane["tv_stock_only_pack"](root)
    assert isinstance(test,ast.Module) and isinstance(method,ast.Module)
    for raw in (b"scope=tv-p05-aspect-exit\n",marker.read_bytes()+b"\n",
                marker.read_bytes().replace(b"full",b"synthetic-media")):
        marker.write_bytes(raw)
        assert not lane["tv_p05_aspect_exit"](root)
print(f"P05 EXIT ONLY SCOPE: {len(blocks)} Bash blocks, exclusive marker, new one-fact receipt, old 7 unchanged")
