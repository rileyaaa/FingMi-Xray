"""Current same-job stock package + one fixed A06 User-Agent scenario."""
from hashlib import sha256
from pathlib import Path
from runpy import run_path
import math,re,time

D=Path(__file__).resolve().parent
A=run_path(str(D/"ua-stock-android-adapter.py"))
CASE="A06_USER_AGENT"
BOUND=(630,1120)

def need(b,lod):
    if not b:raise ValueError(lod)
def plan(ci,runner,storage,prefs,receipt,*,abi,expected,deadline,
         clock=time.monotonic,attach=A["attach"]):
    state=receipt.load(); who=receipt.who
    need(set(who)=={"run","attempt","source","job"} and who["attempt"]=="1" and who["job"]=="android-test"
         and abi=="arm64-v8a" and type(expected) is str and re.fullmatch(r"[a-f0-9]{64}",expected) and
         state.get("identity")==who and state.get("v")==ci["A06_UA_VERSION"] and state.get("phase")=="ANDROID_READY"
         and state.get("tests")=={abi:{"install":"VERIFIED","cases":{CASE:"STARTED"},"proof":{},"apk_sha256":expected}},
         "A06_UA_STOCK_RECEIPT_IDENTITY")
    need(type(deadline) is float and math.isfinite(deadline),"A06_UA_HOSTED_BUDGET")
    if not BOUND[0]<=deadline-clock()<=BOUND[1]:return False
    need(ci["A06_UA_STEPS"]=={CASE:A["API"]["RESULTS"]},"A06_UA_RECEIPT_SCHEMA")
    phase=[]
    def emit(tag):
        need(clock()<deadline-55. and len(phase)<len(A["API"]["RESULTS"]) and
             tag==A["API"]["RESULTS"][len(phase)],"A06_UA_RECEIPT_ORDER")
        receipt.local_phase(abi,CASE,tag);phase.append(tag)
        print(abi,CASE,tag,"VERIFIED",flush=True)
    serial=sha256(("A06-UA:"+who["run"]+":"+who["source"]).encode()).hexdigest()[:16]
    okay=attach(runner["shell"],runner,storage,prefs,emit,expected,
                deadline=deadline,confirmed=True,shell_id=serial)
    need(okay is True and tuple(phase)==A["API"]["RESULTS"] and clock()<deadline-54.,
         "A06_UA_RECEIPT_INCOMPLETE")
    return True
