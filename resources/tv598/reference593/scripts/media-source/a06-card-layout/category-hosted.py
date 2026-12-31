"""A06 category-only hosted adapter: reuse the admitted stock APK and ordinary UI."""
from pathlib import Path
from runpy import run_path
import math
import socket
import time

D=Path(__file__).resolve().parent
J=run_path(str(D/"category-journey.py"))
B=run_path(str(D/"bridge.py"))
V=J["V"]
CASE,PHASES=J["CASE"],J["STEPS"]
ABI,PKG=B["ABI"],B["PKG"]
MIN_REMAINING=900.
OUTER_ROUTE_RESERVE=36.

def need(ok,reason):
    V["need"](ok,reason)

def run(root,tv,approval,*,pin,report,deadline,interfaces=socket.if_nameindex,passive=False):
    """Emit each scoped fact in order. Leave the final fact to the owning runner."""
    need(type(approval) is tuple and len(approval)==6 and
         approval[:4]==(CASE,ABI,30,"1") and type(approval[2]) is int and
         type(approval[4]) is str and B["AID"].fullmatch(approval[4]) and approval[5] is True and
         type(passive) is bool and type(pin) is str and B["PIN"].fullmatch(pin) and callable(report) and tv.get("PKG")==PKG and
         type(deadline) is float and math.isfinite(deadline) and
         MIN_REMAINING<=deadline-time.monotonic()<=1120 and
         {name for _,name in interfaces()}=={"lo"},"HOSTED_SCOPE_NOT_RUN")
    sh=tv["shell"]
    props=("ro.build.version.sdk","sys.boot_completed","ro.kernel.qemu","ro.dalvik.vm.native.bridge")
    identity=lambda:B["identity"](tv,pin)
    need(tuple(sh("getprop",p,timeout=4) for p in props)==("30","1","1","libndk_translation.so")
         and identity(),"HOSTED_PLATFORM_OR_BYTES")
    source=B["once"](root); refs=B["J"]["modules"](root)
    prefs=refs["a06-settings/settings-persistence.py"]
    storage=refs["tv-ci-source-storage.py"]
    vod=run_path(str(root/"tv-ci-vod.py"))
    need(prefs["CARD_SIZE_HOME_TITLE"]==J["C"]["TITLE"],"HOSTED_SOURCE_PIN")
    seen=[]
    expire=deadline-OUTER_ROUTE_RESERVE

    def emit(fact):
        need(time.monotonic()<expire and len(seen)<len(PHASES)-1 and
             fact==PHASES[len(seen)] and identity(),"HOSTED_PROOF_ORDER")
        seen.append(fact); report(fact)

    with V["fixture"]() as (origin,ledger):
        port=int(origin.rsplit(":",1)[1])

        def execute():
            # Stock Settings' reader deliberately cannot access VodActivity.
            # The previously admitted V02 category reader keeps that boundary;
            # both readers must independently agree on Home WMS + app PID.
            d=prefs["settings_reader"](storage,tv,expire-55.,source=J["C"]["TITLE"])
            d.pid=d.sh("pidof",PKG,timeout=3)

            def category_driver(pid,cut,home):
                x=source["driver"](tv,storage,cut)
                x.pid=pid
                need(d.pid==pid and x.sh("pidof",PKG,timeout=3)==pid and
                     d.owns(PKG,"HomeActivity")==x.owns(PKG,"HomeActivity")==home,
                     "HOSTED_HOME_DRIVER_OWNER")
                return x

            def seed(address,name,pid,cut):
                home=d.screen("HomeActivity")
                need(name==J["C"]["TITLE"] and address==origin+J["C"]["CONFIG"] and
                     identity(),"HOSTED_SEED_SCOPE")
                x=category_driver(pid,cut,home)
                restore=run_path(str(D/"config-return-owned.py"))["seed"]
                restore(source["config"],x,ledger,address,vod)
                x.wait(lambda:ledger.read(pid,time.monotonic()),"A06_CATEGORY_SIZE_HOSTED_SEED_BODY",12)
                return identity() and d.pid==x.pid==x.sh("pidof",PKG,timeout=3)==pid and x.owns(PKG,"HomeActivity")==home

            def observe(pid,index,cut):
                home=d.screen("HomeActivity")
                x=category_driver(pid,cut,home)
                pair=V["visit"](x,tv,ledger,identity,index,deadline=cut,passive=passive)
                need(d.pid==pid and d.owns(PKG,"HomeActivity")==home,"HOSTED_HOME_DRIVER_RETURN")
                return pair

            return J["journey"](prefs,d,observe,seed,origin,ledger,identity,deadline=expire,emit=emit)

        last=source["use_reverse"](tv,port,execute)
    need(last==PHASES[-1] and tuple(seen)==PHASES[:-1] and identity() and
         tv["adb"]("reverse","--list",timeout=4)=="" and time.monotonic()+12.<deadline,
         "HOSTED_CLEAN_RETURN")
    return last
