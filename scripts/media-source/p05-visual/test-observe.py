from dataclasses import replace
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace as NS
from tempfile import TemporaryDirectory
import sys

HERE=Path(__file__).resolve().parent
O=run_path(str(HERE/"observe.py"))
P=run_path(str(HERE/"project.py"))
ref=Path(sys.argv[1]).resolve()
codec=O["load"](ref/"tv-ci-vod-codec.py",O["CODEC"])
assert O["CASE"] in O["load"](ref/"tv-ci-format-pair.py",O["FORMAT"])["EXPERIMENTS"]
asset=run_path(str(ref/"tv-ci-format-pin.py"))["load"](ref,"H264")
assert len(asset)==16654

def wire(body="P05_PAIR_PRIVATE;12600,12710,29400,29540",signal="WITNESSED",code=-1,rc=0):
    return NS(returncode=rc,stdout=f"INSTRUMENTATION_STATUS: probe={body}\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal={signal}\nINSTRUMENTATION_CODE: {code}\n")
good=O["packet"](wire())
assert type(good) is O["Pair"]
wires=[wire(rc=1),wire("P05_PAIR_PRIVATE;0,100,300,400"),wire("P05_PAIR_PRIVATE;12600,13901,29400,29540"),
       wire("P05_PAIR_PRIVATE;12600,12710,12710,29540"),wire("P05_PAIR_PRIVATE;12600,12710,39400,39540"),
       wire("PRIVATE_BODY"),wire(code=0),wire(signal="NO_MATCH"),wire("P05_PAIR_EARLY_UNWITNESSED","NO_MATCH",0),
       NS(returncode=0,stdout=wire().stdout+"raw-data\n"),NS(returncode=0,stdout=wire().stdout.replace("STATUS_CODE: 1","STATUS_CODE: 2")),
       NS(returncode=0,stdout=""),NS(returncode=0,stdout="x"*351)]
assert all(type(O["packet"](w)) is str for w in wires)
assert O["packet"](wires[8])=="P05_PAIR_EARLY_UNWITNESSED"
print("P05_FINITE_WIRE 14/14; partial/late/malformed never accepts")
pid=401
def media(ms,at,**kw):
    base=dict(owner=(pid,10142,0),record_tag="fixture",active=True,status="PLAYING",
              title="TITLE_MATCH",speed=1.,position=ms,updated=at)
    return NS(**(base|kw))
S=O["Sample"]
series=[S(12400,12420,5.1,media(6800,12100)),S(12800,12820,5.50,media(7100,12400)),
        S(29200,29220,21.90,media(23600,28900)),S(29700,29720,22.35,media(23900,29200))]
assert O["match"](good,series,pid,codec,owner_uid=10142)
assert not O["match"](good,series,pid,codec,owner_uid=10144)
bad=[
 (good,series[:3],pid),
 (good,series,pid+1),
 (good,[replace(s,watch=s.watch+999000.) for s in series[:2]]+series[2:],pid),
 (good,[replace(s,watch=90.) for s in series],pid),
 (good,[replace(series[0],upper=13000)]+series[1:],pid),
 (good,[replace(series[0],lower=9000,upper=9005)]+series[1:],pid),
 (good,[replace(series[0],item=media(6800,12100,status="PAUSED"))]+series[1:],pid),
 (good,series[:3]+[replace(series[3],item=media(23900,29200,record_tag="other"))],pid),
 (good,series[:2]+[replace(series[2],item=media(23600,28900,owner=(pid,10331,0)))]+series[3:],pid),
 (good,series[:3]+[replace(series[3],item=media(23900,29200,title="TITLE_OTHER"))],pid),
 (good,series[:2]+[replace(series[2],item=media(10,28900))]+series[3:],pid),
 (good,series[:3]+[replace(series[3],item=media(23900,28900))],pid),
 (good,[replace(series[0],item=media(15500,12100))]+series[1:],pid),
 (good,series[:3]+[replace(series[3],watch=40.0)],pid),
 (replace(good,first=14000,first_end=14110),series,pid),
 (replace(good,second=39300,second_end=39400),series,pid),
]
for i,((packet,ss,pp)) in enumerate(bad):
    assert not O["match"](packet,ss,pp,codec),i
post_shutter=series.copy()
post_shutter[1]=replace(series[1],item=media(7500,12800))
assert O["match"](good,post_shutter,pid,codec)
later_clock=[replace(s,watch=s.watch+900000.) for s in series]
assert O["match"](good,later_clock,pid,codec)
delta=7200000
q=O["Pair"](*(x+delta for x in (good.first,good.first_end,good.second,good.second_end)))
guest_shift=[replace(s,lower=s.lower+delta,upper=s.upper+delta,
                     item=NS(**(vars(s.item)|{"updated":s.item.updated+delta}))) for s in series]
assert O["match"](q,guest_shift,pid,codec)
print("P05_PHASE_BOOT_AND_HOST_CLOCK 21/21; both independent epoch shifts, late/wrong owner rejected")
with TemporaryDirectory(prefix="p05-stage-test-") as tmp:
    root=Path(tmp)
    src=root/"ref";src.mkdir()
    inputs={n:(ref/"helper"/n).read_bytes() for n in P["HELPER_TREE"]}
    for n,b in inputs.items():(src/n).write_bytes(b)
    dest=root/"out"
    (src/"UnusedLegacy.java").write_text("Not a P05 input")
    assert P["stage"](src,dest,scope=P["SCOPE"])==tuple(sorted(set(inputs)|{"P05Optical.java","P05Pair.java"}))
    assert all((src/n).read_bytes()==b for n,b in inputs.items())
    assert (dest/"FrameGrid.java").read_bytes()==inputs["FrameGrid.java"]
    assert (dest/"AndroidManifest.xml").read_bytes()==inputs["AndroidManifest.xml"]
    m=(dest/"WholeProof.java").read_text()
    assert m.count("P05Pair.MODE")==2 and "ownedVod(ui)" in m and "P05Optical.sample" in m and "window.getRoot()" in m
    for n,symlink,scope in (("wrong",False,"full"),("wrong-digest",False,P["SCOPE"]),("link",True,P["SCOPE"])):
        f=src/"FrameGrid.java"
        f.unlink()
        if symlink:f.symlink_to(ref/"helper/FrameGrid.java")
        else:f.write_bytes(inputs["FrameGrid.java"]+b" ")
        try:P["stage"](src,root/n,scope=scope)
        except ValueError:pass
        else:raise AssertionError(n)
        assert not (root/n).exists()
    (src/"FrameGrid.java").unlink()
    (src/"FrameGrid.java").write_bytes(inputs["FrameGrid.java"])
    try:P["stage"](src,dest,scope=P["SCOPE"])
    except ValueError:pass
    else:raise AssertionError("overwrite")
print("P05_ISOLATED_PROJECTION 5/5; pinned source, generic selection/symlink/digest/overwrite refused")
old=(ref/"tv-ci-media-helper.py").read_bytes()
new=P["builder_source"](old)
assert new.replace(',"P05Pair.java","P05Optical.java"','').encode()==old and 'MAX_HELPER=128*1024' in new
try:P["builder_source"](old+b" ")
except ValueError as e:assert str(e)=="P05_HELPER_BUILDER_PIN"
else:raise AssertionError("unsigned builder source pin")
print("P05_BUILD_RECIPE 2/2; private two-source extension only, preserves original manifest/cap/DEX/alignment recipe")


relay=O["load"](ref/"session-release.py",O["SESSION"])
def blank():
    return "\n".join((relay["PREFIX"],"","0 sessions listeners.",
              "Global priority session is null","User Records:","Record for full_user=0",
              *(x+("0 listener(s)" if x.endswith("added ") else "null") for x in relay["USER_FIELDS"]),
              "  Sessions Stack - have 0 sessions:",relay["AUDIO"]))
for mode,wanted in (("complete",True),("still-service",False),("short",False),("new-pid",False),("changed-window",False)):
    trace=[];t=[0.]
    def clock():return t[0]
    def sleep(v):t[0]+=v
    def window(tv,kind):
        return ("a" if mode!="changed-window" or not trace else "b") if kind=="HomeActivity" else None
    def sh(*args,**kw):
        trace.append(args)
        if args==("pidof",O["APP"]):return "999" if mode=="new-pid" else "401"
        if args==("dumpsys","media_session"):return "User Records:" if mode=="short" else blank()
        assert args==("dumpsys","activity","services",O["COMPONENT"])
        return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n "+(
            "* ServiceRecord{1 u0 "+O["COMPONENT"]+"}" if mode=="still-service" else "(nothing)")
    assert O["strict_release"]({"shell":sh},{"current_window":window},relay,401,2.,clock=clock,sleep=sleep) is wanted,mode
print("P05_EXACT_EXIT 5/5; same process/known Home, clear session and playback component twice")

from http.client import HTTPConnection
from urllib.parse import urlsplit
fmt=O["load"](ref/"tv-ci-format-pair.py",O["FORMAT"])
vod=run_path(str(ref/"tv-ci-vod.py"))
obs=run_path(str(ref/"tv-ci-format-start.py"))["Observation"]
def route(variant):
    reverse={}
    tx=[]
    def adb(*args,**kw):
        if args==("reverse","--list"):return "\n".join("guest "+p+" "+d for p,d in reverse.items())
        if args[:2]==("reverse","--no-rebind"):
            assert len(args)==4 and args[2]==args[3] and not reverse
            reverse[args[2]]=args[3];return ""
        if args[:2]==("reverse","--remove"):del reverse[args[2]];return ""
        raise AssertionError(args)
    with fmt["catalog"]({"require":O["need"],"adb":adb},vod,(ref/"P05-alternate.mp4").read_bytes(),asset,obs) as (origin,journal):
        port=urlsplit(origin).port
        def get(head=False,portion=None):
            c=HTTPConnection("127.0.0.1",port,timeout=3)
            try:
                c.request("HEAD" if head else "GET",vod["MEDIA"][1],headers={} if portion is None else {"Range":portion})
                resp=c.getresponse()
                piece=resp.read();tx.append((resp.status,piece));return piece
            finally:c.close()
        if variant!="early":journal.asset.arm()
        if variant=="head":
            assert get(True)==b""
        elif variant=="split":
            n=len(asset)//2
            assert get(portion=f"bytes=0-{n-1}")==asset[:n]
            for _ in range(100):
                if journal.asset.phase()=="FORMAT_PARTIAL_AUTHORED_BYTES":break
                __import__("time").sleep(.005)
            else:raise AssertionError("partial body unobserved")
            assert get(portion=f"bytes={n}-")==asset[n:]
        else:assert get()==asset
        target={"early":"FORMAT_WRONG_REQUEST_SCOPE","head":"FORMAT_NO_MEDIA_GET",
                "split":"FORMAT_ALL_AUTHORED_BYTES","fresh":"FORMAT_ALL_AUTHORED_BYTES"}[variant]
        for _ in range(100):
            if journal.asset.phase()==target:break
            __import__("time").sleep(.005)
        else:raise AssertionError((variant,journal.asset.phase()))
    assert not reverse
for mode in ("fresh","head","early","split"):route(mode)
print("P05_REAL_LOOPBACK_AUTHORED_BYTES 4/4 pinned H.264 HTTP full/range vs HEAD/early; fake adb only")

from unittest.mock import patch
def staged_run(mode):
    fakepin="a"*64
    helperpin="b"*64
    class Receipt:
        who={"attempt":"1","source":"c"*40}
        def load(self):
            return dict(identity=self.who,v=901,tests={O["ABI"]:dict(install="VERIFIED",
                apk_sha256=fakepin,cases={O["CASE"]:"STARTED"})},phase="ANDROID_READY")
    accepted=[];shell=[]
    def sh(*args,**kw):
        shell.append(args)
        if args[0]=="getprop":
            return {"ro.build.version.sdk":"30","ro.kernel.qemu":"1","ro.dalvik.vm.native.bridge":
                    "libndk_translation.so","sys.boot_completed":"1"}[args[1]]
        if args[:3]==("pm","list","packages"):
            return f"package:{args[-1]} uid:{10142 if args[-1]==O['APP'] else 10143}"
        if args[0]=="pm":return f'instrumentation:{O["INSTRUMENT"]} (target={O["HELPER"]})'
        if args[0]=="pidof":return "401"
        raise AssertionError(args)
    check_engine=lambda e,*_,**__:e=="MPV" and mode!="engine-fell-back"
    fmty={}
    def inner(tv,vod,proof,cc,eng,case,clip,controls,report,note,**opts):
        assert case==O["CASE"] and opts["version"]==901
        for step in O["STEPS"][:4]:
            report(step if mode!="early-stage-claim" else O["STEPS"][4])
        ready=NS(pid=401,view=None,sample=None)
        fmty["frames"](ready,cc,report,note)
        report("NORMAL_BACK_AND_RELEASE")
        return True
    # The production module is a private runpy dictionary. This fake
    # old journey's globals is the compatible injection point, not the CI.
    inner.__globals__["frames"]=None
    class Clone:
        __globals__=fmty
        def __call__(self,*args,**kwargs):return inner(*args,**kwargs)
    def load(path,pin):
        return {"tv-ci-format-pair.py":{"run":Clone()},"session-release.py":relay,
                "tv-ci-vod-codec.py":codec,"tv-ci-av1-engine-ab.py":{"active":check_engine}}[path.name]
    def verify(pin,kind):
        return (helperpin if mode!="wrong-helper" else "d"*64) if kind==O["HELPER"] else fakepin
    guard=O["run"].__globals__
    with patch.dict(guard,load=load,only_loopback=lambda:True,installed=verify,
                   sample_pair=lambda *a,**k:mode!="unwitnessed-frame",
                   strict_release=lambda *a,**k:mode!="unreleased-service"):
        try:
            actual=O["run"]({"REPORT":Receipt(),"shell":sh,"require":O["need"]},None,None,lambda *_:None,
                accepted.append,scope=O["SCOPE"] if mode!="other-scope" else "full",
                apk_sha=fakepin,helper_sha=helperpin,media_source=ref,base_mp4=b"fixture",
                deadline=__import__("time").monotonic()+(278 if mode=="low-budget" else 320),
                version=901,staged_same_job=True,verify_once_signed=True)
        except ValueError as e:actual=str(e)
    return actual,accepted,shell
for mode,wanted,mark in (("exact",True,7),("other-scope","P05_STOCK_SCOPE",0),("wrong-helper","P05_INSTALLED_IDENTITY",0),
                        ("low-budget","P05_STOCK_SCOPE",0),("early-stage-claim","P05_UNEXPECTED_PHASE",0),
                        ("unwitnessed-frame","P05_COMPOSITOR_UNWITNESSED",4),("engine-fell-back","P05_POST_CAPTURE_ENGINE_UNWITNESSED",4),
                        ("unreleased-service","P05_EXACT_PLAYER_RELEASE_UNWITNESSED",6)):
    answer,phases,shell=staged_run(mode)
    assert answer==wanted and phases==list(O["STEPS"][:mark]),(mode,answer,phases,wanted)
    if mode in ("other-scope","low-budget"):assert not shell
print("P05_SCOPED_FORMAT_ADAPTER 8/8; existing normal case only, no false terminal phase")

# Execute the real scoped transport/clock adapter against a scripted device,
# including actual concurrent onStart capture vs public session-only polling.
from threading import Lock,Event
from time import sleep as real_sleep
class FakeStop(Exception):pass
for mode,want in (("paired",True),("late_cut","P05_CAPTURE_LATE_OR_IDENTITY_CHANGED"),
                  ("capture_timeout","P05_CAPTURE_TOOL_UNWITNESSED"),
                  ("owner_changed","P05_CAPTURE_LATE_OR_IDENTITY_CHANGED"),
                  ("admission","P05_CAPTURE_ADMISSION_REFUSED"),
                  ("one_phase_only","P05_PAIR_LATE_UNWITNESSED")):
    ready=Event()
    lock=Lock()
    t=[10000]
    acts=[]
    steps=[0]
    def tick():
        with lock:return t[0]
    def now():return 999.+tick()/1000.
    def sleeper(duration):
        with lock:
            t[0]+=round(duration*1000)
            if t[0]>=29720:ready.set()
        real_sleep(.001)
    def shell(*args,**kw):
        assert args==("am","instrument","-w","-r","-e","mode",O["MODE"],O["INSTRUMENT"])
        assert kw=={"timeout":28,"check":False}
        acts.append("P05_SELF_TARGET_ONLY")
        if mode=="capture_timeout":raise FakeStop("ADB_SHELL_TIMEOUT")
        assert ready.wait(3.)
        if mode=="late_cut":
            with lock:t[0]+=31000
        if mode=="one_phase_only":return wire("P05_PAIR_LATE_UNWITNESSED","NO_MATCH",0)
        return wire()
    def ident():
        steps[0]+=1
        return mode!="owner_changed" or steps[0]<2
    def playing():
        with lock:
            t[0]+=10 # guest quantization during a real dumpsys publication sample
            at=t[0]-30
        return media(at-5900,at)
    io=NS(deadline=now()+(43 if mode=="admission" else 120),now=now,pid=pid,sample=playing,guest=tick,Stop=FakeStop)
    try:observed=O["sample_pair"](io,shell,codec,check_identity=ident,sleep=sleeper)
    except ValueError as exc:observed=str(exc)
    assert observed==want and acts==([] if mode=="admission" else ["P05_SELF_TARGET_ONLY"]),(mode,observed,acts)
print("P05_ONE_PRIVATE_CAPTURE_ACTOR 6/6 actual host launcher with fake ADB/session; no second instrumentation or late credit")
