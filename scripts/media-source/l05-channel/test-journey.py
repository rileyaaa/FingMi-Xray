"""Executable host positives/negatives; true loopback and FFmpeg, no actual Android calls."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
from runpy import run_path
import shutil
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
from urllib.parse import urlsplit

J=run_path(str(Path(__file__).with_name("journey.py")))
MK=J["FIX"]
P=J["PKG"]
MEDIA=J["MEDIA"]
F=J["FINISHED"]
FLAGS=J["ROW"]
R=run_path(str(Path(__file__).with_name("release_transcript.py")))


class Stop(Exception):pass
def need(value,code):
    if not value:raise Stop(code)
def response(text="",rc=0):
    return SimpleNamespace(stdout=text,returncode=rc)
def wait(p,code,seconds):
    # Run the actual evidence synchronously, while no fake expiry is
    # allowed to save a failure.
    threshold=time.monotonic()+min(1.35,seconds)
    while time.monotonic()<threshold:
        got=p()
        if got:return got
        time.sleep(.29)
    raise Stop(code)


def http(port,path,method="GET",range_=None):
    c=HTTPConnection("127.0.0.1",port,timeout=3)
    try:
        c.request(method,path,headers={} if range_ is None else {"Range":range_})
        r=c.getresponse()
        return r.status,r.read()
    finally:c.close()


def clips(path):
    return MK["generate"](path,shutil.which("ffmpeg"),shutil.which("ffprobe"))


def session(pid,title,start,tag="atlas",state=3):
    now=time.monotonic()
    pos=int(1000*(now-start))
    return R["dump"](R["record"](pid,title,state=state,pos=pos,updated=int(now*1000),tag=tag),
                     route=f"{P}/{tag} (userId=0)" if state==3 else "null")


class Fake:
    def __init__(self,kind,clips):
        self.kind=kind; self.clips=clips
        self.pid=501;self.cap=2
        self.token="abc";self.host=self.token;self.activity="HomeActivity";self.mode="FULL"
        self.source="PA";self.group="N";self.focus="VIDEO";self.sel="N"
        self.last={"PA":"N","PB":"B"};self.keep=set();self.stopped=True
        self.keys=[];self.result=[];self.port=0;self.link=False;self.fresh=False;self.begin=time.monotonic()
        self.ledger=[];self.canceled=False;self.media_exit_reads=0;self.serv_reads=0
    def owner(self):return self.pid,self.token,self.activity
    def download(self,path):
        c,data=http(self.port,path)
        assert c==200
        self.ledger.append(path)
        return data
    @contextmanager
    def mirror(self,port):
        assert not self.link
        self.link=True;self.port=port
        try:yield
        finally:self.link=False
    def configure(self,url,book,deadline):
        assert urlsplit(url).port==self.port and url.endswith("/catalog.json")
        x=json.loads(self.download("/catalog.json"))
        assert x["lives"][1]["url"].endswith("/provider-b.json")
        return self.owner()
    def enter(self,home,deadline):
        assert self.owner()==home
        at=time.monotonic()
        self.cap+=1;self.host=self.token=f"abc{self.cap:x}";self.activity="LiveActivity";self.mode="FULL"
        self.download("/provider-a.json" if self.source=="PA" else "/provider-b.json")
        chosen = self.last[self.source] if self.kind!="wrong_cold" or not self.fresh else "N"
        self.tune(chosen)
        self.keys.append("OWNED_LIVE_CARD")
        return at
    def cold(self,home,deadline):
        assert self.owner()==home and self.stopped
        self.fresh=True
        if self.kind!="retained_pid":self.pid+=1
        self.cap+=1;self.token=f"abc{self.cap:x}"
        return self.owner()
    def tune(self,k):
        assert self.download(MEDIA[k])==self.clips[k]
        self.sel=k;self.last[self.source]=k
        self.group={"N":"N","S":"S","A":"N","P":"S","B":"B","Q":"B"}[k]
        self.begin=time.monotonic();self.mode="FULL";self.stopped=False
    def rows(self):
        if self.group=="K":
            if self.source=="PB":return (() if "T" not in self.keep else ("T31",))
            return tuple(r for r,tag in (("T11","T"),("A12","A")) if tag in self.keep)
        return {"N":("T11","A12"),"S":("T21","S22"),"B":("T31","B32")}[self.group]
    def view(self):
        if self.mode=="DRAWER":
            rows=self.rows()
            flag=next((FLAGS[x] for x in rows if self.is_selected(x)),0)
            return J["View"]("DRAWER",self.focus,self.group,7 if self.source=="PA" else 9,
                             sum(FLAGS[x] for x in rows),flag)
        if self.mode=="RAIL":return J["View"]("RAIL",self.focus,"X",0,0,0)
        if self.mode=="SOURCE":return J["View"]("SOURCE",self.focus,"X",3,0,0)
        return J["View"]("FULL","VIDEO","X",0,0,0)
    def is_selected(self,row):
        wanted={"N":"T11","S":"T21","A":"A12","P":"S22","B":"T31","Q":"B32"}
        return self.sel is not None and wanted[self.sel]==row and getattr(self,"from_group",self.group)==self.group
    def play_row(self):
        prev={"T11":"N","T21":"S","A12":"A","S22":"P","T31":"B","B32":"Q"}[self.focus]
        group=self.group;row=self.focus
        self.tune("N" if self.kind=="wrong_twin" and prev=="S" and not self.fresh else prev)
        self.from_group=group
        self.prevrow=row
    def dispatch(self,key):
        self.keys.append(key)
        if self.mode=="FULL":
            if key=="BACK":
                self.activity="HomeActivity";self.cap+=1;self.token=f"abc{self.cap:x}"
                self.stopped=self.kind!="playing_after_back";self.media_exit_reads=0;self.serv_reads=0
            if key=="MENU":
                self.mode="RAIL";self.focus="CONFIG"
            if key=="DPAD_CENTER":
                self.mode="DRAWER";self.group=getattr(self,"from_group",self.group)
                if self.group=="K" and not self.rows():
                    self.focus="GK";return
                rows=self.rows()
                self.focus=next((x for x in rows if self.is_selected(x)),rows[0])
            return
        if self.mode=="DRAWER":
            if key=="BACK":self.mode="FULL";return
            if key=="DPAD_LEFT":self.focus="G"+self.group;return
            if self.focus.startswith("G"):
                if key=="DPAD_RIGHT":
                    self.focus=self.rows()[0];return
                order=("K","N","S") if self.source=="PA" else ("K","B")
                i=order.index(self.group)
                delta=1 if key=="DPAD_DOWN" else -1
                self.group=order[i+delta];self.focus="G"+self.group
                if self.kind=="premature_south" and self.group=="S":
                    self.download(MEDIA["S"])
                return
            if key in ("DPAD_DOWN","DPAD_UP"):
                rows=self.rows();i=rows.index(self.focus)
                self.focus=rows[i+(1 if key=="DPAD_DOWN" else -1)]
                return
            if key=="DPAD_CENTER":
                self.play_row();return
        if self.mode=="RAIL":
            if key=="DPAD_RIGHT":
                self.focus="HOME";return
            if key=="DPAD_CENTER":
                assert self.focus=="HOME"
                self.mode="SOURCE";self.token="d1a";self.focus=self.source
                return
        if self.mode=="SOURCE":
            if key in ("DPAD_DOWN","DPAD_UP"):
                self.focus="PB" if key=="DPAD_DOWN" else "PA";return
            if key=="DPAD_CENTER":
                self.source=self.focus
                self.token=self.host
                self.download("/provider-a.json" if self.source=="PA" else "/provider-b.json")
                self.tune(self.last[self.source])
                self.from_group=self.group
                return
        raise AssertionError((self.mode,key))
    def shell(self,*args,**kw):
        if args==("getprop","ro.kernel.qemu"):return "1"
        if args==("getprop","ro.build.version.sdk"):return "30"
        if args==("pidof",P):return str(self.pid)
        if args==("dumpsys","window"):
            return f"  mCurrentFocus=Window{{{self.token} u0 {P}/.ui.activity.{self.activity}}}"
        if args==("dumpsys","window","-a"):
            w=J["modal_token"].__globals__
            tag="Normal source window / no expected title"
            comp=P+"/.ui.activity.LiveActivity"
            def block(num,token,label):
                return (f"  Window #{num} Window{{{token} u0 {label}}}:\n"
                        "    mDisplayId=0 rootTaskId=12 mSession=fixture\n"
                        f"    mOwnerUid=10142 showForAllUsers=false package={P} appop=NONE\n"
                        f"    mActivityRecord=ActivityRecord{{aa u0 {comp} t37}}\n")
            return w["WMS_DISPLAYS"]+"\n"+f"  mCurrentFocus=Window{{{self.token} u0 {tag}}}\n"+w["WMS_TOKENS"]+"\n"+w["WMS_WINDOWS"]+"\n"+block(0,self.token,tag)+block(1,self.host,comp)+"  mTopFocusedDisplayId=0\n"
        if args==("dumpsys","media_session"):
            if self.activity=="HomeActivity":
                self.media_exit_reads+=1
                if self.kind=="truncated_exit":
                    raw=R["SHORT_ABSENT"]
                elif self.kind=="paused_exit":
                    raw=session(self.pid,J["TITLES"][self.sel],self.begin,state=2)
                elif self.kind=="inactive_exit":
                    raw=session(self.pid,J["TITLES"][self.sel],self.begin,state=1)
                elif self.kind=="stale_pid_exit":
                    raw=session(self.pid-1,J["TITLES"][self.sel],self.begin)
                elif self.kind=="playing_after_back":
                    raw=session(self.pid,J["TITLES"][self.sel],self.begin)
                elif self.kind=="foreign_complete":
                    raw=R["dump"](priority=R["record"](888,tag="other",pkg=R["FOREIGN"]),other_user=True)
                elif self.kind=="one_read_rc_failure" and self.media_exit_reads>1:
                    return response(R["dump"](),1)
                else:raw=R["dump"]()
                return response(raw) if kw.get("check") is False else raw
            return session(self.pid,J["TITLES"][self.sel],self.begin)
        if args==("dumpsys","activity","services",R["COMPONENT"]):
            assert kw["check"] is False and self.activity=="HomeActivity"
            self.serv_reads+=1
            if self.kind=="changed_home":self.token="dad"
            if self.kind=="late_exit_get" and self.serv_reads==2:self.download(MEDIA[self.sel])
            return response(R["OWN_SERVICE"] if self.kind=="service_retained" else R["NO_SERVICE"])
        if args[:3]==("input","dpad","keyevent"):
            self.dispatch(args[-1].removeprefix("KEYCODE_"))
            return response()
        if args[:2]==("am","instrument"):
            mode=args[args.index("mode")+1]
            if self.kind=="ambiguous_provider" and self.mode=="SOURCE":
                return response("INSTRUMENTATION_RESULT: l05=L05_1;SOURCE,PA,X,1,0,0\nINSTRUMENTATION_CODE: -1")
            if mode=="READ":
                return response(f"INSTRUMENTATION_RESULT: l05=L05_1;{self.view().wire()}\nINSTRUMENTATION_CODE: -1")
            assert mode in ("LONG","SELECT")
            if args[args.index("expect")+1]!=self.view().wire() or self.mode!="DRAWER":
                return response("INSTRUMENTATION_RESULT: l05=L05_UNWITNESSED\nINSTRUMENTATION_CODE: 0")
            if mode=="SELECT":
                assert self.focus in J["ROW"]
                self.dispatch("DPAD_CENTER")
                return response("INSTRUMENTATION_RESULT: l05=L05_SHORT_DISPATCHED\nINSTRUMENTATION_CODE: -1")
            assert self.focus in ("T11","T21","A12")
            self.keys.append("LONG_"+self.focus)
            mark="A" if self.focus=="A12" else "T"
            if mark in self.keep:
                self.keep.remove(mark)
                if self.kind=="delete_unrelated":self.keep.discard("A")
                self.canceled=True
                if self.group=="K":self.focus="A12" if self.rows() else "GK"
            else:
                self.keep.add(mark)
            return response("INSTRUMENTATION_RESULT: l05=L05_LONG_DISPATCHED\nINSTRUMENTATION_CODE: -1")
        raise AssertionError(args)
    def tv(self):return {"require":need,"wait":wait,"shell":self.shell,"Stop":Stop}
    def ops(self):return {"mirror":self.mirror,"configure_live":self.configure,
                          "enter_live":self.enter,"cold_stock_home":self.cold}


def run(clip,kind,fail,prior,frozen=None,*,tail=False,keep_only=False):
    f=Fake(kind,clip)
    try:
        send=time.monotonic()+J["ACTIVE"]+10
        assert J["run"](f.tv(),f.ops(),clip,f.result.append,abi="arm64-v8a",
                        verified=True,deadline=send,cleanup_deadline=send+J["RESERVE"]+2,tail=tail,keep_only=keep_only)
        assert fail is None
    except Stop as error:
        assert str(error)==fail,(kind,str(error),fail,f.keys,f.result)
    assert not f.link and tuple(f.result)==(F[4:4+prior] if keep_only else F[2:2+prior] if tail else F[:prior]),(kind,f.result)
    if frozen is not None:assert f.keys[-1]==frozen, (kind,f.keys)
    if fail is None:
        assert set(f.ledger)>=set(("/north.mp4","/south.mp4","/anchor.mp4","/other.mp4","/provider-a.json","/provider-b.json"))
        assert "A" in f.keep and "T" not in f.keep and f.canceled and f.pid==502
        assert f.last["PA"]=="S" and f.last["PB"]=="B" and f.stopped
    print("L05_FULL_HOST_CASE",kind,len(f.result),fail or "ALL_FINITE_STAGES")


with TemporaryDirectory(prefix="l05-media-") as temp:
    bodies=clips(Path(temp))
    no_scope=Fake("scope",bodies)
    ns=J["run"].__globals__
    original=ns["isolated_loopback"]
    ns["isolated_loopback"]=lambda:False
    try:
        end=time.monotonic()+740
        J["run"](no_scope.tv(),no_scope.ops(),bodies,no_scope.result.append,abi="arm64-v8a",
                 verified=True,deadline=end,cleanup_deadline=end+70)
        raise AssertionError("unisolated host ran")
    except Stop as denied:
        assert str(denied)=="L05_LOOPBACK_NAMESPACE_REQUIRED" and not no_scope.link
    ns["isolated_loopback"]=lambda:True
    run(bodies,"normal",None,8)
    run(bodies,"premature_south","L05_STATION_FETCHED_BEFORE_ACTIVATION",0,"DPAD_DOWN")
    run(bodies,"wrong_twin","L05_FRESH_MEDIA_AND_CLOCK_UNWITNESSED",0,"DPAD_CENTER")
    run(bodies,"retained_pid","L05_COLD_PID_NOT_NEW",3,"BACK")
    run(bodies,"wrong_cold","L05_FRESH_MEDIA_AND_CLOCK_UNWITNESSED",3,"OWNED_LIVE_CARD")
    run(bodies,"delete_unrelated","L05_KEEP_CANCEL_REMOVED_OTHER_STATION",4,"LONG_T11")
    run(bodies,"ambiguous_provider","L05_SOURCE_UNWITNESSED",5,"DPAD_CENTER")
    run(bodies,"playing_after_back","L05_EXIT_SESSION_PLAYING_PUBLISHED",2,"BACK")
    run(bodies,"truncated_exit","L05_EXIT_SESSION_DUMP_UNWITNESSED",2,"BACK")
    for kind,err in (("foreign_complete",None),("paused_exit","SESSION_PAUSED_RETAINED"),
                     ("inactive_exit","SESSION_INACTIVE_RETAINED"),("stale_pid_exit","SESSION_STALE_OWNER"),
                     ("service_retained","SERVICE_RETAINED"),("changed_home","L05_WINDOW_OR_PID_CHANGED"),
                     ("one_read_rc_failure","SESSION_DUMP_UNWITNESSED"),("late_exit_get","MEDIA_REQUEST_AFTER_ABSENCE")):
        verdict=None if err is None else err if err.startswith("L05_") else "L05_EXIT_"+err
        run(bodies,kind,verdict,6 if not err else 0,"BACK" if err else None,tail=True)
    print("L05_TAIL_TRUE_HTTP_FAKE_ANDROID 8/8; tail 6 only, mismatched release never enters warm path")
    for name,error,score,last in (
        ("normal",None,4,None),
        ("wrong_cold","L05_FRESH_MEDIA_AND_CLOCK_UNWITNESSED",0,"OWNED_LIVE_CARD"),
        ("retained_pid","L05_COLD_PID_NOT_NEW",0,"BACK"),
        ("delete_unrelated","L05_KEEP_CANCEL_REMOVED_OTHER_STATION",0,"LONG_T11"),
        ("ambiguous_provider","L05_SOURCE_UNWITNESSED",1,"DPAD_CENTER")):
        run(bodies,name,error,score,last,tail=True,keep_only=True)
    print("L05_KEEP_TRUE_HTTP_FAKE_ANDROID 5/5; only four unverified stages, prior warm/cold replay unscored")
    f=Fake("radio",bodies)
    with MK["serve"](bodies,f.mirror) as (origin,book):
        start=time.monotonic()
        assert http(f.port,"/north.mp4","HEAD")== (200,b"")
        assert not book.started("/north.mp4",start)
        guard={"/north.mp4":bodies["N"]}
        split=len(guard["/north.mp4"])//2
        assert http(f.port,"/north.mp4",range_=f"bytes=0-{split-1}")== (206,guard["/north.mp4"][:split])
        assert not book.whole("/north.mp4",start)
        assert http(f.port,"/north.mp4",range_=f"bytes={split}-")== (206,guard["/north.mp4"][split:])
        assert wait(lambda:book.whole("/north.mp4",start),"RANGE_COMPLETE",2)
        assert not book.whole("/north.mp4",time.monotonic())
        assert http(f.port,"/unused.mp4")[0]==404
    assert not f.link
    for abi,ok,budget in (("armeabi-v7a",True,740),("arm64-v8a",False,740),("arm64-v8a",True,500)):
        try:
            now=time.monotonic()+budget
            J["run"](f.tv(),f.ops(),bodies,f.result.append,abi=abi,verified=ok,deadline=now,cleanup_deadline=now+100)
            raise AssertionError("bad outer scope accepted")
        except Stop as error:assert str(error)=="L05_DISPOSABLE_SCOPE_OR_BUDGET"
    assert not f.link and not f.keys
    ns["isolated_loopback"]=original
bad=R["dump"]().replace("User Records:\n","User Records:\nUser Records:\n")
assert J["REL"]["session_status"](bad,501,J["PROOF"]["parse"])=="SESSION_DUMP_UNWITNESSED"
print("L05_HOST_REAL_HTTP_MEDIA 9 original journeys + range/early-body chronology + 4 rejected scopes; Android NOT_RUN")
