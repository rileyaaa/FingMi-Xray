"""Device entry for a future stock A05 lane, not an installer or runner trigger."""
from pathlib import Path
import re,runpy,socket,time
D=Path(__file__).resolve().parent
P=runpy.run_path(str(D/"stock.py"))
J=P["J"];APP=P["APP"];PHASES=J["PHASES"]
def run(tv,report,abi,apk_hash,deadline,*,same_install,reverse,loopback=None,stock=None):
 sh=tv["shell"];adb=tv["adb"]
 local=(lambda:{n for _,n in socket.if_nameindex()}=={"lo"}) if loopback is None else loopback
 J["check"](abi=="arm64-v8a" and type(apk_hash) is str and re.fullmatch(r"[a-f0-9]{64}",apk_hash) is not None and
      type(deadline) is float and 630<=deadline-time.monotonic()<=1120 and local() is True,
      "A05_STOCK_ENTRY_SCOPE")
 J["check"](tuple(sh("getprop",n,timeout=3) for n in ("ro.build.version.sdk","ro.kernel.qemu",
      "ro.dalvik.vm.native.bridge","sys.boot_completed"))==("30","1","libndk_translation.so","1")
      and same_install(sh,apk_hash) is True and adb("reverse","--list",timeout=4)=="","A05_STOCK_ENTRY_SCOPE")
 if stock is None:stock=P["Stock"]
 seen=[]
 def event(fact):
  J["check"](fact in PHASES and len(seen)<len(PHASES) and fact==PHASES[len(seen)],"A05_STOCK_ENTRY_ORDER")
  seen.append(fact)
  if fact!=PHASES[-1]:report(fact)
 with J["fixture"]() as (origin,led):
  port=int(origin.rsplit(":",1)[1])
  with reverse(tv,port):
   d=stock(tv,origin,deadline,lambda:same_install(sh,apk_hash),True,led)
   J["check"](J["flow"](d,origin,led,event,deadline=deadline) is True and tuple(seen)==PHASES,
        "A05_STOCK_ENTRY_PATH_INCOMPLETE")
 J["check"](adb("reverse","--list",timeout=4)=="" and same_install(sh,apk_hash) is True,"A05_STOCK_ENTRY_CLEANUP")
 # The final report belongs to the caller only after same-owner package uninstall.
 return True
