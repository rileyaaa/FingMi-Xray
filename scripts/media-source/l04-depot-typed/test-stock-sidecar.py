from pathlib import Path
from runpy import run_path
import sqlite3,time
from types import SimpleNamespace as N

P=Path(__file__).resolve().parent
M=run_path(str(P/"stock-sidecar.py"))
O=run_path(str(P/"test-fixture.py"),init_globals={"DEPOT_TYPES":M["F"]})
A=M["F"];APK="4"*64
PATH="/data/app/~~depotfixture/owned/base.apk"
PKG=M["PKG"]
HOME=PKG+"/.ui.activity.HomeActivity"
def req(ok,code):
    if not ok:raise ValueError(code)
class Runner:
    def __init__(self,bad):
        self.bad=bad;self.calls=[];self.born=False
        self.mapping=None if bad!="foreign_reverse" else "tcp:42022"
    def adb(self,*args,check=True,timeout=0):
        assert timeout>0
        self.calls.append(args)
        if args==("reverse","--list"):
            return "" if self.mapping is None else "(reverse) "+self.mapping+" "+self.mapping
        if args[:2]==("reverse","--no-rebind"):
            assert args[2]==args[3] and self.mapping is None
            self.mapping=args[2]
            return ""
        if args[:2]==("reverse","--remove"):
            assert self.mapping==args[2] and self.bad!="wrong_cleanup_target"
            self.mapping="tcp:43117" if self.bad=="wrong_restored_mapping" else None
            return ""
        raise AssertionError(args)
    def sh(self,*args,check=True,timeout=0):
        assert timeout>0;self.calls.append(args)
        if args==("pm","path",PKG):return "package:"+PATH
        if args==("sha256sum",PATH):return ("5"*64 if self.bad=="wrong_apk" else APK)+"  "+PATH
        if args==("dumpsys","window"):
            return "  mCurrentFocus=Window{abcdef12 u0 "+PKG+"/.ui.activity.HomeActivity}"
        if args==("pidof",PKG):
            return ("3201" if self.born else "") if check else N(returncode=int(not self.born),stdout="3201" if self.born else "")
        if args==("pm","clear",PKG):return "Success"
        if args[:3]==("am","start","-W"):
            assert args[-2:]==("-n",HOME);self.born=True;return "Status: ok"
        if args[0]=="getprop":
            return {"ro.build.version.sdk":"29" if self.bad=="api" else "30","ro.kernel.qemu":"1",
                    "sys.boot_completed":"1","ro.dalvik.vm.native.bridge":"libndk_translation.so"}[args[1]]
        raise AssertionError(args)

for bad,want,phases in ((None,A["STEPS"][-1],3),
   ("rollback","DEPOT_TV_COLD_PRE_LIVE_DEFAULTS",2),
   ("wrong_restored_mapping","V02_LOCAL_REVERSE_RESTORE",3),("foreign_shape","DEPOT_TV_INITIAL_HOME",0),
   ("wrong_apk","DEPOT_TV_SCOPE_INSTALLED_STOCK",0),("api","DEPOT_TV_SCOPE_INSTALLED_STOCK",0),
   ("abi","DEPOT_TV_SCOPE_ENTRY",0),("late","DEPOT_TV_SCOPE_ENTRY",0),
   ("foreign_reverse","DEPOT_TV_SCOPE_REVERSE_PREEXISTING",0),("other_interface","DEPOT_TV_SCOPE_ENTRY",0)):
    x=Runner(bad);cases=[]
    context=(M["CASE"],"armeabi-v7a" if bad=="abi" else "arm64-v8a",30,"1","1"*40,True)
    with sqlite3.connect(":memory:") as db:
        def actor(_d,_modules,l,identity,**_):
            assert identity()
            model=O["Ordinary"](l,db,"old_prune" if bad=="rollback" else None)
            if bad=="foreign_shape":
                another=run_path(str(P/"fixture.py"))
                model.where=another["Home"](3201,"ab1001","FongMi-Xray")
            return model
        try:
            code=M["run"](P.parent,{"PKG":PKG,"HOME":HOME,"shell":x.sh,"adb":x.adb,"require":req},
                context,APK,cases.append,deadline=time.monotonic()+(850. if bad=="late" else 980.),
                interfaces=lambda:((1,"lo"),(2,"eth0")) if bad=="other_interface" else ((1,"lo"),),
                make_movie=lambda:O["mp4"],actor=actor)
        except ValueError as err:code=str(err)
    assert (code,cases)==(want,list(A["STEPS"][:phases])),(bad,code,cases,x.calls)
    if bad in ("abi","late","other_interface"):assert not x.calls
    if bad in ("wrong_apk","api","foreign_reverse"):
        assert ("pm","clear",PKG) not in x.calls and not any(a[:2]==("reverse","--no-rebind") for a in x.calls)
    if bad is None:assert x.mapping is None and sum(a[:2]==("reverse","--remove") for a in x.calls)==1
    if bad=="wrong_restored_mapping":assert x.mapping=="tcp:43117"
print("TV_DEPOT_STOCK_ONLY_SIDECAR_HOST 10/10 actual stock admission modules, localhost, fake guest; no Android")
