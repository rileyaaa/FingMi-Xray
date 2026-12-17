"""Run fixed offline bridge calls only on the attested disposable dual-ABI Android 11 AVD."""
import hashlib
import json
from pathlib import Path
import re
import runpy

HERE=Path(__file__).resolve().parent
PKG="org.fingmi593.bridgecallproof"
PROBE=runpy.run_path(str(HERE/"probe-receipt.py"))
CRASH=runpy.run_path(str(HERE.parent/"native-crash-summary.py"))


def artifact(ci,pair,who):
    path=pair/"bridge-call-helper.apk"
    ci["exact_dir"](pair)
    ci["require"]({p.name for p in pair.iterdir()}=={"signed-pair.json","bridge-call-helper.json",
                   path.name,"arm64-v8a.apk","armeabi-v7a.apk"},"XRAY_CALL_PROBE_INPUT")
    pin=json.loads(ci["read_fixed"](pair/"bridge-call-helper.json",512).decode("ascii"),object_pairs_hook=ci["unique"])
    ci["require"](type(pin) is dict and set(pin)=={"identity","sha256","size"} and pin["identity"]==who and
                  type(pin["sha256"]) is str and re.fullmatch(r"[a-f0-9]{64}",pin["sha256"]) and
                  type(pin["size"]) is int and 0<pin["size"]<=65536,"XRAY_CALL_PROBE_INPUT")
    body=ci["read_fixed"](path,pin["size"])
    ci["require"](body.startswith(b"PK\x03\x04") and len(body)==pin["size"] and
                  hashlib.sha256(body).hexdigest()==pin["sha256"],"XRAY_CALL_PROBE_INPUT")
    return path,pin["sha256"]


def controls(abi,target,adb,shell,sleep,require):
    # A fresh instrumentation process per distinct boundary, never a retry. The
    # private crash buffer is cleared first; only the single target record counts.
    blocked=False
    for mode in PROBE["MODES"]:
        if blocked:
            print(abi,"XRAY_CALL",mode,"NOT_RUN","INIT_BLOCKED")
            continue
        shell("am","force-stop",target,timeout=8)
        adb("logcat","-b","crash","-c",timeout=5)
        result=shell("am","instrument","-w","-r","-e","mode",mode,PKG+"/.BridgeCallProbe",timeout=16,check=False)
        evidence=PROBE["classify"](mode,result)
        sleep(1.0)  # Let debuggerd finish a tombstone before identifying the next fresh process.
        tomb=adb("logcat","-d","-b","crash","-v","threadtime","-t","220",timeout=6,check=False)
        info=CRASH["classify"](tomb.stdout,None,fresh_private_probe=True) if not tomb.returncode else ()
        observed="PROCESS_CRASH" if info else evidence.result
        print(abi,"XRAY_CALL",mode,observed,evidence.boundary)
        for line in info:print(abi,"XRAY_CALL",mode,line)
        # The scope is diagnostic, not a permissive substitute for any case.
        # Avoid re-entering an already refused bootstrap for the later modes.
        if mode=="INIT" and observed!="VERIFIED":blocked=True
    shell("am","force-stop",target,timeout=8)


def run(tv,abi,app,expected,helper,pin,report):
    require,adb,shell=tv["require"],tv["adb"],tv["shell"]
    require(not shell("pm","list","packages",PKG),"XRAY_CALL_PROBE_PREEXISTING")
    report.install(abi,"STARTED")
    tv["package_info"](abi,app,expected)
    try:
        report.install(abi,"VERIFIED")
        res=adb("install","-t","--streaming","--no-incremental",str(helper),timeout=35,check=False)
        require(res.returncode==0 and "Success" in res.stdout.splitlines(),"XRAY_CALL_PROBE_INSTALL")
        try:
            path=re.fullmatch(r"package:(/data/app/[A-Za-z0-9_+./~=-]+/base\.apk)",shell("pm","path",PKG))
            require(path is not None,"XRAY_CALL_PROBE_INSTALLED_PATH")
            check=re.fullmatch(r"([a-f0-9]{64})[ \t]+\*?"+re.escape(path[1]),shell("sha256sum",path[1]))
            require(check is not None and check[1]==pin,"XRAY_CALL_PROBE_INSTALLED_HASH")
            controls(abi,tv["PKG"],adb,shell,tv["time"].sleep,require)
        finally:
            require("Success" in adb("uninstall",PKG,timeout=30),"XRAY_CALL_PROBE_UNINSTALL")
    finally:
        require("Success" in adb("uninstall",tv["PKG"],timeout=30),"XRAY_CALL_PROBE_PRODUCT_CLEANUP")
