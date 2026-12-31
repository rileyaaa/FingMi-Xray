"""Wire the independently tested release-only actor into one normal stock H.264 launch."""
from pathlib import Path
import hashlib,math,re,runpy,time
D=Path(__file__).resolve().parent
T=runpy.run_path(str(D/"tail_adapter.py"))
ROUTE=runpy.run_path(str(D/"settings_route.py"))
SCOPE="tv-p05-aspect-exit"
CASE="P05_H264_ASPECT_EXIT"
ABI="arm64-v8a"
APP="com.fongmi.android.tv"
HELPER="org.fingmi593.wholeproof"
STEPS=(T["ONLY_PHASE"],)
SEED=( "FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED",
       "EXACT_FORMAT_BODY_AND_OWNED_EPISODE_PLAYING","ACTUAL_FORMAT_ENGINE_WITNESSED")
PINS={
    "tv-ci-format-pair.py":"e514a909841cfcfc7b83abc927316fcb6bad22c7",
    "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
    "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
    "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
    "tv-ci-av1-engine-ab.py":"99907c4e03d37f52c6269643b101d0b1ac8ad439",
    "v06-profile/session-release.py":"a80be362c5a7d1dbcc74dd4f7367c38614170362",
}
MOVIE=(31018,"a6567ad8be5a5b2be818a5237f11118d155d578a2b299f037e7038d777bbfa37")
SHA=re.compile(r"[0-9a-f]{64}")
class Stop(ValueError):pass
class _CompletedNormalExit(Exception):pass
def require(ok,why):
    if not ok:raise Stop(why)
def source(base,key):
    f=base/key
    require(not f.is_symlink() and f.is_file() and f.stat().st_size<=100000,"P05_EXIT_BASE_PIN")
    data=f.read_bytes()
    require(hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==PINS[key],"P05_EXIT_BASE_PIN")
    return runpy.run_path(str(f))
def dispatch(fmt,tv,vod,proof,codec,engine,clip,controls,callback,*,frame_callback,version,deadline,source_fixtures):
    fmt_run=fmt["run"]; public=fmt_run.__globals__
    require(CASE not in public["CASES"] and public["catalog"] is fmt["catalog"] and
            public["frames"] is fmt["frames"],"P05_EXIT_STOCK_CONTEXT_ALREADY_MODIFIED")
    public["CASES"]={**public["CASES"],CASE:("H264","EXO")}
    original_catalog=public["catalog"]
    asset=source_fixtures.parent/"p05-tv-aspect/atlas-scale-long.mkv"
    require(asset.is_file() and not asset.is_symlink() and asset.stat().st_size==MOVIE[0],"P05_EXIT_MOVIE_SCOPE")
    data=asset.read_bytes()
    require(hashlib.sha256(data).hexdigest()==MOVIE[1],"P05_EXIT_MOVIE_PIN")
    def longer(tv_,vod_,mp4,old,guard):
        require(len(old)<=20000 and old.startswith(b"\x1a\x45\xdf\xa3"),"P05_EXIT_BASE_CATALOG_PIN")
        return original_catalog(tv_,vod_,mp4,data,guard)
    public["catalog"]=longer

    lead=[]
    def seed(reason):
        require(len(lead)<len(SEED) and SEED[len(lead)]==reason,"P05_EXIT_SEED_PHASE_ORDER")
        lead.append(reason)
    occurred=False
    def frames(io,_codec,emit,_note,**flags):
        nonlocal occurred
        require(not occurred and tuple(lead)==SEED and codec is _codec and flags.get("diagnose") is False,
                "P05_EXIT_SCOPE_FRAME_ENTRY")
        occurred=True
        # Raising only this explicitly created sentinel preserves the existing catalog
        # context's normal finally/owned reverse retirement and avoids the old frame/exit hooks.
        require(frame_callback(io) == STEPS[0],"P05_EXIT_UNWITNESSED")
        raise _CompletedNormalExit()
    public["frames"]=frames
    try:
        fmt_run(tv,vod,proof,codec,engine,CASE,clip,controls,seed,lambda _:None,
                deadline=deadline-17,version=version,fixtures=source_fixtures)
    except _CompletedNormalExit:
        require(occurred and tuple(lead)==SEED and time.monotonic()<deadline,"P05_EXIT_EARLY_OR_LATE_RECEIPT")
        callback(STEPS[0])
        return True
    raise Stop("P05_EXIT_SEPARATE_TAIL_NOT_WITNESSED")
def normal(tv,proof,controls,report,*,scope,apk_sha,helper_sha,base,base_mp4,deadline,version,confirmed_isolated):
    base=Path(base)
    observe=source(base,"p05-visual/observe.py")
    vod=source(base,"tv-ci-vod.py")
    codec=source(base,"tv-ci-vod-codec.py")
    fmt=source(base,"tv-ci-format-pair.py")
    release=source(base,"v06-profile/session-release.py")
    engine=source(base,"tv-ci-av1-engine-ab.py")
    rc=tv.get("REPORT")
    doc=rc.load()
    row=doc.get("tests",{}).get(ABI,{})
    require(confirmed_isolated is True and scope==SCOPE and observe["only_loopback"]() and
            type(version) is int and doc.get("v")==version and doc.get("identity")==rc.who and rc.who["attempt"]=="1"
            and set(doc.get("tests",{}))=={ABI} and doc.get("phase")=="ANDROID_READY" and row.get("install")=="VERIFIED"
            and row.get("apk_sha256")==apk_sha and row.get("cases",{}).get(CASE)=="STARTED"
            and isinstance(apk_sha,str) and SHA.fullmatch(apk_sha) and isinstance(helper_sha,str) and SHA.fullmatch(helper_sha)
            and isinstance(deadline,float) and math.isfinite(deadline) and 320<=deadline-time.monotonic()<=1120,
            "P05_EXIT_ENTRY_SCOPE")
    sh=tv["shell"]
    require(tuple(sh("getprop",x,timeout=3) for x in ("ro.build.version.sdk","ro.kernel.qemu",
                                                    "ro.dalvik.vm.native.bridge","sys.boot_completed"))
            ==("30","1","libndk_translation.so","1"),"P05_EXIT_STOCK_OS")
    require(sh("pm","list","instrumentation",observe["HELPER"],timeout=3) in (
       f"instrumentation:{observe['INSTRUMENT']} (target={observe['HELPER']})",
       f"instrumentation:{observe['HELPER']}/{observe['HELPER']}.WholeProof (target={observe['HELPER']})"),
        "P05_EXIT_SELF_TARGET")
    p,h=(observe["user_uid"](sh,z) for z in (observe["APP"],observe["HELPER"]))
    require(p and h and p!=h and observe["installed"](sh,observe["APP"])==apk_sha and
            observe["installed"](sh,observe["HELPER"])==helper_sha,"P05_EXIT_APK_IDENTITY")
    def tail(io):
        anchor=io.sample()
        require(codec["scope"](anchor,io.pid) and anchor.owner[1]==p,"P05_EXIT_BEGUN_SAME_EXO_SCOPE")
        return T["owned_exit"](tv,vod,release,controls,io,anchor)
    scoped_engine=ROUTE["engine_only"](tv,engine,base,deadline)
    return dispatch(fmt,tv,vod,proof,codec,scoped_engine,base_mp4,controls,report,
                    frame_callback=tail,version=version,deadline=deadline,source_fixtures=base/"fixtures")
