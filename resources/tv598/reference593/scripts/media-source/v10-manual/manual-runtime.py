"""Only ordinary stock Android 11 TV controls for manual OP/ED."""
from pathlib import Path
import re,runpy,socket,time
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent
FIX=ROOT.parent/"v10-auto"
SITE=runpy.run_path(str(FIX/"type4-fixture.py"))
PKG="com.fongmi.android.tv"
CASE="V10_SKIP_MANUAL"
STEPS=("PAUSED_STOCK_VIDEO_OWNED","OP_ED_ALL_MODES_READ_BACK",
       "SAME_EPISODE_RESUMED_AFTER_EDIT","NORMAL_BACK_AND_RELEASE")
MODES=("V10_OP_OFF","V10_OP_ONE","V10_OP_AUTO","V10_ED_OFF","V10_ED_ONE","V10_ED_AUTO")
# The pinned 76.000 s video is early enough for stock TV short-Up to
# choose the opening chip even though both ends are eligible.
OP_SHORTCUT_MAX=35000
# Same pinned 76.000 s clip. Past halfway short-Up chooses ED; its
# automatic next-episode marker is at 56 s, so leave a late-pause margin.
ED_SHORTCUT_MIN=42000
ED_START_CEILING=50000
ED_PAUSED_CEILING=52000
ED_MAX_PLAYING_PUBLICATION_AGE=47000
MIN=365
CLEANUP=45

class Refused(ValueError):pass
def need(ok,why):
    if not ok:raise Refused("V10_MANUAL_"+why)

def guest_boot_millis(raw):
    """Parse only the normal Android /proc/uptime BOOTTIME read."""
    m=re.fullmatch(r"([0-9]{1,10})[.]([0-9]{2}) [0-9]{1,12}[.][0-9]{2}(?:\r?\n)?",raw) if type(raw) is str else None
    need(m is not None,"PAUSE_BOOT_CLOCK_UNAVAILABLE")
    return int(m[1])*1000+int(m[2])*10


def pause_baseline(before,key_floor,max_age=15000):
    return (before.title=="TITLE_MATCH" and before.status=="PLAYING" and before.speed==1 and
            before.position is not None and before.position>=500 and before.updated is not None and
            0<before.updated<=key_floor+9 and key_floor-before.updated<=max_age)


def pause_publication_reason(before,paused,key_floor,observed_floor,jitter_ms,max_age=15000):
    if not pause_baseline(before,key_floor,max_age) or not 0<observed_floor-key_floor<=8500:
        return "CLOCK_WINDOW"
    if paused.updated is None or not key_floor+10<=paused.updated<=observed_floor+9:
        return "PUBLICATION_OUTSIDE_KEY_WINDOW"
    if paused.title!="TITLE_MATCH" or paused.status!="PAUSED" or paused.position is None or paused.position>=76000:
        return "STATE_UNWITNESSED"
    delta=paused.position-before.position
    # Android dumps raw stored PlaybackState; its publication positions must
    # be related by guest elapsedRealtime, not by host observation timestamps.
    if delta<0 or abs(delta-(paused.updated-before.updated))>jitter_ms:
        return "POSITION_INCONSISTENT"
    return None


def run(tv,vod,proof,controls,report,*,scope,deadline,reverse,app_absence,clips_at=FIX):
    clock=time.monotonic
    need(type(scope) is tuple and len(scope)==5 and scope[:4]==(CASE,"arm64-v8a",30,"1") and
         type(scope[2]) is int and type(scope[4]) is str and re.fullmatch("[a-f0-9]{64}",scope[4]) and
         all(callable(x) for x in (reverse,app_absence,controls,report)) and
         type(deadline) is float and MIN<=deadline-clock()<=1120 and
         {name for _,name in socket.if_nameindex()}=={"lo"},"DEVICE_SCOPE")
    sh=tv["shell"]
    need(sh("getprop","ro.kernel.qemu",timeout=3)=="1" and sh("getprop","ro.build.version.sdk",timeout=3)=="30","DEVICE_API")
    p=sh("pm","path",PKG,timeout=3)
    m=re.fullmatch(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)",p)
    need(m and ".." not in m[1] and sh("sha256sum",m[1],timeout=4).split()==[scope[4],m[1]],"APK_BYTES")
    info=sh("dumpsys","package",PKG,timeout=4)
    read=lambda k:re.findall(r"(?m)^[ \t]*"+k+r"=([^ \t\r\n]+)",info)
    need(read("versionCode")==["593"] and read("versionName")==["5.9.3"] and read("primaryCpuAbi")==["arm64-v8a"],"ABI_VERSION")
    pid=sh("pidof",PKG,timeout=3)
    need(re.fullmatch("[1-9][0-9]{0,9}",pid or ""),"APP_OWNER")
    cut=deadline-CLEANUP
    def bound_shell(*a,timeout=10,**kw):
        remaining=cut-clock()
        need(remaining>.4,"ACTIVE_BUDGET")
        try:
            return sh(*a,timeout=min(timeout,remaining-.1),**kw)
        finally:
            need(clock()<cut,"ACTIVE_BUDGET")
    def wait(check,why,seconds):
        remaining=cut-clock()
        need(remaining>.4,"ACTIVE_BUDGET")
        def sample():
            out=check()
            need(clock()<cut,"ACTIVE_BUDGET")
            return out
        return tv["wait"](sample,why,min(seconds,remaining))
    guest={**tv,"shell":bound_shell,"wait":wait}
    catalog=[]
    def stage(x):
        if x=="CATALOG_OPEN":
            win=vod["current_window"](guest,"VodActivity")
            need(win and bound_shell("pidof",PKG,timeout=3)==pid and not catalog,"CATALOG_OWNER")
            catalog.append(win)
    with SITE["server"](vod,clips_at) as (origin,j):
        with reverse(tv,urlsplit(origin).port):
            owner=vod["show_catalog"](guest,origin,j,stage)
            need(len(catalog)==1 and owner.pid==pid and owner.window!=catalog[0] and "detail" in j.gates,"DETAIL_OWNER")
            label=vod["EPISODES"][0]
            gate=j.gates["detail"]
            def ctrl(mode,timeout=8):
                owner.verify(guest,"V10_MANUAL_VIDEO_OWNER")
                need(cut-clock()>timeout+.3,"CONTROL_BUDGET")
                outcome=controls(mode,timeout=timeout)
                need(clock()<cut,"CONTROL_BUDGET")
                owner.verify(guest,"V10_MANUAL_VIDEO_OWNER")
                return outcome
            def sample(paused=False):
                owner.verify(guest,"V10_MANUAL_VIDEO_OWNER")
                body=bound_shell("dumpsys","media_session",timeout=4)
                now=clock()
                data=vod["observed_episode"](body,label,proof,paused=paused)
                owner.verify(guest,"V10_MANUAL_VIDEO_OWNER")
                if data is None:return None
                need(data.owner[0]==int(pid),"MEDIA_PID")
                return data,now
            def stableSame(a,b):
                return a is not None and b is not None and (a[0].owner,a[0].record_tag)==(b[0].owner,b[0].record_tag)
            def initial():
                q=sample()
                return q if q and j.after("finished","play-1",gate) and j.after("full",SITE["CLIP"][0],gate) else None
            first=wait(initial,"V10_MANUAL_FIXTURE_NOT_PLAYING",15)
            inspect,key=vod["direct_detail"](guest,owner,ctrl)
            if not ctrl("OWNED_FULLSCREEN",timeout=5):
                v=wait(inspect,"V10_MANUAL_DETAIL_NOT_WITNESSED",8)
                vod["prime_detail"](guest,v,inspect,key,lambda _:None)
                _,current=vod["choose_dpad"]({**guest,"key":key},inspect,"episode",{label})
                need(inspect()==current and stableSame(first,sample()),"EPISODE_BEFORE_FULLSCREEN")
                key("DPAD_CENTER")
            wait(lambda:ctrl("OWNED_FULLSCREEN",timeout=4),"V10_MANUAL_FULLSCREEN_NOT_WITNESSED",8)
            def eligible_pause():
                q=sample()
                if q is None:return None
                need(stableSame(first,q) and q[0].position is not None and q[0].position<45000,"PAUSE_OWNER_OR_TIME")
                return q if q[0].position>=500 else None
            a=wait(eligible_pause,"V10_MANUAL_PAUSE_BASELINE_NOT_WITNESSED",5)
            def pause_owned(playing,max_age=15000):
                key_floor=guest_boot_millis(bound_shell("cat","/proc/uptime",timeout=3))
                need(pause_baseline(playing[0],key_floor,max_age),"PAUSE_BASELINE_CLOCK_UNANCHORED")
                key("DPAD_CENTER")
                frozen=wait(lambda:sample(paused=True),"V10_MANUAL_PAUSE_NOT_WITNESSED",8)
                need(stableSame(playing,frozen),"PAUSE_EDGE_OWNER_CHANGED")
                observed_floor=guest_boot_millis(bound_shell("cat","/proc/uptime",timeout=3))
                reason=pause_publication_reason(playing[0],frozen[0],key_floor,observed_floor,proof["PROGRESS_JITTER_MS"],max_age)
                need(reason is None,"PAUSE_EDGE_"+(reason or ""))
                need(cut-clock()>1.35,"PAUSE_HOLD_BUDGET")
                due=max(0,.85-(clock()-frozen[1]))
                if due:time.sleep(due)
                later=sample(paused=True)
                need(stableSame(frozen,later) and proof["paused_hold"](frozen[0],later[0],later[1]-frozen[1]),
                     "PAUSE_HOLD_POSITION_OR_OWNER_CHANGED")
                return frozen
            frozen=pause_owned(a)
            def paused():
                p=sample(paused=True)
                need(stableSame(frozen,p) and proof["paused_consistent"](frozen[0],p[0]),"PAUSE_OWNER_OR_POSITION_CHANGED")
                return p
            paused()
            report(STEPS[0])
            need(500<=frozen[0].position<=OP_SHORTCUT_MAX,"OP_SHORTCUT_POSITION")
            def set_marker(mode):
                paused()
                # Allow the helper startup outside its internal 7.2 s read/key cut.
                code=ctrl(mode,timeout=12)
                if not code:
                    suffix=getattr(code,"reason","UNWITNESSED")
                    ok={"SCOPE","INITIAL_NOT_STABLE","INITIAL_OWNER_UNAVAILABLE","INITIAL_OWNER_CHANGED",
                        "INITIAL_PROJECTION_UNWITNESSED","INITIAL_VIEW_UNSTABLE",
                        "POST_OP_SHORTCUT_FOCUS_UNWITNESSED","POST_OP_SHORTCUT_VIEW_UNWITNESSED",
                        "POST_ED_SHORTCUT_FOCUS_UNWITNESSED","POST_ED_SHORTCUT_VIEW_UNWITNESSED",
                        "OWNER_CHANGED","BAD_FOCUS","BAD_STATE","UNEXPECTED_TRANSITION",
                        "NO_ACK","POST_KEY_TIME","BAD_MODE","DEADLINE","SIBLING_NOT_AUTO","COMMAND_FAILED","PROTOCOL",
                        "PRE_KEY_OWNER_UNAVAILABLE","PRE_KEY_VIEW_CHANGED","POST_KEY_OWNER_UNAVAILABLE","POST_KEY_VIEW_UNWITNESSED",
                        "POST_MENU_VIEW_UNWITNESSED","POST_FOCUS_MOVE_VIEW_UNWITNESSED","POST_VALUE_VIEW_UNWITNESSED",
                        "FINAL_OWNER_UNAVAILABLE","FINAL_VIEW_CHANGED"}
                    need(False,"MODE_"+mode.removeprefix("V10_")+"_"+(suffix if suffix in ok else "UNWITNESSED"))
                paused()
            for mode in MODES[:3]:
                set_marker(mode)
            # Navigate to the same episode's late section through natural
            # playback. The exact stock short-Up chooses the closer marker.
            # Do not guess another focusable item or seek to fake progress.
            wait(lambda:ctrl("OWNED_FULLSCREEN",timeout=4),"V10_MANUAL_OP_RAIL_DID_NOT_HIDE",12)
            frozen_before_op_resume=paused()
            key("DPAD_CENTER")
            op_resume=wait(sample,"V10_MANUAL_OP_RESUME_NOT_WITNESSED",9)
            need(stableSame(frozen_before_op_resume,op_resume) and
                 frozen_before_op_resume[0].position-900<=op_resume[0].position<=frozen_before_op_resume[0].position+4500,
                 "OP_RESUME_POSITION")
            def ending_window():
                q=sample()
                if q is None:return None
                need(stableSame(op_resume,q),"ED_WINDOW_OWNER_CHANGED")
                tick=guest_boot_millis(bound_shell("cat","/proc/uptime",timeout=3))
                need(pause_baseline(q[0],tick,ED_MAX_PLAYING_PUBLICATION_AGE) and
                     q[0].updated>=op_resume[0].updated and q[0].position>=op_resume[0].position-40,
                     "ED_WINDOW_CLOCK_UNANCHORED")
                # A playing session can keep its last raw publication. Use
                # the same guest clock only to time the normal pause; the
                # new paused publication must independently prove the real
                # position and holder before any ED input is sent.
                aim=q[0].position+max(0,tick-q[0].updated)
                need(aim<ED_START_CEILING,"ED_WINDOW_OVERSHOT")
                return q if aim>=ED_SHORTCUT_MIN else None
            late=wait(ending_window,"V10_MANUAL_ED_WINDOW_NOT_WITNESSED",56)
            frozen=pause_owned(late,ED_MAX_PLAYING_PUBLICATION_AGE)
            need(ED_SHORTCUT_MIN<=frozen[0].position<ED_PAUSED_CEILING,"ED_SHORTCUT_POSITION")
            for mode in MODES[3:]:
                set_marker(mode)
            report(STEPS[1])
            wait(lambda:ctrl("OWNED_FULLSCREEN",timeout=4),"V10_MANUAL_RAIL_DID_NOT_HIDE",12)
            b=paused()
            key("DPAD_CENTER")
            after=wait(sample,"V10_MANUAL_RESUME_NOT_WITNESSED",9)
            need(stableSame(b,after) and b[0].position-900<=after[0].position<=b[0].position+4500,
                 "RESUME_POSITION")
            def later():
                q=sample()
                if q is None:return None
                need(stableSame(after,q),"RESUME_OWNER_CHANGED")
                return q if proof["publication_pair"](after[0],q[0],q[1]-after[1])=="POSITION_ADVANCED" else None
            end=wait(later,"V10_MANUAL_RESUME_NOT_ADVANCING",8)
            report(STEPS[2])
            need(cut-clock()>20 and ctrl("OWNED_FULLSCREEN",timeout=4),"EXIT_FULLSCREEN_NOT_WITNESSED")
            key("BACK")
            detail=wait(inspect,"V10_MANUAL_BACK_DETAIL_NOT_WITNESSED",8)
            need(inspect()==detail and label in detail.order,"EXIT_DETAIL_CHANGED")
            key("BACK")
            def clean():
                if vod["current_window"](guest,"VodActivity")!=catalog[0] or bound_shell("pidof",PKG,timeout=3)!=pid:return False
                raw=bound_shell("dumpsys","media_session",timeout=4)
                svc=bound_shell("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=3)
                return (vod["current_window"](guest,"VodActivity")==catalog[0] and bound_shell("pidof",PKG,timeout=3)==pid and
                        app_absence(raw,end[0].owner[2])=="COMPLETE_APP_ABSENT" and
                        svc.splitlines()==["ACTIVITY MANAGER SERVICES (dumpsys activity services)","  (nothing)"])
            wait(clean,"V10_MANUAL_RELEASE_NOT_WITNESSED",9)
            time.sleep(.55)
            need(clean(),"EXIT_NOT_STABLE")
    need(clock()<deadline,"EXIT_CLEANUP_DEADLINE")
    report(STEPS[3])
    return True
