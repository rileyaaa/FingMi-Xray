"""Private package-identity gate before ordinary stock TV category actions."""
from pathlib import Path
import re
import runpy
import time
HERE=Path(__file__).resolve().parent
G=runpy.run_path(str(HERE/"v02-filter-guest.py"))
PKG=G["PKG"]
CASE="V02_FILTER"
PIN=re.compile("[a-f0-9]{64}")
BASE=re.compile(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)")
ORDER=("INITIAL_EMPTY","FILTER_BLUE","REFRESH_BLUE","CLEAR_FILTER","CHANGE_SITE","NORMAL_EXIT")
FLOOR=G["WORK_MIN"]+G["RESERVE"]

def need(ok,reason):
    if not ok:raise ValueError(reason)

def plan(ci,runner,storage,vod,receipt,*,abi,expected,deadline):
    who=receipt.who
    loaded=receipt.load()
    row=loaded.get("tests",{}).get(abi,{})
    need(abi=="arm64-v8a" and type(expected) is str and PIN.fullmatch(expected) and
         who.get("attempt")=="1" and who.get("job")=="android-test" and
         loaded.get("v")==ci["V02_FILTERS_VERSION"] and loaded.get("identity")==who and
         loaded.get("phase")=="ANDROID_READY" and row.get("install")=="VERIFIED" and
         row.get("apk_sha256")==expected and row.get("cases",{}).get(CASE)=="STARTED" and
         CASE not in row.get("proof",{}),"V02_LOCAL_STOCK_INSTALL_IDENTITY")
    need(type(deadline) is float,"V02_LOCAL_DEADLINE_SCOPE")
    if not FLOOR+10<=deadline-time.monotonic()<=1120:return False
    sh=runner["shell"]
    pm=sh("pm","path",PKG,timeout=3)
    p=BASE.fullmatch(pm) if type(pm) is str else None
    need(p and ".." not in p[1],"V02_LOCAL_STOCK_INSTALL_PATH")
    pin=sh("sha256sum",p[1],timeout=4)
    need(type(pin) is str and pin.split()==[expected,p[1]],"V02_LOCAL_CURRENT_APK_DIGEST")
    if deadline-time.monotonic()<FLOOR:return False
    marks=[]
    def add(name):
        i=len(marks)
        need(i<len(ORDER) and name==ORDER[i],"V02_LOCAL_RECEIPT_PHASE_SCOPE")
        receipt.local_phase(abi,CASE,name)
        marks.append(name)
    done=G["run"](runner,storage,vod,(CASE,abi,30,"1",True,True),add,deadline=deadline)
    need(done is True and tuple(marks)==ORDER,"V02_LOCAL_INCOMPLETE")
    return True
