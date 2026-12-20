"""Real staging, package verification and bounded receipt path with a controlled fake ADB."""
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from dataclasses import replace

H=runpy.run_path(str(Path(__file__).resolve().with_name("hosted-timebar.py")))
ROOT=H["ROOT"]
R=runpy.run_path(str(ROOT/"tv-emulator-test.py"))
C=R["CI"]; L=R["LANES"]
K=H["trusted"](ROOT)
O=runpy.run_path(str(K["p05-visual/observe.py"]))
S=runpy.run_path(str(K["tv-ci-local-sources-stage.py"]))
ABI,CASE,APP,HELPER,STEPS=(H[n] for n in ("ABI","CASE","APP","HELPER","STEPS"))
WHO={"run":"75643","attempt":"1","source":"a"*40,"job":"android-test"}
DATA={APP:b"PK\x03\x04synthetic APK test data",HELPER:b"PK\x03\x04synthetic helper test data"}
SHA={k:hashlib.sha256(v).hexdigest() for k,v in DATA.items()}
PKG={APP:10451,HELPER:10452}
def put(p,data):
    p.write_bytes(data);p.chmod(0o600)
def stage(t):
    work=S["scratch"](C,t,WHO)
    p=work/"pair";p.mkdir(mode=0o700)
    put(p/(ABI+".apk"),DATA[APP]);put(p/"media-helper.apk",DATA[HELPER])
    put(p/"signed-pair.json",C["canonical"]({"identity":WHO,"sha256":{ABI:SHA[APP]}}))
    put(p/"media-helper.json",C["canonical"]({"identity":WHO,"sha256":SHA[HELPER],"size":len(DATA[HELPER])}))
    return p
def opened(t):
    q=C["Receipt"](t/"receipt",WHO);q.start(regression=True,p07_focused_timebar=True)
    assert q.load()["v"]==67
    for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):q.advance(phase)
    return q
def caught(fn):
    try:fn()
    except (ValueError,R["Stop"]):return True
    return False

class Device:
    def __init__(self,case):
        self.case=case;self.now=1000.;self.live={};self.rev=[];self.events=[];self.called=0
    def clock(self):return self.now
    def shell(self,*a,timeout=20,check=True):
        assert .25<=timeout<=20,a;self.events.append(a)
        if a[:6]==("pm","list","packages","-U","--user","0"):
            p=a[6];return f"package:{p} uid:{self.live[p][0]}" if p in self.live else ""
        if a==("pm","list","packages",APP):return f"package:{APP}" if APP in self.live else ""
        if a[:2]==("pm","path") and a[2] in self.live:return f"package:/data/app/~~test/{a[2]}/base.apk"
        if a[0]=="sha256sum":return self.live[a[1].split("/")[-2]][1]+"  "+a[1]
        if a==("dumpsys","package",APP):
            return f"  primaryCpuAbi={ABI if self.case!='wrong_abi' else 'armeabi-v7a'}\n  versionCode=593 minSdk=24\n  versionName=5.9.3"
        if a==("pm","list","instrumentation",HELPER):
            return f"instrumentation:{O['INSTRUMENT']} (target={APP if self.case=='wrong_target' else HELPER})"
        if a[:2]==("am","start"):
            assert a[-1]==R["HOME"];return "Status: ok"
        if a==("am","instrument","-w","-r","-e","mode","ENGINE_CHECK_EXO",O["INSTRUMENT"]):return NS(stdout="bounded",returncode=0)
        raise AssertionError(a)
    def adb(self,*a,timeout=20,check=True):
        assert .25<=timeout<=54,a;self.events.append(a)
        def result(out="",rc=0):return NS(stdout=out,returncode=rc)
        if a[:1]==("install",):
            p=HELPER if a[1]=="-t" else APP
            assert p not in self.live and Path(a[-1]).read_bytes()==DATA[p]
            self.live[p]=(PKG[p] if self.case!="shared_uid" else PKG[APP],SHA[p] if self.case!="helper_bytes" or p==APP else "2"*64)
            return result("Performing Streamed Install\nSuccess\n" if self.case!="bang" or p==APP else "alien\nSuccess\n")
        if a==("reverse","--list"):return "\n".join("(reverse) "+x+" "+y for x,y in self.rev)
        if a==("reverse","--no-rebind","tcp:34567","tcp:34567"):
            assert not self.rev and check is False
            self.rev.append((a[-1],a[-1]))
            if self.case=="late_map":self.now=1000.+H["BOOTSTRAP"]+H["ACTIVE"]+.1
            return result("34567\n")
        if a==("reverse","--remove","tcp:34567"):
            assert self.rev==[("tcp:34567","tcp:34567")] and check is False
            self.rev.clear();return result()
        if a[0]=="uninstall":
            assert a[1] in self.live and check is False
            if self.case=="cleanup_denied" and a[1]==HELPER:return result("Failure",1)
            self.live.pop(a[1]);return result("Success\n")
        raise AssertionError(a)
def simulate(case):
    with TemporaryDirectory(prefix="tv593-preview-v67-") as f:
        temp=Path(f).resolve()
        p=stage(temp);q=opened(temp);g=Device(case)
        data=H["staged"](C,p,WHO,SHA[APP],ROOT)
        run=R|{"shell":g.shell,"adb":g.adb}
        if case=="foreign":g.rev=[("tcp:31000","tcp:31000")]
        def journey(tv,vod,proof,controls,scope,clips,write,**kwargs):
            g.called+=1
            assert kwargs["identity"](scope) and clips[0].name=="synthetic-sidecar-intro.mp4" and clips[1].name=="dual-distinct-glyphs.mkv"
            if case=="forbidden":controls("GRID_DIAG_EARLY",timeout=3)
            assert controls("ENGINE_CHECK_EXO",timeout=3) is True
            tv["adb"]("reverse","--no-rebind","tcp:34567","tcp:34567",timeout=5)
            fill=STEPS[:2] if case=="partial" else STEPS[1:2] if case=="out_of_order" else STEPS
            for v in fill:write(v)
            return case not in ("false_return","partial")
        dst=1000.+(850 if case=="budget" else 1100)
        with redirect_stdout(io.StringIO()) as out:
            try:
                failed=H["batch"](C,{"parse_control_output":lambda mode,result:mode=="ENGINE_CHECK_EXO" and result.stdout=="bounded"},
                                   run,q,data.apk,ABI,SHA[APP],data,dst,media_root=ROOT,clock=g.clock,run=journey,
                                   isolated=lambda:case!="outside")
            except (ValueError,R["Stop"]):
                assert case in ("outside","foreign")
                failed=[CASE]
        assert (not failed)==(case=="normal"),(case,failed,out.getvalue())
        row=q.load()["tests"][ABI]
        assert (row["cases"].get(CASE)=="VERIFIED")== (case=="normal")
        assert (STEPS[-1] in row["proof"].get(CASE,()))==(case=="normal")
        if case in ("outside","budget","foreign"):
            assert not g.called and not any(e[0]=="install" for e in g.events)
        if case=="late_map":assert not g.rev
        if case=="foreign":assert g.rev==[("tcp:31000","tcp:31000")]
        if case in ("wrong_abi","wrong_target","shared_uid","helper_bytes","bang"):
            assert g.called==0
        q.finish()
        result=q.export(temp/"export","success")
        assert result["final"]==("VERIFIED_TV_FOCUSED_TIMEBAR" if case=="normal" else "INCOMPLETE")
        files=list((temp/"export").iterdir())
        assert len(files)==1 and files[0].name=="receipt.json" and files[0].stat().st_size<=8192
        if case=="normal":
            assert tuple(row["proof"][CASE])==STEPS and not g.rev and not g.live
            assert q.export(temp/"cancelled","cancelled")["final"]=="INCOMPLETE"
            return files[0].stat().st_size
scenarios=("normal","outside","budget","foreign","wrong_abi","wrong_target","shared_uid","helper_bytes","bang",
           "forbidden","partial","out_of_order","false_return","late_map","cleanup_denied")
size=simulate("normal")
for case in scenarios[1:]:simulate(case)
print(f"P07_TIMEBAR_STOCK_TO_SMALL_RECEIPT {len(scenarios)}/{len(scenarios)}; real package_info and v67 receipt over fake ADB; only {size} B")
with TemporaryDirectory(prefix="tv593-preview-scope-") as f:
    t=Path(f).resolve();p=stage(t)
    assert caught(lambda:H["staged"](C,p,WHO,"9"*64,ROOT))
    assert caught(lambda:H["staged"](C,p,WHO|{"attempt":"2"},SHA[APP],ROOT))
    marker=t/".ac"/"fingmi593-tv-test"
    marker.parent.mkdir()
    valid=b"mode=full\nscope=tv-focused-timebar\nrun=20261220t123456z-01\n"
    marker.write_bytes(valid)
    assert L["select_mode"](t)=="full" and L["tv_focused_timebar"](t) and L["tv_stock_with_helper_pack"](t)
    for invalid in (valid+b"\n",valid.replace(b"full",b"dependencies"),valid.replace(b"z-01",b"z-00"),
                     valid.replace(b"\n",b"\r\n"),valid.replace(b"scope=tv-",b"scope=tv- -")):
        marker.write_bytes(invalid)
        assert not L["tv_focused_timebar"](t) and caught(lambda:L["select_mode"](t))
    marker.write_bytes(valid.replace(b"tv-focused-timebar",b"tv-subtitle-offset"))
    assert L["select_mode"](t)=="full" and not L["tv_focused_timebar"](t)
print("P07_TIMEBAR_STAGED_AND_MARKER 9 exact source/scope checks; old offset separate")


# Exercise the actual stock admission and normal P07 journey from the signed-
# pair dispatch using fake package I/O and a real H.264 request on loopback.
# The existing VOD suite tests listing/edit/confirm before the detail handoff.
from contextlib import closing
import http.client
import socket
from urllib.parse import urlsplit
from unittest.mock import patch

P=runpy.run_path(str(Path(__file__).with_name("test-stock-timebar-driver.py")))
V=P["V"]
Q=H["R"]
parse=runpy.run_path(str(ROOT/"tv-ci-media.py"))["parse_control_output"]
BOX=("10,10,1100,220/20,410,1200,510/20,520,1200,575/80,525,200,560/"
     "210,525,330,560/30,430,210,490/220,430,400,490/410,430,590,490")
FRAMES=("video,O,20,40,900,300","flag,O,30,350,350,390","episode,E1,30,430,210,490",
        "episode,E2,220,430,400,490","episode,E3,410,430,590,490")
ENTERS=("DPAD_DOWN","DPAD_DOWN","DPAD_RIGHT","DPAD_RIGHT","DPAD_CENTER","DPAD_CENTER")
LOCK=(ROOT/"p07-focused"/"timebar-stock.mp4").read_bytes()

def wire(tag):
    return NS(returncode=0,stdout=f"INSTRUMENTATION_STATUS: probe={tag}\nINSTRUMENTATION_STATUS_CODE: 1\n"
              "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")

class JourneyDevice(Device):
    def __init__(self,case):
        super().__init__(case)
        self.tv=P["Fake"](case if case in ("cancel seek","no seek") else None)
        self.keys=[];self.origin=None;self.download=None;self.active_reads=0;self.focus=0;self.set_clock=0
    def clock(self):return self.tv.clock()
    def adb(self,*args,timeout=20,check=True):
        if args[:2]==("reverse","--no-rebind"):
            assert not self.rev and args[2]==args[3] and args[2].startswith("tcp:")
            self.rev=[(args[2],args[3])]
            return NS(stdout=args[2][4:]+"\n",returncode=0)
        if args[:2]==("reverse","--remove"):
            assert self.rev==[(args[2],args[2])]
            self.rev.clear()
            return NS(stdout="",returncode=0)
        if args[0]=="install" and args[1]!="-t":
            self.live[APP]=(10297,SHA[APP])
            return NS(stdout="Performing Streamed Install\nSuccess\n",returncode=0)
        return super().adb(*args,timeout=timeout,check=check)
    def read(self,path):
        assert self.rev==[(f"tcp:{self.origin}",)*2]
        with closing(http.client.HTTPConnection("127.0.0.1",self.origin,timeout=2)) as c:
            c.request("GET",path)
            r=c.getresponse()
            raw=r.read(32770)
            assert r.status==200 and len(raw)==int(r.getheader("Content-Length"))
            return raw
    def stock_catalog(self,tv,origin,journal,report):
        assert urlsplit(origin).hostname=="127.0.0.1"
        self.origin=urlsplit(origin).port
        for path in (V["CONFIG"],V["API"],V["API"]+"?ac=detail&ids=atlas-series"):
            assert self.read(path)
        return V["DetailOwner"]("461",P["token"])
    def shell(self,*args,timeout=20,check=True):
        if args[0]=="getprop":
            self.set_clock+=1
            return ("28" if self.case=="api28" else "30") if args[1]=="ro.build.version.sdk" else "1"
        if args[:3]==("input","dpad","keyevent") and len(self.keys)<len(ENTERS):
            key=args[3].removeprefix("KEYCODE_")
            assert key==ENTERS[len(self.keys)] and check is False
            self.keys.append(key)
            if len(self.keys)<=4:self.focus+=1
            elif len(self.keys)==5:self.download=self.read(V["MEDIA"][2])
            return NS(returncode=0,stdout="")
        if args[:3]==("input","dpad","keyevent") and args[3]=="KEYCODE_BACK":
            self.tv.key("BACK")
            return NS(returncode=0,stdout="")
        if args==("dumpsys","media_session") and self.tv.back==2:
            self.tv.now+=.45
            return ("MEDIA SESSION SERVICE (dumpsys media_session)\n\n0 sessions listeners.\n"
                    "Global priority session is null\nUser Records:\nRecord for full_user=0\n"
                    "  Volume key long-press listener: null\n  Volume key long-press listener package: null\n"
                    "  Media key listener: null\n  Media key listener package: null\n"
                    "  OnMediaKeyEventDispatchedListener: added 0 listener(s)\n"
                    "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)\n"
                    "  Last MediaButtonReceiver: null\n  Media button session is null\n"
                    "  Sessions Stack - have 0 sessions:\nAudio playback (lastly played comes first)\n")
        if args[:3]==("dumpsys","activity","services") and self.tv.back==2:
            return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n(nothing)"
        if args[:4]==("am","instrument","-w","-r"):
            cmd=args[6]
            if cmd=="VOD_DETAIL":return wire(f"VOD_DETAIL_READY;42;123;R;{FRAMES[self.focus]};{BOX}")
            if cmd=="OWNED_FULLSCREEN":
                assert tuple(self.keys)==ENTERS
                return wire("OWNED_FULLSCREEN_READY") if not self.tv.rail else NS(returncode=1,stdout="")
            if cmd=="ENGINE_CHECK_EXO":
                return wire("ENGINE_REMOTE_WITNESSED") if self.case!="wrong_exo" else NS(returncode=1,stdout="")
        if args in (("dumpsys","window"),("dumpsys","media_session"),("pidof",APP)) or args[0] in ("input","am") and args[1]!="start":
            return self.tv.shell(*args,timeout=timeout,check=check)
        return super().shell(*args,timeout=timeout,check=check)

def stock(case,expected,phase_count):
    with TemporaryDirectory(prefix="tv593-p07-real-entry-") as f:
        t=Path(f).resolve();pair=stage(t);q=opened(t);d=JourneyDevice(case)
        data=H["staged"](C,pair,WHO,SHA[APP],ROOT)
        runner=R|{"shell":d.shell,"adb":d.adb}
        def go(tv,vod,proof,controls,scope,clips,mark,**kw):
            # Preserve exact owner, detail, fixture, opens, advance, guards and
            # real final cleanup; only the already separately tested setup UI
            # is replaced by type-1 loopback document fetch at the fake devices.
            return Q["run"](tv,vod|{"show_catalog":d.stock_catalog},proof,controls,scope,clips,mark,
                            **(kw|{"sleep":d.tv.sleep}))
        out=io.StringIO()
        ifaces=[(1,"lo"),(2,"eth0")] if case=="inner_network" else [(1,"lo")]
        with patch.object(socket,"if_nameindex",return_value=ifaces),redirect_stdout(out):
            failed=H["batch"](C,{"parse_control_output":parse},runner,q,data.apk,ABI,SHA[APP],data,1500.,
                              media_root=ROOT,clock=d.clock,run=go,isolated=lambda:True)
        assert not d.live and not d.rev
        assert len(q.load()["tests"][ABI]["proof"].get(CASE,()))==phase_count,(case,out.getvalue())
        assert expected in out.getvalue().split(),(case,out.getvalue())
        assert (not failed)==(case=="normal")
        if case=="inner_network":assert not d.set_clock and not d.keys
        if case=="api28":assert d.set_clock==1 and not d.keys
        if phase_count>=1 or case=="wrong_exo":assert tuple(d.keys)==ENTERS and d.download==LOCK

for case,expected,n in (("normal","P07_TIMEBAR_PREVIEW_CANCEL_AND_SEEK_VERIFIED",4),
    ("cancel seek","P07_CANCEL_DID_NOT_HOLD_POINT",1),("no seek","P07_SEEK_AND_RESUME_CLOCK_UNWITNESSED",2),
    ("inner_network","P07_SCOPE_NOT_RUN",0),("api28","P07_API30_NOT_RUN",0),
    ("wrong_exo","P07_REAL_STOCK_EXO_UNWITNESSED",0)):
    stock(case,expected,n)
print("P07_ACTUAL_STOCK_TO_STOCK_RECEIPT 6/6 real local HTTP/fixed MP4 and real entry/driver/parsers; fake Android only")
