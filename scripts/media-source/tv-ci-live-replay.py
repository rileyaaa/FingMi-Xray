"""Read the exact stock live programme and perform one normal PLAY/Back sequence.

Dependency injection is only for existing, attested normal TV controls.
This file doesn't select a workflow or start a VM.
"""
from pathlib import Path
import http.server
import re
import runpy
import socket
import subprocess
import threading
import time


class Leg:
    def __init__(self, reset_below=None):
        self.first=None
        self.reset_below=reset_below

    def read(self,sample,stamp):
        if (not isinstance(sample,tuple) or len(sample)!=3 or sample[:2]!=("0",3) or
            type(sample[2]) is not int or not 0<=sample[2]<=120000):
            self.first=None
            return None
        pos=sample[2]
        if self.first is None or pos<self.first[1]:
            if self.reset_below is None or pos+300<self.reset_below:
                self.first=(stamp,pos)
            return None
        elapsed=stamp-self.first[0]
        if elapsed>7:
            self.first=(stamp,pos)
            return None
        delta=pos-self.first[1]
        if .5<=elapsed<=7 and 250<=delta<=elapsed*1000+900:
            return pos
        return None


def exercise(tv,guide,vod,numeric,controls,wire,report,*,deadline,clock=time.monotonic):
    req,wait=tv["require"],tv["wait"]
    req(100<=deadline-clock()<=190,"L07_BUDGET_SCOPE")
    owner=wait(lambda:guide["live_owner"](tv),"L07_OWNER_UNWITNESSED",7)
    req(owner is not None,"L07_OWNER_UNWITNESSED")

    def same_owner():
        req(clock()<deadline-7 and owner==guide["live_owner"](tv),"L07_OWNER_OR_DEADLINE_CHANGED")

    def snapshot():
        same_owner()
        reading=tv["d07_session"]()
        same_owner()
        return reading

    def still_live():
        s=snapshot()
        req(isinstance(s,tuple) and len(s)==3 and s[:2]==("0",3) and s[2]>=0,"L07_STATION_UNWITNESSED")
        return s[2]

    def gate(mode):
        still_live()
        answer=controls(mode,timeout=7)
        same_owner()
        req(bool(answer),"L07_"+mode+"_UNWITNESSED")

    def key(name):
        still_live()
        vod["dpad_key"](tv,name,"L07_INPUT_UNWITNESSED")
        same_owner()

    def check(leg, delivered):
        if clock()>=deadline-7 or not delivered():
            return None
        sample=snapshot()
        return leg.read(sample,clock())

    initial=Leg()
    wait(lambda:check(initial,wire.media_initial),"L07_LIVE_INITIAL_UNWITNESSED",28)
    report("L07_LIVE_PROGRAMME_PLAYING")
    def player_surface():
        still_live()
        seen=controls("LG_PLAYER",timeout=5)
        same_owner()
        return bool(seen)
    wait(player_surface,"L07_FULLSCREEN_UNWITNESSED",10)
    gate("LNAV")
    key("DPAD_CENTER")  # Open the normal channel drawer once.
    gate("LG_LIST")
    key("DPAD_RIGHT")   # The known channel row opens the EPG.
    gate("LR_PAST")     # Real focused row, not title text alone.
    from_position=still_live()
    req(wire.arm_selection(focused_expected=True,owned_playing=True),"L07_ARCHIVE_ALREADY_REQUESTED")
    key("DPAD_CENTER")  # Only this Center selects the scoped authored archive.
    report("L07_ARCHIVE_KEY_DISPATCHED")

    replay=Leg(reset_below=from_position)
    replay_position=wait(lambda:check(replay,wire.replay_complete),"L07_ARCHIVE_PLAYBACK_UNWITNESSED",17)
    req(wire.arm_automatic_return(owned_replay_advancing=replay_position is not None),"L07_ARCHIVE_CHAIN_UNWITNESSED")
    report("L07_ARCHIVE_BODY_AND_POSITION")
    returned=Leg(reset_below=replay_position)
    wait(lambda:check(returned,wire.fresh_return),"L07_LIVE_RETURN_UNWITNESSED",22)
    report("L07_ORIGINAL_LIVE_BODY_AND_POSITION")
    numeric["exit_without_overlay"](tv,controls,str(owner[0]),deadline=deadline,clock=clock,station="0")
    req(wire.live_resumed(owned_live_advancing=True,normal_release=True),"L07_EXIT_NOT_CLASSIFIED")
    report("L07_END_AND_NORMAL_BACK_RELEASE")
    return True

def stock_run(tv,guide,vod,numeric,controls,report,sample,*,deadline,version):
    req,sh,adb=tv["require"],tv["shell"],tv["adb"]
    receipt=tv["REPORT"]
    state=receipt.load()
    arm=state["tests"].get("arm64-v8a",{})
    req(version==31 and state["v"]==version and state["identity"]==receipt.who and
        receipt.who["attempt"]=="1" and state["phase"]=="ANDROID_READY" and arm.get("install")=="VERIFIED"
        and arm.get("cases",{}).get("L07_REPLAY")=="STARTED" and callable(controls)
        and {name for _,name in socket.if_nameindex()}=={"lo"} and
        sh("getprop","ro.build.version.sdk",timeout=3)=="30", "L07_SCOPE")
    epoch,zone=sh("date","+%s",timeout=3),sh("date","+%z",timeout=3)
    req(re.fullmatch("[0-9]{10}",epoch) and re.fullmatch(r"[+-](?:0[0-9]|1[0-4])[0-5][0-9]",zone),
        "L07_ANDROID_CLOCK_UNWITNESSED")
    offset=(int(zone[1:3])*60+int(zone[3:]))*(-1 if zone.startswith("-") else 1)
    archive=subprocess.check_output(("ffmpeg","-v","error","-nostdin","-f","lavfi","-i",
        "color=c=lime:s=160x90:r=8","-t","12","-c:v","libx264","-pix_fmt","yuv420p",
        "-movflags","frag_keyframe+empty_moov","-f","mp4","pipe:1"),stderr=subprocess.DEVNULL,timeout=12)
    wire=runpy.run_path(str(Path(__file__).resolve().with_name("tv-ci-live-replay-wire.py")))
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),wire["ReplayHttp"]) as host:
        origin="http://127.0.0.1:"+str(host.server_port)
        host.wire=wire["Wire"](wire["fixture"](origin,int(epoch),offset,sample,archive))
        class Completed:
            def __contains__(self,path):
                with host.wire.lock:
                    return any(x[1]==path and x[2]==0 and x[3]==len(host.wire.fixture.files[path])-1
                               for x in host.wire.completed) if path==wire["FEED"] else False
        host.hits=Completed()
        port="tcp:"+str(host.server_port)

        def mapping():
            return [row[-1] for line in adb("reverse","--list",timeout=4).splitlines()
                    if len(row:=line.split())>=2 and row[-2]==port]
        req(mapping()==[],"L07_REVERSE_PREEXISTING")
        worker=None
        try:
            adb("reverse","--no-rebind",port,port,timeout=4)
            req(mapping()==[port],"L07_REVERSE_UNWITNESSED")
            worker=threading.Thread(target=host.serve_forever,kwargs={"poll_interval":.1},daemon=True)
            worker.start()
            tv["select_playlist"](origin,host)
            return exercise(tv,guide,vod,numeric,controls,host.wire,report,deadline=deadline)
        finally:
            if worker is not None:
                host.shutdown()
                worker.join(timeout=2)
            current=mapping()
            if current==[port]:
                adb("reverse","--remove",port,timeout=5,check=False)
            req(not mapping(),"L07_REVERSE_CLEANUP")
