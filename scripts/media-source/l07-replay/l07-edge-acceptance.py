"""One attested stock TV APK, one temporary helper per case, no other TV checks."""
from contextlib import contextmanager
import http.server
import math
from pathlib import Path
import re
import runpy
import socket
import subprocess
import threading
import time

HERE=Path(__file__).resolve().parent
ABI="arm64-v8a"
PKG="com.fongmi.android.tv"
CASES=("L07_EMPTY_GUIDE","L07_SEEK_AND_LINE")
HANDOFF=12
RESET=65
HELPER=100
TEARDOWN=46
STOCK_CLEAN=45
MINIMUM={CASES[0]:95,CASES[1]:182}

def need(ok,code):
    if not ok:raise ValueError(code)

def module(home,name):
    return runpy.run_path(str(Path(home)/name))

def floor(case):
    return HANDOFF+RESET+HELPER+TEARDOWN+MINIMUM[case]

def available(deadline,now,case,second):
    remaining=deadline-STOCK_CLEAN-now
    if remaining<floor(case):return None
    if second is not None and remaining>=floor(case)+floor(second):
        remaining-=floor(second)
    return now+min(floor(case)+40,remaining)

@contextmanager
def listener(tv,modules,clips,*,empty,deadline,clock=time.monotonic):
    f=modules["fixture"];sh=tv["shell"];adb=tv["adb"]
    need({n for _,n in socket.if_nameindex()}=={"lo"}
         and sh("getprop","ro.build.version.sdk",timeout=3)=="30"
         and sh("getprop","ro.kernel.qemu",timeout=3)=="1","L07_EDGE_ENVIRONMENT")
    epoch,zone=sh("date","+%s",timeout=3),sh("date","+%z",timeout=3)
    need(bool(re.fullmatch(r"[0-9]{10}",epoch) and re.fullmatch(r"[+-](?:0[0-9]|1[0-4])[0-5][0-9]",zone))
         and deadline-clock()>=MINIMUM[CASES[0] if empty else CASES[1]],"L07_EDGE_DEVICE_CLOCK_OR_BUDGET")
    offset=(-1 if zone.startswith("-") else 1)*(int(zone[1:3])*60+int(zone[3:]))
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),f["HTTP"]) as server:
        origin=f"http://127.0.0.1:{server.server_port}"
        server.ledger=f["Ledger"](f["create"](origin,int(epoch),offset,*clips,empty=empty),clock=clock)
        server.hits=server.ledger
        port=f"tcp:{server.server_port}"; worker=None;owned=False;started=False
        def maps():
            rows=adb("reverse","--list",timeout=4).splitlines()
            return tuple(r[-1] for line in rows if (len(r:=line.split())>=2 and r[-2]==port))
        try:
            need(maps()==(),"L07_EDGE_REVERSE_PREEXISTING")
            adb("reverse","--no-rebind",port,port,timeout=4)
            owned=True
            need(maps()==(port,),"L07_EDGE_REVERSE_UNWITNESSED")
            worker=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.12},daemon=True)
            worker.start();started=True
            yield origin,server
        finally:
            if started:
                server.shutdown();worker.join(2)
            if owned:
                status=maps()
                need(status in ((),(port,)),"L07_EDGE_REVERSE_AMBIGUOUS")
                if status:adb("reverse","--remove",port,timeout=5,check=False)
                need(maps()==(),"L07_EDGE_REVERSE_CLEANUP")

def check(ci,report,abi,sha,deadline):
    body=report.load()
    need(body.get("identity")==report.who and report.who.get("attempt")=="1" and
         body["phase"]=="ANDROID_READY" and body["v"]==ci["REPLAY_EDGES_VERSION"] and
         set(body["tests"])=={ABI} and abi==ABI and bool(re.fullmatch(r"[0-9a-f]{64}",sha)) and
         type(deadline) is float and math.isfinite(deadline) and {n for _,n in socket.if_nameindex()}=={"lo"},
         "L07_EDGE_STOCK_SCOPE")
    return body["tests"][abi]

def batch(ci,media,runner,report,apk,abi,sha,media_source,deadline,*,clock=time.monotonic,sleep=time.sleep):
    installed=check(ci,report,abi,sha,deadline)
    need(installed["install"]=="NOT_RUN","L07_EDGE_PREEXISTING_RECEIPT")
    sh,adb=runner["shell"],runner["adb"]
    stop=runner["Stop"]
    choices={"stock":module(media_source,"tv-ci-local-sources.py"),"guide":module(media_source,"tv-ci-live-guide.py"),
             "vod":module(media_source,"tv-ci-vod.py"),"numeric":module(media_source,"tv-ci-live-number.py"),
             "lines":module(media_source,"tv-ci-live-line.py"),"storage":module(media_source,"tv-ci-source-storage.py"),
             "session":module(media_source,"v06-profile/session-release.py"),
             "release":module(media_source,"l06-guide/guide-acceptance.py"),"fixture":module(HERE,"l07-edge-fixture.py"),
             "journey":module(HERE,"l07-edge-journey.py"),"media":module(HERE,"l07-edge-assets.py")}
    stock=choices["stock"];useful=deadline-clock()-STOCK_CLEAN
    need(useful>=floor(CASES[0])+88,"L07_EDGE_STOCK_ADMISSION_NOT_RUN")
    try:
        clips=choices["media"]["checked"](deadline=min(deadline-floor(CASES[0])-STOCK_CLEAN-30,clock()+55),clock=clock)
    except (OSError,subprocess.SubprocessError,ValueError):
        raise ValueError("L07_EDGE_AUTHORING_UNAVAILABLE") from None
    need("package:"+PKG not in sh("pm","list","packages",PKG,timeout=4).splitlines(),"L07_EDGE_PREEXISTING_STOCK")
    report.install(abi,"STARTED")
    failures=[]
    try:
        runner["package_info"](abi,apk,sha)
        report.install(abi,"VERIFIED",apk_sha256=sha)
        for i,case in enumerate(CASES):
            report.case(abi,case,"STARTED");status="NOT_RUN"; why="L07_EDGE_CASE_BUDGET"
            cut=available(deadline,clock(),case,CASES[i+1] if i+1<len(CASES) else None)
            emitted=[];helper_pkg=media["PACKAGE"]
            expected=choices["journey"]["EMPTY" if i==0 else "ARCHIVE"]
            if cut is not None:
                try:
                    old=stock["clean_handoff"](runner,helper_pkg,min(cut-TEARDOWN,clock()+HANDOFF),clock)
                except (stop,ValueError,OSError):
                    old=False
                if old:
                    try:
                        active=cut-TEARDOWN
                        need(stock["fresh"](runner,sha,min(active,clock()+RESET),choices["storage"],clock,sleep),
                             "L07_EDGE_FRESH_HOME_UNWITNESSED")
                        def publish(step):
                            need(clock()<active and len(emitted)<len(expected) and step==expected[len(emitted)],"L07_EDGE_PHASE_ORDER")
                            report.local_phase(abi,case,step);emitted.append(step)
                            print(abi,case,step,"VERIFIED")
                        with stock["line_gateway"](runner,helper_pkg,apk.parent/"media-helper.apk",lambda:active,cut,clock) as tv:
                            with media["helper"](tv,apk.parent,report.who) as controls:
                                need(callable(controls),"L07_EDGE_HELPER_UNAVAILABLE")
                                release=choices["release"]["release_reader"](tv,choices["vod"],choices["session"],clock=clock)
                                n=dict(choices["numeric"])
                                run_exit=n["exit_without_overlay"]
                                def exit_and_close(*args,**kwargs):
                                    run_exit(*args,**kwargs)
                                    pid=int(args[2])
                                    tv["wait"](lambda:release(pid),"L07_EDGE_COMPLETE_RELEASE_UNWITNESSED",8)
                                n["exit_without_overlay"]=exit_and_close
                                with listener(tv,choices,clips,empty=i==0,deadline=active,clock=clock) as feed:
                                    status="ASSERTION_NOT_MET"
                                    result=choices["journey"]["exercise"](tv,choices["guide"],choices["vod"],n,
                                      choices["lines"],controls,feed,publish,empty=i==0,deadline=active,clock=clock)
                        need(stock["clean_handoff"](runner,helper_pkg,min(deadline-STOCK_CLEAN,clock()+HANDOFF),clock),
                             "L07_EDGE_CASE_CLEANUP")
                        if result is True and tuple(emitted)==expected:status="VERIFIED";why="L07_EDGE_COMPLETE"
                        elif not emitted:status="NOT_RUN"
                        else:why="L07_EDGE_PARTIAL"
                    except (stop,ValueError,OSError) as error:
                        atom=str(error)
                        why=atom if re.fullmatch(r"L07_(?:EDGE|NEAR)_[A-Z0-9_]{1,65}",atom) else "L07_EDGE_CASE_UNWITNESSED"
                else:why="L07_EDGE_PRIOR_SCOPE_NOT_CLEAN"
            report.case(abi,case,status)
            print(abi,case,status,why)
            if status!="VERIFIED":failures.append(case)
        return failures
    finally:
        if "package:"+PKG in sh("pm","list","packages",PKG,timeout=5).splitlines():
            need(stock["same_install"](sh,sha),"L07_EDGE_UNINSTALL_OWNER")
            need("Success" in adb("uninstall",PKG,timeout=18).splitlines()
                 and not sh("pm","list","packages",PKG,timeout=5).strip(),"L07_EDGE_UNINSTALL")
