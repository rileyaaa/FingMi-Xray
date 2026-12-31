"""The one ordinary TV direct RTMP case; no external network, protected stream or product change."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import http.server
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess as sp
import threading
import time

D=Path(__file__).resolve().parent
R=D.parent
T=runpy.run_path(str(D/"transport-control.py"))
VISION=runpy.run_path(str(D/"visual.py"))
VO=runpy.run_path(str(D/"visual-journey.py"))
APP="com.fongmi.android.tv"
CASE="P04_DIRECT_RTMP"
STEPS=("RTMP_SECOND_EPISODE_NORMAL_REMOTE","RTMP_FRESH_ORIGIN_AND_STOCK_POSITION_ADVANCED",
       "RTMP_NORMAL_BACK_AND_RELEASE")
VISUAL_CASE="P04_RTMP_COMPOSED"
VISUAL_STEPS=(STEPS[0],"RTMP_FRESH_ORIGIN_AND_OWNED_COMPOSED_PHASES",STEPS[2])
FFMPEG="/usr/bin/ffmpeg"
A05_PIN="f09b421f403718590da3e94e70c6787e0d2994bb"
STREAM_EP=1
EP=re.compile(r"tcp:([1-9][0-9]{3,4})")
LABEL=re.compile(r"[A-Za-z0-9_.()/:-]{1,64}")

def need(ok,why):
    if not ok:raise ValueError(why)

def observe_routes(text):
    need(type(text) is str and text.isascii() and len(text)<=400,"P04_RTMP_REVERSE_DESCRIPTOR")
    rows={}
    for line in text.splitlines():
        row=tuple(line.split())
        if not row:continue
        need(len(row) in (2,3) and (len(row)==2 or LABEL.fullmatch(row[0])) and
             all(EP.fullmatch(x) and int(x[4:])<=65535 for x in row[-2:]) and row[-2] not in rows,
             "P04_RTMP_REVERSE_DESCRIPTOR")
        rows[row[-2]]=row
    return rows

class Routes:
    def __init__(self,main,clean,clock,cut,final):
        self.main,self.clean,self.clock,self.cut,self.final=main,clean,clock,cut,final
        self.owned={};self.attempts=set()
    def read(self,op,limit):
        need(self.clock()<limit,"P04_RTMP_REVERSE_TIME")
        rows=observe_routes(op("reverse","--list",timeout=4))
        need(self.clock()<limit,"P04_RTMP_REVERSE_TIME")
        return rows
    @contextmanager
    def route(self,port):
        need(type(port) is int and 1024<=port<=65535,"P04_RTMP_REVERSE_PORT")
        to=f"tcp:{port}"
        need(len(self.attempts)<2 and to not in self.attempts and all(self.owned.values()) and
             self.read(self.main,self.cut)==self.owned,"P04_RTMP_REVERSE_NOT_ISOLATED")
        self.attempts.add(to)
        try:
            ack=self.main("reverse","--no-rebind",to,to,timeout=5,check=False)
            need(ack.returncode==0 and ack.stdout.splitlines() in ([],[str(port)]),"P04_RTMP_REVERSE_ACK")
            self.owned[to]=None # changed state, including ACK at the active cut; retirement only
            rows=self.read(self.main,self.cut)
            need(set(rows)==set(self.owned) and rows[to][-2:]==(to,to) and
                 all(rows.get(k)==v for k,v in self.owned.items() if k!=to),"P04_RTMP_REVERSE_CREATED_UNWITNESSED")
            self.owned[to]=rows[to]
            yield
        finally:
            rows=self.read(self.clean,self.final);row=rows.get(to)
            if row is not None:
                need(to in self.owned and row[-2:]==(to,to) and
                     (row==self.owned[to] or (self.owned[to] is None and set(rows)==set(self.owned) and
                           all(rows.get(k)==v for k,v in self.owned.items() if k!=to))),"P04_RTMP_REVERSE_NOT_OWNED")
                ack=self.clean("reverse","--remove",to,timeout=6,check=False)
                del rows[to]
                need(ack.returncode==0 and not ack.stdout.splitlines() and self.read(self.clean,self.final)==rows,
                     "P04_RTMP_REVERSE_NOT_REMOVED")
            self.owned.pop(to,None)
    def finish(self):
        need(not self.owned and self.read(self.clean,self.final)=={},"P04_RTMP_REVERSE_REMAINS")

def only_loopback():
    return {n for _,n in socket.if_nameindex()}=={"lo"}

def origin(port):
    need(type(port) is int and 1024<=port<=65535,"P04_RTMP_LOOPBACK_ONLY")
    return f"rtmp://127.0.0.1:{port}/app/atlas-qa"

def create(work):
    dst=work/"atlas.flv"
    need(work.is_dir() and not work.is_symlink() and not os.path.lexists(dst),"P04_RTMP_FIXTURE_SCOPE")
    result=sp.run([FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-n","-threads","1",
        "-f","lavfi","-i","testsrc2=size=240x144:rate=12:duration=36",
        "-f","lavfi","-i","sine=f=445:r=48000:d=36","-map","0:v:0","-map","1:a:0","-c:v","libx264",
        "-preset","ultrafast","-pix_fmt","yuv420p","-g","12","-c:a","aac","-threads","1","-f","flv",str(dst)],
        stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=15,check=False)
    need(result.returncode==0 and dst.is_file() and not dst.is_symlink() and
         32000<=dst.stat().st_size<=2000000 and dst.read_bytes()[:3]==b"FLV","P04_RTMP_FIXTURE_GENERATION")
    return dst

def sockets(pid,port):
    need(type(pid) is int and 0<pid<2**32,"P04_RTMP_ORIGIN_PROCESS")
    wanted=f"0100007F:{port:04X}"
    root=Path("/proc")/str(pid);mine=set()
    try:
        for fd in (root/"fd").iterdir():
            try:m=re.fullmatch(r"socket:\[([1-9][0-9]{0,19})\]",os.readlink(fd))
            except FileNotFoundError:continue
            if m:mine.add(m[1])
        found=[]
        for family in ("tcp","tcp6"):
            with (root/"net"/family).open(encoding="ascii") as f:
                for line in f.readlines()[1:]:
                    row=line.split()
                    if len(row)<10 or row[9] not in mine or row[1].rsplit(":",1)[-1]!=wanted[-4:]:continue
                    need(family=="tcp" and row[1]==wanted,"P04_RTMP_BOUND_NON_LOOPBACK")
                    if row[3] in ("01","0A"):found.append(row[3])
        return tuple(sorted(found))
    except (FileNotFoundError,ProcessLookupError):
        return ()

@dataclass(frozen=True)
class Sample:
    when:float
    frame:int
    micros:int
    connections:tuple
    phase:str

class Writer:
    def __init__(self,proc,port):
        self.proc,self.port=proc,port
        self.frame=self.micros=self.count=0
        self.phase="PREPARED";self.invalid=False;self.lock=threading.Lock()
        self.reader=threading.Thread(target=self.progress,name="p04-local-progress",daemon=True);self.reader.start()
    def progress(self):
        batch={}
        for line in self.proc.stdout:
            if len(line)>512 or "\0" in line:
                with self.lock:self.invalid=True
                return
            k,_,v=line.strip().partition("=")
            if k in ("frame","out_time_us") and re.fullmatch(r"[0-9]{1,9}",v):batch[k]=int(v)
            if k=="progress":
                with self.lock:
                    self.count+=1
                    if self.count>224 or v not in ("continue","end"):
                        self.invalid=True;return
                    if set(batch)=={"frame","out_time_us"}:
                        f,u=batch["frame"],batch["out_time_us"]
                        if not self.frame<=f<=600 or not self.micros<=u<=50_000_000:
                            self.invalid=True;return
                        self.frame,self.micros,self.phase=f,u,"FINISHED" if v=="end" else "STREAMING"
                batch={}
    def sample(self):
        live=() if self.proc.poll() is not None else sockets(self.proc.pid,self.port)
        with self.lock:
            need(not self.invalid and len(live)<=1,"P04_RTMP_ORIGIN_SCOPE")
            return Sample(time.monotonic(),self.frame,self.micros,live,self.phase)

def sender_argv(clip,port):
    # FFmpeg 6.1's machine progress emits frame= only for filtered video.
    # Transcode the tiny authored video, not user media; keep the AAC bitstream.
    return [FFMPEG,"-nostdin","-hide_banner","-loglevel","error","-nostats","-progress","pipe:1",
      "-stats_period","0.22","-re","-i",str(clip),"-map","0:v:0","-map","0:a:0",
      "-filter:v","null","-c:v","libx264","-preset","ultrafast","-tune","zerolatency",
      "-pix_fmt","yuv420p","-g","12","-threads:v","1","-fps_mode","passthrough","-c:a","copy",
      "-f","flv","-flvflags","no_duration_filesize","-listen","1",origin(port)]

@contextmanager
def serve(clip,*,host_fixture=False):
    need(host_fixture is True or only_loopback(),"P04_RTMP_ISOLATED_GUEST_ONLY")
    need(clip.is_file() and not clip.is_symlink() and clip.name=="atlas.flv" and
         clip.stat().st_size<=2000000 and clip.read_bytes()[:3]==b"FLV","P04_RTMP_FIXTURE_SCOPE")
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    proc=sp.Popen(sender_argv(clip,port),stdin=sp.DEVNULL,stderr=sp.DEVNULL,stdout=sp.PIPE,text=True)
    writer=Writer(proc,port)
    try:
        until=time.monotonic()+3
        while time.monotonic()<until and proc.poll() is None:
            st=writer.sample()
            if st.phase=="PREPARED" and st.connections==("0A",) and st.frame==st.micros==0:break
            time.sleep(.025)
        else:raise ValueError("P04_RTMP_LOOPBACK_LISTENER_NOT_WITNESSED")
        yield writer
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=2)
            except sp.TimeoutExpired:proc.kill();proc.wait(timeout=2)
        writer.reader.join(2);proc.stdout.close()
        need(not writer.reader.is_alive() and proc.poll() is not None,"P04_RTMP_WRITER_RETIRE")

def new_frames(before,after,key,now):
    return (type(before) is Sample and type(after) is Sample and before.phase=="PREPARED" and
            before.connections==("0A",) and before.frame==before.micros==0 and after.phase=="STREAMING" and
            after.connections==("01",) and before.when<=key<after.when<=now and
            after.frame>=24 and after.micros>=2_000_000)

@contextmanager
def catalog(vod,mp4,mkv,port,route,*,comparison=None):
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as server:
        base=f"http://127.0.0.1:{server.server_port}"
        if comparison is None:
            fixture=vod["Fixture"](base,mp4,mkv,vod["synthetic_poster"]())
            fixture.media.pop(vod["MEDIA"][STREAM_EP])
            fixture.detail["vod_play_url"]="#".join(l+"$"+(origin(port) if i==STREAM_EP else base+vod["MEDIA"][i])
                                                        for i,l in enumerate(vod["EPISODES"]))
        else:
            fixture=T["fixture"](vod,base,mp4,mkv,comparison,origin(port))
        server.fixture,server.journal=fixture,vod["Journal"]()
        with route(server.server_port):
            task=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.04},daemon=True);task.start()
            try:yield base,server.journal
            finally:
                server.shutdown();task.join(2)
                need(not task.is_alive(),"P04_RTMP_CATALOG_RETIRE")

def input_catalog(tv,vod,base,journal,deadline,owns,*,root=R):
    req=tv["require"];sh=tv["shell"];m=re.fullmatch(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})",base)
    req(m and 1024<=int(m[1])<=65535 and type(journal) is vod["Journal"] and
        vod["CONFIG"]=="/atlas-source.json" and vod["SOURCE"]=="Atlas TV Source" and owns(sh) and
        time.monotonic()+115<=deadline,"P04_RTMP_DPAD_FRESH_INPUT_SCOPE")
    file=root/"a05-selective-history/stock.py"
    req(file.is_file() and not file.is_symlink() and file.stat().st_size<=10000,"P04_RTMP_DPAD_ADAPTER_PIN")
    raw=file.read_bytes()
    req(hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==A05_PIN,"P04_RTMP_DPAD_ADAPTER_PIN")
    stock=runpy.run_path(str(file))
    class Source(stock["Stock"]):
        def __init__(self):
            self.tv,self.sh,self.origin,self.cut=tv,sh,base,deadline
            self.name,self.active="FongMi-Xray",None
            self.addresses={vod["SOURCE"]:base+vod["CONFIG"]}
            self.p=self.get_pid()
            self.D=stock["OwnedSnapshot"](tv,vod,int(self.p),deadline)
    x=Source();d=x.D
    req(d.token() is not None and d.token()[0]=="HomeActivity","P04_RTMP_INPUT_HOME_OWNER")
    _,setting=x.setting();x.choose(setting,("vod",),"vod")
    editor=d.until(lambda:o if (o:=d.token()) and o[0]=="SettingActivity" and o[1]!=setting else None,
                   "P04_RTMP_INPUT_EDITOR_SCOPE")
    address=base+vod["CONFIG"];x.apply_text(editor[1],address,None)
    req(owns(sh) and x.get_pid()==x.p and time.monotonic()+32<deadline,"P04_RTMP_INPUT_CONFIRM_SCOPE")
    try:gate=journal.gate("config");journal.gate("home")
    except ValueError:raise ValueError("P04_RTMP_INPUT_PREMATURE_CATALOG") from None
    x.choose(editor[1],("text","positive"),"positive")
    def saved():
        d.phase="SETTING"; q=d.snap("SettingActivity")
        n=stock["N"]["resource"](q[1],"vodUrl") if q and q[0]==setting else None
        return n is not None and stock["N"]["named"](n)==address and journal.follows("config",gate) and x.get_pid()==x.p
    req(d.until(saved,"P04_RTMP_INPUT_SAVE_UNWITNESSED",16) and saved(),"P04_RTMP_INPUT_SAVE_UNWITNESSED")
    d.key("SettingActivity",setting,"BACK")
    req(d.until(lambda:x.home_seen(vod["SOURCE"]) and journal.follows("home",gate),"P04_RTMP_INPUT_HOME_RETURN",16)
        and owns(sh) and x.get_pid()==x.p,"P04_RTMP_INPUT_HOME_RETURN")
    return vod["catalog_navigation"](tv,journal,lambda _:None)

class StockClockObservation:
    """Describe which existing clock requirement was reached, never score a frame."""
    def __init__(self, vod, proof, label, pid):
        self.vod,self.proof,self.label,self.pid=vod,proof,label,int(pid)
        self.anchor=None
        self.best=(0,"P04_RTMP_APP_CLOCK_NOT_SAMPLED")
        self.count=0
        self.reanchored=False

    def seen(self,rank,code):
        if rank>=self.best[0]:self.best=(rank,"P04_RTMP_APP_CLOCK_"+code)

    def accept(self,raw,when,require):
        if type(raw) is not str or len(raw)>65536 or self.count>=40:
            return False
        self.count+=1
        summary=self.proof["parse"](raw,self.vod["SHOW"])
        if summary.owner is None or summary.owner[0]!=self.pid:
            # Preserve the stock owner guard for a ready selected episode.
            sample=self.vod["observed_episode"](raw,self.label,self.proof)
            if sample is not None:
                require(sample.owner[0]==self.pid,"VOD_RECORD_OWNER_MISMATCH")
            self.seen(1,"OWNER_NOT_READ")
            return False
        if summary.title!="TITLE_MATCH":
            self.seen(2,"SHOW_NOT_READ")
            return False
        if summary.status!="PLAYING":
            status={"BUFFERING":"SHOW_BUFFERING","ERROR":"SHOW_ERROR","PAUSED":"SHOW_PAUSED",
                    "STOPPED":"SHOW_STOPPED","CONNECTING":"SHOW_CONNECTING"}.get(summary.status,"NOT_PLAYING")
            self.seen(3,status)
            return False
        sample=self.vod["observed_episode"](raw,self.label,self.proof)
        if sample is None:
            why=T["reason"](raw,self.vod,self.proof,self.label,self.pid)
            self.seen(4,why)
            return False
        if self.anchor is None:
            self.anchor=(sample,when)
            self.seen(5,"ONE_PUBLICATION")
            return False
        first,stamp=self.anchor
        require((sample.owner,sample.record_tag)==(first.owner,first.record_tag),"VOD_RECORD_REPLACED")
        elapsed=when-stamp
        why=self.proof["publication_pair"](first,sample,elapsed)
        if why=="POSITION_ADVANCED":
            return True
        # A legitimate long publication gap may precede a return to normal
        # cadence. It is not evidence of playback. Once only, use that newer
        # observation as a new baseline and wait for a full, separate pair.
        if (why=="POSITION_PUBLICATION_INVALID" and not self.reanchored and
                first.speed==sample.speed and first.speed is not None and
                first.updated is not None and sample.updated is not None and
                first.position is not None and sample.position is not None):
            publisher_ms=sample.updated-first.updated
            position_ms=sample.position-first.position
            if (6000<publisher_ms<=12000 and abs(publisher_ms-round(elapsed*1000))<=1800 and
                    0<=position_ms<=publisher_ms*first.speed+1000):
                self.anchor=(sample,when)
                self.reanchored=True
                self.seen(6,"AWAITING_FRESH_PAIR_AFTER_GAP")
                return False
        code={
            "SAMPLE_TIME_INVALID":"UNPAIRED_SAMPLE_TIME",
            "POSITION_PUBLICATION_STALE":"STALE_PUBLICATION",
            "POSITION_PUBLICATION_INVALID":"INVALID_PUBLICATION",
            "POSITION_MOVED_BACK":"POSITION_NOT_FORWARD",
            "POSITION_PROGRESS_TOO_SMALL":"POSITION_NOT_FORWARD",
            "POSITION_JUMP_IMPLAUSIBLE":"POSITION_JUMP",
            "POSITION_RATE_CHANGED":"RATE_CHANGED",
        }.get(why,"PROGRESSION_UNWITNESSED")
        self.seen(6,code)
        return False

    def wait(self,tv,owner,request,clock):
        def pair():
            owner.verify(tv,"VOD_PLAY_OWNER_CHANGED")
            if not request():
                return False
            raw=tv["shell"]("dumpsys","media_session")
            owner.verify(tv,"VOD_PLAY_OWNER_CHANGED")
            return self.accept(raw,clock(),tv["require"])
        tv["wait"](pair,"VOD_EPISODE_NOT_ADVANCING",20)

    def reason(self):
        return self.best[1]


def exercise(tv,vod,proof,controls,writer,location,journal,released,mark,owns,deadline,*,comparison=False,visual=False):
    req=tv["require"];sh=tv["shell"]
    req(not(visual and comparison),"P04_RTMP_VISUAL_SCOPE")
    gate=journal.untouched_media_gate(vod["MEDIA"][0]) if comparison else None
    owner=input_catalog(tv,vod,location,journal,deadline,owns)
    inspect,key=vod["direct_detail"](tv,owner,controls)
    initial=tv["wait"](inspect,"P04_RTMP_DETAIL_NOT_READY",12)
    vod["prime_detail"](tv,initial,inspect,key,lambda _:None)
    if comparison:
        # Normal owned selected E01, no new input and no RTMP proof. A missing
        # HTTP comparison does not count for/against the later RTMP score.
        if deadline-time.monotonic()>=57:
            status=T["control"](tv,vod,proof,owner,journal,gate,deadline)
        else:
            status="HTTP_E01_NOT_RUN_BUDGET"
        print("P04_TRANSPORT_CONTROL",status,flush=True)
    label=vod["EPISODES"][STREAM_EP]
    vod["choose_dpad"]({**tv,"key":key},inspect,"episode",{label})
    before=writer.sample()
    req(before.phase=="PREPARED" and before.connections==("0A",) and before.frame==before.micros==0,
        "P04_RTMP_EARLY_ORIGIN_CONNECTION")
    issued=time.monotonic()
    req(issued+(39 if visual else 29)<=deadline,"P04_RTMP_ACTIVATION_BUDGET")
    key("DPAD_CENTER")
    mark(STEPS[0])
    connected=flowed=False
    def post_key_frames():
        nonlocal connected,flowed
        sample=writer.sample()
        connected=connected or (sample.when>issued and sample.connections==("01",))
        result=new_frames(before,sample,issued,time.monotonic())
        flowed=flowed or result
        return result
    if visual:
        active=VO["open_once"](tv,vod,proof,T,VISION,owner,controls,inspect,key,writer,post_key_frames,issued)
        req(VISION["read"](tv,vod,proof,T,owner,controls,writer,before,new_frames,issued,deadline,
                           owner_record=active) is True,"P04_RTMP_VISUAL_OWNED_NOT_WITNESSED")
        mark(VISUAL_STEPS[1])
        VO["first_back"](tv,vod,proof,T,VISION,owner,controls,inspect,key,writer,active,issued,deadline)
        sample=writer.sample()
        req(sample.connections==("01",) and sample.phase=="STREAMING" and
            sample.micros<=29_000_000 and time.monotonic()<min(issued+30,deadline-10),
            "P04_RTMP_VISUAL_SECOND_BACK_UNWITNESSED")
    else:
        observation=StockClockObservation(vod,proof,label,owner.pid)
        try:
            observation.wait(tv,owner,post_key_frames,time.monotonic)
        except tv["Stop"] as exc:
            if str(exc)!="VOD_EPISODE_NOT_ADVANCING":raise
            # Only fixed evidence from this owned local child. A wire-side frame
            # counter cannot substitute for advancing the stock player's clock.
            raise ValueError(observation.reason() if flowed else
                             "P04_RTMP_CONNECTED_FRAMES_UNWITNESSED" if connected else
                             "P04_RTMP_LOCAL_CONNECTION_UNWITNESSED") from None
        mark(STEPS[1])
        owner.verify(tv,"P04_RTMP_EXIT_WINDOW_CHANGED")
        view=tv["wait"](inspect,"P04_RTMP_EXIT_DETAIL_NOT_READY",4)
        req(inspect()==view and label in view.order and time.monotonic()-issued<27. and
            writer.sample().connections==("01",) and time.monotonic()+11<=deadline,"P04_RTMP_NORMAL_BACK_NOT_ADMITTED")
    key("BACK")
    stop_deadline=min(deadline,issued+35.8) if visual else deadline
    pairs=released["Pair"]();anchored=None
    def stopped():
        nonlocal anchored
        now=time.monotonic()
        if now>=stop_deadline or sh("pidof",APP,timeout=3)!=owner.pid:return False
        locations=tuple((k,w) for k in ("HomeActivity","VodActivity") if (w:=vod["current_window"](tv,k)) and w!=owner.window)
        if len(locations)!=1 or (anchored is not None and anchored!=locations):
            anchored=None;return pairs.observe("WINDOW_NOT_RETURNED",now,lambda _:True)
        anchored=locations
        session=released["session_status"](sh("dumpsys","media_session",timeout=4),int(owner.pid),proof["parse"])
        service=released["service_status"](sh("dumpsys","activity","services",released["COMPONENT"],timeout=4))
        place=tuple((k,vod["current_window"](tv,k)) for k,_ in anchored)
        ok=(place==anchored and sh("pidof",APP,timeout=3)==owner.pid and
            session==service=="RELEASED" and not writer.sample().connections and time.monotonic()<stop_deadline)
        return pairs.observe("RELEASED" if ok else "RELEASE_UNWITNESSED",time.monotonic(),
                             lambda _:writer.sample().connections!=())
    tv["wait"](stopped,"P04_RTMP_DID_NOT_RELEASE",9)
    return True
