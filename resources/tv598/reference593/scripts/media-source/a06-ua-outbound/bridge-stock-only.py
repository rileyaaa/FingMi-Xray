"""Private qualification for a future ordinary Android 11, stock-only lane.

Not wired to repository Actions. The caller must own the same signed APK
installation, normal launcher and destructive test guest disposal.
"""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from runpy import run_path
import math,re,socket,time

D=Path(__file__).resolve().parent
U=run_path(str(D/"local-stock-ua-workflow.py"))
W=U["W"]; A=U["A"]
PKG=W["PKG"]; CASE="A06_UA_OUTBOUND_VIEW"; ABI="arm64-v8a"
# No version assigned or injected into public runner by this local module.
ASSET_BYTES=217243
ASSET_SHA="c4007359ebc4a0b8ab51d7064aed7c18c0016ca16758234e2e00cb844023b80f"
HEX=re.compile(r"[0-9a-f]{64}\Z")
PLATFORM=("30","1","libndk_translation.so","1")
APK=re.compile(r"package:(/data/app/[A-Za-z0-9_.~+=/-]{1,180}/base[.]apk)\Z")
SDK=("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed")
MIN,MAX=700.,1120.
def need(ok,why):W["needs"](ok,why)

def admitted(ci,tv,current,abi,pin,version,deadline,*,clock=time.monotonic,ports=socket.if_nameindex):
    who=current.who
    d=current.load()
    registered=ci.get("A06_UA_OUTBOUND_STEPS")
    need(type(version) is int and version==ci.get("A06_UA_OUTBOUND_VERSION") and version!=94 and
         registered=={CASE:W["FACTS"]} and type(who) is dict and set(who)=={"run","attempt","source","job"}
         and who["job"]=="android-test" and who["attempt"]=="1"
         and type(who["run"]) is str and re.fullmatch(r"[1-9][0-9]{2,20}",who["run"])
         and type(who["source"]) is str and re.fullmatch("[0-9a-f]{40}",who["source"])
         and d.get("identity")==who and d.get("v")==version and d.get("phase")=="ANDROID_READY" and d.get("final") is None
         and abi==ABI and type(pin) is str and HEX.fullmatch(pin)
         and d.get("tests")=={ABI:{"install":"VERIFIED","apk_sha256":pin,"cases":{CASE:"STARTED"},"proof":{}}}
         and tv.get("PKG")==PKG and {name for _,name in ports()}=={"lo"},"STOCK_ADMISSION")
    need(type(deadline) is float and math.isfinite(deadline) and MIN<=deadline-clock()<=MAX,"TIME_ADMISSION")
    sh=tv["shell"]
    need(tuple(sh("getprop",k,timeout=4) for k in SDK)==PLATFORM and clock()<deadline-90.,"API30_TRANSLATED_STOCK")
    found=sh("pm","path",PKG,timeout=4)
    leaf=APK.fullmatch(found) if type(found) is str else None
    need(leaf is not None and not any(p in ("",".","..") for p in leaf[1].split("/")[1:]),"PACKAGE_PATH")
    h=sh("sha256sum",leaf[1],timeout=7)
    need(type(h) is str and re.fullmatch(re.escape(pin)+r"[ \t]+\*?"+re.escape(leaf[1]),h),
         "PACKAGE_SHA")
    pid=sh("pidof",PKG,timeout=3)
    need(type(pid) is str and A["PID"].fullmatch(pid) and clock()<deadline-90.,"STOCK_PID")
    return (pid,sha256((who["run"]+":"+who["source"]+":A06-outbound").encode()).hexdigest()[:16])

@contextmanager
def opened(tv,p):
    # Private IPv4 route only. An ambiguous acknowledgement never allows
    # sending a second mapping. Clean only our known exact mapping.
    key=f"tcp:{p}"
    need(type(p) is int and 1024<=p<=65535,"REVERSE_PORT")
    def current():
        b=tv["adb"]("reverse","--list",timeout=4)
        need(type(b) is str and len(b)<=400 and b.isascii(),"REVERSE_PACKET")
        return [tuple(x.split()) for x in b.splitlines() if x.strip()]
    def own(v):
        return len(v)==1 and len(v[0]) in (2,3) and v[0][-2:]==(key,key)
    need(current()==[],"REVERSE_PREEXISTING")
    ack=False
    try:
        tv["adb"]("reverse","--no-rebind",key,key,timeout=6)
        ack=True
        need(own(current()),"REVERSE_UNPROVEN")
        yield
    finally:
        if ack:
            found=current()
            if own(found):tv["adb"]("reverse","--remove",key,timeout=5)
            need(current()==[],"REVERSE_RETIRED")

def registered(ci,tv,storage,prefs,receipt,*,abi,apk_sha,version,deadline,media,clock=time.monotonic,sleep=time.sleep,observer=lambda _:None):
    need(type(media) is bytes and len(media)==ASSET_BYTES and sha256(media).hexdigest()==ASSET_SHA,"SEALED_VIDEO")
    pid,serial=admitted(ci,tv,receipt,abi,apk_sha,version,deadline,clock=clock)
    r=W["deps"](); clip,handler=W["fixture"](r,media,ASSET_SHA)
    settings=prefs["settings_reader"](storage,tv,deadline-85.)
    settings.pid=pid
    editor=A["Adapter"](tv["shell"],storage,settings,deadline,serial,now=clock)
    msgs=[]
    def emit(code):
        need(clock()<deadline-40 and len(msgs)<len(W["FACTS"]) and W["FACTS"][len(msgs)]==code,"PHASE_ORDER")
        if code==W["FACTS"][-1]:
            need(clip.quiet() and clip.next==3 and clip.allowed is None,"FINAL_CLIP_RETIRED")
        msgs.append(code);receipt.local_phase(ABI,CASE,code);observer(code)
    verdict=U["run"](lambda address:W["actor"](r,tv,clip,address,deadline-74,clock=clock,sleep=sleep),
         editor,r,lambda:W["listener"](r,clip,handler,lambda p:opened(tv,p)),emit,deadline=deadline)
    need(verdict is True and tuple(msgs)==W["FACTS"] and clip.quiet() and clock()<deadline-40,"INCOMPLETE")
    return True
