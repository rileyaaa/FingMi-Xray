from pathlib import Path
from tempfile import TemporaryDirectory
import runpy, shutil, subprocess, sys
from types import SimpleNamespace
from unittest.mock import patch
root=Path(__file__).resolve().parent
p=runpy.run_path(str(root/"project-scale.py"))
ref=Path(sys.argv[1]).resolve(strict=True)
tool=(ref/"tv-ci-media-helper.py").read_bytes()
ready=p["builder_source"](tool)
assert all(ready.count('"'+n+'"')==1 for n in p["SOURCES"])
assert ready.startswith(tool.decode().split('"RepeatAndroid.java","RedrawRows.java"')[0])
trace=[]
def original(value,generated):trace.append((value,generated))
full=b"PV_MODE_FULL..P05_MODE_BATCH_PRIVATE;..ScaleWhole..PV_COLD_VIEW..P05_COLD_COMPACT_PRIVATE;"
p["verify_code"](full,original,True)
assert trace==[(full,True)]
for raw in (b"",b"PV_MODE_FULL",b"PV_MODE_FULL..P05_MODE_BATCH_PRIVATE;",b"PV_MODE_FULL..P05_MODE_BATCH_PRIVATE;..ScaleWhole..PV_COLD_VIEW"):
    try:p["verify_code"](raw,original,True)
    except ValueError as ex:assert str(ex)=="P05_SCALE_DEX_UNWITNESSED"
    else:raise AssertionError("missing DEX marker accepted")
with TemporaryDirectory(dir=root) as d:
    try:p["build"](None,None,d,builder=ref/"tv-ci-media-helper.py",source=ref/"helper",scope="tv-p05-mpv-visual")
    except ValueError as ex:assert str(ex)=="P05_SCALE_BUILD_SCOPE"
    else:raise AssertionError("unrelated build scope entered")
    assert not list(Path(d).iterdir())
bad=tool+b"# unreviewed edit"
try:p["builder_source"](bad)
except ValueError as ex:assert str(ex)=="P05_SCALE_BUILDER_PIN"
else:raise AssertionError("modified build script admitted")
def refused(expected,fn):
    try:fn()
    except ValueError as error:assert str(error)==expected,(expected,str(error))
    else:raise AssertionError("untrusted source was admitted")

class CompileStart(Exception):pass
src=ref/"media-proof-helper"
with TemporaryDirectory(dir=root) as d:
    tmp=Path(d)
    clone=tmp/"stock"
    clone.mkdir()
    for name in p["BASE"]:
        leaf=src/name
        assert leaf.is_file() and not leaf.is_symlink(),name
        shutil.copyfile(leaf,clone/name)
    observed=[]
    def observe(*argv,**opts):
        command=argv[0]; aligned=tmp/"p05-scale-helper-source"
        assert command[0]==Path("/verified-ci/jbr/bin/javac")
        assert "--release" in command and "17" in command and "-proc:none" in command
        actual=[x for x in command if isinstance(x,Path) and x.suffix==".java"]
        assert {v.name for v in actual}==(set(p["BASE"])-{"AndroidManifest.xml"})|set(p["SOURCES"])
        assert all(v.parent==aligned for v in actual)
        assert (aligned/"AndroidManifest.xml").read_bytes()==(clone/"AndroidManifest.xml").read_bytes()
        whole=(aligned/"WholeProof.java").read_text()
        assert whole.count('"PV_MODE_FULL"')==1 and whole.count('else if(ScaleWhole.MODE.equals(mode))')==1
        assert all(whole.count('"'+mode+'"')==1 for mode in p["CASES"])
        assert whole.count('else if(ScaleWhole.COLD.contains(mode))')==1
        # The newer, legitimate A07 branches and the ability to run prior helper modes do not disappear.
        assert 'done=localGrid(ui,' in whole and 'else if(gridPhase)done=readFrameGrid(ui);' in whole
        assert all((aligned/name).read_bytes()==(clone/name).read_bytes()
                   for name in p["BASE"] if name!="WholeProof.java")
        assert all((aligned/name).read_bytes()==(root/name).read_bytes() for name in p["SOURCES"])
        observed.append("PINNED_COMPILER_ENTRY")
        raise CompileStart  # No AAPT, DEX, signing, Android or external access in preflight.
    with patch.object(subprocess,"run",side_effect=observe):
        try:p["build"](SimpleNamespace(java=Path("/verified-ci/jbr/bin/java"),tools=Path("/verified-ci/sdk/build-tools/37.0.0")),
                       Path("/verified-ci/sdk"),tmp,builder=ref/"tv-ci-media-helper.py",source=clone,scope=p["SCOPE"])
        except CompileStart:pass
        else:raise AssertionError("did not reach exact compiler entry")
    assert observed==["PINNED_COMPILER_ENTRY"]
    whole=clone/"WholeProof.java"; data=whole.read_bytes()
    assert len(data)==p["STOCK_WHOLE_BYTES"]==99_600
    whole.write_bytes(b"P"+data[1:])
    refused("P05_PROJECTION_PIN",lambda:p["cook"](clone,tmp/"bad-pin"))
    whole.write_bytes(data+b" ")
    refused("P05_PROJECTION_SCOPE",lambda:p["cook"](clone,tmp/"wrong-whole-size"))
    whole.write_bytes(data)
    other=clone/"A04VodFixture.java"; original=other.read_bytes()
    other.write_bytes(b" "*96_001)
    refused("P05_PROJECTION_SCOPE",lambda:p["cook"](clone,tmp/"wrong-other-size"))
    other.unlink()
    other.symlink_to(src/"A04VodFixture.java")
    refused("P05_PROJECTION_SCOPE",lambda:p["cook"](clone,tmp/"wrong-leaf-type"))
    assert not any((tmp/n).exists() for n in ("bad-pin","wrong-whole-size","wrong-other-size","wrong-leaf-type"))
print("P05_SCALE_UNSIGNED_RECIPE_HOST 7/7; exact stock compiler dispatch 1/1, projection refusals 4/4; unsigned APK, real DEX, ZIP alignment and signer NOT_RUN")
