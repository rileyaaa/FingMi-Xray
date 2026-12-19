"""Normal stock Android 11 Type-4 episode row redraw; fixed synthetic test only."""
from pathlib import Path
import re,runpy,socket,time
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent
FIX=ROOT.parent/"v10-auto"
SITE=runpy.run_path(str(ROOT/"redraw-fixture.py"))
OBS=runpy.run_path(str(ROOT/"redraw-witness.py"))
SETUP=runpy.run_path(str(ROOT.parent/"v10-playback-tail"/"settings-driver.py"))
PKG="com.fongmi.android.tv"
CASE="V10_EPISODE_REDRAW"
STEPS=("EXO_AND_PRELOAD_OFF","OWNED_INITIAL_SINGLE_EPISODE",
       "ACTIVE_SOURCE_REDREW_OWN_NEW_ROWS","NORMAL_NEW_EPISODE_PLAYING","NORMAL_BACK_AND_RELEASE")
MIN=535
CLEANUP=45

class Refused(ValueError):pass
def need(ok,why):
    if not ok:raise Refused("V10_REDRAW_RUNTIME_"+why)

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
            leaf=f"/data/local/tmp/atlas593-redraw-setting-{time.monotonic_ns()}.xml"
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
    with SITE["run"](vod,clips_at) as (origin,j):
        with reverse(tv,urlsplit(origin).port):
            owner=vod["show_catalog"](guest,origin,j,stage,before_catalog=setup)
            need(len(catalog)==1 and owner.pid==pid and owner.window!=catalog[0] and "detail" in j.gates,"DETAIL_OWNER")
            public_owner=(pid,owner.window)
            def owned():
                owner.verify(guest,"V10_REDRAW_VIDEO_OWNER")
            def snap(names,edge=None):
                owned()
                cutoff=cut if edge is None else min(edge,cut)
                left=cutoff-clock()
                need(left>1.2,"ROW_READ_TIME")
                leaf=f"/data/local/tmp/atlas593-redraw-owned-{time.monotonic_ns()}.xml"
                free=bound_shell("test","!","-e",leaf,check=False,timeout=min(left-.1,2))
                need(free.returncode==0 and not free.stdout.strip(),"ROW_SCRATCH_EXISTS")
                try:
                    left=cutoff-clock()
                    need(left>.5,"ROW_READ_TIME")
                    reply=bound_shell("uiautomator","dump",leaf,check=False,timeout=min(left-.1,12))
                    need(reply.returncode==0 and reply.stdout.strip()=="UI hierchary dumped to: "+leaf,"ROW_DUMP_UNWITNESSED")
                    left=cutoff-clock()
                    need(left>.3,"ROW_READ_TIME")
                    raw=bound_shell("cat",leaf,check=False,timeout=min(left-.1,3))
                    need(raw.returncode==0,"ROW_READ_UNWITNESSED")
                    owned()
                    need(clock()<cutoff,"ROW_READ_TIME")
                    return OBS["read"](public_owner,raw.stdout,names)
                finally:
                    gone=sh("rm","-f",leaf,timeout=3,check=False)
                    need(gone.returncode==0,"ROW_XML_NOT_REMOVED")
            wait(j.once_started.is_set,"V10_REDRAW_FIRST_RESOLVER_NOT_OPEN",7)
            need(j.first_at is not None and j.healthy(),"FIRST_RESOLVER_NOT_OWNED")
            edge=j.first_at+9.7
            first=snap(vod["EPISODES"][:1],edge)
            # This is acquired from the original single-row response,
            # before sending a byte of the enriched first-play response.
            need(first.selected==vod["EPISODES"][0] and snap(vod["EPISODES"][:1],edge)==first,"FIRST_EPISODE_NOT_STABLE")
            report(STEPS[1])
            issued=j.baseline_then_release()
            def sample(label):
                owned()
                raw=bound_shell("dumpsys","media_session",timeout=4)
                now=clock()
                match=vod["observed_episode"](raw,label,proof)
                owned()
                if match is not None:need(match.owner[0]==int(pid),"CLOCK_PID")
                return (match,now) if match is not None else None
            initial_play=wait(lambda:j.after("full",SITE["FIRST"],issued) and sample(vod["EPISODES"][0]),"V10_REDRAW_FIRST_PLAYBACK_NOT_WITNESSED",13)

            def read_live_rows():
                owned()
                left=cut-clock()
                need(left>1.25,"LIVE_ROW_TIME")
                evidence=controls("V10_REDRAW_ROWS",timeout=min(left-.10,9))
                owned()
                need(clock()<cut,"LIVE_ROW_TIME")
                if not evidence:
                    reason=getattr(evidence,"reason",None)
                    if reason=="V10_REDRAW_ROW_NOT_READY":return None
                    reasons={"V10_REDRAW_ROW_CHANGED","V10_REDRAW_ROW_UNAVAILABLE","PROTOCOL","COMMAND_FAILED"}
                    raise Refused("V10_REDRAW_RUNTIME_LIVE_ROW_"+(reason if reason in reasons else "REFUSED"))
                row=getattr(evidence,"row",None)
                need(getattr(evidence,"reason",None)=="VERIFIED" and row is not None and
                     type(row.accessibility_window) is int and row.accessibility_window>0,"LIVE_ROW_PACKET")
                # Each am instrument invocation creates a separate
                # accessibility connection. API 30 can allocate a new A11y ID
                # to the same IWindow after re-registration. The helper
                # already paired one real root within its own connection.
                # Across connections require the original, independently
                # bracketed WMS activity/window and PID, plus the exact
                # logical shape, selection and focus checked by Row.
                return OBS["Row"](public_owner,row.frame,row.rail,row.boxes,vod["EPISODES"],row.selected,row.focus)

            def live_rows():
                return wait(read_live_rows,"V10_REDRAW_LIVE_ROW_NOT_READY",10)

            # The preview can be rendering continuously. Retain the observed
            # earlier one-row XML and selection, but use the in-process Android
            # accessibility witness for the three-row, non-idle journey.
            a=read_live_rows()
            if a is None:
                owned()
                ready=controls("OWNED_FULLSCREEN",timeout=4)
                owned()
                if ready:
                    # A normal preview may transition to fullscreen on
                    # playback start. Back only when the verified unobscured
                    # video truly owns input; never back out on a missing row.
                    vod["dpad_key"](guest,"BACK","V10_REDRAW_RETURN_TO_DETAIL_NOT_ACK")
                    owned()
                    prev=initial_play[0]
                    def same_preview():
                        continued=sample(vod["EPISODES"][0])
                        if continued is None:return False
                        now=continued[0]
                        need(prev.owner==now.owner and prev.record_tag==now.record_tag and
                             prev.position is not None and now.position is not None and
                             now.position>=prev.position,"LIVE_ROW_PREVIEW_OWNER_OR_CLOCK_CHANGED")
                        return j.healthy()
                    wait(same_preview,"V10_REDRAW_RETURNED_DETAIL_PLAYBACK_NOT_WITNESSED",8)
                a=live_rows()
            c=live_rows()
            need(j.healthy() and OBS["redraw"](first,a,c)==STEPS[2],"NEW_ROWS_NOT_PROVEN")
            report(STEPS[2])
            current=c
            for _ in range(5):
                need(j.healthy() and current==live_rows(),"ROW_CHANGED_BEFORE_KEY")
                k,expected=OBS["next_key"](current,vod["EPISODES"][2])
                owned()
                if k=="DPAD_CENTER":
                    timestamp=j.select_third()
                    vod["dpad_key"](guest,k,"V10_REDRAW_CENTER_NO_ACK")
                    break
                vod["dpad_key"](guest,k,"V10_REDRAW_MOVE_NO_ACK")
                current=OBS["progress"](current,live_rows(),expected)
            else:
                raise Refused("V10_REDRAW_RUNTIME_E03_NOT_FOCUSED")
            anchor=wait(lambda:j.healthy() and j.after("full",SITE["THIRD"],timestamp) and sample(vod["EPISODES"][2]),
                      "V10_REDRAW_NEW_EPISODE_NOT_PLAYING",13)
            require_scope=(anchor[0].owner,anchor[0].record_tag)
            def forward():
                after=sample(vod["EPISODES"][2])
                if after is None:return None
                d,when=after
                need(require_scope==(d.owner,d.record_tag),"NEW_EPISODE_OWNER_CHANGED")
                return after if proof["publication_pair"](anchor[0],d,when-anchor[1])=="POSITION_ADVANCED" else None
            end=wait(forward,"V10_REDRAW_NEW_EPISODE_NOT_FORWARD",8)
            need(j.healthy(),"RESOLVER_IDENTITY")
            report(STEPS[3])
            need(cut-clock()>25,"EXIT_TIME")
            owned()
            if controls("OWNED_FULLSCREEN",timeout=4):
                vod["dpad_key"](guest,"BACK","V10_REDRAW_LEAVE_FULLSCREEN_NOT_ACK")
                owned()
            newrows=live_rows()
            need(newrows.selected==vod["EPISODES"][2],"EXIT_DETAIL_NOT_WITNESSED")
            owned()
            vod["dpad_key"](guest,"BACK","V10_REDRAW_LEAVE_DETAIL_NOT_ACK")
            def release():
                if vod["current_window"](guest,"VodActivity")!=catalog[0] or bound_shell("pidof",PKG,timeout=3)!=pid:return False
                raw=bound_shell("dumpsys","media_session",timeout=4)
                svc=bound_shell("dumpsys","activity","services",PKG+"/.service.PlaybackService",timeout=3)
                return (vod["current_window"](guest,"VodActivity")==catalog[0] and bound_shell("pidof",PKG,timeout=3)==pid and
                    app_absence(raw,end[0].owner[2])=="COMPLETE_APP_ABSENT" and
                    svc.splitlines()==["ACTIVITY MANAGER SERVICES (dumpsys activity services)","  (nothing)"])
            wait(release,"V10_REDRAW_RELEASE_NOT_WITNESSED",9)
            time.sleep(.55)
            need(release(),"EXIT_NOT_STABLE")
    need(clock()<deadline,"REVERSE_CLEANUP_DEADLINE")
    report(STEPS[-1])
    return True
