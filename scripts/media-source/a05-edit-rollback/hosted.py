"""One stock TV API30 normal current-source edit, failure and cold restart."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib, json, math, re, runpy, socket, subprocess, time
from pathlib import Path

D=Path(__file__).resolve().parent
ROOT=D.parent
R=runpy.run_path(str(D/"rollback-stock-driver.py"))
ST=runpy.run_path(str(ROOT/"tv-ci-local-sources-stage.py"))
C=runpy.run_path(str(ROOT/"p05-visual/hosted.py"))
INSTALL=runpy.run_path(str(ROOT/"tv-ci-streamed-install.py"))
SOURCE=runpy.run_path(str(ROOT/"tv-ci-local-sources.py"))
ABI,APP,HELPER="arm64-v8a",R["APP"],R["ASSISTANT"]
CASE,STEPS="A05_VOD_EDIT_ROLLBACK",R["STEPS"]
SHA=re.compile(r"[0-9a-f]{64}")
ACTIVE,SETUP,REVERSE_CLEAN,PACKAGE_CLEAN=665.,135.,26.,90.
MIN=ACTIVE+SETUP+REVERSE_CLEAN+PACKAGE_CLEAN+4.
def need(ok,why):
    if not ok:raise ValueError(why)

@dataclass(frozen=True)
class Staged:
    apk:Path
    apk_pin:str
    helper:Path
    helper_pin:str

def staged(ci,pair,who,pin):
    apk,digest=ST["verify"](ci,pair,who)
    need(apk==pair/(ABI+".apk") and type(pin) is str and SHA.fullmatch(pin) and pin==digest,
         "A05_EDIT_STAGE_STOCK_SCOPE")
    raw=ci["read_fixed"](pair/"media-helper.json",512)
    doc=json.loads(raw.decode("ascii"),object_pairs_hook=ci["unique"])
    need(type(doc) is dict and set(doc)=={"identity","sha256","size"} and doc["identity"]==who and
         type(doc["sha256"]) is str and SHA.fullmatch(doc["sha256"]) and
         type(doc["size"]) is int and 0<doc["size"]<=128*1024,"A05_EDIT_STAGE_HELPER_SCOPE")
    apk_helper=pair/"media-helper.apk"
    bb=ci["read_fixed"](apk_helper,doc["size"])
    need(len(bb)==doc["size"] and hashlib.sha256(bb).hexdigest()==doc["sha256"],"A05_EDIT_STAGE_HELPER_PIN")
    return Staged(apk,pin,apk_helper,doc["sha256"])

def inst(sh):
    ret=sh("pm","list","instrumentation",HELPER,timeout=4)
    return ret in (f"instrumentation:{HELPER}/.WholeProof (target={HELPER})",
                   f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})")

def runtime(tv,reverse,st,owns_helper,mark,deadline,*,valid=False):
    spec=runpy.run_path(str(ROOT/"a05-selective-history/stock.py"))
    app_owner=lambda:SOURCE["same_install"](tv["shell"],st.apk_pin)
    detail=runpy.run_path(str(D/"valid-edit.py")) if valid else None
    ctx=spec["J"]["fixture"]() if valid else R["J"]["fixture"](spec["J"])
    with ctx as (origin,ledger):
        port=origin.rsplit(":",1)[1];endpoint="tcp:"+port
        reverse("reverse","--no-rebind",endpoint,endpoint,timeout=7)
        stock=spec["Stock"](tv,origin,deadline,app_owner,True,ledger)
        if valid:
            driver=detail["Stock"](stock,spec["N"],origin,view_tool=owns_helper)
            ret=detail["flow"](driver,origin,ledger,mark,deadline=deadline)
            return type(ret) is tuple and len(ret)==3 and ret[1]==detail["TITLE"]
        driver=R["StockDriver"](stock,spec["N"],origin,view_tool=owns_helper)
        ret=R["J"]["flow"](driver,origin,ledger,mark,deadline=deadline)
        return type(ret) is tuple and len(ret)==3 and ret[1]==R["SOURCE"]

def batch(ci,runner,report,apk,abi,pin,data,deadline,*,clock=time.monotonic,sleep=time.sleep,run=None,
          isolated=lambda:{n for _,n in socket.if_nameindex()}=={"lo"}):
    record=report.load()
    valid=record["v"]==ci.get("A05_VALID_EDIT_VERSION")
    case,steps,registry=("A05_VALID_EDIT_DEFAULT",
        ("A05_VALID_EDIT_A_SEEDED","A05_VALID_EDIT_B_WARM","A05_VALID_EDIT_B_COLD"),
        "A05_VALID_EDIT_STEPS") if valid else (CASE,STEPS,"A05_EDIT_RETURN_STEPS")
    if run is None:
        def run(tv,reverse,st,owns_helper,mark,deadline):
            return runtime(tv,reverse,st,owns_helper,mark,deadline,valid=valid)
    need(record["identity"]==report.who and report.who["attempt"]=="1" and record["phase"]=="ANDROID_READY"
         and (valid or record["v"]==ci["A05_EDIT_RETURN_VERSION"]) and set(record["tests"])=={ABI}
         and record["tests"][ABI]=={"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}
         and ci[registry]=={case:steps} and abi==ABI
         and type(data) is Staged and data.apk==apk and apk.name==ABI+".apk" and data.apk_pin==pin
         and data.helper==apk.parent/"media-helper.apk" and SHA.fullmatch(pin) and SHA.fullmatch(data.helper_pin)
         and type(deadline) is float and math.isfinite(deadline) and 0<deadline-clock()<=1120 and isolated(),
         "A05_EDIT_HOSTED_SCOPE")
    if deadline-clock()<MIN:
        print(ABI,case,"NOT_RUN","A05_EDIT_BOOTSTRAP_BUDGET",flush=True)
        return [case]
    cut=min(deadline-REVERSE_CLEAN-PACKAGE_CLEAN,clock()+ACTIVE+SETUP)
    cleanup=min(deadline,cut+REVERSE_CLEAN+PACKAGE_CLEAN)
    sh=C["cap"](runner["shell"],cut,clock)
    adb=C["cap"](runner["adb"],cut,clock)
    loop=C["Loopback"](adb,C["cap"](runner["adb"],cut+REVERSE_CLEAN,clock))
    tv=C["capped_tv"](runner,sh,adb,cut,clock)
    uid=C["O"]["user_uid"];present=C["O"]["installed"]
    need(uid(sh,APP) is None and uid(sh,HELPER) is None and
         tuple(sh("getprop",key,timeout=3) for key in
               ("ro.build.version.sdk","ro.kernel.qemu","ro.dalvik.vm.native.bridge","sys.boot_completed"))
                  ==("30","1","libndk_translation.so","1") and
         C["reverse_list"](adb)[1]==(),"A05_EDIT_DEVICE_ISOLATION")
    app_attempted=helper_attempted=started=success=False
    facts=[]; status="NOT_RUN"; code="A05_EDIT_NOT_ENTERED"
    handled=(runner["Stop"],ValueError,OSError,subprocess.SubprocessError)
    def mark(name):
        need(clock()<cut and len(facts)<2 and name==steps[len(facts)],"A05_EDIT_STAGE_ORDER")
        report.local_phase(ABI,case,name)
        facts.append(name)
        print(ABI,case,name,"VERIFIED",flush=True)
    def bound_helper():
        return uid(sh,APP)==owner and uid(sh,HELPER)==helper_uid and present(sh,HELPER)==data.helper_pin and inst(sh)
    try:
        report.install(ABI,"STARTED");app_attempted=True
        tv["package_info"](ABI,apk,pin,install_timeout=54)
        owner=uid(sh,APP)
        need(owner is not None and SOURCE["same_install"](sh,pin),"A05_EDIT_STOCK_INSTALLED_PIN")
        report.install(ABI,"VERIFIED",apk_sha256=pin)
        report.case(ABI,case,"STARTED");started=True;status="ASSERTION_NOT_MET"
        helper_attempted=True
        ans=adb("install","-t","--streaming","--no-incremental",str(data.helper),timeout=24,check=False)
        need(INSTALL["status"](ans)==INSTALL["READY"],"A05_EDIT_HELPER_INSTALL_UNWITNESSED")
        helper_uid=uid(sh,HELPER)
        need(helper_uid not in (None,owner) and bound_helper(),"A05_EDIT_HELPER_INSTALLED_SCOPE")
        storage=runpy.run_path(str(ROOT/"tv-ci-source-storage.py"))
        need(SOURCE["fresh"](tv,pin,min(cut-650.,clock()+44.),storage,clock,sleep),
             "A05_EDIT_STOCK_COLD_HOME")
        need(cut-clock()>=650.,"A05_EDIT_ENTRY_BUDGET")
        success=(run(tv,loop,data,bound_helper,mark,cut) is True and tuple(facts)==steps[:2] and clock()<cut and
                 SOURCE["same_install"](sh,pin))
        code="A05_EDIT_COLD_RETURN" if success else "A05_EDIT_COLD_PATH_UNWITNESSED"
    except handled as exc:
        raw=str(exc)
        code=raw if re.fullmatch(r"A05_[A-Z0-9_]{1,72}",raw) else "A05_EDIT_OWNED_PATH_REFUSED"
    finally:
        # Retire the reverse before packages, inside distinct fixed reserves.
        clean=True
        try:
            loop.retire()
            need(C["reverse_list"](C["cap"](runner["adb"],cut+REVERSE_CLEAN,clock))[1]==(),
                 "A05_EDIT_REVERSE_CLEANUP")
        except handled:clean=False
        sh2=C["cap"](runner["shell"],cleanup,clock)
        a2=C["cap"](runner["adb"],cleanup,clock)
        for attempted,pkg,digest in ((helper_attempted,HELPER,data.helper_pin),(app_attempted,APP,pin)):
            if attempted:
                try:C["retire"](sh2,a2,pkg,digest)
                except handled:clean=False
        if success and clean:
            report.local_phase(ABI,case,steps[-1]);status="VERIFIED"
            print(ABI,case,steps[-1],"VERIFIED",flush=True)
        elif not clean:code="A05_EDIT_OWNED_CLEANUP_UNWITNESSED"
        if started:report.case(ABI,case,status)
    print(ABI,case,status,code,flush=True)
    return [] if status=="VERIFIED" else [case]
