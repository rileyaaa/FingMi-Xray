"""One scoped hosted Android 11 ARM64 case, reusing stock package attestations."""
from dataclasses import dataclass
import hashlib,json,math,re,runpy,subprocess,time
from pathlib import Path
from tempfile import TemporaryDirectory

D=Path(__file__).resolve().parent
R=D.parent
J=runpy.run_path(str(D/"journey.py"))
C=runpy.run_path(str(R/"p05-visual/hosted.py"))
ST=runpy.run_path(str(R/"tv-ci-local-sources-stage.py"))
I=runpy.run_path(str(R/"tv-ci-streamed-install.py"))
ABI,APP,HELPER="arm64-v8a",J["APP"],C["HELPER"]
CASE,STEPS=J["VISUAL_CASE"],J["VISUAL_STEPS"]
NAME="tv-p04-plain-rtmp"
SHA=re.compile(r"[0-9a-f]{64}")
MP4=("p07-focused/timebar-stock.mp4",24246,"bac2559a56c85efbfbacd5aa7d5987b41bef1c28501198a1166ce80ad9f5c025")
MKV=("p05-tv-aspect/atlas-scale-long.mkv",31018,"a6567ad8be5a5b2be818a5237f11118d155d578a2b299f037e7038d777bbfa37")
STOCK=("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed")
API=("30","1","libndk_translation.so","1")
ACTIVE,START,FINAL,ROUTES=350.,156.,94.,32.
MIN=ACTIVE+START+FINAL+4.
need=J["need"]

@dataclass(frozen=True)
class Input:
    apk:Path
    pin:str
    helper:Path
    helper_pin:str
    mp4:bytes
    mkv:bytes

def fixed(base,which):
    leaf,size,digest=which
    p=base/leaf
    need(p.is_file() and p.resolve()==p and p.stat().st_size==size,"P04_RTMP_PREVIEW_FIXTURE_SCOPE")
    data=p.read_bytes()
    need(len(data)==size and hashlib.sha256(data).hexdigest()==digest,"P04_RTMP_PREVIEW_FIXTURE_PIN")
    return data

def staged(ci,pair,who,pin):
    apk,digest=ST["verify"](ci,pair,who)
    need(apk==pair/(ABI+".apk") and type(pin) is str and SHA.fullmatch(pin) and digest==pin,
         "P04_RTMP_STAGE_APP")
    helper=pair/"media-helper.apk"
    raw=ci["read_fixed"](pair/"media-helper.json",512)
    info=json.loads(raw.decode("ascii"),object_pairs_hook=ci["unique"])
    need(type(info) is dict and set(info)=={"identity","sha256","size"} and info["identity"]==who and
         type(info["sha256"]) is str and SHA.fullmatch(info["sha256"]) and type(info["size"]) is int
         and 0<info["size"]<=128*1024,"P04_RTMP_STAGE_HELPER")
    bits=ci["read_fixed"](helper,info["size"])
    need(len(bits)==info["size"] and hashlib.sha256(bits).hexdigest()==info["sha256"],"P04_RTMP_STAGE_HELPER")
    return Input(apk,pin,helper,info["sha256"],fixed(R,MP4),fixed(R,MKV))

def runtime(tv,bare_adb,media,data,controls,owns,mark,deadline):
    need(J["only_loopback"](),"P04_RTMP_ONLY_LOOPBACK")
    vod=runpy.run_path(str(R/"tv-ci-vod.py"))
    proof=runpy.run_path(str(R/"tv-ci-media-proof.py"))
    release=runpy.run_path(str(R/"l05-channel/release.py"))
    early=deadline-ROUTES
    need(early-time.monotonic()>=260.,"P04_RTMP_JOURNEY_BUDGET")
    sh=C["cap"](tv["shell"],early,time.monotonic);adb=C["cap"](bare_adb,early,time.monotonic)
    scoped=C["capped_tv"](tv,sh,adb,early,time.monotonic)
    route=J["Routes"](adb,C["cap"](bare_adb,deadline-5.,time.monotonic),time.monotonic,early,deadline-5.)
    with TemporaryDirectory(prefix="p04-plain-rtmp-") as name:
        clip=J["VISION"]["make"](Path(name))
        try:
            controls_at=lambda mode,*,timeout: controls(mode,timeout=min(timeout,max(0.,early-time.monotonic())))
            with J["serve"](clip) as writer, route.route(writer.port), \
                 J["catalog"](vod,data.mp4,data.mkv,writer.port,route.route) as (origin,ledger):
                played=J["exercise"](scoped,vod,proof,controls_at,writer,origin,ledger,release,mark,owns,early,visual=True)
        finally:
            route.finish()
    return played is True and time.monotonic()<deadline and owns(tv["shell"])

def batch(ci,media,runner,report,apk,abi,pin,data,deadline,*,clock=time.monotonic,run=runtime,isolated=J["only_loopback"]):
    state=report.load()
    need(state["identity"]==report.who and report.who["attempt"]=="1" and state["phase"]=="ANDROID_READY" and
         state["v"]==ci["P04_PLAIN_RTMP_VERSION"] and ci["P04_PLAIN_RTMP_STEPS"]=={CASE:STEPS} and
         set(state["tests"])=={ABI} and state["tests"][ABI]=={"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}
         and abi==ABI and type(data) is Input and data.apk==apk and apk.name==ABI+".apk" and pin==data.pin
         and SHA.fullmatch(pin) and SHA.fullmatch(data.helper_pin) and data.helper==apk.parent/"media-helper.apk"
         and type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120 and isolated(),
         "P04_RTMP_HOSTED_SCOPE")
    if deadline-clock()<MIN:
        print(ABI,CASE,"NOT_RUN","P04_RTMP_BOOTSTRAP_BUDGET",flush=True)
        return [CASE]
    final=min(deadline,clock()+ACTIVE+START+FINAL)
    cut=final-FINAL
    rawadb=runner["adb"]
    sh=C["cap"](runner["shell"],cut,clock);adb=C["cap"](rawadb,cut,clock)
    tv=C["capped_tv"](runner,sh,adb,cut,clock)
    uid=C["O"]["user_uid"];installed=C["O"]["installed"]
    need(uid(sh,APP) is None and uid(sh,HELPER) is None and
         tuple(sh("getprop",k,timeout=3) for k in STOCK)==API and
         J["observe_routes"](adb("reverse","--list",timeout=4))=={},"P04_RTMP_DEVICE_ISOLATION")
    attempted_app=attempted_helper=started=success=False
    status,reason="NOT_RUN","P04_RTMP_NO_START";facts=[]
    caught=(runner["Stop"],ValueError,OSError,subprocess.SubprocessError)
    try:
        report.install(ABI,"STARTED");attempted_app=True
        tv["package_info"](ABI,apk,pin,install_timeout=54)
        owner=uid(sh,APP)
        need(owner is not None and installed(sh,APP)==pin,"P04_RTMP_INSTALLED_APP")
        report.install(ABI,"VERIFIED",apk_sha256=pin)
        report.case(ABI,CASE,"STARTED");started=True;status="ASSERTION_NOT_MET"
        need(cut-clock()>=ACTIVE+52.,"P04_RTMP_HELPER_BUDGET")
        attempted_helper=True
        out=adb("install","-t","--streaming","--no-incremental",str(data.helper),timeout=27,check=False)
        need(I["status"](out)==I["READY"],"P04_RTMP_HELPER_INSTALL")
        helper_uid=uid(sh,HELPER)
        need(helper_uid not in (None,owner) and installed(sh,HELPER)==data.helper_pin,"P04_RTMP_INSTALLED_HELPER")
        instrument=C["O"]["INSTRUMENT"]
        expected={f"instrumentation:{instrument} (target={HELPER})",
                  f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})"}
        need(sh("pm","list","instrumentation",HELPER,timeout=4) in expected,"P04_RTMP_SELF_TARGET_HELPER")
        need(runner["HOME"]==APP+"/.ui.activity.HomeActivity","P04_RTMP_STOCK_HOME")
        ready=sh("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
                  "-f","0x10200000","-n",runner["HOME"],timeout=18)
        need(ready.splitlines().count("Status: ok")==1 and cut-clock()>=ACTIVE-1.,"P04_RTMP_STOCK_HOME_UNWITNESSED")
        def owns(s):
            return uid(s,APP)==owner and installed(s,APP)==pin
        def controls(mode,*,timeout):
            need(mode in ("VOD_DETAIL","OWNED_FULLSCREEN",*J["VISION"]["WINDOW_MODES"]) and timeout>=1 and owned_clock(),"P04_RTMP_CONTROL_SCOPE")
            result=sh("am","instrument","-w","-r","-e","mode",mode,instrument,timeout=timeout,check=False)
            return media["parse_control_output"](mode,result)
        def owned_clock():
            return clock()<cut-ROUTES
        def mark(name):
            need(owned_clock() and len(facts)<2 and name==STEPS[len(facts)],"P04_RTMP_RECEIPT_ORDER")
            report.local_phase(ABI,CASE,name);facts.append(name)
            print(ABI,CASE,name,"VERIFIED",flush=True)
        success=run(tv,rawadb,media,data,controls,owns,mark,cut) is True and tuple(facts)==STEPS[:2] and clock()<cut
        reason="P04_RTMP_NORMAL_ROUTE" if success else "P04_RTMP_ROUTE_UNWITNESSED"
    except caught as exc:
        code=str(exc)
        reason=code if re.fullmatch(r"(?:P04_RTMP|P04_VISUAL|VOD|A05)_[A-Z0-9_]{1,63}",code) else "P04_RTMP_OWNED_ROUTE_UNWITNESSED"
    finally:
        endsh,endadb=C["cap"](runner["shell"],final,clock),C["cap"](rawadb,final,clock)
        clean=True
        try:need(J["observe_routes"](endadb("reverse","--list",timeout=4))=={},"P04_RTMP_UNOWNED_REVERSE_REMAINS")
        except caught:clean=False
        for attempted,pkg,digest in ((attempted_helper,HELPER,data.helper_pin),(attempted_app,APP,pin)):
            if attempted:
                try:C["retire"](endsh,endadb,pkg,digest)
                except caught:clean=False
        if not clean:reason="P04_RTMP_OWNED_CLEANUP_UNWITNESSED"
        if clean and success:
            report.local_phase(ABI,CASE,STEPS[-1]);status="VERIFIED"
            print(ABI,CASE,STEPS[-1],"VERIFIED",flush=True)
        if started:report.case(ABI,CASE,status)
    print(ABI,CASE,status,reason,flush=True)
    return [] if status=="VERIFIED" else [CASE]
