"""Local L06 runtime candidate: one warm/cold stock TV journey, same loopback feed.

Staging (not done by this module) supplies the already verified stock APK,
known test UI helper and a clean Android 11 guest. No build, signature or
user data are read here. Binary fixture and product APK are never uploaded.
"""
from contextlib import contextmanager
import http.server
import math
from pathlib import Path
import re
import runpy
import socket
import threading
import time

ROOT=Path(__file__).resolve().parent
LOOPBACK={"lo"}
PKG="com.fongmi.android.tv"
rx_pid=re.compile(r"[1-9][0-9]{0,9}")
rx_zone=re.compile(r"[+-](?:0[0-9]|1[0-4])[0-5][0-9]")
rx_epoch=re.compile(r"[0-9]{10}")
MIN=310


@contextmanager
def served(tv,guide,cross,evidence,sample,*,epoch,offset):
    # Keep the same listener/URL and complete request ledger across the
    # observed process restart. Do not reuse any existing reverse mapping.
    class Clip(tv["Clip"]):
        def serve(self,body):
            path=self.path
            if path!=guide["GUIDE"] and path not in guide["CLIPS"]:
                return super().serve(body)
            # Record admission (including HEAD/404/broken body), not just
            # successful requests. Only full GET bodies count as completion.
            mark=time.monotonic()
            key=object()
            local.key=key
            with lock: started[key]=(path,mark)
            try:
                return super().serve(body)
            finally:
                at=time.monotonic()
                with lock:
                    current=started.pop(key)
                    full=key in completed
                    completed.discard(key)
                    journal.append(evidence["Transfer"](path,current[1],at,"COMPLETE" if full else "FAILED"))
                del local.key

        def send_header(self,k,v):
            if k.lower()=="content-type":
                v={guide["GUIDE"]:"application/xml",**dict.fromkeys(guide["LOGOS"],"image/png")}.get(self.path,v)
            return super().send_header(k,v)

    started={};completed=set();journal=[];spans=[];lock=threading.Lock();local=threading.local()
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),Clip) as server:
        origin=f"http://127.0.0.1:{server.server_port}"
        assets=cross["_fixture"](guide,origin,epoch,(sample,sample),tuple(guide["synthetic_logo"](i) for i in (0,1)),
                                 zone_offset_minutes=offset)
        server.files=assets.bodies
        server.hits=set()
        server.d07_requests=tv["D07Requests"]()
        def mark(path,first,last):
            key=getattr(local,"key",None)
            if key is None:return
            with lock:
                owner=started.get(key)
                if owner is None or owner[0]!=path:return
                size=len(server.files[path])
                if (first,last)==(0,size-1):completed.add(key)
                if path in guide["CLIPS"] and len(spans)<=128:
                    spans.append(evidence["WholeBody"](path,owner[1],time.monotonic(),first,last+1,size))
        server.on_body_sent=mark
        port=f"tcp:{server.server_port}"
        tv["adb"]("reverse","--no-rebind",port,port)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        def spans_read():
            with lock:return tuple(spans)
        def evidence_read():
            with lock:
                inflight=[evidence["Transfer"](path,at,at,"FAILED") for path,at in started.values()]
                return tuple(journal)+tuple(inflight)
        online=False
        try:
            worker.start()
            online=True
            server.l06_completed_spans=spans_read
            yield origin,server,evidence_read
        finally:
            try:
                if online:
                    server.shutdown()
                    worker.join(timeout=2)
            finally:
                tv["adb"]("reverse","--remove",port,check=False)


def run(tv,vod,guide,cross,sample,controls,bootstrap,released,report,*,stock,deadline):
    # 'stock' is the existing signed-APK/install readback plus API provenance
    # from the runner. 'bootstrap' returns through the actual Home live card,
    # retaining only this sandbox application's normal data/cache.
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    evidence=runpy.run_path(str(ROOT/"guide-journey-evidence.py"))
    req(type(stock) is tuple and len(stock)==4 and stock[:2]==("arm64-v8a",30) and
        type(stock[1]) is int and stock[2] is True and stock[3] is True and type(deadline) is float and math.isfinite(deadline) and
        {n for _,n in socket.if_nameindex()}==LOOPBACK and callable(controls) and
        callable(bootstrap) and callable(released) and callable(report),"GUIDE_CACHE_WRONG_SCOPE")
    req(sh("getprop","ro.build.version.sdk")=="30" and sh("getprop","ro.kernel.qemu")=="1",
        "GUIDE_CACHE_ANDROID_UNWITNESSED")
    now=time.monotonic()
    if deadline-now<MIN:return False
    deadline=min(deadline,now+evidence["MAX_ACTIVE"])
    epoch,zone=sh("date","+%s"),sh("date","+%z")
    req(rx_epoch.fullmatch(epoch) is not None and rx_zone.fullmatch(zone) is not None,"GUIDE_CACHE_CLOCK_UNWITNESSED")
    offset=(int(zone[1:3])*60+int(zone[3:]))*(-1 if zone[0]=="-" else 1)

    def home(pid):
        value=sh("pidof",PKG)
        return rx_pid.fullmatch(value) is not None and int(value)==pid and bool(vod["current_window"](tv,"HomeActivity"))

    def normal_key(label,owner):
        req(deadline-time.monotonic()>=12 and guide["live_owner"](tv)==owner,"GUIDE_CACHE_WINDOW_OR_TIME")
        vod["dpad_key"](tv,label,"GUIDE_CACHE_KEY_UNACKNOWLEDGED")

    def visit(when):
        owner=guide["live_owner"](tv)
        req(owner is not None,"GUIDE_CACHE_LIVE_OWNER_UNWITNESSED")
        def ui(mode):
            req(guide["live_owner"](tv)==owner and deadline-time.monotonic()>=14,"GUIDE_CACHE_WINDOW_OR_TIME")
            sample=controls(mode,timeout=8)
            req(sample and guide["live_owner"](tv)==owner,"GUIDE_CACHE_"+mode+"_UNWITNESSED")
        ui("LG_PLAYER")
        ui("LNAV")
        normal_key("DPAD_CENTER",owner);ui("LG_LIST")
        normal_key("DPAD_RIGHT",owner);ui("LG_MIDNIGHT_ROWS")
        def read():
            req(guide["live_owner"](tv)==owner,"GUIDE_CACHE_WINDOW_CHANGED")
            value=tv["d07_session"](); at=time.monotonic()
            if value is None or value[:2]!=("0",3) or value[2]<0:return None
            return evidence["Read"](at,owner[0],owner[1],0,value[2],True,evidence["ATLAS"][0])
        a=wait(read,"GUIDE_CACHE_CURRENT_ACTIVE_UNWITNESSED",4)
        def advance():
            b=read()
            return b if b is not None and evidence["visible"]((a,b),0,when,deadline) else None
        b=wait(advance,"GUIDE_CACHE_ADVANCING_POSITION_UNWITNESSED",4)
        ui("LG_MIDNIGHT_ROWS")
        normal_key("BACK",owner);ui("LG_PLAYER");normal_key("BACK",owner)
        wait(lambda:home(owner[0]) and released(owner[0]),"GUIDE_CACHE_NORMAL_BACK_RELEASE_UNWITNESSED",10)
        return a,b

    with served(tv,guide,cross,evidence,sample,epoch=int(epoch),offset=offset) as (origin,server,receipts):
        t0=time.monotonic()
        tv["select_playlist"](origin,server);tv["d07_initial"]("arm64-v8a",server)
        def warm_xml():
            return next((x for x in receipts() if x.path==guide["GUIDE"] and x.outcome=="COMPLETE"),None)
        xml=wait(warm_xml,"GUIDE_CACHE_FULL_XML_UNWITNESSED",12)
        warm=visit(xml.end)
        left=time.monotonic()
        report("MIDNIGHT_OWNED_XML_AND_NORMAL_BACK")
        req(left<deadline-125,"GUIDE_CACHE_COLD_TIME_NOT_RUN")
        server.d07_requests=tv["D07Requests"]()
        boot=time.monotonic()
        req(bootstrap(warm[0].pid,deadline),"GUIDE_CACHE_COLD_HOME_AND_CARD_UNWITNESSED")
        tv["d07_initial"]("arm64-v8a",server)
        fresh=guide["live_owner"](tv)
        req(fresh is not None and fresh[0]!=warm[0].pid,"GUIDE_CACHE_PROCESS_DID_NOT_RESTART")
        after=visit(boot)
        trace=receipts()
        found=evidence["cold_reason"](warm=warm,cold=after,warm_start=t0,quit_at=left,relaunch_at=boot,
                     normal_exit_at=time.monotonic(),xml_gets=tuple(x for x in trace if x.path==guide["GUIDE"]),
                     receipt=trace,deadline=deadline,spans=server.l06_completed_spans(),media_size=len(sample))
        req(found=="COLD_GUIDE_VISIBLE_WITH_NO_XML_GET",found)
    report("COLD_GUIDE_VISIBLE_WITH_NO_XML_GET")
    return True
