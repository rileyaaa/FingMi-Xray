from pathlib import Path
from tempfile import TemporaryDirectory
import runpy, sys
root=Path(__file__).resolve().parent
p=runpy.run_path(str(root/"project-scale.py"))
ref=Path(sys.argv[1]).resolve(strict=True)
tool=(ref/"tv-ci-media-helper.py").read_bytes()
ready=p["builder_source"](tool)
assert all(ready.count('"'+n+'"')==1 for n in p["SOURCES"])
assert ready.startswith(tool.decode().split('"RepeatAndroid.java","RedrawRows.java"')[0])
trace=[]
def original(value,generated):trace.append((value,generated))
full=b"PV_MODE_FULL..P05_MODE_BATCH_PRIVATE;..ScaleWhole"
p["verify_code"](full,original,True)
assert trace==[(full,True)]
for raw in (b"",b"PV_MODE_FULL",b"PV_MODE_FULL..P05_MODE_BATCH_PRIVATE;"):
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
print("P05_SCALE_UNSIGNED_RECIPE_HOST 7/7; unsigned APK, real DEX, ZIP alignment and signer NOT_RUN")
