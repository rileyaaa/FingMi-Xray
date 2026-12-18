"""One optional normal type-4 / external SRT case. Not a workflow or trigger."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
import re
import socket
from threading import Thread
import time

CASE = "P08_SRT_SIDECAR"
PKG = "com.fongmi.android.tv"
HEX = re.compile("[0-9a-f]{64}")


@contextmanager
def server(tv,vod,pack,inputs):
    handler,bind=pack["owned_handler"](vod)
    gate=pack["EpisodeGate"]()
    adb,req=tv["adb"],tv["require"]
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as service:
        port=f"tcp:{service.server_port}"
        origin="http://127.0.0.1:"+str(service.server_port)
        fixture=pack["Fixture"](vod,origin,*inputs)
        journal=bind(service,fixture,gate)
        def mapped():
            return [row[-1] for line in adb("reverse","--list",timeout=4).splitlines()
                    if len(row:=line.split())>=2 and row[-2]==port]
        req(mapped()==[],"SRT_REVERSE_PREEXISTING")
        worker=None
        try:
            adb("reverse","--no-rebind",port,port,timeout=5)
            req(mapped()==[port],"SRT_REVERSE_UNCONFIRMED")
            worker=Thread(target=service.serve_forever,kwargs={"poll_interval":.1},daemon=True)
            worker.start()
            yield origin,gate,journal
        finally:
            if worker is not None and worker.is_alive():
                service.shutdown()
                worker.join(2.)
            active=mapped()
            if active==[port]:
                adb("reverse","--remove",port,timeout=5,check=False)
            req(mapped()==[],"SRT_REVERSE_NOT_CLEARED")


def run(tv,vod,proof,codec,cue,pack,trial,settings,tools,controls,inputs,report,
        *,deadline,version,clock=time.monotonic,network=socket.if_nameindex):
    req,sh=tv["require"],tv["shell"]
    r=tv.get("REPORT")
    req(r is not None and callable(controls) and callable(report) and vod["PKG"]==PKG and
        type(version) is int and version>=33 and type(deadline) is float and 160<=deadline-clock()<=270 and
        {name for _,name in network()}=={"lo"},"SRT_SCOPE_NOT_APPROVED")
    loaded=r.load()
    arm=loaded.get("tests",{}).get("arm64-v8a",{})
    req(loaded.get("v")==version and loaded.get("identity")==r.who and
        r.who.get("attempt")=="1" and loaded.get("phase")=="ANDROID_READY" and
        arm.get("install")=="VERIFIED" and HEX.fullmatch(arm.get("apk_sha256","")) is not None and
        arm.get("cases",{}).get(CASE)=="STARTED","SRT_STOCK_APK_CASE_NOT_ATTESTED")
    req(sh("getprop","ro.build.version.sdk",timeout=3)=="30","SRT_ANDROID_SCOPE")
    driver=tools["Driver"](tv,deadline-12)
    settings_ready=settings["read"](tv,driver,controls,report=report)
    req(settings_ready==(True,True),"SRT_SETTING_RECEIPT_INVALID")
    with server(tv,vod,pack,inputs) as (origin,gate,journal):
        owner=vod["show_catalog"](tv,origin,journal,lambda _:None)
        inspect,key=vod["direct_detail"](tv,owner,controls)
        remaining_start=clock()
        play_until=min(deadline-8,remaining_start+170.)
        # This is a measurable guard, not a subtitle failure. Never shrink
        # the controlled E01/E02 request, visual cue, or Back proof window.
        req(play_until-remaining_start>=125.,"SRT_POST_SETUP_PLAYBACK_WINDOW_SHORT")
        return trial["run"](tv,vod,proof,codec,cue,pack,owner,inspect,key,controls,gate,report,
                            deadline=play_until,
                            preload_off=True,engine_exo=True,now=clock)
