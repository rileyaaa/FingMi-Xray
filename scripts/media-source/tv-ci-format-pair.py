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


def frames(io,codec,report,note):
    """Same exact owner/time windows as the earlier timed palette."""
    early=None
    for grid,source,first,last in (
        ("GRID_PHASE_EARLY","PALETTE_EARLY",1000,15500),
        ("GRID_PHASE_LATE","PALETTE_LATE",19600,33800),
    ):
        found=set()
        allowed={"GRID_NOT_WITNESSED","GRID_ALTERNATE_PHASE","GRID_OWNER_UNWITNESSED","GRID_CAPTURE_UNAVAILABLE"}
        def trial():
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
            raise
        if early is None:early=result
        report("EARLY_GRID_AND_PLAYING_WITNESSED" if grid=="GRID_PHASE_EARLY" else "LATE_GRID_AND_PROGRESS_WITNESSED")


def run(tv,vod,proof,codec,engine,case,mp4,controls,report,note,*,deadline,version,fixtures):
    req, wait, shell = tv["require"],tv["wait"],tv["shell"]
    receipt=tv.get("REPORT")
    req(receipt is not None and case in CASES and callable(controls) and type(version) is int
        and type(deadline) is float and deadline-time.monotonic()>=175 and
        {name for _,name in socket.if_nameindex()}=={"lo"},"FORMAT_PAIR_SCOPE")
    record=receipt.load()
    arm=record["tests"].get("arm64-v8a",{})
    req(record["identity"]==receipt.who and receipt.who["attempt"]=="1" and record["phase"]=="ANDROID_READY"
        and record["v"]==version and arm.get("install")=="VERIFIED" and
        arm["cases"].get(case)=="STARTED","FORMAT_PAIR_SCOPE")
    loader=runpy.run_path(str(ROOT/"tv-ci-format-pin.py"))["load"]
    info=runpy.run_path(str(ROOT/"tv-ci-format-start.py"))
    family,mode=CASES[case]
    asset=loader(fixtures,family)
    req(engine["choose"](tv,vod,controls,mode)==mode,"FORMAT_PAIR_ENGINE_SETTINGS_NOT_VERIFIED")
    report("FRESH_PROCESS_USER_ENGINE_SETTING_VERIFIED")
    label=vod["EPISODES"][1]
    with catalog(tv,vod,mp4,asset,info["Observation"]) as (origin,journal):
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
        inspect,key=vod["direct_detail"](tv,owner,controls)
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
        io=SimpleNamespace(sample=sample,view=view,guest=guest,wait=wait,now=time.monotonic,pid=pid,
                           deadline=deadline,Stop=tv["Stop"])
        frames(io,codec,report,note)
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
