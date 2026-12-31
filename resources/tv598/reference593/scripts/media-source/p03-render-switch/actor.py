"""Check the visible same-episode surface after two real ordinary TV engine handoffs."""
from pathlib import Path
import hashlib,math,re,runpy,sys,time,types
D=Path(__file__).resolve().parent
F=runpy.run_path(str(D/"fixture.py"))
WIRE=runpy.run_path(str(D/"snapshot-wire.py"))
SCOPE="tv-p03-render-switch"
CASE="P03_ENGINE_RENDER_SWITCH"
STEPS=("P03_MPV_COMPOSED_FRAMES_REBUILT","P03_EXO_COMPOSED_FRAMES_REBUILT","P03_SCREEN_SWITCH_NORMAL_EXIT")
ABI="arm64-v8a"
APP="com.fongmi.android.tv"
HELPER="org.fingmi593.wholeproof"
INSTRUMENT=HELPER+"/.WholeProof"
PINS={
    "tv-ci-engine.py":"79613101315579153efaf19409a1c0a071e76c19",
    "tv-ci-vod.py":"b19c2649afbb11804241f8d5191d5e21d24626e8",
    "tv-ci-vod-codec.py":"8e11f4196367c722e160023de85690cdd3ffdf71",
    "p05-visual/observe.py":"4a864bec3575c6c167cadc1332e22081e2cf8a7a",
    "v06-profile/session-release.py":"a80be362c5a7d1dbcc74dd4f7367c38614170362",
    "l05-channel/release.py":"4a49533e3e30d214ca28496e04e02d62337a9ea2",
}
SHA=re.compile(r"[0-9a-f]{64}")
def need(ok,why):
    if not ok:raise ValueError(why)
def stock(base,name):
    p=Path(base)/name
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<100000,"P03_RENDER_SOURCE_SIZE")
    b=p.read_bytes()
    need(hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()==PINS[name],"P03_RENDER_SOURCE_PIN")
    return b
def engine_private(base):
    key="tv-ci-engine.py";data=stock(base,key).decode("utf-8")
    tail_start='        tv["exit_player"]("TV","P03_ENGINE_SWITCH_FINISH")'
    at=data.find(tail_start)
    need(at>0 and data.endswith('        report("NORMAL_BACK_RELEASED_PLAYING_SESSION")\n')
         and data.count(tail_start)==1,"P03_RENDER_ENGINE_TAIL_PIN")
    data=data[:at]+'''        close(owner,inspect,key,point,fullscreen_command)
        report("NORMAL_BACK_RELEASED_PLAYING_SESSION")
'''
    subs={
        "*,note=lambda _:None):":"*,picture,close,note=lambda _:None):",
        "open_fence=journal.gate(path)":"open_fence=journal.untouched_media_gate(path)",
        '        report("OWNED_FULLSCREEN_FROM_REMOTE")':
            '        fullscreen_command("ENGINE_CHECK_EXO",13)\n        report("OWNED_FULLSCREEN_FROM_REMOTE")',
        "lambda:journal.follows(path,open_fence)":"lambda:journal.full_file_after(path,open_fence)",
        '        report("EXO_TO_MPV_ACTUAL_SELECTION_AND_SAME_PLAYING_POSITION")':
           '        report("EXO_TO_MPV_ACTUAL_SELECTION_AND_SAME_PLAYING_POSITION")\n        picture("MPV",owner,point,fullscreen_command)',
        '        report("EXO_RESUMED_SAME_EPISODE_AND_CLOCK_ADVANCED")':
           '        report("EXO_RESUMED_SAME_EPISODE_AND_CLOCK_ADVANCED")\n        picture("EXO",owner,point,fullscreen_command)',
    }
    for a,b in subs.items():
        need(data.count(a)==1,"P03_RENDER_ENGINE_PROJECTION")
        data=data.replace(a,b,1)
    env=types.ModuleType("tv593_p03_render_engine_projection")
    need(env.__name__ not in sys.modules,"P03_RENDER_ENGINE_REENTRY")
    sys.modules[env.__name__]=env
    try:exec(compile(data,str(Path(base)/key),"exec"),env.__dict__)
    finally:del sys.modules[env.__name__]
    return env.__dict__

def phase_range(a,b):
    if type(a) is not int or type(b) is not int or not 0<=a<=b<F["LENGTH"]*1000 or b-a>4200:return None
    cycle=a//F["PERIOD"]
    if cycle!=b//F["PERIOD"]:return None
    lo,hi=a%F["PERIOD"],b%F["PERIOD"]
    if 1200<=lo<=hi<=15600:return "GRID_PHASE_EARLY"
    if 20400<=lo<=hi<=33800:return "GRID_PHASE_LATE"
    return None

def screen_pair(point,view,tick,wait,codec,anchor,pid,uid):
    """Two authored patterns independently bracketed by one advancing same-episode clock."""
    found={}
    def owned(s):
        return codec["scope"](s,pid) and codec["same"](anchor,s) and s.owner==(pid,uid,0)
    need(owned(anchor),"P03_RENDER_STARTING_CLOCK")
    def trial():
        before=point()
        if before is None:return None
        need(owned(before),"P03_RENDER_OWNER_CHANGED")
        if before.position<anchor.position:return None
        a=tick()
        if type(a) is not int or not 0<=a-before.updated<=3800:return None
        mode=phase_range(before.position+a-before.updated-650,before.position+a-before.updated+1500)
        if mode is None or mode in found:return None
        shot=view(mode,timeout=4)
        b=tick()
        after=point()
        if after is None:return None
        need(owned(after),"P03_RENDER_OWNER_CHANGED")
        if not (type(shot) is WIRE["Exposure"] and shot.phase==mode and
                type(shot.opened) is int and type(shot.closed) is int and
                type(b) is int and 0<=b-a<=3000 and a<=shot.opened<=shot.closed<=b+9 and
                shot.closed-shot.opened<=1800 and codec["same"](before,after) and
                before.updated<=after.updated<=b+30 and
                (after.updated>before.updated or after.position==before.position) and abs((after.position-before.position)-
                (after.updated-before.updated))<=750):return None
        # The independent publication brackets the actual shutter, not
        # bitmap classification/IPC time. Keep the full host command cap.
        if phase_range(before.position+shot.opened-before.updated-650,
                       before.position+shot.closed-before.updated+675)!=mode:
            return None
        if found:
            old=next(iter(found.values()))
            if not (after.updated>old.updated and after.position-old.position>=1000):return None
        found[mode]=after
        return after if len(found)==2 else None
    return wait(trial,"P03_RENDER_TWO_PHASES_UNWITNESSED",47)

def run(tv,proof,controls,report,*,scope,apk_sha,helper_sha,base,base_mp4,deadline,version,confirmed_isolated):
    base=Path(base)
    for q in ("p05-visual/observe.py","tv-ci-vod.py","tv-ci-vod-codec.py","v06-profile/session-release.py",
              "l05-channel/release.py"):stock(base,q)
    observe=runpy.run_path(str(base/"p05-visual/observe.py"))
    vod,codec,release,service=[runpy.run_path(str(base/n)) for n in
        ("tv-ci-vod.py","tv-ci-vod-codec.py","v06-profile/session-release.py","l05-channel/release.py")]
    r=tv["REPORT"];b=r.load();rec=b.get("tests",{}).get(ABI,{})
    now=time.monotonic
    need(scope==SCOPE and confirmed_isolated is True and observe["only_loopback"]() and
         type(deadline) is float and math.isfinite(deadline) and 345<=deadline-now()<=1120 and
         b["identity"]==r.who and r.who.get("attempt")=="1" and b["phase"]=="ANDROID_READY" and
         b["v"]==version==82 and set(b["tests"])=={ABI} and rec["install"]=="VERIFIED" and rec["apk_sha256"]==apk_sha and
         rec["cases"]=={CASE:"STARTED"} and type(apk_sha) is str and SHA.fullmatch(apk_sha) and
         type(helper_sha) is str and SHA.fullmatch(helper_sha) and type(base_mp4) is bytes and
         1000<=len(base_mp4)<=64*1024 and base_mp4[4:8]==b"ftyp","P03_RENDER_SCOPE")
    sh,wait=tv["shell"],tv["wait"]
    need(tuple(sh("getprop",x,timeout=3) for x in ("ro.build.version.sdk","ro.kernel.qemu",
         "ro.dalvik.vm.native.bridge","sys.boot_completed"))==("30","1","libndk_translation.so","1"),
         "P03_RENDER_ANDROID_SCOPE")
    uid=observe["user_uid"](sh,APP)
    helper_uid=observe["user_uid"](sh,HELPER)
    need(uid and helper_uid and uid!=helper_uid and observe["installed"](sh,APP)==apk_sha and
         observe["installed"](sh,HELPER)==helper_sha and sh("pm","list","instrumentation",HELPER,timeout=4) in (
             f"instrumentation:{INSTRUMENT} (target={HELPER})",
             f"instrumentation:{HELPER}/{HELPER}.WholeProof (target={HELPER})"),"P03_RENDER_PACKAGE_IDENTITY")
    seen=[]
    detail_label=vod["EPISODES"][1]
    movie=F["generate"]()
    need(now()+310<deadline,"P03_RENDER_TIME_BEFORE_START")
    def safe_cut(extra):
        need(now()+extra<deadline,"P03_RENDER_ACTION_CUT")
    def picture(which,owner,point,command):
        safe_cut(58)
        need(which in ("MPV","EXO") and len(seen)==(0 if which=="MPV" else 1),"P03_RENDER_ENGINE_ORDER")
        # The projected original route has already read back this exact engine.
        # Do not reopen another modal while trying to identify the composed frame.
        anchor=point()
        def visual(mode,*,timeout):
            safe_cut(timeout+7)
            need(mode in ("GRID_PHASE_EARLY","GRID_PHASE_LATE"),"P03_RENDER_FRAME_MODE")
            owner.verify(tv,"P03_RENDER_FRAME_WINDOW_CHANGED")
            data=controls(WIRE["MODES"][mode],timeout=timeout)
            owner.verify(tv,"P03_RENDER_FRAME_WINDOW_CHANGED")
            return data
        result=screen_pair(point,visual,lambda:codec["guest_tick"](sh),wait,codec,anchor,int(owner.pid),uid)
        need(result is not None and now()<deadline,"P03_RENDER_FRAME_PAIR_UNWITNESSED")
        item=STEPS[len(seen)];seen.append(item);report(item)
    def close(owner,inspect,key,point,command):
        safe_cut(35)
        need(tuple(seen)==STEPS[:2],"P03_RENDER_EXIT_ORDER")
        need(point() is not None and command("OWNED_FULLSCREEN",5),"P03_RENDER_EXIT_FULLSCREEN_UNWITNESSED")
        key("BACK")
        d=wait(inspect,"P03_RENDER_EXIT_DETAIL_UNWITNESSED",8)
        need(detail_label in d.order and inspect()==d,"P03_RENDER_EXIT_DETAIL_CHANGED")
        key("BACK")
        first=[None]
        def absent():
            w=vod["current_window"](tv,"HomeActivity") or vod["current_window"](tv,"VodActivity")
            if (not w or sh("pidof",APP,timeout=4)!=owner.pid or
                not release["complete_stack_absent"](sh("dumpsys","media_session",timeout=5),0)
                or service["service_status"](sh("dumpsys","activity","services",APP+"/.service.PlaybackService",
                                                timeout=5))!="RELEASED"):
                first[0]=None;return None
            t=now()
            if first[0] is None:
                first[0]=(w,t);return None
            prev,at=first[0]
            need(prev==w and t-at<=8,"P03_RENDER_EXIT_OWNER_CHANGED")
            return t-at>=.35
        wait(absent,"P03_RENDER_EXIT_RELEASE_UNWITNESSED",14)
    # Legacy logical playback steps are required by the genuine actor but never counted here.
    engine_private(base)["run"](tv,vod,proof,base_mp4,movie,controls,lambda _:None,picture=picture,close=close)
    need(now()<deadline and tuple(seen)==STEPS[:2],"P03_RENDER_NORMAL_EXIT_UNWITNESSED")
    report(STEPS[2])
    return True
