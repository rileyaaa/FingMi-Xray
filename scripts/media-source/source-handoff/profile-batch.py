"""Normal source switching + ordinary source backup, one existing stock TV pair."""
from pathlib import Path
import math,re,runpy,socket,time

HOME=Path(__file__).resolve().parent
H=runpy.run_path(str(HOME/"hosted.py"))
W=runpy.run_path(str(HOME/"wire.py"))
E=runpy.run_path(str(HOME/"entry.py"))
S=runpy.run_path(str(HOME/"source-switch-outcomes.py"))
need=W["L"]["need"]
PKG=H["PKG"]
GENERATOR=E["GENERATOR"]
# Reserve at least the complete existing storage active+cleanup budget. The
# source step itself finishes early when witnessed. No second Android lease.
SOURCE_MIN=380
SOURCE_MAX=430
STORAGE_RESERVE=675

def source_deadline(now,end):
    # The caller constructs an absolute capped deadline. Compare it against
    # the same absolute bound: subtracting at a fractional monotonic uptime
    # may round a legal 1120-second partition one ulp above its cap.
    if not all(type(x) is float and math.isfinite(x) for x in (now,end)) or not now<end<=now+1120.:
        return None
    cut=min(end-STORAGE_RESERVE,now+SOURCE_MAX)
    return cut if cut>=now+SOURCE_MIN else None

def run_source(tv,abi,pin,folder,report,observe,*,deadline):
    now=time.monotonic()
    need(folder.resolve(strict=True)==HOME.parent and abi=="arm64-v8a" and H["SHA"].fullmatch(pin)
        and type(deadline) is float and now<deadline<=now+SOURCE_MAX,
        "PROFILE_STOCK_BINDING")
    pid=tv["shell"]("pidof",PKG,timeout=4)
    need(isinstance(pid,str) and H["PID"].fullmatch(pid),"PROFILE_STOCK_PID")
    def read(p):return runpy.run_path(str(folder/p))
    storage=read("tv-ci-source-storage.py")
    stock=read("v06-profile/profile-journey.py")
    vod=read("tv-ci-vod.py")
    vehicle=H["ordinary_guest"](tv,storage,pid,deadline-60)
    normal=stock["Normal"](vehicle,vod,None,storage,None,None,pid,deadline-60,None)
    clips=stock["clips_from_checkout"](folder)
    raw=(folder/"tv-source.py").read_bytes()
    oid=H["sha1"](f"blob {len(raw)}\0".encode()+raw,usedforsecurity=False).hexdigest()
    need(oid==GENERATOR,"PROFILE_GENERATOR")
    return run_owned(vehicle,stock,vod,clips,normal,pin,report,observe,deadline=deadline,installed=H["installed"])

def run_owned(tv,profile,vod,clips,g,pin,report,observe,*,deadline,installed,interfaces=socket.if_nameindex,clock=time.monotonic):
    shell=tv["shell"];adb=tv["adb"]
    def own():
        return ({n for _,n in interfaces()}=={"lo"} and
                tuple(shell("getprop",k,timeout=2) for k in ("sys.boot_completed","ro.build.version.sdk",
                     "ro.kernel.qemu","ro.dalvik.vm.native.bridge"))==("1","30","1","libndk_translation.so") and
                installed(shell,pin) is True)
    need(own() and adb("reverse","--list",timeout=4)=="","PROFILE_STOCK_INSTALLED")
    facts=S["FACTS"];marks=[]
    def stage(p):
        need(len(marks)<len(facts) and p==facts[len(marks)],"PROFILE_PROOF_ORDER")
        marks.append(p)
        if p!=facts[-1]:report(p)
    with W["scoped"](lambda origin:profile["Fixture"](origin,clips,vod)) as (origin,wire,armed):
        port=int(origin.rsplit(":",1)[1])
        with profile["reverse"](tv,port):
            need(own(),"PROFILE_STOCK_CHANGED")
            g.setup(origin+profile["BOOT"]);g.switch("north","south")
            need(own() and g.home("south") and deadline-clock()>=220,"PROFILE_SEED")
            armed.set()
            result=S["flow"](W["L"]["Normal"](g,vod),wire,tv["wait"],stage,deadline-60)
    # Neither the finite settlement enum nor final normal Back are credited
    # unless the same APK is still attested and owned reverse is gone.
    need(tuple(marks)==facts and adb("reverse","--list",timeout=4)=="" and own()
         and clock()<deadline-40 and result.outcome in S["OUTCOMES"] and
         result.strict_late_complete == (result.outcome=="A_BODY_FLUSHED_AFTER_B_ACCEPTED"),
         "PROFILE_SOURCE_CLEANUP")
    observe(result.outcome);report(facts[-1])
    return True

def run_backup(tv,root,apk,who,abi,stage,*,deadline):
    """The previously approved ordinary A05 backup UI, unchanged product actions."""
    left=deadline-time.monotonic()
    if left<660:return False
    need(tv["adb"]("reverse","--list",timeout=4)=="","PROFILE_REVERSE_NOT_CLEAN")
    env=dict(tv)
    env["storage_cleanup_note"]=lambda code:print(abi,"A05_SOURCE_BACKUP","OBSERVATION",code)
    env["storage_progress_note"]=lambda code:print(abi,"A05_SOURCE_BACKUP","OBSERVATION",code)
    storage=runpy.run_path(str(HOME.parent/"tv-ci-source-storage.py"))
    with tv["MEDIA"]["helper"](env,apk.parent,who) as controls:
        need(controls is not None,"PROFILE_STANDARD_HELPER_NOT_STAGED")
        if deadline-time.monotonic()<621:return False
        env["storage_empty_editor"]=controls
        return storage["run_a05"](env,root,stage,abi=abi,confirmed_isolated=True,
                                      seconds=540,deadline=deadline)
