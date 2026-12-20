"""One existing-runner-accepted ARM64 P06 case with an own package pair."""
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import subprocess
import time

ROOT=Path(__file__).resolve().parent
N=runpy.run_path(str(ROOT/"normal.py"))
D=N["D"]
FX=N["FX"]
ST=runpy.run_path(str(ROOT.parent/"tv-ci-local-sources-stage.py"))
INSTALL=runpy.run_path(str(ROOT.parent/"tv-ci-streamed-install.py"))
APP,PULSE=N["APP"],N["PULSE"]
ABI="arm64-v8a"
CASE="P06_AUDIO_FOCUS"
STEPS=N["PHASES"]
PIN=re.compile(r"[0-9a-f]{64}")
MEDIA="focus-clip.mp4"
ACTIVE=330.
RESERVE=126. # reverse retirement (26s), exact helper+stock retirement (100s)
BOOTSTRAP=137. # installation, UID, package/checks, owned home startup
MAX_HELPER=128*1024

def need(ok,label):
    if not ok:raise ValueError(label)

def sha(raw):return hashlib.sha256(raw).hexdigest()

def owned(ci,work,who):
    need(work==ST["exact"](ci,work.parent,who),"P06_WORK_IDENTITY")
    ST["own"](ci,work,who)

def load(ci,path,cap):
    return json.loads(ci["read_fixed"](path,cap).decode("ascii"),object_pairs_hook=ci["unique"])

@dataclass(frozen=True)
class Staged:
    helper:Path
    stock_sha:str
    helper_sha:str
    clip:bytes

def staged(ci,pair,who,expected):
    work=pair.parent
    owned(ci,work,who)
    actual,path=ST["verify"](ci,pair,who)
    need(actual==pair/(ABI+".apk") and expected==path,"P06_STOCK_STAGE_DIGEST")
    info=load(ci,pair/"media-helper.json",512)
    need(type(info) is dict and set(info)=={"identity","sha256","size"} and info["identity"]==who
         and type(info["size"]) is int and 0<info["size"]<=MAX_HELPER
         and type(info["sha256"]) is str and PIN.fullmatch(info["sha256"]),"P06_HELPER_ATTESTATION")
    media=work/"p06-media"
    ci["exact_dir"](media)
    need({n.name for n in media.iterdir()}=={MEDIA,"input.json"},"P06_FIXTURE_LEAVES")
    pin=load(ci,media/"input.json",768)
    need(type(pin) is dict and set(pin)=={"identity","stock","helper","size","sha256"}
         and pin["identity"]==who and pin["stock"]==expected and pin["helper"]==info["sha256"]
         and type(pin["size"]) is int and 1024<=pin["size"]<=FX["CAP"]
         and type(pin["sha256"]) is str and PIN.fullmatch(pin["sha256"]),"P06_FIXTURE_STOCK_BINDING")
    clip=ci["read_fixed"](media/MEDIA,pin["size"])
    need(len(clip)==pin["size"] and sha(clip)==pin["sha256"],"P06_FIXTURE_DIGEST")
    return Staged(pair/"media-helper.apk",expected,info["sha256"],FX["assert_media"](clip))

def stage_assets(ci,work,who,stock):
    owned(ci,work,who)
    pair=work/"pair"
    _,expected=ST["verify"](ci,pair,who)
    need(type(stock) is str and PIN.fullmatch(stock) and expected==stock,"P06_STOCK_STAGE_DIGEST")
    helper=load(ci,pair/"media-helper.json",512)
    media=work/"p06-media"
    media.mkdir(mode=0o700)
    ffmpeg,ffprobe=(Path("/usr/bin")/tool for tool in ("ffmpeg","ffprobe"))
    need(all(x.is_file() and x.resolve()==x and os.access(x,os.X_OK) for x in (ffmpeg,ffprobe)),"P06_FIXTURE_TOOLS")
    path=media/MEDIA
    clip=FX["create"](path,ffmpeg,ffprobe)
    path.chmod(0o600)
    with (media/"input.json").open("xb") as file:
        os.fchmod(file.fileno(),0o600)
        file.write(ci["canonical"](dict(identity=who,stock=stock,helper=helper["sha256"],size=len(clip),sha256=sha(clip))))
    staged(ci,pair,who,stock)
    print("P06_GENERATED_H264_AAC_VALIDATED")

def package(sh,pkg):
    need(pkg in (APP,PULSE),"P06_PACKAGE_SCOPE")
    row=sh("pm","list","packages","-U","--user","0",pkg,timeout=5)
    if row=="":return None
    hit=re.fullmatch(r"package:"+re.escape(pkg)+r" uid:(1[0-9]{4})",row) if type(row) is str else None
    need(hit is not None,"P06_PACKAGE_UID_UNWITNESSED")
    return int(hit[1])

def apk_sha(sh,pkg):
    raw=sh("pm","path",pkg,timeout=5)
    hit=re.fullmatch(r"package:(/data/app/[\w+/~.=-]+/base[.]apk)",raw)
    if not hit:return None
    row=sh("sha256sum",hit[1],timeout=10)
    val=re.fullmatch(r"([a-f0-9]{64})[ \t]+\*?"+re.escape(hit[1]),row)
    return val[1] if val else None

def inst(sh):
    raw=sh("pm","list","instrumentation",PULSE,timeout=4)
    need(raw in (f"instrumentation:{PULSE}/.FocusPulse (target={PULSE})",
                 f"instrumentation:{PULSE}/{PULSE}.FocusPulse (target={PULSE})"),"P06_INSTRUMENTATION_SCOPE")

def retire(sh,adb,pkg,pin):
    if package(sh,pkg) is None:return
    need(apk_sha(sh,pkg)==pin,"P06_UNINSTALL_OWNER_CHANGED")
    x=adb("uninstall",pkg,timeout=15,check=False)
    need(x.returncode==0 and x.stdout.splitlines()==["Success"] and package(sh,pkg) is None,"P06_UNINSTALL_UNWITNESSED")

def batch(ci,runner,report,apk,abi,expected,data,deadline,*,clock=time.monotonic,run=N["run"],isolated=FX["isolated"]):
    rec=report.load()
    need(rec["identity"]==report.who and report.who["attempt"]=="1" and rec["phase"]=="ANDROID_READY"
         and rec["v"]==ci["P06_AUDIO_FOCUS_VERSION"] and ci["P06_AUDIO_FOCUS_STEPS"]=={CASE:STEPS}
         and set(rec["tests"])=={ABI} and rec["tests"][ABI]["install"]=="NOT_RUN"
         and abi==ABI and type(expected) is str and PIN.fullmatch(expected) and type(data) is Staged
         and data.stock_sha==expected and type(deadline) is float and math.isfinite(deadline) and isolated(),
         "P06_HOSTED_SCOPE")
    sh,adb=runner["shell"],runner["adb"]
    need(package(sh,APP) is None and package(sh,PULSE) is None,"P06_PREEXISTING_PACKAGE")
    if deadline-clock()<ACTIVE+RESERVE+BOOTSTRAP:
        print(ABI,CASE,"NOT_RUN","P06_HOSTED_TIME_OR_CLEANUP_BUDGET")
        return [CASE]
    # Use an absolute per-run cutoff, not independent timeout renewals.
    cut=min(deadline-RESERVE,clock()+ACTIVE+BOOTSTRAP)
    final=cut+RESERVE
    main={**runner,"shell":N["limited"](sh,cut,clock),"adb":N["limited"](adb,cut,clock)}
    cleanup=dict(shell=N["limited"](sh,cut+26.,clock),adb=N["limited"](adb,cut+26.,clock))
    s,a=main["shell"],main["adb"]
    owned_app=False
    owned_helper=False
    started=False
    status="NOT_RUN"; code="P06_NO_START"
    facts=[]
    try:
        report.install(ABI,"STARTED")
        owned_app=True
        runner["package_info"](ABI,apk,expected,install_timeout=54)
        uid=package(s,APP)
        need(uid is not None and apk_sha(s,APP)==expected,"P06_STOCK_INSTALLED_PIN")
        report.install(ABI,"VERIFIED",apk_sha256=expected)
        report.case(ABI,CASE,"STARTED")
        started=True
        need(cut-clock()>=ACTIVE+42.,"P06_HELPER_TIME_BUDGET")
        owned_helper=True
        out=a("install","-t","--streaming","--no-incremental",str(data.helper),timeout=28,check=False)
        outcome=INSTALL["status"](out)
        need(outcome==INSTALL["READY"],"P06_HELPER_INSTALL_"+outcome)
        h_uid=package(s,PULSE)
        need(h_uid is not None and h_uid!=uid and apk_sha(s,PULSE)==data.helper_sha,"P06_HELPER_INSTALLED_PIN")
        inst(s)
        print(ABI,"P06_SYNTHETIC_HELPER_INSTALL_VERIFIED",flush=True)
        need(s("getprop","ro.build.version.sdk",timeout=4)=="30","P06_API30_REQUIRED")
        need(runner["HOME"]==APP+"/.ui.activity.HomeActivity","P06_STOCK_HOME")
        ready=s("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
                "-f","0x10200000","-n",runner["HOME"],timeout=18)
        need(ready.splitlines().count("Status: ok")==1,"P06_HOME_LAUNCH")
        need(cut-clock()>=ACTIVE-2.,"P06_ACTION_DEADLINE")
        scope=D["Stock"](ABI,30,expected,data.helper_sha,True,True,False,uid,h_uid)
        def step(name):
            need(len(facts)<len(STEPS) and name==STEPS[len(facts)] and clock()<cut,"P06_RECEIPT_ORDER")
            report.local_phase(ABI,CASE,name)
            facts.append(name)
            print(ABI,CASE,name,"VERIFIED")
        status="ASSERTION_NOT_MET"
        if run(main,data.clip,scope,cut,cleanup,step,clock=clock) is True and tuple(facts)==STEPS:
            status,code="VERIFIED","P06_FULL_NORMAL_CASE"
        else:code="P06_JOURNEY_REFUSED"
    except (runner["Stop"],ValueError,OSError,subprocess.SubprocessError) as problem:
        label=str(problem)
        code=label if re.fullmatch(r"P06_[A-Z0-9_]{1,72}",label) else "P06_STOCK_PATH_UNWITNESSED"
        if started and facts:status="ASSERTION_NOT_MET"
    finally:
        clean=True
        final_sh=N["limited"](sh,final,clock)
        final_adb=N["limited"](adb,final,clock)
        for attempted,pkg,digest in ((owned_helper,PULSE,data.helper_sha),(owned_app,APP,expected)):
            if attempted:
                try:retire(final_sh,final_adb,pkg,digest)
                except (runner["Stop"],ValueError,OSError,subprocess.SubprocessError):clean=False
        if not clean:status,code=("ASSERTION_NOT_MET" if started else "NOT_RUN"),"P06_OWNED_CLEANUP_UNWITNESSED"
        if started:report.case(ABI,CASE,status)
        print(ABI,CASE,status,code)
    return [] if status=="VERIFIED" else [CASE]
