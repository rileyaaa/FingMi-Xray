"""Independent neutral frame format controls; TV QA only, not yet an active lane."""
from contextlib import contextmanager
from types import SimpleNamespace
from pathlib import Path
import http.server
import runpy
import socket
import threading
import time

CASES={
 "P05_H264_GRID_EXO":("H264","EXO"), "P05_H264_GRID_MPV":("H264","MPV"),
 "P05_AV1_GRID_EXO":("AV1","EXO"), "P05_AV1_GRID_MPV":("AV1","MPV"),
}
EXPERIMENTS={
 "P05_AV1_EXO_SURFACE":("AV1","EXO"),
 "P05_H264_MPV_SURFACE":("H264","MPV"),
 "P05_H264_MPV_TEXTURE":("H264","MPV"),
 "P05_AV1_MPV_HARDWARE":("AV1","MPV"),
}
AV1_CAPACITY=frozenset(("AV1_HW_AND_SW_ADVERTISED","AV1_HW_ADVERTISED",
    "AV1_SW_ADVERTISED","AV1_UNCLASSIFIED_ADVERTISED","AV1_NOT_ADVERTISED"))
ROOT=Path(__file__).resolve().parent


@contextmanager
def catalog(tv,vod,mp4,movie,guard):
    target=vod["MEDIA"][1]
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as server:
        host=f"http://127.0.0.1:{server.server_port}"
        server.fixture=vod["Fixture"](host,mp4,movie,vod["synthetic_poster"]())
        witness=server.journal=guard(vod["Journal"](),target,len(movie))
        worker=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        port=f"tcp:{server.server_port}"
        req,adb=tv["require"],tv["adb"]
        def mappings():
            got=adb("reverse","--list",timeout=5)
            return [row[-1] for line in got.splitlines() if len(row:=line.split())>=2 and row[-2]==port]
        req(mappings()==[],"FORMAT_REVERSE_PREEXISTING")
        try:
            adb("reverse","--no-rebind",port,port,timeout=5)
            req(mappings()==[port],"FORMAT_REVERSE_NOT_WITNESSED")
            worker.start()
            try:
                yield host,witness
            finally:
                server.shutdown()
                worker.join(timeout=2.)
        finally:
            live=mappings()
            if live==[port]:
                adb("reverse","--remove",port,timeout=5,check=False)
                req(mappings()==[],"FORMAT_REVERSE_NOT_CLEARED")
            else:req(live==[],"FORMAT_REVERSE_WRONG_OWNER")


def scoped_frame_diagnosis(io,codec,source,grid):
    """Extra pixels stay inside the guest and cannot replace strict proof."""
    expected={
        "GRID_PHASE_EARLY":("PALETTE_EARLY","GRID_DIAG_EARLY",1000,15500),
        "GRID_PHASE_LATE":("PALETTE_LATE","GRID_DIAG_LATE",19600,33800),
    }.get(grid)
    if expected is None or source!=expected[0] or io.deadline-io.now()<12:
        return None
    before=io.sample()
    if not codec["scope"](before,io.pid) or not expected[2]<=before.position<=expected[3]:
        return None
    a=io.guest()
    evidence=io.view(expected[1],timeout=4)
    b=io.guest()
    after=io.sample()
    if (not codec["scope"](after,io.pid) or not codec["same"](before,after) or
            not codec["paced_phase_clock"](source,before,after,a,b)):
        return None
    code=getattr(evidence,"observation",None)
    return code if code in ("GRID_DIAG_DARK_CROP","GRID_DIAG_NONMATCHING_CROP","GRID_DIAG_SHIFTED_EXPECTED",
           "GRID_DIAG_OPPOSITE_PATTERN","GRID_DIAG_EXACT_PATTERN") else None


def frames(io,codec,report,note,*,diagnose=False,observation=lambda *_:None):
    """Same exact owner/time windows as the earlier timed palette."""
    early=None
    for grid,source,first,last in (
        ("GRID_PHASE_EARLY","PALETTE_EARLY",1000,15500),
        ("GRID_PHASE_LATE","PALETTE_LATE",19600,33800),
    ):
        found=set()
        diagnosed=None
        scanned=False
        allowed={"GRID_NOT_WITNESSED","GRID_ALTERNATE_PHASE","GRID_OWNER_UNWITNESSED","GRID_CAPTURE_UNAVAILABLE"}
        def trial():
            nonlocal diagnosed,scanned
            if io.deadline-io.now()<8:raise io.Stop("FORMAT_GRID_BUDGET")
            before=io.sample()
            if not codec["scope"](before,io.pid):
                found.add("GRID_NO_OWNED_PLAYING")
                return None
            if not first<=before.position<=last:
                found.add("GRID_BEFORE_WINDOW" if before.position<first else "GRID_AFTER_WINDOW")
                return None
            start=io.guest()
            acquired=io.view(grid,timeout=4)
            end=io.guest()
            after=io.sample()
            if not codec["scope"](after,io.pid) or not codec["same"](before,after):
                found.add("GRID_SESSION_NOT_WITNESSED")
                return None
            reason=getattr(acquired,"reason",None)
            if not (acquired or reason in allowed):
                found.add("GRID_HELPER_PROTOCOL_NOT_WITNESSED")
                return None
            if not codec["paced_phase_clock"](source,before,after,start,end):
                found.add("GRID_TIME_NOT_CORRELATED")
                return None
            if not acquired:
                found.add(reason)
                if diagnose and not scanned and reason=="GRID_NOT_WITNESSED":
                    scanned=True
                    try:
                        diagnosed=scoped_frame_diagnosis(io,codec,source,grid)
                    except (io.Stop,OSError,ValueError):
                        diagnosed=None
                return None
            if not codec["frame_valid"](source,True,before,after,owner=io.pid,windows=codec["PACED_WINDOWS"]):
                found.add("GRID_TIME_NOT_CORRELATED")
                return None
            if early is not None and not codec["distinct_clock"](early[0],after,io.now()-early[1],max_elapsed=34.):
                found.add("GRID_NO_ADVANCING_CLOCK")
                return None
            return after,io.now()
        try:
            result=io.wait(trial,"FORMAT_"+grid+"_UNWITNESSED",15 if early is None else 26)
        except io.Stop:
            reason=next((k for k in (
                "GRID_NOT_WITNESSED","GRID_ALTERNATE_PHASE","GRID_NO_ADVANCING_CLOCK","GRID_TIME_NOT_CORRELATED",
                "GRID_OWNER_UNWITNESSED","GRID_CAPTURE_UNAVAILABLE","GRID_SESSION_NOT_WITNESSED",
                "GRID_HELPER_PROTOCOL_NOT_WITNESSED","GRID_AFTER_WINDOW","GRID_BEFORE_WINDOW","GRID_NO_OWNED_PLAYING"
            ) if k in found),"GRID_NO_SAMPLE")
            note(grid+"_"+reason)
            if diagnosed is not None:observation(diagnosed)
            raise
        if early is None:early=result
        report("EARLY_GRID_AND_PLAYING_WITNESSED" if grid=="GRID_PHASE_EARLY" else "LATE_GRID_AND_PROGRESS_WITNESSED")


def readback_hardware(mode,view,req):
    req(mode in ("MPV_HARDWARE_PREPARE","MPV_HARDWARE_READ"),"FORMAT_BAD_HARDWARE_ACTION")
    result=view(mode,timeout=10)
    req(getattr(result,"observation",None)=="MPV_HARDWARE_PREFERENCE_READBACK",
        "FORMAT_MPV_HARDWARE_PREFERENCE_UNWITNESSED")


def prep_hardware(tv,vod,codec,proof,owner,view,media,inspect,key,journal,gate,report):
    """Set mode using the real TV UI on a different known H264 item."""
    req,wait=tv["require"],tv["wait"]
    label=vod["EPISODES"][0]
    first=wait(inspect,"FORMAT_MPV_CONTROL_DETAIL_NOT_WITNESSED",12)
    vod["prime_detail"](tv,first,inspect,key,lambda _:None)
    vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
    key("DPAD_CENTER")
    def witness():
        sample=vod["observed_episode"](media(),label,proof)
        return sample if codec["scope"](sample,int(owner.pid)) and journal.base.newly_started(vod["MEDIA"][0],gate) else None
    wait(witness,"FORMAT_MPV_H264_PREVIEW_UNWITNESSED",15)
    if not view("OWNED_FULLSCREEN",timeout=5):
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        key("DPAD_CENTER")
        req(view("OWNED_FULLSCREEN",timeout=5),"FORMAT_MPV_CONTROL_FULLSCREEN_UNWITNESSED")
    readback_hardware("MPV_HARDWARE_PREPARE",view,req)
    report("MPV_HARDWARE_PREFERENCE_WITNESSED_ON_H264_CONTROL")
    prior=wait(witness,"FORMAT_MPV_HARDWARE_H264_CONTROL_DID_NOT_PLAY",16)
    def advanced():
        next_sample=witness()
        return (next_sample is not None and codec["same"](prior,next_sample) and
                next_sample.position-prior.position>=300)
    wait(advanced,"FORMAT_MPV_HARDWARE_H264_CONTROL_NOT_ADVANCING",7)
    report("MPV_HARDWARE_CONTROL_H264_TITLE_AND_PROGRESS")
    req(view("OWNED_FULLSCREEN",timeout=5),"FORMAT_MPV_CONTROL_BACK_SURFACE_UNWITNESSED")
    key("BACK")
    wait(inspect,"FORMAT_MPV_CONTROL_BACK_DETAIL_UNWITNESSED",7)


def setting_preflight(tv,vod,engine,controls,case,mode,report,*,render=None):
    req=tv["require"]
    req(engine["choose"](tv,vod,controls,mode)==mode,"FORMAT_PAIR_ENGINE_SETTINGS_NOT_VERIFIED")
    report("FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED")
    if case=="P05_H264_MPV_TEXTURE":
        req(mode=="MPV","FORMAT_PAIR_RENDER_NOT_MPV")
        if render is None:
            render=runpy.run_path(str(ROOT/"tv-ci-render-choice.py"))["select"]
        req(render(tv,vod,controls,report) is True,"FORMAT_PAIR_RENDER_PREFERENCE_NOT_VERIFIED")


def run(tv,vod,proof,codec,engine,case,mp4,controls,report,note,*,deadline,version,fixtures,
        advisory=lambda _:None):
    req, wait, shell = tv["require"],tv["wait"],tv["shell"]
    receipt=tv.get("REPORT")
    explicit=case=="P05_AV1_MPV_HARDWARE"
    diagnosis=case in EXPERIMENTS
    req(receipt is not None and (case in CASES or diagnosis) and callable(controls) and type(version) is int
        and type(deadline) is float and deadline-time.monotonic()>=(300 if explicit else 225 if case=="P05_H264_MPV_TEXTURE" else 175) and
        {name for _,name in socket.if_nameindex()}=={"lo"},"FORMAT_PAIR_SCOPE")
    record=receipt.load()
    arm=record["tests"].get("arm64-v8a",{})
    req(record["identity"]==receipt.who and receipt.who["attempt"]=="1" and record["phase"]=="ANDROID_READY"
        and record["v"]==version and arm.get("install")=="VERIFIED" and
        arm["cases"].get(case)=="STARTED","FORMAT_PAIR_SCOPE")
    loader=runpy.run_path(str(ROOT/"tv-ci-format-pin.py"))["load"]
    info=runpy.run_path(str(ROOT/"tv-ci-format-start.py"))
    family,mode=(EXPERIMENTS if diagnosis else CASES)[case]
    asset=loader(fixtures,family)
    setting_preflight(tv,vod,engine,controls,case,mode,report)
    label=vod["EPISODES"][1]
    with catalog(tv,vod,mp4,asset,info["Observation"]) as (origin,journal):
        h264_gate=journal.base.untouched_media_gate(vod["MEDIA"][0]) if explicit else None
        owner=vod["show_catalog"](tv,origin,journal,lambda _:None)
        pid=int(owner.pid)
        assess=info["PlaybackObservation"](pid)
        def verify():owner.verify(tv,"FORMAT_PAIR_OWNER_CHANGED")
        def view(code,timeout):
            verify()
            value=controls(code,timeout=timeout)
            verify()
            return value
        def media():
            verify()
            raw=shell("dumpsys","media_session",timeout=4)
            verify()
            return raw
        def sample():return vod["observed_episode"](media(),label,proof)
        def guest():
            try:return codec["guest_tick"](shell)
            except (tv["Stop"],OSError):return None
        if diagnosis and family=="AV1":
            capability=getattr(view("AV1_CAPS",timeout=6),"observation",None)
            advisory(capability if capability in AV1_CAPACITY else "AV1_CAPABILITY_UNWITNESSED")
        inspect,key=vod["direct_detail"](tv,owner,controls)
        if explicit:
            prep_hardware(tv,vod,codec,proof,owner,view,media,inspect,key,journal,h264_gate,report)
        else:
            first=wait(inspect,"FORMAT_PAIR_DETAIL_UNWITNESSED",12)
            vod["prime_detail"](tv,first,inspect,key,lambda _:None)
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        try:
            journal.asset.arm()
        except ValueError:
            raise tv["Stop"]("FORMAT_PAIR_ASSET_REQUESTED_BEFORE_SELECTION") from None
        key("DPAD_CENTER")
        def started():
            raw=media()
            exact=vod["observed_episode"](raw,label,proof)
            item=exact if exact is not None else proof["parse"](raw,vod["SHOW"])
            partial=journal.asset.phase()
            req(partial!="FORMAT_WRONG_REQUEST_SCOPE","FORMAT_PAIR_INVALID_RESPONSE_SCOPE")
            return assess.observed(partial,item,exact is not None)
        try:wait(started,"FORMAT_PAIR_OWNED_START_NOT_WITNESSED",16)
        except tv["Stop"] as stop:
            if str(stop)!="FORMAT_PAIR_OWNED_START_NOT_WITNESSED":raise
            note(assess.summary(journal.asset.phase()))
            raise
        report("EXACT_FORMAT_BODY_AND_OWNED_EPISODE_PLAYING")
        vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
        key("DPAD_CENTER")
        req(view("OWNED_FULLSCREEN",timeout=5),"FORMAT_PAIR_FULLSCREEN_UNWITNESSED")
        req(engine["active"](mode,view,sample,codec["same"],req),"FORMAT_PAIR_ENGINE_NOT_WITNESSED")
        report("ACTUAL_FORMAT_ENGINE_WITNESSED")
        if explicit:
            readback_hardware("MPV_HARDWARE_READ",view,req)
            report("MPV_HARDWARE_PREFERENCE_RETAINED_ON_AV1")
        io=SimpleNamespace(sample=sample,view=view,guest=guest,wait=wait,now=time.monotonic,pid=pid,
                           deadline=deadline,Stop=tv["Stop"])
        frames(io,codec,report,note,diagnose=diagnosis,observation=advisory)
        verify()
        req(view("OWNED_FULLSCREEN",timeout=4),"FORMAT_PAIR_EXIT_SURFACE_UNWITNESSED")
        key("BACK")
        detail=wait(inspect,"FORMAT_PAIR_BACK_DETAIL_UNWITNESSED",5)
        req(label in detail.order and inspect()==detail,"FORMAT_PAIR_DETAIL_REPLACED")
        key("BACK")
        def released():
            if shell("pidof",vod["PKG"])!=owner.pid:return False
            if not (vod["current_window"](tv,"HomeActivity") or vod["current_window"](tv,"VodActivity")):return False
            raw=shell("dumpsys","media_session",timeout=4)
            lines=raw.splitlines()
            if not lines or lines[0]!="MEDIA SESSION SERVICE (dumpsys media_session)" or lines.count("User Records:")!=1:
                return False
            value=proof["parse"](raw,vod["SHOW"])
            return value.status=="SESSION_MISSING" or (value.active is False and value.status in ("NONE","STOPPED"))
        wait(released,"FORMAT_PAIR_EXIT_NOT_WITNESSED",8)
        report("NORMAL_BACK_AND_RELEASE")
    return True
