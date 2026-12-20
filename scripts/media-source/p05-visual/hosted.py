"""v64 checked stock ARM64 H.264/MPV, one API30 public capture actor, no new artifacts."""
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import runpy
import subprocess as sp
import time
from types import FunctionType

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
O=runpy.run_path(str(HERE/"observe.py"))
ST=runpy.run_path(str(ROOT/"tv-ci-local-sources-stage.py"))
INSTALL=runpy.run_path(str(ROOT/"tv-ci-streamed-install.py"))
ABI,CASE,STEPS,APP,HELPER=tuple(O[x] for x in ("ABI","CASE","STEPS","APP","HELPER"))
ASSET_PIN="76c8677936fb2065b68946bb03000706a1e43c343a5a031afe5dda8be2f3e41f"
ASSET_LOADER="86851c2f0dbba0def1d5a9cfa79d3936b5ca320b"
TRACE_MODES=frozenset(("OWNED_FULLSCREEN","VOD_DETAIL","ENGINE_SETTING","ENGINE_CHECK_MPV","RENDER_SETTING"))
HOME=APP+"/.ui.activity.HomeActivity"
SHA=re.compile(r"[0-9a-f]{64}")
PORT=re.compile(r"tcp:([1-9][0-9]{3,4})")
# Same two/three-field descriptor grammar as the scoped, actual API30
# P06/L05 route: the adb -s selector identifies the disposable transport.
ENDPOINT_RE=re.compile(r"tcp:[1-9][0-9]{3,4}")
TRANSPORT_LABEL=re.compile(r"[A-Za-z0-9_.()/:-]{1,64}")
ACTIVE=285.
BOOTSTRAP=150.
REVERSE_RESERVE=24.
TOTAL_RESERVE=118.  # 24 reverse + 94 two exact package removals, inside existing runner deadline
MAX_FIXTURE=65536

def need(ok,code):
    if not ok:raise ValueError(code)


LEGACY_STOCK_FAILURES=frozenset((
    "FORMAT_PAIR_ASSET_REQUESTED_BEFORE_SELECTION","FORMAT_PAIR_BACK_DETAIL_UNWITNESSED",
    "FORMAT_PAIR_DETAIL_REPLACED","FORMAT_PAIR_DETAIL_UNWITNESSED","FORMAT_PAIR_ENGINE_NOT_WITNESSED",
    "FORMAT_PAIR_ENGINE_SETTINGS_NOT_VERIFIED","FORMAT_PAIR_EXIT_NOT_WITNESSED",
    "FORMAT_PAIR_EXIT_SURFACE_UNWITNESSED","FORMAT_PAIR_FULLSCREEN_UNWITNESSED",
    "FORMAT_PAIR_INVALID_RESPONSE_SCOPE","FORMAT_PAIR_OWNED_START_NOT_WITNESSED",
    "FORMAT_PAIR_OWNER_CHANGED","FORMAT_PAIR_RENDER_NOT_MPV","FORMAT_PAIR_RENDER_PREFERENCE_NOT_VERIFIED",
    "FORMAT_PAIR_SCOPE","ADB_SHELL_TIMEOUT","UI_DUMP_UNAVAILABLE"))
FALLBACK_BY_PHASE=("P05_STOCK_ROUTE_UNWITNESSED","P05_RENDER_ROUTE_UNWITNESSED",
                   "P05_CATALOG_ROUTE_UNWITNESSED","P05_FULLSCREEN_OR_ENGINE_UNWITNESSED",
                   "P05_DISPLAY_PAIR_UNWITNESSED","P05_DISPLAY_PAIR_UNWITNESSED",
                   "P05_NORMAL_EXIT_UNWITNESSED")


def failure_code(exception,confirmed):
    # Only static codes from the synthetic tester are printed. Labels, raw
    # roots, stderr, endpoint details and unknown exception text stay private.
    shape=tuple(confirmed)
    if len(shape)>=len(STEPS) or shape!=STEPS[:len(shape)]:return FALLBACK_BY_PHASE[0]
    raw=str(exception)
    if re.fullmatch(r"P05_[A-Z0-9_]{1,72}",raw):return raw
    if raw in LEGACY_STOCK_FAILURES:
        print("P05_FINITE_STOCK_REFUSAL",raw,flush=True)
    return FALLBACK_BY_PHASE[len(shape)]

def base_clip(media_source):
    loader=O["load"](media_source/"tv-ci-format-pin.py",ASSET_LOADER)
    h264=loader["load"](media_source/"fixtures","H264")
    need(len(h264)==16654 and hashlib.sha256(h264).hexdigest()==ASSET_PIN,"P05_FORMAT_PIN")
    tools=[Path("/usr/bin")/n for n in ("ffmpeg","ffprobe")]
    need(all(x.is_file() and x.resolve()==x and os.access(x,os.X_OK) for x in tools),"P05_FORMAT_TOOLS")
    env={"PATH":"/usr/bin:/bin","LC_ALL":"C"}
    out=sp.run([tools[0],"-hide_banner","-nostdin","-loglevel","error","-threads","1","-f","matroska","-i","pipe:0",
                "-map","0:v:0","-c","copy","-movflags","frag_keyframe+empty_moov+default_base_moof","-f","mp4","pipe:1"],
                input=h264,check=True,env=env,capture_output=True,timeout=12).stdout
    need(1024<=len(out)<=MAX_FIXTURE and out[4:8]==b"ftyp","P05_FORMAT_ALT_BYTES")
    meta=sp.run([tools[1],"-v","error","-f","mov","-i","pipe:0","-show_entries","stream=codec_name,width,height",
                 "-of","json"],input=out,check=True,env=env,capture_output=True,timeout=12).stdout
    need(len(meta)<=1024,"P05_FORMAT_ALT_PROBE")
    doc=json.loads(meta)
    need(type(doc) is dict and set(doc)<={"programs","stream_groups","streams"}
         and doc.get("programs",[])==[] and doc.get("stream_groups",[])==[]
         and doc.get("streams")==[{"codec_name":"h264","width":320,"height":180}],"P05_FORMAT_ALT_PROBE")
    return out

@dataclass(frozen=True)
class Input:
    apk:Path
    stock_sha:str
    helper:Path
    helper_sha:str
    alt:bytes

def staged(ci,pair,who,pin,media_source):
    apk,digest=ST["verify"](ci,pair,who)
    need(apk==pair/(ABI+".apk") and pin==digest and SHA.fullmatch(digest),"P05_STOCK_STAGE_PIN")
    raw=ci["read_fixed"](pair/"media-helper.json",512)
    doc=json.loads(raw.decode("ascii"),object_pairs_hook=ci["unique"])
    need(type(doc) is dict and set(doc)=={"identity","sha256","size"} and doc["identity"]==who
         and type(doc["size"]) is int and 0<doc["size"]<=128*1024
         and type(doc["sha256"]) is str and SHA.fullmatch(doc["sha256"]),"P05_HELPER_STAGE_IDENTITY")
    helper=pair/"media-helper.apk"
    data=ci["read_fixed"](helper,doc["size"])
    need(len(data)==doc["size"] and hashlib.sha256(data).hexdigest()==doc["sha256"],"P05_HELPER_STAGE_PIN")
    return Input(apk,digest,helper,doc["sha256"],base_clip(media_source))

def cap(op,until,clock):
    def bounded(*args,timeout=20,**kw):
        left=until-clock()
        need(left>=.25,"P05_ABSOLUTE_ACTION_CUT")
        return op(*args,timeout=min(timeout,left),**kw)
    return bounded

def reverse_list(adb):
    raw=adb("reverse","--list",timeout=5)
    need(type(raw) is str and len(raw)<=400 and raw.isascii(),"P05_REVERSE_LIST_UNWITNESSED")
    rows=tuple(tuple(text.split()) for text in raw.splitlines() if text.strip())
    for row in rows:
        need(len(row) in (2,3) and (len(row)==2 or TRANSPORT_LABEL.fullmatch(row[0]) is not None)
             and all(ENDPOINT_RE.fullmatch(t) is not None for t in row[-2:]),
             "P05_REVERSE_ENDPOINT_UNWITNESSED")
    return raw,rows

class Loopback:
    """A single fresh identical endpoint, with an independent retirement reserve."""
    def __init__(self,active,cleanup):
        self.active,self.cleanup=active,cleanup
        self.owned=None
        self.observed=None
        self.expired_after_owned_ack=False
        self.attempted=False

    def __call__(self,*args,timeout=5,check=True):
        if args==("reverse","--list"):
            return reverse_list(self.cleanup if self.attempted else self.active)[0]
        if args[:2]==("reverse","--remove"):
            need(self.owned is not None and args[2:]==(self.owned,),"P05_REVERSE_REMOVE_SCOPE")
            self.retire()
            return ""
        need(len(args)==4 and args[:2]==("reverse","--no-rebind") and args[2]==args[3]
             and (m:=PORT.fullmatch(args[2])) is not None and 1024<=int(m[1])<=65535
             and not self.attempted and reverse_list(self.active)[1]==(),"P05_REVERSE_CREATE_SCOPE")
        self.attempted=True
        result=self.active(*args,timeout=min(timeout,7),check=False)
        # Capture owned creation before any post-operation timeout/ack check.
        if result.returncode==0:self.owned=args[2]
        need(self.owned is not None and result.stdout.splitlines() in ([],[m[1]]),"P05_REVERSE_CREATE_UNWITNESSED")
        try:
            rows=reverse_list(self.active)[1]
        except ValueError as e:
            # Exact, fresh create ACK came before an owned post-read. If the
            # active cut prevents that read, allow *retirement only* using the
            # sole matching descriptor. Do not do this on format/mapping disagreement.
            self.expired_after_owned_ack=str(e)=="P05_ABSOLUTE_ACTION_CUT"
            raise
        need(len(rows)==1 and rows[0][-2:]==(self.owned,self.owned),"P05_REVERSE_CREATE_UNWITNESSED")
        self.observed=rows
        print("P05_REVERSE_DESCRIPTOR_"+("PAIR_TWO" if len(rows[0])==2 else "PAIR_THREE"),flush=True)
        return ""

    def retire(self):
        if not self.attempted:return
        rows=reverse_list(self.cleanup)[1]
        if not rows:return
        if self.expired_after_owned_ack and self.observed is None and self.owned is not None:
            if len(rows)==1 and rows[0][-2:]==(self.owned,self.owned):self.observed=rows
        need(self.owned is not None and self.observed is not None and rows==self.observed,
             "P05_REVERSE_RETIRE_OWNER")
        got=self.cleanup("reverse","--remove",self.owned,timeout=7,check=False)
        need(got.returncode==0 and got.stdout.splitlines()==[] and reverse_list(self.cleanup)[1]==(),
             "P05_REVERSE_RETIRE_UNWITNESSED")

def capped_tv(runner,sh,adb,cut,clock):
    tv=dict(runner)
    # Rebind only Python functions from the existing runner into its private
    # scope so their nested UI reads also use scoped shell/ADB and wait.
    filename=runner.get("__file__")
    if filename is not None and Path(filename).name=="tv-emulator-test.py":
        for k,v in runner.items():
            if isinstance(v,FunctionType) and v.__globals__.get("__file__")==filename:
                f=FunctionType(v.__code__,tv,v.__name__,v.__defaults__,v.__closure__)
                f.__kwdefaults__=v.__kwdefaults__
                tv[k]=f
    tv["shell"],tv["adb"]=sh,adb
    def wait(predicate,label,seconds=20):
        end=min(cut,clock()+seconds)
        while clock()<end:
            r=predicate()
            if r and clock()<end:return r
            time.sleep(min(.55,max(0.,end-clock())))
        raise tv["Stop"](label)
    tv["wait"]=wait
    return tv

def retire(sh,adb,pkg,pin):
    if O["user_uid"](sh,pkg) is None:return
    need(O["installed"](sh,pkg)==pin,"P05_UNINSTALL_CHANGED_OWNER")
    out=adb("uninstall",pkg,timeout=15,check=False)
    need(out.returncode==0 and out.stdout.splitlines()==["Success"]
         and O["user_uid"](sh,pkg) is None,"P05_UNINSTALL_UNWITNESSED")

def batch(ci,media,runner,report,apk,abi,pin,data,media_source,deadline,*,clock=time.monotonic,
          run=O["run"],isolated=O["only_loopback"]):
    rec=report.load()
    need(rec["identity"]==report.who and report.who["attempt"]=="1" and rec["phase"]=="ANDROID_READY"
         and rec["v"]==ci["P05_OWNED_VISUAL_VERSION"] and ci["P05_OWNED_VISUAL_STEPS"]=={CASE:STEPS}
         and set(rec["tests"])=={ABI} and rec["tests"][ABI]=={"install":"NOT_RUN","cases":{},"proof":{},"apk_sha256":None}
         and abi==ABI and type(pin) is str and SHA.fullmatch(pin) and type(data) is Input
         and data.apk==apk and data.stock_sha==pin and SHA.fullmatch(data.helper_sha)
         and data.helper==apk.parent/"media-helper.apk" and type(deadline) is float
         and math.isfinite(deadline) and 0<deadline-clock()<=1120 and isolated(),"P05_HOSTED_SCOPE")
    if deadline-clock()<ACTIVE+BOOTSTRAP+TOTAL_RESERVE:
        print(ABI,CASE,"NOT_RUN","P05_HOSTED_TIME_OR_CLEANUP_BUDGET")
        return [CASE]
    cut=min(deadline-TOTAL_RESERVE,clock()+ACTIVE+BOOTSTRAP)
    sh=cap(runner["shell"],cut,clock)
    adb=cap(runner["adb"],cut,clock)
    route=Loopback(adb,cap(runner["adb"],cut+REVERSE_RESERVE,clock))
    need(O["user_uid"](sh,APP) is None and O["user_uid"](sh,HELPER) is None
         and reverse_list(adb)[1]==(),"P05_PREEXISTING_PACKAGE_OR_REVERSE")
    tv=capped_tv(runner,sh,adb,cut,clock)
    # package_info uses the real A01 path, with all nested adb/shell timeouts
    # clipped. No manifest change, auxiliary install or alternate ABI.
    tv["REPORT"]=report
    attempted_app=attempted_helper=started=finished=legacy_end=False
    status,code="NOT_RUN","P05_NO_START"
    seen=[]
    try:
        report.install(ABI,"STARTED")
        attempted_app=True
        tv["package_info"](ABI,apk,pin,install_timeout=54)
        uid=O["user_uid"](sh,APP)
        need(uid is not None and O["installed"](sh,APP)==pin,"P05_STOCK_INSTALLED_PIN")
        report.install(ABI,"VERIFIED",apk_sha256=pin)
        report.case(ABI,CASE,"STARTED")
        started=True
        need(cut-clock()>=ACTIVE+55.,"P05_ACTION_BUDGET")
        attempted_helper=True
        out=adb("install","-t","--streaming","--no-incremental",str(data.helper),timeout=28,check=False)
        ack=INSTALL["status"](out)
        need(ack==INSTALL["READY"],"P05_HELPER_INSTALL_"+ack)
        huid=O["user_uid"](sh,HELPER)
        need(huid is not None and huid!=uid and O["installed"](sh,HELPER)==data.helper_sha,
             "P05_HELPER_INSTALLED_PIN")
        inst=sh("pm","list","instrumentation",HELPER,timeout=4)
        need(inst in (f"instrumentation:{O['INSTRUMENT']} (target={HELPER})",
                      f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})"),"P05_HELPER_SELF_TARGET")
        print(ABI,"P05_SYNTHETIC_HELPER_INSTALL_VERIFIED",flush=True)
        need(runner["HOME"]==HOME,"P05_STOCK_HOME")
        ready=sh("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",
                 "-f","0x10200000","-n",HOME,timeout=18)
        need(ready.splitlines().count("Status: ok")==1 and cut-clock()>=ACTIVE+1.,"P05_FRESH_HOME_UNWITNESSED")

        def controls(mode,*,timeout):
            need(mode in TRACE_MODES,"P05_CONTROL_SCOPE")
            response=sh("am","instrument","-w","-r","-e","mode",mode,O["INSTRUMENT"],check=False,timeout=timeout)
            return media["parse_control_output"](mode,response)

        def mark(name):
            nonlocal legacy_end
            need(not legacy_end and len(seen)<len(STEPS) and name==STEPS[len(seen)] and clock()<cut,
                 "P05_RECEIPT_PHASE_BOUNDARY")
            if name==STEPS[-1]:
                legacy_end=True
                return
            report.local_phase(ABI,CASE,name)
            seen.append(name)
            print(ABI,CASE,name,"VERIFIED")

        vod=runpy.run_path(str(media_source/"tv-ci-vod.py"))
        proof=runpy.run_path(str(media_source/"tv-ci-media-proof.py"))
        status="ASSERTION_NOT_MET"
        finished=(run({**tv,"adb":route},vod,proof,controls,mark,scope=O["SCOPE"],apk_sha=pin,helper_sha=data.helper_sha,
                      media_source=media_source,base_mp4=data.alt,deadline=cut,version=rec["v"],
                      staged_same_job=True,verify_once_signed=True) is True and legacy_end and tuple(seen)==STEPS[:-1])
        if not finished:code="P05_JOURNEY_UNWITNESSED"
    except (runner["Stop"],ValueError,OSError,sp.SubprocessError) as exc:
        code=failure_code(exc,seen)
        if seen:status="ASSERTION_NOT_MET"
    finally:
        clean=True
        stop_errors=(runner["Stop"],ValueError,OSError,sp.SubprocessError)
        try:route.retire()
        except stop_errors:clean=False
        fin_sh,fin_adb=cap(runner["shell"],deadline,clock),cap(runner["adb"],deadline,clock)
        for began,pkg,digest in ((attempted_helper,HELPER,data.helper_sha),(attempted_app,APP,pin)):
            if began:
                try:retire(fin_sh,fin_adb,pkg,digest)
                except stop_errors:clean=False
        if not clean:
            status,code=("ASSERTION_NOT_MET" if started else "NOT_RUN"),"P05_OWNED_CLEANUP_UNWITNESSED"
        elif finished:
            status,code="VERIFIED","P05_OWNED_COMPOSED_COMPLETE"
            report.local_phase(ABI,CASE,STEPS[-1])
            print(ABI,CASE,STEPS[-1],"VERIFIED")
        if started:report.case(ABI,CASE,status)
    print(ABI,CASE,status,code)
    return [] if status=="VERIFIED" else [CASE]
