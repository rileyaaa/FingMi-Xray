"""TV guide candidate for real stale earlier-channel HTTP; synthetic path only."""
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
import http.server
import json
import math
from pathlib import Path
import re
import runpy
import socket
import threading
import time

ROOT=Path(__file__).resolve().parent
PKG="com.fongmi.android.tv"
BUDGET=245
HOLD=55
IDS=("atlas-593-one","atlas-593-two")
FOCUS=runpy.run_path(str(ROOT/"late-live-focus.py"))
live_scoped_window=FOCUS["window"]


def fixtures(base,evidence,origin,epoch,offset,sample,*,sample_b=None):
    original=base["fixture"](origin,epoch,(sample,sample if sample_b is None else sample_b),tuple(base["synthetic_logo"](i) for i in (0,1)),
                             zone_offset_minutes=offset)
    z=timezone(timedelta(minutes=offset))
    today=datetime.fromtimestamp(epoch,z)
    start=max(today.replace(hour=0,minute=0,second=0,microsecond=0),
              today.replace(second=0,microsecond=0)-timedelta(minutes=25))
    tomorrow=today.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
    second=min(today.replace(second=0,microsecond=0)+timedelta(hours=1),tomorrow-timedelta(minutes=8))
    end=min(second+timedelta(minutes=30),tomorrow-timedelta(minutes=1))
    if not start<=today<second<end:raise ValueError("GUIDE_LATE_CLOCK_SCOPE")
    previous=(today-timedelta(days=1)).date().isoformat()
    date=today.date().isoformat()
    prefix=[f"/day/{i}" for i in IDS]
    routes={label:f"{prefix[station]}/{day}" for label,station,day in (
            ("A_BASE",0,date),("A_OLD",0,previous),("B_BASE",1,date))}
    source = original.bodies["/live.m3u"].decode("utf-8").splitlines()
    source[0]='#EXTM3U tvg-url="'+origin+'/day/{id}/{date}"'
    bodies={**original.bodies,"/live.m3u":("\n".join(source)+"\n").encode()}
    bodies.pop(base["GUIDE"])
    for k,i in (("A_BASE",0),("B_BASE",1)):
        rows=[{"title":name,"start":lo.strftime("%H:%M"),"end":hi.strftime("%H:%M")}
              for name,lo,hi in zip(evidence["ATLAS"][i],(start,second),(second,end),strict=True)]
        bodies[routes[k]]=json.dumps({"date":date,"epg_data":rows}).encode()
    # A's ordinary previous-day request is held. Its synthetic old row
    # crosses midnight, so accepting it for B would contaminate the guide.
    bodies[routes["A_OLD"]]=json.dumps({"date":previous,"epg_data":[
        {"title":"Atlas One Delayed Previous Day","start":"23:57","end":second.strftime("%H:%M")}]}).encode()
    return bodies,routes


@contextmanager
def serve(tv,base,evidence,sample,*,epoch,offset,sample_b=None):
    marks=[];media_spans=[];inflight={};transmitted={};lock=threading.Lock();released=threading.Event();entered=threading.Event()
    class Clip(tv["Clip"]):
        def send_header(self,key,value):
            if key.lower()=="content-type" and self.path in data_path:value="application/json"
            return super().send_header(key,value)

        def serve(self,body):
            if self.path in track:
                started=time.monotonic()
                key=object()
                with lock:inflight[key]=(track[self.path],started)
                self.l06_key=key
                if self.path==routes["A_OLD"] and body:
                    entered.set()
                    if not released.wait(HOLD):
                        with lock:
                            inflight.pop(key)
                            marks.append(evidence["Transfer"](track[self.path],started,time.monotonic(),"FAILED"))
                        self.send_error(504)
                        return
                    # Use the standard writer for all routes except the held
                    # response, whose disconnect needs to be distinguished.
                    data=self.server.files[self.path]
                    result="FAILED"
                    try:
                        self.send_response(200)
                        self.send_header("Content-Type","application/json")
                        self.send_header("Connection","close")
                        self.send_header("Content-Length",str(len(data)))
                        self.end_headers()
                        self.wfile.write(data);self.wfile.flush()
                        result="COMPLETE"
                    except (BrokenPipeError,ConnectionResetError):
                        result="DISCONNECTED"
                    finally:
                        with lock:
                            inflight.pop(key)
                            marks.append(evidence["Transfer"](track[self.path],started,time.monotonic(),result))
                    return
                try:
                    return super().serve(body)
                finally:
                    with lock:
                        route,mark=inflight.pop(key)
                        outcome="COMPLETE" if key in full else "FAILED"
                        full.discard(key)
                        finish=time.monotonic()
                        marks.append(evidence["Transfer"](route,mark,finish,outcome))
                        bounds=transmitted.pop(key,None)
                        if bounds is not None and len(media_spans)<129:
                            # Make overflow unprovable, never silently trim edges.
                            media_spans.append(evidence["WholeBody"](
                                route,mark,finish,*bounds,len(self.server.files[self.path])))
                        local.current=None
            return super().serve(body)

        # Base Clip reports only a fully written body. Mark the current
        # request by thread, never a different connection with the same path.
        def handle_one_request(self):
            local.current=self
            try:return super().handle_one_request()
            finally:local.current=None

    local=threading.local();full=set()
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),Clip) as server:
        origin=f"http://127.0.0.1:{server.server_port}"
        server.files,routes=fixtures(base,evidence,origin,epoch,offset,sample,sample_b=sample_b)
        server.hits=set();server.d07_requests=tv["D07Requests"]()
        data_path=set(routes.values())
        track={routes["A_OLD"]:evidence["PROGRAMME"][0],routes["B_BASE"]:evidence["PROGRAMME"][1],
               routes["A_BASE"]:"/day/atlas-593-one/today",**dict.fromkeys(base["CLIPS"],None)}
        track.update({p:p for p in base["CLIPS"]})
        def on_body(path,first,last):
            cur=getattr(local,"current",None)
            key=getattr(cur,"l06_key",None)
            if key is not None and path in track:
                with lock:
                    if key in inflight and track[path]==inflight[key][0]:
                        if (first,last)==(0,len(server.files[path])-1):full.add(key)
                        if path==base["CLIPS"][1]:transmitted[key]=(first,last+1)
        server.on_body_sent=on_body
        def observed(*,with_spans=False):
            with lock:
                pending=tuple(evidence["Transfer"](path,start,start,"PENDING") for path,start in inflight.values())
                trace=tuple(marks)+pending
                return (trace,tuple(media_spans)) if with_spans else trace
        port=f"tcp:{server.server_port}"
        tv["adb"]("reverse","--no-rebind",port,port)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        online=False
        try:
            worker.start();online=True
            yield origin,server,observed,entered,released
        finally:
            released.set()
            try:
                if online:server.shutdown();worker.join(timeout=2)
            finally:
                tv["adb"]("reverse","--remove",port,check=False)


def run(tv,vod,base,sample,controls,released_app,report,*,stock,deadline,timed_witness=False,sample_b=None):
    evidence=runpy.run_path(str(ROOT/"guide-journey-evidence.py"))
    tv["require"](type(timed_witness) is bool,"GUIDE_LATE_TIMING_SCOPE")
    timing=runpy.run_path(str(ROOT/"late-drawer-window.py")) if timed_witness else None
    req,wait,sh=tv["require"],tv["wait"],tv["shell"]
    req(type(stock) is tuple and len(stock)==4 and stock[:2]==("arm64-v8a",30)
        and type(stock[1]) is int and stock[2] is True and stock[3] is True and
        {n for _,n in socket.if_nameindex()}=={"lo"} and type(deadline) is float and math.isfinite(deadline) and
        callable(controls) and callable(released_app) and callable(report),"GUIDE_LATE_WRONG_SCOPE")
    req(sh("getprop","ro.build.version.sdk")=="30" and sh("getprop","ro.kernel.qemu")=="1","GUIDE_LATE_WRONG_ENV")
    if deadline-time.monotonic()<BUDGET:return False
    epoch,zone=sh("date","+%s"),sh("date","+%z")
    req(re.fullmatch(r"[0-9]{10}",epoch) is not None and re.fullmatch(r"[+-](?:0[0-9]|1[0-4])[0-5][0-9]",zone) is not None,
        "GUIDE_LATE_CLOCK_UNWITNESSED")
    offset=(int(zone[1:3])*60+int(zone[3:]))*(-1 if zone[0]=="-" else 1)

    req(sample_b is None or (timed_witness is True and type(sample_b) is bytes and
         0<len(sample_b)<32768 and sample_b!=sample),"GUIDE_LATE_B_FIXTURE_SCOPE")
    media_size=len(sample if sample_b is None else sample_b)
    with serve(tv,base,evidence,sample,epoch=int(epoch),offset=offset,
               **({"sample_b":sample_b} if sample_b is not None else {})) as (origin,server,seen,entered,released):
        def fact(status):
            # These names describe separate observations, not scored phases.
            # They carry no title, timestamp, URL, visual data or raw device text.
            if timed_witness:
                print("GUIDE_LATE_NONCREDIT",status,flush=True)
        tv["select_playlist"](origin,server)
        tv["d07_initial"]("arm64-v8a",server)
        if timed_witness:
            owner,reason=FOCUS["live"](tv)
            if owner is None:print("GUIDE_LATE_NONCREDIT_OWNER_STOP","INITIAL_OWNER",flush=True)
            req(owner is not None,reason or "GUIDE_LATE_LIVE_OWNER")
        else:
            owner=base["live_owner"](tv);req(owner is not None,"GUIDE_LATE_LIVE_OWNER")
        def owned(where="SAME_STATION_SAMPLE"):
            if not timed_witness:
                req(base["live_owner"](tv)==owner and deadline-time.monotonic()>=13,"GUIDE_LATE_WINDOW_TIME")
                return
            if deadline-time.monotonic()<13:
                print("GUIDE_LATE_NONCREDIT_OWNER_STOP",where,flush=True)
                req(False,"GUIDE_LATE_WINDOW_BUDGET")
            actual,reason=FOCUS["live"](tv)
            if actual is not None and actual[0]!=owner[0]:reason="GUIDE_LATE_DISPLAY_PROCESS_CHANGED"
            elif actual is not None and actual[1]!=owner[1]:reason="GUIDE_LATE_DISPLAY_TOKEN_CHANGED"
            if reason is None and deadline-time.monotonic()<13:reason="GUIDE_LATE_WINDOW_BUDGET"
            if reason is not None:print("GUIDE_LATE_NONCREDIT_OWNER_STOP",where,flush=True)
            req(reason is None,reason)
        def read_control(name,seconds=8):
            owned("BEFORE_"+name)
            ok=controls(name,timeout=seconds)
            owned("AFTER_"+name)
            return ok
        def control(name):
            req(read_control(name),"GUIDE_LATE_"+name+"_UNWITNESSED")
        def press(key):
            owned("BEFORE_KEY_"+key);vod["dpad_key"](tv,key,"GUIDE_LATE_KEY_REFUSED")
        def current(station):
            owned()
            value=tv["d07_session"]();now=time.monotonic()
            if value is None or value[:2]!=(str(station),3) or value[2]<0:return None
            return evidence["Read"](now,owner[0],owner[1],station,value[2],True,evidence["ATLAS"][station])
        def pair(station,cut):
            first=wait(lambda:current(station),"GUIDE_LATE_NO_ACTIVE_TITLE",5)
            def advancing():
                second=current(station)
                return (first,second) if second is not None and evidence["visible"]((first,second),station,cut,deadline) else None
            return wait(advancing,"GUIDE_LATE_PLAYING_CLOCK_UNWITNESSED",4)
        def open_rows(second):
            control("LG_PLAYER");control("LNAV")
            press("DPAD_CENTER");control("LG_SECOND_LIST" if second else "LG_LIST")
            started=time.monotonic()
            press("DPAD_RIGHT")
            ack=time.monotonic()
            if not second:
                if timing is None:
                    control("LG_ROWS")
                    return None
                window=timing["Drawer"].checked(started,ack)
                req(window is not None,"GUIDE_LATE_A_DRAWER_KEY_TIMING")
                budget=window.read_time(time.monotonic())
                req(budget is not None,"GUIDE_LATE_A_PRE_PANEL_BUDGET")
                if read_control("LG_ROWS",budget):
                    req(time.monotonic()<window.earlier_expiry(),"GUIDE_LATE_A_PRE_PANEL_BUDGET")
                    return window
                # Only classify the surface. Never resend Right or activate a
                # different channel when the first rows were not witnessed.
                if read_control("LG_LIST",6):
                    req(False,"GUIDE_LATE_A_CHANNEL_LIST_RETAINED")
                if read_control("LG_PLAYER",6):
                    req(False,"GUIDE_LATE_A_FULLSCREEN_WITHOUT_GUIDE")
                req(False,"GUIDE_LATE_A_PROGRAMME_PANE_OR_ROWS_UNWITNESSED")
            else:
                if timing is None:
                    seen=read_control("LG_SECOND_ROWS")
                    if seen:return True
                else:
                    window=timing["Drawer"].checked(started,ack)
                    req(window is not None,"GUIDE_LATE_B_DRAWER_KEY_TIMING")
                    budget=window.read_time(time.monotonic())
                    req(budget is not None,"GUIDE_LATE_B_PRE_RELEASE_PANEL_BUDGET")
                    seen=read_control("LG_SECOND_ROWS",budget)
                    if seen:
                        req(time.monotonic()<window.earlier_expiry(),"GUIDE_LATE_B_PRE_RELEASE_PANEL_BUDGET")
                        return window
                known={prefix:"GUIDE_LATE_B_"+prefix for prefix in
                       ("PLAYER_CONTEXT","CHANNEL_PANE","PROGRAMME_PANE","ROW_NODE_COUNT",
                        "PANE_OR_COUNT","TITLE_PAIR","TIME_FORMAT","ROW_BOUNDS")}
                flag=getattr(seen,"reason",None)
                if type(flag) is str and flag.startswith("LIVE_GUIDE_SECOND_"):
                    atom=flag.removeprefix("LIVE_GUIDE_SECOND_")
                    if atom in known:req(False,known[atom])
                # Only when there was no stable finite reason, distinguish
                # the residual station chooser or cleared fullscreen by two
                # bounded read-only calls. Never resend the Right key.
                if read_control("LG_SECOND_LIST",6):
                    req(False,"GUIDE_LATE_B_CHANNEL_LIST_RETAINED")
                if read_control("LG_PLAYER",6):
                    req(False,"GUIDE_LATE_B_FULLSCREEN_WITHOUT_GUIDE")
                req(False,"GUIDE_LATE_B_PROGRAMME_PANE_OR_ROWS_UNWITNESSED")
        wait(entered.is_set,"GUIDE_LATE_OLD_HTTP_NEVER_STARTED",8)
        warm_cut=time.monotonic()
        if timing is None:
            open_rows(False);a=pair(0,warm_cut)
            control("LG_ROWS");press("BACK");control("LG_PLAYER")
        else:
            # Today's complete A response and its independent playing
            # position pair belong before the ordinary five-second drawer.
            # The held A previous-day result is still gated until B appears.
            wait(lambda:any(x.path=="/day/atlas-593-one/today" and x.outcome=="COMPLETE" for x in seen()),
                 "GUIDE_LATE_A_CURRENT_BODY_UNWITNESSED",7)
            a=pair(0,warm_cut)
            first=open_rows(False)
            req(first is not None and a[-1].at<first.started,"GUIDE_LATE_A_PANEL_CLOCK_ORDER")
            # Do not issue Back when the drawer may be expiring: in
            # fullscreen the same key would exit the still-playing A.
            wait(lambda:time.monotonic()>=first.guaranteed_expiry() and
                 read_control("LG_PLAYER",4) and current(0) is not None,"GUIDE_LATE_A_EXIT_PLAYER_UNWITNESSED",11)
        control("LNAV")
        owned();known_a=current(0)
        req(known_a is not None and (timing is None or known_a.pos>=a[-1].pos),"GUIDE_LATE_OLD_TITLE_CHANGED")
        fact("A_PROGRAMME_AND_PLAYING_BEFORE_SWITCH")
        # The guide journey can exceed D07’s short fresh-launch window.
        # Verify no backup request already exists; A is witnessed separately.
        cut=time.monotonic()
        trace=seen()
        req(any(t.path==base["CLIPS"][0] and t.outcome=="COMPLETE" for t in trace) and
            not any(t.path==base["CLIPS"][1] for t in trace),"GUIDE_LATE_SWITCH_REQUEST_OWNERSHIP")
        press("DPAD_DOWN")
        progress=tv["D07Progress"]("1")
        def b_media():
            owned()
            return server.d07_requests.target_after(cut) and progress.witnessed(tv["d07_session"](),time.monotonic())
        wait(b_media,"GUIDE_LATE_B_MEDIA_UNWITNESSED",16)
        def b_guide():
            return any(x.path==evidence["PROGRAMME"][1] and x.outcome=="COMPLETE" and x.start>=cut for x in seen())
        wait(b_guide,"GUIDE_LATE_B_REPLACEMENT_BODY_UNWITNESSED",12)
        fact("B_NEW_RESPONSE_AND_PLAYING_NOT_FULL_MEDIA")
        def wait_old(release):
            def finished():
                return next((x for x in seen() if x.path==evidence["PROGRAMME"][0] and x.start<cut and
                             x.outcome in ("COMPLETE","DISCONNECTED") and x.end>=release),None)
            prior=wait(finished,"GUIDE_LATE_OLD_RESPONSE_OR_CANCEL_UNWITNESSED",7)
            fact("A_DELAYED_BODY_FINISHED" if prior.outcome=="COMPLETE" else "A_DELAYED_TRANSPORT_DISCONNECTED")
            return prior
        def same_player():
            return read_control("LG_PLAYER",4) and current(1) is not None
        if timing is None:
            open_rows(True);before=pair(1,cut);control("LG_SECOND_ROWS")
            release=time.monotonic();released.set();wait_old(release)
            control("LG_SECOND_ROWS");after=pair(1,release);control("LG_SECOND_ROWS")
        else:
            # Do not spend a normal five-second panel lifetime on the B
            # playback preconditions. A's selected prior response stays held.
            def complete_b():
                _,spans=seen(with_spans=True)
                return evidence["late_media_coverage"](spans,cut,time.monotonic(),media_size)
            # Do not start the drawer clock until new B has a complete body;
            # D07's first successful response may have been a partial 206.
            try:
                wait(complete_b,"GUIDE_LATE_B_MEDIA_COVERAGE_MISSING",5)
            except Exception as exc:  # exact wait refusal below; always rethrow unchanged
                if str(exc)=="GUIDE_LATE_B_MEDIA_COVERAGE_MISSING":
                    _,spans=seen(with_spans=True)
                    code=evidence["late_media_state"](spans,cut,time.monotonic(),media_size)
                    print("GUIDE_LATE_B_COVERAGE",code,flush=True)
                raise
            before=pair(1,cut)
            _,closed=seen(with_spans=True)
            state=evidence["late_media_state"](closed,cut,before[0].at,media_size)
            # Do not release A until the validated B media was already fully
            # covered before the first independent B position sample.
            req(state in ("COMPLETE","REPEATED_IDENTICAL_B_FULL_BODIES"),
                "GUIDE_LATE_B_MEDIA_COVERAGE_MISSING")
            fact("B_FIXED_MEDIA_BYTES_COVERED")
            if state=="REPEATED_IDENTICAL_B_FULL_BODIES":
                print("GUIDE_LATE_B_TRANSPORT",state,flush=True)
            drawer=open_rows(True)
            fact("B_VISIBLE_PROGRAMME_BEFORE_A_RELEASE")
            read_b=lambda limit:read_control("LG_SECOND_ROWS",limit)
            release,after_guide=timing["observe_late"](window=drawer,before=before,unblock=released.set,
                          wait_old=wait_old,read_rows=read_b,read_player=same_player,clock=time.monotonic,need=req)
            fact("B_VISIBLE_PROGRAMME_AFTER_A_RELEASE")
            after=pair(1,release)
        current_mark,spans=seen(with_spans=True) if timed_witness else (seen(),None)
        result=evidence["late_reason"](old_station_visible=a,b_before=before,b_after=after,switch_at=cut,
                           unblock_at=release,guide=tuple(x for x in current_mark if x.path.startswith("/day/")),
                           media=current_mark,deadline=deadline,spans=spans,media_size=media_size)
        req(result in evidence["LATE_RESULTS"],result if timed_witness else "GUIDE_LATE_RESULT_WITNESS_REFUSED")
        fact("B_RETAINED_WITHOUT_REFETCH_AND_ADVANCING")
        if timing is None:
            press("BACK");control("LG_PLAYER")
        else:
            # Normal expiry is not a second Back. Confirm the same visible
            # B player before the single normal final exit below.
            timing["await_normal_close"](drawer,after_guide,read_player=same_player,
                wait_hidden=lambda read:wait(read,"GUIDE_LATE_B_EXIT_PLAYER_UNWITNESSED",11),
                clock=time.monotonic,need=req)
        req(current(1) is not None,"GUIDE_LATE_BACK_STATION_CHANGED")
        press("BACK")
        def released_player():
            return bool(vod["current_window"](tv,"HomeActivity")) and sh("pidof",PKG)==str(owner[0]) and released_app(owner[0])
        wait(released_player,"GUIDE_LATE_NORMAL_EXIT_UNWITNESSED",10)
        req(time.monotonic()<deadline,"GUIDE_LATE_DEADLINE")
        # Normal app exit is not certification of outer host cleanup.
        fact("B_NORMAL_BACK_RELEASE_WITNESSED")
    report(result)
    return True
