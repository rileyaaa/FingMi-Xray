"""Use the real helper gate in a disposable fake guest; no signing/SDK/device."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
X=runpy.run_path(str(HERE/"probe-runner.py"))
K=runpy.run_path(str(HERE/"probe-apk.py"))
MEDIA=HERE.parents[1]/"media-source"
CI=runpy.run_path(str(MEDIA/"tv-ci-receipt.py"))
LANE=runpy.run_path(str(MEDIA/"tv-ci-lane.py"))
WHO=dict(run="501",attempt="1",source="d"*40,job="android-test")
MARK=b"mode=full\nprobe=xray-call\nrun=20261217t164500z-01\n"
os.umask(0o077)

def refused(fn):
    try:fn()
    except ValueError:return
    raise AssertionError("accepted invalid input")

with TemporaryDirectory() as d:
    root=Path(d).resolve();(root/".ac").mkdir();m=root/".ac/fingmi593-tv-test"
    m.write_bytes(MARK)
    assert LANE["xray_probe"](root) and LANE["select_mode"](root)=="full"
    for bad in (MARK.replace(b"20261217",b"20261232"),MARK.replace(b"probe=xray-call",b"probe=other"),
                MARK.replace(b"-01",b"-00"),MARK+b"junk\n",MARK.replace(b"\n",b"\r\n")):
        m.write_bytes(bad);refused(lambda:LANE["select_mode"](root));assert not LANE["xray_probe"](root)
    m.write_bytes(b"mode=full\n");assert not LANE["xray_probe"](root) and LANE["select_mode"](root)=="full"
print("CALL_PROBE_MARKER exact 7/7; normal full unchanged")

dex=b"\x00com.fingmi593.bridge.Bridge\x00go.Seq\x00CHECK_ENTER\x00VERSION_ENTER\x00"
content=("package=org.fingmi593.bridgecallproof\nA: android:testOnly(0x01)=true\n"
         "A: android:allowBackup(0x01)=false\nA: android:usesCleartextTraffic(0x01)=false\n"
         'E: instrumentation (line=6)\nA: name=".BridgeCallProbe"\nA: targetPackage="com.fongmi.android.tv"\n')
files=["AndroidManifest.xml","classes.dex"]
K["verify"](content,files,dex,dex)
for marker,names,code in ((content+"E: service \n",files,dex),(content,files+["lib/a.so"],dex),
                          (content,files,dex+b"https://synthetic.invalid/"),(content.replace('="com.fongmi.android.tv"','="wrong"'),files,dex)):
    refused(lambda:K["verify"](marker,names,code,dex))
print("CALL_PROBE_UNSIGNED 5/5; no extra Android components or native code")

with TemporaryDirectory() as d:
    pair=Path(d).resolve(); apk=pair/"bridge-call-helper.apk"; blob=b"PK\x03\x04SYNTHETIC"
    apk.write_bytes(blob)
    for n in ("signed-pair.json","arm64-v8a.apk","armeabi-v7a.apk"):(pair/n).write_bytes(b"fixture")
    f=pair/"bridge-call-helper.json";pin=hashlib.sha256(blob).hexdigest()
    f.write_text(json.dumps(dict(identity=WHO,sha256=pin,size=len(blob))))
    assert X["artifact"](CI,pair,WHO)==(apk,pin)
    refused(lambda:X["artifact"](CI,pair,{**WHO,"attempt":"2"}))
    apk.write_bytes(blob[:-1]+b"x");refused(lambda:X["artifact"](CI,pair,WHO))
print("CALL_PROBE_ATTEST 3/3")

def instrument(mode,variant):
    phases=X["PROBE"]["MODES"][mode]
    if variant=="INIT_CRASH" and mode=="INIT":
        phases=phases[:3];end="INSTRUMENTATION_RESULT: shortMsg=Process crashed.\nINSTRUMENTATION_CODE: 0\n"
    else:end="INSTRUMENTATION_RESULT: result=VERIFIED\nINSTRUMENTATION_CODE: -1\n"
    return SimpleNamespace(returncode=0,stdout=''.join(f"INSTRUMENTATION_STATUS: phase={x}\nINSTRUMENTATION_STATUS_CODE: 1\n" for x in phases)+end)

for variant in ("ALL_VALID","INIT_CRASH","AFTER_VERDICT_CRASH"):
    calls=[];mode_holder=[]
    def shell(*args,**kw):
        if args[:2]==("am","force-stop"):
            assert args[2]=="com.fongmi.android.tv";calls.append("STOP");return ""
        assert args[:6]==("am","instrument","-w","-r","-e","mode") and args[-1]==X["PKG"]+"/.BridgeCallProbe"
        calls.append(args[6]);mode_holder.append(args[6]);return instrument(args[6],variant)
    def adb(*args,**kw):
        if args==("logcat","-b","crash","-c"):calls.append("CLEAR");return ""
        assert args==("logcat","-d","-b","crash","-v","threadtime","-t","220")
        calls.append("COLLECT")
        if variant=="AFTER_VERDICT_CRASH" and mode_holder==["INIT"]:
            lines=(X["CRASH"]["BEGIN"],"ABI: 'x86_64'","pid: 21, tid: 22, name: fixture >>> com.fongmi.android.tv <<<",
                   "signal 4 (SIGILL), code 1 (ILL_ILLOPC), fault addr 0x12345678")
            return SimpleNamespace(returncode=0,stdout='\n'.join("12-18 00:00:00.000  123  123 F DEBUG : "+s for s in lines))
        return SimpleNamespace(returncode=0,stdout="")
    out=io.StringIO()
    with redirect_stdout(out):X["controls"]("arm64-v8a","com.fongmi.android.tv",adb,shell,lambda s:None,CI["require"])
    good=variant=="ALL_VALID"
    assert len(mode_holder)==(4 if good else 1) and calls[-1]=="STOP"
    assert calls==[step for mode in mode_holder for step in ("STOP","CLEAR",mode,"COLLECT")]+["STOP"]
    assert ("PROCESS_CRASH" in out.getvalue())==(not good) and "12345678" not in out.getvalue()
    if not good:assert out.getvalue().count("INIT_BLOCKED")==3
    print("PASS",variant,"CALLS",len(mode_holder))
print("CALL_PROBE_RUN 3/3; no APK signature, no device")
