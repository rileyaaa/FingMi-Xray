"""The existing tv-settings-prefs stock-only scope; sign/install is outside this adapter."""
from hashlib import sha256
from pathlib import Path
from runpy import run_path
import math,re,socket,time

D=Path(__file__).resolve().parent
B=D.parent
F=run_path(str(D/"fixture.py"));J=run_path(str(D/"journey.py"));A=run_path(str(D/"android.py"))
REVERSE=run_path(str(B/"a06-ua-outbound/bridge-stock-only.py"))["opened"]
CASE="A06_INCOGNITO_HISTORY";ABI="arm64-v8a";PKG="com.fongmi.android.tv"
MIN,MAX=830.,1120.
HEX=re.compile(r"[a-f0-9]{64}")
APK=re.compile(r"package:(/data/app/[A-Za-z0-9_.~+=/-]{1,180}/base[.]apk)")
SDK=("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed")
PLATFORM=("30","1","libndk_translation.so","1")
N=F["need"]

def identity(sh,pin):
    path=sh("pm","path",PKG,timeout=4)
    ok=APK.fullmatch(path) if type(path) is str else None
    N(ok is not None and all(x not in ("",".","..") for x in ok[1].split("/")[1:]),"STOCK_PACKAGE_PATH")
    check=sh("sha256sum",ok[1],timeout=7)
    N(type(check) is str and re.fullmatch(re.escape(pin)+r"[ \t]+\*?"+re.escape(ok[1]),check),
      "STOCK_PACKAGE_HASH")
    pid=sh("pidof",PKG,timeout=3)
    N(type(pid) is str and re.fullmatch(r"[1-9][0-9]{0,9}",pid),"STOCK_PID")
    return pid

def admitted(ci,tv,receipt,abi,pin,version,deadline,*,clock=time.monotonic,interfaces=socket.if_nameindex):
    who=receipt.who;doc=receipt.load()
    N(type(version) is int and version==ci.get("A06_INCOGNITO_VERSION")==96 and
      type(who) is dict and set(who)=={"run","attempt","source","job"} and who["attempt"]=="1" and
      who["job"]=="android-test" and type(who["run"]) is str and
      re.fullmatch(r"[1-9][0-9]{2,20}",who["run"]) and type(who["source"]) is str and
      re.fullmatch(r"[a-f0-9]{40}",who["source"]) and doc.get("v")==version and doc.get("identity")==who
      and doc.get("phase")=="ANDROID_READY" and doc.get("final") is None and abi==ABI and
      type(pin) is str and HEX.fullmatch(pin) and ci["A06_INCOGNITO_STEPS"]=={CASE:J["PHASES"]} and
      doc.get("tests")=={ABI:{"install":"VERIFIED","apk_sha256":pin,"cases":{CASE:"STARTED"},"proof":{}}} and
      tv.get("PKG")==PKG and {n for _,n in interfaces()}=={"lo"},"STOCK_SCOPE")
    N(type(deadline) is float and math.isfinite(deadline) and MIN<=deadline-clock()<=MAX,"STOCK_TIME")
    sh=tv["shell"]
    N(tuple(sh("getprop",k,timeout=4) for k in SDK)==PLATFORM,"PLATFORM")
    return identity(sh,pin)

def run(ci,tv,receipt,*,abi,apk_sha,version,deadline,media,clock=time.monotonic,sleep=time.sleep,
        observer=lambda _:None):
    N(type(media) is bytes and (len(media),sha256(media).hexdigest())==F["SEALED"],"SEALED_MEDIA")
    origin_pid=admitted(ci,tv,receipt,abi,apk_sha,version,deadline,clock=clock)
    prefs=run_path(str(B/"a06-settings/settings-persistence.py"))
    storage=run_path(str(B/"tv-ci-source-storage.py"))
    vod=run_path(str(B/"tv-ci-vod.py"))
    clip=F["Clip"](media)
    seen=[]
    def emit(label):
        N(clock()<deadline-20 and tuple(seen)==J["PHASES"][:len(seen)] and len(seen)<len(J["PHASES"])
          and label==J["PHASES"][len(seen)],"RECEIPT_ORDER")
        seen.append(label)
        if label!=J["PHASES"][-1]:
            receipt.local_phase(ABI,CASE,label);observer(label)
    with F["listen"](clip,lambda port:REVERSE(tv,port)) as address:
        guest=A["Guest"](tv,prefs,storage,vod,clip,address,deadline,origin_pid,clock=clock,sleep=sleep)
        N(J["run"](guest,emit,deadline=deadline-38.,clock=clock) is True and tuple(seen)==J["PHASES"],
          "JOURNEY_INCOMPLETE")
        pid=guest.current_pid()
    N(pid is not None and clip.quiet() and clip.n==len(F["PLAN"]) and clock()<deadline-14. and
      tv["adb"]("reverse","--list",timeout=4)=="" and identity(tv["shell"],apk_sha)==pid,"OWNED_CLEANUP")
    final=J["PHASES"][-1]
    receipt.local_phase(ABI,CASE,final);observer(final)
    return True
