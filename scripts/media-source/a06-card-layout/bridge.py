"""Candidate A06 host-side runtime: stock only, normal source editor, no companion."""
from hashlib import sha1
from pathlib import Path
from runpy import run_path
import math,re,socket,time
P=Path(__file__).resolve().parent
J=run_path(str(P/"stock-layout-journey.py"))
C=J["C"]
CASE=J["CASE"];PHASES=J["PHASES"];ABI="arm64-v8a";PKG=J["S"]["PKG"]
V02={"v02-filter-guest.py":"0550a6745d094b36e2df026e2e55d3783d149a4f",
     "v02-filter-normal.py":"6a1a8344f5f840038c0b5c67d708b40f9410e6ce",
     "v02-filter-wire.py":"6cb3c014c4931d93cb5b893e0dc2e4a69915fb3e"}
APK=re.compile(r"package:(/data/app/[A-Za-z0-9_.~+=/-]{1,180}/base[.]apk)\Z")
PIN=re.compile(r"[a-f0-9]{64}\Z")
AID=re.compile(r"[a-f0-9]{40}\Z")
def need(ok,tag):
    if not ok:raise ValueError("A06_LAYOUT_"+tag)
def once(root):
    common=root/"v02-filter"
    for name,want in V02.items():
        f=common/name
        need(f.is_file() and not f.is_symlink() and f.stat().st_size<25000,"BOOTSTRAP_CODE")
        b=f.read_bytes()
        need(sha1(b"blob "+str(len(b)).encode()+bytes(1)+b).hexdigest()==want,"BOOTSTRAP_CODE")
    return run_path(str(common/"v02-filter-guest.py"))

def identity(tv,pin):
    sh=tv["shell"]
    raw=sh("pm","path",PKG,timeout=4)
    owned=APK.fullmatch(raw) if type(raw) is str else None
    if owned is None or not all(p not in ("",".","..") for p in owned[1].split("/")[1:]):return False
    actual=sh("sha256sum",owned[1],timeout=7)
    return type(actual) is str and re.fullmatch(re.escape(pin)+r"[ \t]+\*?"+re.escape(owned[1]),actual) is not None

WARM_LEANBACK_HOME="ae63be6b80bdfae5ce6bddb467c5400dce86f06c"
WARM_SOURCE="app/src/leanback/java/com/fongmi/android/tv/ui/activity/HomeActivity.java"
def warm_source(root):
    file=root.parents[1]/WARM_SOURCE
    if not file.is_file() or file.is_symlink() or not 1000<file.stat().st_size<80000:return False
    data=file.read_bytes()
    return sha1(b"blob "+str(len(data)).encode()+bytes(1)+data).hexdigest()==WARM_LEANBACK_HOME

def run(root,tv,approval,*,pin,report,deadline,clock=time.monotonic,interfaces=socket.if_nameindex,
        warm_offline=False):
    """Read-only approval tuple comes only from the separate owner-bound stock installer.
    Caller must still uninstall original APK, finalize a single bounded receipt,
    and keep raw output out of the artifact. This prototype does not schedule it.
    """
    need(type(approval) is tuple and len(approval)==6 and approval[0:4]==(CASE,ABI,30,"1") and
         type(approval[2]) is int and type(approval[4]) is str and AID.fullmatch(approval[4]) and approval[5] is True
         and type(pin) is str and PIN.fullmatch(pin) and callable(report) and tv.get("PKG")==PKG
         and {n for _,n in interfaces()}=={"lo"} and type(deadline) is float and math.isfinite(deadline)
         and 865<=deadline-clock()<=1120,"HOSTED_SCOPE_NOT_RUN")
    need(type(warm_offline) is bool and (not warm_offline or warm_source(root)),"WARM_REBIND_PRODUCT")
    sh=tv["shell"]
    need(tuple(sh("getprop",p,timeout=4) for p in ("ro.build.version.sdk","sys.boot_completed","ro.kernel.qemu","ro.dalvik.vm.native.bridge"))
         ==("30","1","1","libndk_translation.so") and identity(tv,pin),"PLATFORM_OR_BYTES")
    source=once(root);refs=J["modules"](root)
    storage=refs["tv-ci-source-storage.py"];vod=run_path(str(root/"tv-ci-vod.py"))
    seen=[]
    def emit(phase):
        need(clock()+38<deadline and len(seen)<len(PHASES) and phase==PHASES[len(seen)],"FIXED_FACT_ORDER")
        seen.append(phase)
        report(phase)
    with C["fixture"](warm_offline=warm_offline) as (origin,ledger):
        port=int(origin.rsplit(":",1)[1])
        def execute():
            def seed(addr,title,pid,cut):
                need(title==C["TITLE"] and addr==origin+C["CONFIG"] and identity(tv,pin),"SOURCE_ENTRY")
                actor=source["driver"](tv,storage,cut)
                actor.pid=pid
                need(actor.sh("pidof",PKG,timeout=3)==pid,"SOURCE_OWNER")
                source["config"](actor,ledger,addr,vod)
                return actor.sh("pidof",PKG,timeout=3)==pid
            return J["run"](root,tv,origin,ledger,seed,lambda:identity(tv,pin),deadline=deadline-35.,emit=emit,clock=clock)
        phases=source["use_reverse"](tv,port,execute)
    need(phases==PHASES and tuple(seen)==PHASES[:-1] and tv["adb"]("reverse","--list",timeout=4)=="" and
         identity(tv,pin) and clock()+20<deadline,"ROUTE_OR_FINAL_IDENTITY")
    if warm_offline:print("A06_WARM_RETENTION_NO_CATALOGUE_REQUEST_WITNESSED",flush=True)
    # The caller queries scope-owned package cleanup before publishing the
    # complete test. Existing signing and cleanup mechanisms are unmodified.
    return PHASES[-1]
