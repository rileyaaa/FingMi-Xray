"""One ordinary Android 11 TV video aspect journey. No selector or CI wiring here."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path
import hashlib, math, re, runpy, time

HERE=Path(__file__).resolve().parent
WIRE=runpy.run_path(str(HERE/"scale-wire-host.py"))
APP="com.fongmi.android.tv"
HELPER="org.fingmi593.wholeproof"
INSTRUMENT=HELPER+"/.WholeProof"
ABI="arm64-v8a"
SCOPE="tv-p05-aspect-present"
CASE="P05_H264_TV_ASPECT"
SHA=re.compile(r"[0-9a-f]{64}")
FIXTURE=(31018,"a6567ad8be5a5b2be818a5237f11118d155d578a2b299f037e7038d777bbfa37")
PINS={
    "tv-ci-format-pair.py":"e514a909841cfcfc7b83abc927316fcb6bad22c7",
    "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
    "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
    "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
}
STEPS=("EXACT_FORMAT_BODY_AND_OWNED_EPISODE_PLAYING","ACTUAL_FORMAT_ENGINE_WITNESSED",*WIRE["PHASES"],
       "NORMAL_BACK_AND_RELEASE")

class Stop(ValueError):pass

def need(condition, why):
    if not condition:raise Stop(why)

def load(base,name):
    p=base/name
    need(not p.is_symlink() and p.is_file() and p.stat().st_size<=100000,"P05_SCALE_FILE_SCOPE")
    data=p.read_bytes()
    need(PINS[name]==hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest(),"P05_SCALE_BASE_PINS")
    return runpy.run_path(str(p))

class ReceiptOrder:
    """Strict projection of the stock format runner, not a proof from settings."""
    SETUP="FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED"

    def __init__(self,emit,deadline,*,now=time.monotonic):
        self.emit=emit
        self.deadline=deadline
        self.now=now
        self.configured=False
        self.phases=[]
        self.legacy_release=False

    def accept(self,code):
        ready=not self.legacy_release and self.now()<self.deadline
        if code==self.SETUP:
            need(ready and not self.configured and not self.phases,"P05_SCALE_RECEIPT_SCOPE")
            self.configured=True
            return
        need(ready and self.configured and len(self.phases)<len(STEPS) and code==STEPS[len(self.phases)],
             "P05_SCALE_RECEIPT_SCOPE")
        if code==STEPS[-1]:
            self.legacy_release=True
        else:
            self.phases.append(code)
            self.emit(code)

def trial(sh,io,codec,verify,uid,*,sleep=time.sleep,advice=lambda _code:None):
    need(io.deadline-io.now()>=111 and verify(),"P05_SCALE_CAPACITY_OR_OWNER")
    anchor=io.sample()
    need(codec["scope"](anchor,io.pid) and anchor.owner[1]==uid and 0<=anchor.position<=30000,
         "P05_SCALE_BASE_PLAYING")
    identified=WIRE["OWNER"](io.pid,uid,"same-checked-by-host-snapshot",1,anchor.record_tag,
                              "Atlas fixture","EXO")
    sequence=[]
    def poll():
        up0=io.guest()
        observation=io.sample()
        up1=io.guest()
        need(type(up0) is int and type(up1) is int and 0<=up1-up0<=1800 and
             codec["scope"](observation,io.pid) and codec["same"](anchor,observation) and verify(),
             "P05_SCALE_STOCK_SESSION_CHANGED")
        sequence.append(WIRE["Poll"](identified, observation.position, observation.updated, up1,
                                     observation.speed, True))
    poll()
    cut=io.now()+98
    def read():
        return sh("am","instrument","-w","-r","-e","mode","PV_MODE_FULL",INSTRUMENT,
                  timeout=93,check=False)
    try:
        with ThreadPoolExecutor(max_workers=1) as worker:
            capture=worker.submit(read)
            while not capture.done() and io.now()<cut and len(sequence)<276:
                sleep(.31)
                poll()
            need(capture.done() and io.now()<cut,"P05_SCALE_HELPER_OVERDUE")
            payload=WIRE["parse"](capture.result(timeout=.15))
        for _ in range(10):
            if io.now()>=cut or not payload:break
            if sequence[-1].observed>=payload[-1].e2:break
            sleep(.3);poll()
        need(payload is not None and verify() and io.now()<cut,"P05_SCALE_HELPER_NOT_WITNESSED")
        reason,facts=WIRE["join_paired"](payload,identified,sequence,sequence[-1].observed,advice=advice)
        need(reason=="P05_SCALE_PHOTOS_AND_CLOCKS_WITNESSED" and facts==WIRE["PHASES"],
             "P05_SCALE_EXACT_CLOCK_OR_PICTURE_UNWITNESSED")
        return facts
    except (TimeoutError,OSError,io.Stop):
        raise Stop("P05_SCALE_PUBLIC_READ_UNWITNESSED") from None

def run(tv,proof,controls,report,*,scope,apk_sha,helper_sha,base,base_mp4,deadline,version,confirmed_isolated):
    base=Path(base)
    observe=load(base,"p05-visual/observe.py")
    vod=load(base,"tv-ci-vod.py")
    codec=load(base,"tv-ci-vod-codec.py")
    fmt=load(base,"tv-ci-format-pair.py")
    ci=tv.get("REPORT")
    doc=ci.load()
    row=doc.get("tests",{}).get(ABI,{})
    need(scope==SCOPE and confirmed_isolated is True and observe["only_loopback"]()
         and type(version) is int and doc.get("v")==version and doc.get("identity")==ci.who
         and ci.who["attempt"]=="1" and set(doc.get("tests",{}))=={ABI} and doc.get("phase")=="ANDROID_READY"
         and row.get("install")=="VERIFIED" and row.get("apk_sha256")==apk_sha and row.get("cases",{}).get(CASE)=="STARTED"
         and type(apk_sha) is str and SHA.fullmatch(apk_sha) and type(helper_sha) is str and SHA.fullmatch(helper_sha)
         and callable(controls) and callable(report) and type(deadline) is float and math.isfinite(deadline)
         and 455<=deadline-time.monotonic()<=1120,"P05_SCALE_STOCK_SCOPE")
    sh=tv["shell"]
    need(tuple(sh("getprop",x,timeout=3) for x in ("ro.build.version.sdk","ro.kernel.qemu",
            "ro.dalvik.vm.native.bridge","sys.boot_completed"))==("30","1","libndk_translation.so","1"),
         "P05_SCALE_STOCK_OS")
    listing=sh("pm","list","instrumentation",HELPER,timeout=3)
    need(listing in (f"instrumentation:{INSTRUMENT} (target={HELPER})",
                     f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})"),
         "P05_SCALE_HELPER_SCOPE")
    app_uid,helper_uid=(observe["user_uid"](sh,x) for x in (APP,HELPER))
    need(app_uid and helper_uid and app_uid!=helper_uid and observe["installed"](sh,APP)==apk_sha
         and observe["installed"](sh,HELPER)==helper_sha,"P05_SCALE_APK_IDENTITY")
    source=HERE/"atlas-scale-long.mkv"
    need(source.is_file() and not source.is_symlink() and source.stat().st_size==FIXTURE[0],"P05_SCALE_FIXTURE_SCOPE")
    movie=source.read_bytes()
    need(hashlib.sha256(movie).hexdigest()==FIXTURE[1],"P05_SCALE_FIXTURE_PIN")
    media=Path(base)
    release=observe["load"](media/"v06-profile/session-release.py",observe["SESSION"])
    engine=observe["load"](media/"tv-ci-av1-engine-ab.py",observe["ENGINE"])
    fmt_run=fmt["run"]; own=fmt_run.__globals__
    need(CASE not in own["CASES"] and own["catalog"] is fmt["catalog"] and own["frames"] is fmt["frames"],
         "P05_SCALE_CONTEXT_ALREADY_MODIFIED")
    own["CASES"]={**own["CASES"],CASE:("H264","EXO")}
    normal_catalog=own["catalog"]
    def catalog(tv_,vod_,mp4,old,guard):
        need(len(old)<=20000 and old.startswith(b"\x1a\x45\xdf\xa3"),"P05_SCALE_BASE_CATALOG_PIN")
        return normal_catalog(tv_,vod_,mp4,movie,guard)
    own["catalog"]=catalog
    receipt=ReceiptOrder(report,deadline)
    selected=None
    def frames(io,_codec,emit,_why,**flags):
        nonlocal selected
        need(selected is None and tuple(receipt.phases)==STEPS[:2] and _codec is codec
             and flags.get("diagnose") is False,"P05_SCALE_NO_STOCK_PLAY")
        selected=io.pid
        player=vod["current_window"](tv,"VideoActivity")
        need(player is not None,"P05_SCALE_NO_STOCK_WINDOW")
        verify=lambda:sh("pidof",APP,timeout=2)==str(io.pid) and vod["current_window"](tv,"VideoActivity")==player
        def safe_advice(reason):
            if re.fullmatch(r"P05_SCALE_CLOCK_(?:0_(?:INVALID_SAMPLE_SET|ORDER_UNWITNESSED)|[1-4]_(?:BRACKET_UNWITNESSED|CONTINUITY_UNWITNESSED|MOTION_OR_PHASE_UNWITNESSED))",reason):
                print(reason,flush=True)
        for fact in trial(sh,io,codec,verify,app_uid,advice=safe_advice):emit(fact)
        need(engine["active"]("EXO",io.view,io.sample,codec["same"],tv["require"]) and verify(),
             "P05_SCALE_STOCK_EXO_CHANGED")
    own["frames"]=frames
    done=fmt_run(tv,vod,proof,codec,engine,CASE,base_mp4,controls,receipt.accept,lambda _:None,deadline=deadline-16,
                 version=version,fixtures=base/"fixtures")
    need(done is True and receipt.legacy_release and selected is not None and
         observe["strict_release"](tv,vod,release,selected,min(deadline,time.monotonic()+13.)),
         "P05_SCALE_BACK_RELEASE_UNWITNESSED")
    report(STEPS[-1])
    return True
