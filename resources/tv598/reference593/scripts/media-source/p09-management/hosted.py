"""Single, same-run API30/ARM64 comment-management lane with existing private runner."""
from pathlib import Path
from dataclasses import dataclass
import hashlib, json, math, re, runpy, subprocess, sys, time

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
SCOPE="tv-comment-management"
CASEDEF=runpy.run_path(str(HERE/"case.py"))
C=runpy.run_path(str(HERE/"companion.py"))
ABI, CASE, STEPS=map(CASEDEF.__getitem__,("ABI","CASE","PHASES"))
COMPANION_DIR="p09-companion"
MARKER="p09-seal.json"
# Reserve 120s to retire the companion, original helper, app and any owned reverse.
CLEANUP=120.
LAUNCH=137.
CASE_BUDGET=CASEDEF["MIN_ACTIVE"]+CASEDEF["CLEAN"]
MAX=1120.
PINS={
 "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
 "tv-ci-media-proof.py":"bc82f73cf90b7ae00e05805a3ece38f1eec51807",
 "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
 "tv-ci-comment-settings.py":"13047c341e40a5c42fc54835daceafe072de6dbe",
 "tv-ci-source-storage.py":"fcbdbf4e575af0855982fe841a5784f4425327c6",
 "v06-profile/profile-journey.py":"7060bbf2a782e011644ec40a8a1a2d9c9be955b7",
}

def need(c,why):
    if not c:raise ValueError(why)

def load_case(name):
    f=BASE/name
    need(f.is_file() and not f.is_symlink() and f.resolve()==f and f.stat().st_size<=120000,
         "P09_MGMT_SUPPORT_FILE")
    data=f.read_bytes()
    need(hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==PINS[name],"P09_MGMT_SUPPORT_PIN")
    return runpy.run_path(str(f))

def stage(ci,gate,work,owned,who,stock,key,cer,cert,unsigned):
    """From the existing sole test key only, not an independently produced APK."""
    ci["exact_identity"](who)
    apk,pin,payload=unsigned
    need(who["job"]=="android-test" and who["attempt"]=="1" and work.resolve()==work and
         apk==work/"p09-controller"/"unsigned.apk" and C["apk"](apk,pin)==(pin,payload) and
         C["HEX"].fullmatch(stock) and C["HEX"].fullmatch(cert),"P09_MGMT_STAGE_SIGN_SCOPE")
    dst=owned/COMPANION_DIR;dst.mkdir(mode=0o700)
    signed=dst/"helper.apk"
    gate.call("Sign scoped synthetic P09 companion with the one-run key",
       gate.java,"-jar",gate.tools/"lib/apksigner.jar","sign","--key",key,
       "--cert",cer,"--v1-signing-enabled","false","--v2-signing-enabled","true",
       "--v3-signing-enabled","false","--v4-signing-enabled","false","--out",signed,apk)
    signed.chmod(0o600)
    digest=C["sealed"](gate,signed,cert,payload)
    entry=dict(identity=who,apk_sha256=stock,helper_sha256=digest,helper_size=signed.stat().st_size)
    with (dst/MARKER).open("xb") as f:f.write(ci["canonical"](entry))
    (dst/MARKER).chmod(0o600)
    return digest

@dataclass(frozen=True)
class Input:
    stock:object
    companion:Path
    digest:str

def staged(ci,pair,who,pin,base):
    need(base==BASE and who.get("attempt")=="1" and who.get("job")=="android-test","P09_MGMT_STAGE_SCOPE")
    import_stock(base)
    saved=STOCK["staged"](ci,pair,who,pin,base)
    d=pair.parent/COMPANION_DIR
    ci["exact_dir"](d)
    need({p.name for p in d.iterdir()}=={"helper.apk",MARKER},"P09_MGMT_STAGE_CONTENTS")
    raw=ci["read_fixed"](d/MARKER,600)
    doc=json.loads(raw.decode("ascii"),object_pairs_hook=ci["unique"])
    need(type(doc) is dict and set(doc)=={"identity","apk_sha256","helper_sha256","helper_size"}
         and ci["canonical"](doc)==raw and doc["identity"]==who and doc["apk_sha256"]==pin
         and type(doc["helper_sha256"]) is str and C["HEX"].fullmatch(doc["helper_sha256"]) and
         type(doc["helper_size"]) is int and 0<doc["helper_size"]<=C["APK_LIMIT"],"P09_MGMT_STAGE_IDENTITY")
    path=d/"helper.apk"
    leaf=ci["read_fixed"](path,doc["helper_size"])
    need(len(leaf)==doc["helper_size"] and C["apk"](path,doc["helper_sha256"])[0]==doc["helper_sha256"],
         "P09_MGMT_STAGE_DIGEST")
    return Input(saved,path,doc["helper_sha256"])

def import_stock(base):
    global STOCK
    # Same stock attestation/installed UID, bounded ADB/reverse and retirement
    # as the already exercised normal P05 lane. Never run its visual case.
    if not globals().get("STOCK"):
        f=base/"p05-visual/hosted.py"
        need(f.is_file() and not f.is_symlink(),"P09_MGMT_STOCK_HELPER")
        spec=runpy.run_path(str(f)); actual=spec["staged"].__globals__
        seed=runpy.run_path(str(base/"v04-vod-lines/line-catalog.py"))["stock_seed"]
        actual["base_clip"]=seed
        globals()["STOCK"]=actual
    return STOCK

def batch(ci,media,runner,report,apk,abi,pin,data,base,deadline,*,clock=time.monotonic,play=None):
    o=import_stock(base); stock=data.stock
    ss=o["O"]; app,helper=o["APP"],o["HELPER"]
    now=clock();rc=report.load()
    need(type(data) is Input and rc["identity"]==report.who and report.who.get("attempt")=="1" and
         report.who.get("job")=="android-test" and rc["phase"]=="ANDROID_READY" and rc["final"] is None and
         rc["v"]==ci["P09_MANAGEMENT_VERSION"] and ci["P09_MANAGEMENT_STEPS"]=={CASE:STEPS}
         and rc["tests"]=={ABI:{"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}} and
         type(pin) is str and C["HEX"].fullmatch(pin) and abi==ABI and apk==stock.apk and pin==stock.stock_sha and
         stock.helper==apk.parent/"media-helper.apk" and data.companion==apk.parent.parent/COMPANION_DIR/"helper.apk"
         and C["HEX"].fullmatch(data.digest) and type(deadline) is float and math.isfinite(deadline)
         and 0<deadline-now<=MAX and ss["only_loopback"](),"P09_MGMT_HOSTED_SCOPE")
    if deadline-now<CASE_BUDGET+LAUNCH+CLEANUP:
        print(ABI,CASE,"NOT_RUN","P09_MGMT_HOSTED_BUDGET",flush=True)
        return [CASE]
    cut=deadline-CLEANUP
    sh,adb=(o["cap"](runner[k],cut,clock) for k in ("shell","adb"))
    end_sh,end_adb=(o["cap"](runner[k],deadline,clock) for k in ("shell","adb"))
    retire_comp={"shell":o["cap"](runner["shell"],deadline-57,clock),
                 "adb":o["cap"](runner["adb"],deadline-57,clock)}
    route=o["Loopback"](adb,o["cap"](runner["adb"],deadline-57,clock))
    need(all(ss["user_uid"](sh,k) is None for k in (app,helper)) and C["present_uid"](sh) is None and o["reverse_list"](adb)[1]==(),
         "P09_MGMT_PREEXISTING_OWNER")
    tv=o["capped_tv"](runner,sh,adb,cut,clock)
    tv["REPORT"]=report
    attempted_app=attempted_helper=started=finished=False
    seen=[]
    code,status="P09_MGMT_NO_START","NOT_RUN"
    errors=(runner["Stop"],OSError,ValueError,subprocess.SubprocessError)
    try:
        report.install(ABI,"STARTED")
        attempted_app=True
        tv["package_info"](ABI,apk,pin,install_timeout=54)
        uid=ss["user_uid"](sh,app)
        need(uid is not None and ss["installed"](sh,app)==pin,"P09_MGMT_STOCK_INSTALLED_PIN")
        report.install(ABI,"VERIFIED",apk_sha256=pin)
        started=True
        report.case(ABI,CASE,"STARTED")
        status="ASSERTION_NOT_MET"
        need(cut-clock()>=CASE_BUDGET+60,"P09_MGMT_ACTION_BUDGET")
        attempted_helper=True
        out=adb("install","-t","--streaming","--no-incremental",str(stock.helper),timeout=28,check=False)
        need(o["INSTALL"]["status"](out)==o["INSTALL"]["READY"],"P09_MGMT_WHOLE_HELPER_INSTALL")
        hid=ss["user_uid"](sh,helper)
        need(hid is not None and uid!=hid and ss["installed"](sh,helper)==stock.helper_sha,"P09_MGMT_WHOLE_HELPER_PIN")
        inst=sh("pm","list","instrumentation",helper,timeout=4)
        need(inst in (f"instrumentation:{ss['INSTRUMENT']} (target={helper})",
                      f"instrumentation:{helper}/{helper}.WholeProof (target={helper})"),"P09_MGMT_WHOLE_HELPER_TARGET")
        need(runner["HOME"]==o["HOME"],"P09_MGMT_HOME_SCOPE")
        started_home=sh("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
                       "-f","0x10200000","-n",o["HOME"],timeout=18)
        need(started_home.splitlines().count("Status: ok")==1,"P09_MGMT_HOME_START")
        modules=[load_case(n) for n in PINS]
        def controls(mode,*,timeout):
            need(mode in ("OWNED_FULLSCREEN","VOD_DETAIL"),"P09_MGMT_WHOLE_CONTROL_SCOPE")
            response=sh("am","instrument","-w","-r","-e","mode",mode,ss["INSTRUMENT"],timeout=timeout,check=False)
            return media["parse_control_output"](mode,response)
        def emit(mark):
            need(clock()<cut and len(seen)<len(STEPS) and mark==STEPS[len(seen)],"P09_MGMT_RECEIPT_ORDER")
            seen.append(mark)
            if mark!=STEPS[-1]:
                report.local_phase(ABI,CASE,mark)
                print(ABI,CASE,mark,"VERIFIED",flush=True)
        with C["with_helper"](tv,data.companion,data.digest,deadline=cut-CASEDEF["CLEAN"],
                          cleanup_deadline=deadline-57,cleanup_tv=retire_comp,clock=clock) as signal:
            cid=C["present_uid"](sh)
            need(cid is not None and cid not in (uid,hid) and cut-clock()>=CASE_BUDGET,"P09_MGMT_COMPANION_OWNER_BUDGET")
            v,p,c,s,d,b=modules
            run=CASEDEF["entry"] if play is None else play
            finished=run({**tv,"adb":route},v,p,c,controls,signal,s,d,b,version=rc["v"],apk_sha=pin,
                         mkv=stock.alt,deadline=cut,emit=emit,clock=clock) is True and tuple(seen)==STEPS
    except errors as e:
        code=str(e) if re.fullmatch(r"(?:P09_MGMT|P09_SETTINGS|VOD|STORAGE)_[A-Z0-9_]{1,77}",str(e)) else "P09_MGMT_WITNESS_UNAVAILABLE"
        finished=False
    finally:
        cleaned=True
        try:
            route.retire()
            need(C["present_uid"](end_sh) is None,"P09_MGMT_COMPANION_RELEASE")
        except errors:cleaned=False
        for hit,pkg,digest in ((attempted_helper,helper,stock.helper_sha),(attempted_app,app,pin)):
            if hit:
                try:o["retire"](end_sh,end_adb,pkg,digest)
                except errors:cleaned=False
        if not cleaned:
            code="P09_MGMT_OWNER_CLEANUP_UNWITNESSED"
        elif finished:
            status,code="VERIFIED","P09_MGMT_ALL_WITNESSED"
            report.local_phase(ABI,CASE,STEPS[-1])
            print(ABI,CASE,STEPS[-1],"VERIFIED",flush=True)
        if started:report.case(ABI,CASE,status)
    print(ABI,CASE,status,code,flush=True)
    return [] if status=="VERIFIED" else [CASE]

if __name__=="__main__":
    need(len(sys.argv)==2 and sys.argv[1]=="preflight","P09_MGMT_HOST_PREFLIGHT")
    for f in PINS:load_case(f)
    CASEDEF["F"]["sealed_movie"]()
    runpy.run_path(str(HERE/"test-optical-reasons.py"))
    runpy.run_path(str(HERE/"test-pair-proof.py"))
    print("P09_MGMT_STATIC_MEDIA_AND_SUPPORT_READY")
