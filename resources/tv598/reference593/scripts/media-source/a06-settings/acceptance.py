"""Private host staging adapter for one future isolated settings verification."""
from pathlib import Path
import re
import runpy
import time

HERE=Path(__file__).resolve().parent
P=runpy.run_path(str(HERE/"settings-persistence.py"))
PKG=P["PKG"]
CASE="A06_PREFS"
PIN=re.compile(r"[a-f0-9]{64}\Z")
APK=re.compile(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)\Z")
BOUND=(420,1120)

def need(ok,code):
    if not ok:raise ValueError(code)

def plan(ci,runner,storage,receipt,*,abi,expected,deadline):
    who=receipt.who
    before=receipt.load(); entry=before.get("tests",{}).get(abi,{})
    need(abi=="arm64-v8a" and isinstance(expected,str) and PIN.fullmatch(expected) is not None and
         who.get("attempt")=="1" and who.get("job")=="android-test"
         and before.get("identity")==who and before.get("v")==ci["A06_SETTINGS_VERSION"]
         and before.get("phase")=="ANDROID_READY" and entry.get("install")=="VERIFIED"
         and entry.get("apk_sha256")==expected and entry.get("cases",{}).get(CASE)=="STARTED"
         and CASE not in entry.get("proof",{}), "A06_STOCK_INSTALL_IDENTITY")
    need(type(deadline) is float,"A06_SETTINGS_DEADLINE_SCOPE")
    # Leave enough time to independently re-check the current installed file
    # and still give the existing preference walk the minimum full window.
    if not BOUND[0]+10 <= deadline-time.monotonic() <= BOUND[1]:
        return False
    sh=runner["shell"]
    pm=sh("pm","path",PKG,timeout=3)
    app=APK.fullmatch(pm) if isinstance(pm,str) else None
    need(app is not None and ".." not in app[1],"A06_STOCK_INSTALL_PATH")
    alive=sh("sha256sum",app[1],timeout=4)
    need(isinstance(alive,str) and alive.split()==[expected,app[1]],"A06_CURRENT_APK_DIGEST")
    if deadline-time.monotonic()<BOUND[0]:
        return False
    confirmed=[]
    def phase(value):
        i=len(confirmed)
        need(i<len(P["PHASES"]) and P["PHASES"][i]==value,"A06_PHASE_ORDER")
        receipt.local_phase(abi,CASE,value)
        confirmed.append(value)
    ok=P["run"](runner,storage,(CASE,abi,30,"1",True,True),phase,deadline=deadline)
    need(ok is True and tuple(confirmed)==P["PHASES"],"A06_COLD_EVIDENCE_INCOMPLETE")
    return True
