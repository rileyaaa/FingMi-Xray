"""Known synthetic API30 stock TV single-episode repeat; no native diagnostics."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import re,runpy,socket,time
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent
FIX=ROOT.parent/"v10-auto"
SITE=runpy.run_path(str(FIX/"type4-fixture.py"))
REPEAT=runpy.run_path(str(ROOT/"repeat-observer.py"))
OBS=REPEAT["W"]
SETUP=runpy.run_path(str(ROOT/"settings-driver.py"))
PKG="com.fongmi.android.tv"
CASE="V10_REPEAT_ONE"
STEPS=("EXO_AND_PRELOAD_OFF","SINGLE_EPISODE_REPEAT_ARMED",REPEAT["REPEAT_SEEN"],"NORMAL_BACK_AND_RELEASE")
MIN=525
CLEANUP=45

class Refused(ValueError):pass
def need(ok,why):
    if not ok:raise Refused("V10_REPEAT_RUNTIME_"+why)

def run(tv,vod,proof,storage,controls,report,*,scope,deadline,reverse,app_absence,clips_at=FIX):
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
    class Setup(storage["Driver"]):
        def snapshot(self,pkg=PKG,cls=None):
            self.check()
            need(pkg==PKG and cls in (SETUP["HOME"],SETUP["SETTINGS"],SETUP["PLAYER"],SETUP["PRELOAD"]),"SETTINGS_SCOPE")
            owner=self.owns(pkg,cls)
            if owner is None:return None
            leaf=f"/data/local/tmp/atlas593-repeat-{time.monotonic_ns()}.xml"
            result=bound_shell("test","!","-e",leaf,check=False,timeout=2)
            need(result.returncode==0 and not result.stdout.strip(),"SETTINGS_SCRATCH_EXISTS")
            try:
                result=bound_shell("uiautomator","dump",leaf,check=False,timeout=12)
                if result.returncode!=0 or result.stdout.strip()!="UI hierchary dumped to: "+leaf:return None
                raw=bound_shell("cat",leaf,check=False,timeout=3)
                if raw.returncode!=0:return None
                rows=storage["clean_nodes"](raw.stdout,pkg)
                return storage["Surface"](owner,rows) if rows and self.owns(pkg,cls)==owner else None
            finally:
                cleanup=sh("rm","-f",leaf,timeout=3,check=False)
                need(cleanup.returncode==0,"SETTINGS_XML_NOT_CLEANED")
    def setup():
        d=Setup(guest,cut);d.pid=pid
        need(SETUP["read_disabled"](d,vod,vod["SOURCE"])==STEPS[0],"SETTINGS_NOT_READ_BACK")
        report(STEPS[0])
    with server(vod,clips_at) as (origin,j):
        with reverse(tv,urlsplit(origin).port):
            owner=vod["show_catalog"](guest,origin,j,stage,before_catalog=setup)
            need(len(catalog)==1 and owner.pid==pid and owner.window!=catalog[0] and "detail" in j.gates,"DETAIL_OWNER")
            gate=j.gates["detail"]
            def owned():
                owner.verify(guest,"V10_REPEAT_VIDEO_OWNER")
            def ctrl(mode,timeout=8):
                owned()
                need(cut-clock()>timeout+.3,"CONTROL_BUDGET")
                outcome=controls(mode,timeout=timeout)
                need(clock()<cut,"CONTROL_BUDGET")
                owned()
                return outcome
            def observe(label):
                owned()
                payload=bound_shell("dumpsys","media_session",timeout=4)
                now=clock()
                data=vod["observed_episode"](payload,label,proof)
                owned()
                if data is None:return None
                need(data.owner[0]==int(pid),"MEDIA_PID")
                return OBS["Read"](now,label,owner.window,data)
            label=vod["EPISODES"][0]
            def initial():
                observed=observe(label)
                return observed if observed is not None and j.after("finished","play-1",gate) and j.after("full",SITE["CLIP"][0],gate) else None
            first=wait(initial,"V10_REPEAT_FIXTURE_NOT_PLAYING",12)
            inspect,key=vod["direct_detail"](guest,owner,ctrl)
            if not ctrl("OWNED_FULLSCREEN",timeout=4):
                v=wait(inspect,"V10_REPEAT_DETAIL_NOT_WITNESSED",8)
                vod["prime_detail"](guest,v,inspect,key,lambda _:None)
                _,current=vod["choose_dpad"]({**guest,"key":key},inspect,"episode",{label})
                r=observe(label)
                need(inspect()==current and r is not None and (r.stats.owner,r.stats.record_tag)==(first.stats.owner,first.stats.record_tag),"EPISODE_BEFORE_FULLSCREEN")
                key("DPAD_CENTER")
            wait(lambda:ctrl("OWNED_FULLSCREEN",timeout=4),"V10_REPEAT_FULLSCREEN_NOT_WITNESSED",8)
            pre=observe(label)
            need(pre is not None and 12000<=pre.stats.position<=26000,"REPEAT_ENTRY_NOT_CURRENT")
            signal=ctrl("REPEAT_ARM",timeout=12)
            helper_reason=getattr(signal,"reason",None)
            if not signal and helper_reason in ("REPEAT_BUDGET","REPEAT_KNOWN_RAIL_NOT_WITNESSED","REPEAT_OWNER_CHANGED",
                    "REPEAT_FOCUS_CHANGED","REPEAT_STATE_NOT_NEW","REPEAT_KEY_NOT_ACKNOWLEDGED",
                    "REPEAT_INPUT_STALE","REPEAT_HELPER_UNAVAILABLE","COMMAND_FAILED","PROTOCOL","NO_MATCH"):
                raise Refused("V10_REPEAT_RUNTIME_CONTROL_"+helper_reason)
            need(bool(signal) and helper_reason=="VERIFIED","REPEAT_UI_NOT_WITNESSED")
            def anchored(a,b,dt):return proof["publication_pair"](a,b,dt,anchored=True)
            def remember():
                n=observe(label)
                if n is None:return None
                if (n.stats.owner,n.stats.record_tag)!=(pre.stats.owner,pre.stats.record_tag):
                    raise Refused("V10_REPEAT_RUNTIME_REPEAT_ARM_OWNER")
                return n if anchored(pre.stats,n.stats,n.seen-pre.seen)=="POSITION_ADVANCED" else None
            armed=wait(remember,"V10_REPEAT_ARM_PLAYBACK_NOT_FORWARD",8)
            w=REPEAT["RepeatWatch"](pre,armed,j.readback(),int(pid),owner.window,gate,anchored,
                                        "REPEAT_SELECTED_READBACK")
            report(STEPS[1])
            def check_repeat():
                sample=observe(label)
                if sample is None:
                    # Absence of a session isn't evidence of repeat.
                    owned()
                    return None
                return sample if w.feed(sample,j.readback())==STEPS[2] else None
            end=wait(check_repeat,"V10_REPEAT_MARKER_REPLAY_NOT_WITNESSED",63)
            report(STEPS[2])
            need(cut-clock()>20,"EXIT_TIME")
            wait(lambda:ctrl("OWNED_FULLSCREEN",timeout=4),"V10_REPEAT_EXIT_FULLSCREEN_NOT_WITNESSED",8)
            key("BACK")
            detail=wait(inspect,"V10_REPEAT_BACK_DETAIL_NOT_WITNESSED",8)
            need(inspect()==detail and end.episode in detail.order,"EXIT_DETAIL_CHANGED")
            key("BACK")
            def released():
                if vod["current_window"](guest,"VodActivity")!=catalog[0] or bound_shell("pidof",PKG,timeout=3)!=pid:return False
                raw=bound_shell("dumpsys","media_session",timeout=4)
                svc=bound_shell("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=3)
                return (vod["current_window"](guest,"VodActivity")==catalog[0] and bound_shell("pidof",PKG,timeout=3)==pid and
                    app_absence(raw,end.stats.owner[2])=="COMPLETE_APP_ABSENT" and
                    svc.splitlines()==["ACTIVITY MANAGER SERVICES (dumpsys activity services)","  (nothing)"])
            wait(released,"V10_REPEAT_RELEASE_NOT_WITNESSED",9)
            time.sleep(.55)
            need(released(),"EXIT_NOT_STABLE")
    need(clock()<deadline,"REVERSE_CLEANUP_DEADLINE")
    report(STEPS[-1])
    return True

@contextmanager
def server(vod,folder):
    with ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as h:
        host,port=h.server_address
        need(host=="127.0.0.1","SERVER_ADDR")
        origin=f"http://{host}:{port}"
        h.fixture=SITE["Fixture"](vod,origin,SITE["clips"](folder))
        h.journal=OBS["Journal"](SITE["Receipt"]())
        task=Thread(target=h.serve_forever,args=(.10,),daemon=True)
        task.start()
        try:yield origin,h.journal
        finally:
            h.shutdown()
            task.join(2)
            need(not task.is_alive(),"SERVER_CLEANUP")
