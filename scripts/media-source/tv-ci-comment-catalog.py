"""Standard VOD fixture registration for the optional local-only P09 path."""
import http.server
from pathlib import Path
import re
import runpy
import socket
import subprocess
from threading import Thread
import time

HERE=Path(__file__).resolve().parent


def mp4_copy(mkv):
    if type(mkv) is not bytes or not 12<=len(mkv)<=1024**2 or not mkv.startswith(bytes.fromhex("1a45dfa3")):
        raise ValueError("P09_ASSET_SCOPE")
    raw=subprocess.run(("ffmpeg","-v","error","-nostdin","-i","pipe:0","-map","0:v:0",
                          "-map","0:a?","-codec","copy","-movflags","frag_keyframe+empty_moov","-f","mp4","pipe:1"),
             input=mkv,capture_output=True,check=True,timeout=12).stdout
    if not 16<=len(raw)<=2*1024**2 or raw[4:8]!=b"ftyp":
        raise ValueError("P09_ASSET_COPIED_CONTAINER")
    return raw


def stock(tv,vod,proof,codec,controls,tools,fixture,settings,trial,mkv,report,*,deadline,version):
    req,sh,adb=tv["require"],tv["shell"],tv["adb"]
    receipt=tv["REPORT"];checked=receipt.load()
    arm=checked["tests"].get("arm64-v8a",{})
    req(version in (32,33,34) and checked["v"]==version and checked["identity"]==receipt.who and
        receipt.who["attempt"]=="1" and checked["phase"]=="ANDROID_READY" and
        arm.get("install")=="VERIFIED" and arm.get("cases",{}).get("P09_COMMENTS")=="STARTED" and
        callable(controls) and {x[1] for x in socket.if_nameindex()}=={"lo"} and
        sh("getprop","ro.build.version.sdk",timeout=3)=="30","P09_STOCK_SCOPE")
    if deadline-time.monotonic()<122:return False
    timed=version==34 and tv.get("p09_timed_comment_cues") is True
    mp4=mp4_copy(mkv)
    driver=tools["Driver"](tv,deadline-10)
    class Handler(vod["Handler"]):
        def do_GET(self):
            if self.server.catalogueComments.route(self.path) is not None:
                # This Handler's own catalogue alias is intentionally the
                # same as the independent finite comment fixture's fields.
                fixture["Handler"].do_GET(self)
            else:
                super().do_GET()

    with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as srv:
        origin="http://127.0.0.1:"+str(srv.server_port)
        srv.catalogueComments=srv.catalog=fixture["Catalogue"](origin,timed=timed)
        srv.script=fixture["Script"]()
        srv.fixture=vod["Fixture"](origin,mp4,mkv,vod["synthetic_poster"]())
        srv.fixture.config=srv.catalog.config(srv.fixture.config)
        srv.journal=vod["Journal"]()
        port="tcp:"+str(srv.server_port)
        def mappings():
            return [row[-1] for line in adb("reverse","--list",timeout=4).splitlines()
                    if len(row:=line.split())>=2 and row[-2]==port]
        req(mappings()==[],"P09_REVERSE_PREEXISTING")
        work=None
        try:
            adb("reverse","--no-rebind",port,port,timeout=5)
            req(mappings()==[port],"P09_REVERSE_NOT_CONFIRMED")
            work=Thread(target=srv.serve_forever,kwargs={"poll_interval":.1},daemon=True)
            work.start()
            natural_since=None
            def from_owned_home():
                nonlocal natural_since
                settings["arm"](tv,driver,report)
                natural_since=time.monotonic()
            try:
                owner=vod["show_catalog"](tv,origin,srv.journal,lambda _:None,before_catalog=from_owned_home)
            except ValueError:
                raise tv["Stop"]("P09_CATALOG_EVIDENCE_REFUSED") from None
            try:
                inspect,key=vod["direct_detail"](tv,owner,controls)
            except ValueError:
                raise tv["Stop"]("P09_DETAIL_EVIDENCE_REFUSED") from None
            allotted=min(deadline-8,time.monotonic()+165)
            if allotted-time.monotonic()<95:
                raise tv["Stop"]("P09_BUDGET_AFTER_SETTINGS")
            return trial["exercise"](tv,vod,proof,codec,owner,inspect,key,controls,srv.script,
                                    srv.journal,report,deadline=allotted,
                                    natural_since=natural_since if version in (33,34) else None,
                                    note=tv.get("p09_natural_note",lambda _:None),
                                    detailed_colours=version==34 and tv.get("p09_compact_optical_diagnostic") is True,
                                    timed_colours=timed)
        finally:
            srv.script.release.set()
            if work is not None:
                srv.shutdown();work.join(timeout=2)
            existing=mappings()
            if existing==[port]:
                adb("reverse","--remove",port,timeout=5,check=False)
            req(not mappings(),"P09_REVERSE_CLEANUP")
