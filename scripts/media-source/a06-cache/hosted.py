"""Run only the stock A06 clear/reopen journey in a verified API30 TV job."""
from pathlib import Path
import math
import re
import runpy
import secrets
import socket
import time
from types import FunctionType

HERE=Path(__file__).resolve().parent
PKG="com.fongmi.android.tv"
ABI="arm64-v8a"
CASE="A06_GUIDE_CACHE"
STEPS=("A06_SOURCE_CACHED_BEFORE_CLEAR","A06_CACHE_CLEARED_AND_SOURCE_RETAINED",
       "A06_SOURCE_FRESH_EPG_AFTER_CLEAR_AND_EXIT")
MIN_REMAINING=780
RELEASE=65
GATEWAY_CLEAN=42
INSTALL=155
FRESH=100
PID=re.compile(r"[1-9][0-9]{0,9}\Z")
PIN=re.compile(r"[a-f0-9]{64}\Z")
VERSION="A06_CACHE_VERSION"
SERVICE=PKG+"/.service.PlaybackService"

def need(ok,why):
    if not ok:raise ValueError(why)

def script(folder,path):
    return runpy.run_path(str(folder/path))

def same_scope(ci,report,abi,pin,deadline,clock):
    state=report.load()
    return (abi==ABI and type(pin) is str and PIN.fullmatch(pin) and type(deadline) is float and
            math.isfinite(deadline) and 0<deadline-clock()<=1120 and
            state["identity"]==report.who and report.who.get("attempt")=="1" and
            report.who.get("job")=="android-test" and state["v"]==ci[VERSION] and state["phase"]=="ANDROID_READY" and
            state["final"] is None and set(state["tests"])=={ABI} and {n for _,n in socket.if_nameindex()}=={"lo"})

def isolated_proof(proof):
    original=proof["parse"]
    return FunctionType(original.__code__,{**original.__globals__,"LABELS":{"Fixture0"}},original.__name__)

def guest_boot_ms(sh):
    raw=sh("cat","/proc/uptime",timeout=3)
    m=re.fullmatch(r"([0-9]{1,10})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}",raw)
    need(m is not None,"A06_CACHE_GUEST_CLOCK")
    return int(m[1])*1000+int(m[2])*10

def configure(d,fixture,path,book,clock):
    d.home_settings()
    started=[]
    def submit():
        need(not started and not book.snapshot(),"A06_CACHE_SOURCE_PREMATURE")
        started.append(clock())
    d.enter(fixture,{""},submit)
    def loaded():
        content=[r for r in book.snapshot() if r.path==path]
        return (len(started)==1 and len(content)==1 and content[0].method=="GET" and
                content[0].code==200 and content[0].complete and started[0]<=content[0].begin<=content[0].end<=clock())
    d.selected(fixture,loaded)
    d.back_to_home()
    need(len(started)==1 and loaded() and not any(x.path in ("/atlas-guide.xml","/clip0.mp4") for x in book.snapshot()),
         "A06_CACHE_SOURCE_PREMATURE")

def cycle(d,bound,controls,book,wire,receipt,parse,release_absence,release_service,version,
          clip_size,home,pid,cut,clock):
    # The action is a normal owned live tile. The server changes epoch only
    # on its exact confirmed DPAD_CENTER, not on any Home probe or Settings read.
    need(d.owns(PKG,"HomeActivity")==home and d.pid==pid and clock()+65<cut,"A06_CACHE_LIVE_ENTRY_TIME_OR_OWNER")
    arm=[]
    def activate():
        need(not arm,"A06_CACHE_LIVE_DUPLICATE_KEY")
        guest=guest_boot_ms(bound.sh)
        arm.append((book.arm(version),guest))
    d.home_function("live",activate)
    need(len(arm)==1,"A06_CACHE_LIVE_NOT_ARMED")
    live=d.screen("LiveActivity")
    need(live!=home and live[1]==PKG and d.owns(PKG,"LiveActivity")==live,"A06_CACHE_LIVE_OWNER")
    at,guest=arm[0]
    def own():
        need(d.owns(PKG,"LiveActivity")==live and d.pid==pid and clock()+8<cut,"A06_CACHE_LIVE_OWNER")
    def control(mode):
        own()
        ans=controls(mode,timeout=8)
        own()
        if not ans:
            raise ValueError("A06_CACHE_"+mode+"_NOT_WITNESSED")
    def live_key(key):
        need(key in ("DPAD_CENTER","DPAD_RIGHT","BACK"),"A06_CACHE_LIVE_KEY_SCOPE")
        own();d.key(live,key)
    def peek():
        own()
        sample=parse(bound.sh("dumpsys","media_session",timeout=5),"Fixture0")
        latest=guest_boot_ms(bound.sh)
        own()
        if (sample.title=="TITLE_MATCH" and sample.status=="PLAYING" and sample.active is True and
            sample.owner is not None and sample.owner[0]==int(pid) and sample.owner[2]==0 and sample.record_tag and
            type(sample.updated) is int and guest<=sample.updated<=latest and
            type(sample.position) is int and 0<=sample.position<85000):
            return sample
        return None
    def first():
        if not wire["covered"](book.snapshot(),wire["CLIP"],version,at,clip_size):return None
        return peek()
    a=bound.wait(first,"A06_CACHE_OWNED_LIVE_VIDEO_NOT_WITNESSED",70.)
    control("LG_PLAYER");control("LNAV");live_key("DPAD_CENTER");control("LG_LIST");live_key("DPAD_RIGHT")
    target=("LG_ROWS","LG_SECOND_ROWS")[version]
    # Probe read-only until the exact fixed programme labels settle. No
    # additional key is issued on a failed or not-yet-available guide read.
    def guide_visible():
        own()
        seen=book.guide(receipt)
        if len(seen)!=version+1 or not seen[-1].complete or seen[-1].begun<at:return None
        if seen[-1].digest!=book.guidepins[version]:return None
        return bool(controls(target,timeout=7)) and d.owns(PKG,"LiveActivity")==live
    bound.wait(guide_visible,"A06_CACHE_"+target+"_NOT_WITNESSED",29.)
    # Same live recording while the actual programme pane is showing; distinguish
    # advancing playback from a single stale PLAYING label before opening it.
    def advanced():
        b=peek()
        return b if (b is not None and b.owner==a.owner and b.record_tag==a.record_tag and
                     b.updated>a.updated and b.position-a.position>=250) else None
    bound.wait(advanced,"A06_CACHE_GUIDE_PLAYING_PROGRESS_UNWITNESSED",19.)
    control(target)
    live_key("BACK");control("LG_PLAYER");live_key("BACK")
    need(d.screen("HomeActivity")==home and d.owns(PKG,"HomeActivity")==home and d.pid==pid,"A06_CACHE_PLAYBACK_RETURN_OWNER")
    snapshot=book.snapshot()
    first_clean=None
    def released():
        nonlocal first_clean
        check_now=book.snapshot()
        if (tuple(r for r in check_now if r.path in (wire["GUIDE"],wire["CLIP"]))!=
            tuple(r for r in snapshot if r.path in (wire["GUIDE"],wire["CLIP"])) or
            any(r.code==0 for r in check_now if r.path in (wire["GUIDE"],wire["CLIP"]))):
            return None
        if not (d.owns(PKG,"HomeActivity")==home and release_absence(
                bound.sh("dumpsys","media_session",timeout=5),0) and release_service(
                bound.sh("dumpsys","activity","services",SERVICE,timeout=5))=="RELEASED"
                and d.owns(PKG,"HomeActivity")==home):return None
        now=clock()
        if first_clean is None or now-first_clean>6.:
            first_clean=now;return None
        return .30<=now-first_clean<=6.
    bound.wait(released,"A06_CACHE_PLAYBACK_RELEASE_UNWITNESSED",20.)
    return True

def exercise(tv,media,report,media_source,apk,sha,phase,active,clean,clock,sleep):
    imp=script(media_source,"tv-ci-live-import.py")
    storage=script(media_source,"tv-ci-source-storage.py")
    prefs=script(media_source,"a06-settings/settings-persistence.py")
    live=script(media_source,"tv-ci-live-guide.py")
    wire=script(HERE,"live-cache-wire.py")
    guard=script(HERE,"cache-readback.py")
    guide=script(media_source,"l06-guide/guide-acceptance.py")
    release=script(media_source,"l05-channel/release.py")
    sessions=script(media_source,"v06-profile/session-release.py")
    parse=isolated_proof(script(media_source,"tv-ci-media-proof.py"))
    clip=guide["authored_clip"](media_source)
    setup=imp["Bound"](tv,active,clock,sleep)
    cleanup=imp["Bound"](tv,clean,clock,sleep)
    nonce=secrets.token_hex(8)
    d=imp["driver"](storage,{},setup,cleanup,nonce)
    d.pid=pid=setup.sh("pidof",PKG,timeout=4)
    need(type(pid) is str and PID.fullmatch(pid),"A06_CACHE_HOME_PID")
    need(tuple(setup.sh("getprop",x,timeout=4) for x in
         ("ro.build.version.sdk","ro.kernel.qemu","sys.boot_completed"))==("30","1","1"),"A06_CACHE_GUEST_SCOPE")
    raw,delta=setup.sh("date","+%s",timeout=3),setup.sh("date","+%z",timeout=3)
    need(re.fullmatch(r"[0-9]{10}",raw) and re.fullmatch(r"[+-](?:0[0-9]|1[0-4])[0-5][0-9]",delta),
         "A06_CACHE_GUIDE_CLOCK_UNWITNESSED")
    zone=(int(delta[1:3])*60+int(delta[3:]))*(-1 if delta[0]=="-" else 1)
    with wire["serve"](tv,live,clip,nonce,epoch=int(raw),zone=zone,clock=clock) as (source,path,book):
        with media["helper"](tv,apk.parent,report.who) as controls:
            need(callable(controls),"A06_CACHE_GUIDE_HELPER_UNAVAILABLE")
            configure(d,source,path,book,clock)
            home=d.screen("HomeActivity")
            receipt_type=guard["GuideReceipt"]
            cycle(d,setup,controls,book,wire,receipt_type,parse,sessions["complete_stack_absent"],
                  release["service_status"],0,len(clip),home,pid,active,clock)
            seen=book.guide(receipt_type)
            need(len(seen)==1 and seen[0].complete,"A06_CACHE_SEED_NOT_COMPLETE")
            cache_actor=prefs["settings_reader"](storage,setup.view(),active)
            cache_actor.pid=pid
            def reopen(prior,process,deadline):
                need((prior,process,deadline)==(home,pid,active),"A06_CACHE_REOPEN_OWNER")
                return cycle(d,setup,controls,book,wire,receipt_type,parse,
                             sessions["complete_stack_absent"],release["service_status"],
                             1,len(clip),home,pid,deadline,clock)
            def focus_note(before,after):
                allowed=set(guard["ROLES"])|{"AMBIGUOUS_OR_UNREADABLE"}
                if before in allowed and after in allowed:
                    print(ABI,CASE,"FOCUS_REFUSAL",before.upper(),after.upper(),flush=True)
            ok=guard["run"](cache_actor,storage,source,(True,home,seen[0]),lambda:book.guide(receipt_type),
                            reopen,phase,deadline=active,clock=clock,note=focus_note)
    need(clock()<clean,"A06_CACHE_CLEANUP_DEADLINE")
    return ok

def batch(ci,media,runner,report,apk,abi,expected,base,deadline,*,clock=time.monotonic,sleep=time.sleep):
    need(same_scope(ci,report,abi,expected,deadline,clock) and report.load()["tests"][abi]["install"]=="NOT_RUN",
         "A06_CACHE_BATCH_SCOPE")
    if deadline-clock()<MIN_REMAINING:
        print(abi,CASE,"NOT_RUN A06_CACHE_CLOCK_BUDGET")
        return [CASE]
    stock=script(base,"tv-ci-local-sources.py")
    storage=script(base,"tv-ci-source-storage.py")
    adb,sh=runner["adb"],runner["shell"]
    need(not sh("pm","list","packages",PKG,timeout=4).strip(),"A06_CACHE_PRIOR_INSTALL")
    helper=media["PACKAGE"]
    uninstall=deadline-RELEASE
    active=uninstall-GATEWAY_CLEAN
    need(stock["clean_handoff"](runner,helper,min(active,clock()+10.),clock),"A06_CACHE_HANDOFF")
    report.install(abi,"STARTED")
    status="NOT_RUN";why="A06_CACHE_INSTALL_DID_NOT_COMPLETE";opened=False
    try:
        runner["package_info"](abi,apk,expected,install_timeout=INSTALL)
        report.install(abi,"VERIFIED",apk_sha256=expected)
        report.case(abi,CASE,"STARTED");opened=True
        need(clock()+400<active,"A06_CACHE_CLOCK_BUDGET")
        need(stock["fresh"](runner,expected,min(active,clock()+FRESH),storage,clock,sleep),
             "A06_CACHE_INITIAL_HOME_UNWITNESSED")
        status="ASSERTION_NOT_MET";why="A06_CACHE_OPERATION_UNWITNESSED";seen=[]
        def phase(code):
            need(clock()<active and len(seen)<len(STEPS) and code==STEPS[len(seen)],"A06_CACHE_PHASE_ORDER")
            report.local_phase(abi,CASE,code)
            seen.append(code);print(abi,CASE,code,"VERIFIED",flush=True)
        with stock["line_gateway"](runner,helper,apk.parent/"media-helper.apk",lambda:active,uninstall,clock) as tv:
            ok=exercise(tv,media,report,base,apk,expected,phase,active,uninstall,clock,sleep)
        if (ok is True and tuple(seen)==STEPS and
                stock["clean_handoff"](runner,helper,min(deadline-30.,clock()+15.),clock)):
            status="VERIFIED";why="A06_CACHE_OWNED_COMPLETE"
    except (runner["Stop"],ValueError,OSError) as exc:
        code=str(exc)
        if re.fullmatch(r"(?:A06_CACHE|L04_IMPORT|GUIDE)_[A-Z0-9_]{1,65}",code):why=code
        if not opened:raise
    finally:
        if sh("pm","list","packages",PKG,timeout=5).strip():
            need(clock()+28<deadline and stock["same_install"](sh,expected),"A06_CACHE_STOCK_CLEAN_OWNER")
            need("Success" in adb("uninstall",PKG,timeout=18).splitlines() and
                 not sh("pm","list","packages",PKG,timeout=5).strip(),"A06_CACHE_STOCK_CLEANUP")
    report.case(abi,CASE,status)
    print(abi,CASE,status,why,flush=True)
    return [] if status=="VERIFIED" else [CASE]
