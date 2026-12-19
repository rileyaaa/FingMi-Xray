"""V10 only: ordinary Android 11 TV Type-4 Auto opening/ending, no extra keys."""
from pathlib import Path
import re,runpy,socket,time
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent
SITE=runpy.run_path(str(ROOT/"type4-fixture.py"))
OBS=runpy.run_path(str(ROOT/"auto-evidence.py"))
CASE="V10_SKIP_AUTO"
STEPS=(*OBS["STEPS"],"NORMAL_BACK_AND_RELEASE")
MIN=275
CLEANUP=43
PKG="com.fongmi.android.tv"

def run(tv,vod,proof,controls,report,*,scope,deadline,reverse,app_absence,clips_at=ROOT):
    """Caller owns ordinary stock APK install, reset, Android clocks and scope."""
    need=OBS["need"]
    clock=time.monotonic
    need(type(scope) is tuple and len(scope)==5 and scope[:4]==(CASE,"arm64-v8a",30,"1") and
         type(scope[2]) is int and type(scope[4]) is str and re.fullmatch("[a-f0-9]{64}",scope[4]) and
         all(callable(c) for c in (reverse,app_absence,controls,report)) and
         type(deadline) is float and MIN<=deadline-clock()<=1120 and
         {x for _,x in socket.if_nameindex()}=={"lo"},"DEVICE_SCOPE")
    sh=tv["shell"]
    need(sh("getprop","ro.kernel.qemu",timeout=3)=="1" and sh("getprop","ro.build.version.sdk",timeout=3)=="30","DEVICE_API")
    path=sh("pm","path",PKG,timeout=3)
    parsed=re.fullmatch(r"package:(/data/app/[A-Za-z0-9_./~+=-]{1,180}/base[.]apk)",path)
    need(parsed and ".." not in parsed[1] and sh("sha256sum",parsed[1],timeout=4).split()==[scope[4],parsed[1]],"APK_BYTES")
    info=sh("dumpsys","package",PKG,timeout=4)
    val=lambda k:re.findall(r"(?m)^[ \t]*"+k+r"=([^ \t\r\n]+)",info)
    need(val("versionCode")==["593"] and val("versionName")==["5.9.3"] and val("primaryCpuAbi")==["arm64-v8a"],"ABI_VERSION")
    pid=sh("pidof",PKG,timeout=3)
    need(re.fullmatch("[1-9][0-9]{0,9}",pid or ""),"APP_OWNER")
    cut=deadline-CLEANUP
    def active_shell(*args,timeout=10,**kwargs):
        left=cut-clock()
        need(left>.4,"ACTIVE_BUDGET")
        try:
            return sh(*args,timeout=min(timeout,left-.1),**kwargs)
        finally:
            need(clock()<cut,"ACTIVE_BUDGET")
    def wait(check,why,seconds):
        left=cut-clock()
        need(left>.4,"ACTIVE_BUDGET")
        def witnessed():
            value=check()
            need(clock()<cut,"ACTIVE_BUDGET")
            return value
        return tv["wait"](witnessed,why,min(left,seconds))
    def active_controls(*args,timeout=8):
        need(cut-clock()>timeout+.3,"CONTROL_BUDGET")
        value=controls(*args,timeout=timeout)
        need(clock()<cut,"ACTIVE_BUDGET")
        return value
    t={**tv,"shell":active_shell,"wait":wait}
    catalog=[]
    def progress(c):
        if c=="CATALOG_OPEN":
            ident=vod["current_window"](t,"VodActivity")
            need(ident is not None and active_shell("pidof",PKG,timeout=3)==pid and not catalog,"CATALOG_OWNER")
            catalog.append(ident)
    with SITE["server"](vod,clips_at) as (origin,j):
        with reverse(tv,urlsplit(origin).port):
            owner=vod["show_catalog"](t,origin,j,progress)
            need(len(catalog)==1 and owner.pid==pid and owner.window!=catalog[0] and "detail" in j.gates,"DETAIL_ACTIVATION")
            start=j.gates["detail"]
            o=OBS["Observe"](start,int(pid),owner.window,j,proof,report)
            def snapshots():
                owner.verify(t,"V10_AUTO_VIDEO_OWNER")
                raw=active_shell("dumpsys","media_session",timeout=4)
                now=clock()
                owner.verify(t,"V10_AUTO_VIDEO_OWNER")
                samples=[(name,s) for name in vod["EPISODES"] if (s:=vod["observed_episode"](raw,name,proof)) is not None]
                need(len(samples)<=1,"MULTIPLE_TITLES")
                if samples:
                    name,s=samples[0]
                    return o.feed(OBS["Moment"](now,owner.window,name,s))
                need(o.a is not None or now-start<=11,"OPENING_SAMPLE_TIMEOUT")
                return False
            wait(snapshots,"V10_AUTO_ENDING_NOT_WITNESSED",92)
            need(o.done and o.b is not None and cut-clock()>20,"EXIT_READ_BUDGET")
            inspect,key=vod["direct_detail"](t,owner,active_controls)
            full=active_controls("OWNED_FULLSCREEN",timeout=5)
            owner.verify(t,"V10_AUTO_EXIT_OWNER")
            if full:key("BACK")
            selected=wait(inspect,"V10_AUTO_DETAIL_AFTER_PLAYBACK_NOT_WITNESSED",8)
            need(inspect()==selected and OBS["EPISODES"][1] in selected.order,"EXIT_DETAIL_CHANGED")
            key("BACK")
            def clean():
                expected=vod["current_window"](t,"VodActivity")==catalog[0]
                if not expected or active_shell("pidof",PKG,timeout=3)!=pid:return False
                raw=active_shell("dumpsys","media_session",timeout=4)
                svc=active_shell("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=3)
                return (vod["current_window"](t,"VodActivity")==catalog[0] and
                        active_shell("pidof",PKG,timeout=3)==pid and
                        app_absence(raw,o.b.read.owner[2])=="COMPLETE_APP_ABSENT" and
                        svc.splitlines()==["ACTIVITY MANAGER SERVICES (dumpsys activity services)","  (nothing)"])
            wait(clean,"V10_AUTO_STOP_UNWITNESSED",9)
            time.sleep(.55)
            need(clean(),"EXIT_NOT_STABLE")
    need(clock()<deadline,"EXIT_CLEANUP_DEADLINE")
    report(STEPS[2])
    return True
