"""Real staging, package verification and bounded receipt path with a controlled fake ADB."""
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
from dataclasses import replace

H=runpy.run_path(str(Path(__file__).resolve().with_name("hosted.py")))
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
    q=C["Receipt"](t/"receipt",WHO);q.start(regression=True,p08_dual_tracks=True)
    assert q.load()["v"]==66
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
            if self.case=="late_map":self.now=1805.1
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
    with TemporaryDirectory(prefix="tv593-dual-v66-") as f:
        temp=Path(f).resolve()
        p=stage(temp);q=opened(temp);g=Device(case)
        data=H["staged"](C,p,WHO,SHA[APP],ROOT)
        run=R|{"shell":g.shell,"adb":g.adb}
        if case=="foreign":g.rev=[("tcp:31000","tcp:31000")]
        def journey(tv,vod,proof,codec,controls,scope,base,write,**kwargs):
            g.called+=1
            assert kwargs["identity"](scope) and base.name=="synthetic-sidecar-intro.mp4"
            if case=="forbidden":controls("GRID_DIAG_EARLY",timeout=3)
            assert controls("ENGINE_CHECK_EXO",timeout=3) is True
            tv["adb"]("reverse","--no-rebind","tcp:34567","tcp:34567",timeout=5)
            fill=STEPS[:2] if case=="partial" else STEPS[1:2] if case=="out_of_order" else STEPS
            for v in fill:write(v)
            return case not in ("false_return","partial")
        dst=1000.+(890 if case=="budget" else 1100)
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
        assert result["final"]==("VERIFIED_TV_EMBEDDED_DUAL_SUBTITLES" if case=="normal" else "INCOMPLETE")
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
print(f"P08_DUAL_STOCK_TO_SMALL_RECEIPT {len(scenarios)}/{len(scenarios)}; real package_info and v66 receipt over fake ADB; only {size} B")
with TemporaryDirectory(prefix="tv593-dual-scope-") as f:
    t=Path(f).resolve();p=stage(t)
    assert caught(lambda:H["staged"](C,p,WHO,"9"*64,ROOT))
    assert caught(lambda:H["staged"](C,p,WHO|{"attempt":"2"},SHA[APP],ROOT))
    marker=t/".ac"/"fingmi593-tv-test"
    marker.parent.mkdir()
    valid=b"mode=full\nscope=tv-dual-subtitles\nrun=20261220t123456z-01\n"
    marker.write_bytes(valid)
    assert L["select_mode"](t)=="full" and L["tv_dual_subtitles"](t) and L["tv_stock_with_helper_pack"](t)
    for invalid in (valid+b"\n",valid.replace(b"full",b"dependencies"),valid.replace(b"z-01",b"z-00"),
                     valid.replace(b"\n",b"\r\n"),valid.replace(b"scope=tv-",b"scope=tv- -")):
        marker.write_bytes(invalid)
        assert not L["tv_dual_subtitles"](t) and caught(lambda:L["select_mode"](t))
    marker.write_bytes(valid.replace(b"tv-dual-subtitles",b"tv-subtitle-offset"))
    assert L["select_mode"](t)=="full" and not L["tv_dual_subtitles"](t)
print("P08_DUAL_STAGED_AND_MARKER 9 exact source/scope checks; old offset separate")

# This is the real stock entry (not the substituted journey above). Run its
# independent admission, exact pinned server, real detail/MediaSession parsers
# and focus progression through a fake Android. Stop before subtitle controls.
from contextlib import closing
import http.client
import socket
from urllib.parse import urlsplit
from unittest.mock import patch

M=runpy.run_path(str(ROOT/"tv-ci-media.py"))
V=runpy.run_path(str(K["tv-ci-vod.py"]))
STOCK=H["R"]["run"]
PID="3141"
BOX=("10,10,1100,220/20,410,1200,510/20,520,1200,575/"
     "80,525,200,560/210,525,330,560/30,430,210,490/"
     "220,430,400,490/410,430,590,490")
FOCUS=("video,O,20,40,900,300","flag,O,30,350,350,390",
       "episode,E1,30,430,210,490","episode,E2,220,430,400,490")
KEYS=("DPAD_DOWN","DPAD_DOWN","DPAD_RIGHT","DPAD_CENTER","DPAD_CENTER")
END="DUAL_DIALOG_OWNER_UNWITNESSED"
VLOCK=(ROOT/"p08-dual"/"dual-distinct-glyphs.mkv").read_bytes()

def packet(probe):
    return NS(returncode=0,stdout=f"INSTRUMENTATION_STATUS: probe={probe}\n"
              "INSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\n"
              "INSTRUMENTATION_CODE: -1\n")

class EntryDevice(Device):
    def __init__(self,case):
        super().__init__(case)
        self.owns=0
        self.keys=[]
        self.guest_started=False
        self.body=None
        self.fixture_port=None
        self.reached_remote=False
    def read(self,path):
        assert self.fixture_port is not None and len(self.rev)==1
        with closing(http.client.HTTPConnection("127.0.0.1",self.fixture_port,timeout=2)) as conn:
            conn.request("GET",path)
            r=conn.getresponse()
            raw=r.read(32770)
            assert r.status==200 and int(r.getheader("Content-Length"))==len(raw)
            return raw
    def adb(self,*a,timeout=20,check=True):
        if a[:2]==("reverse","--no-rebind"):
            assert self.rev==[] and a[2]==a[3] and a[2].startswith("tcp:")
            self.rev=[(a[2],a[3])]
            return NS(returncode=0,stdout=a[2].split(":")[1]+"\n")
        if a[:2]==("reverse","--remove"):
            assert self.rev==[(a[2],a[2])]
            self.rev.clear()
            return NS(returncode=0,stdout="")
        return super().adb(*a,timeout=timeout,check=check)
    def shell(self,*a,timeout=20,check=True):
        self.now+=.002
        if a[0]=="sha256sum" and APP in a[1]:
            self.owns+=1
            if self.case=="entry_pin" and self.owns==3:return "3"*64+"  "+a[1]
        if a[0]=="getprop":
            self.guest_started=True
            assert a[1] in ("ro.build.version.sdk","ro.kernel.qemu")
            return ("28" if self.case=="entry_api28" else "30") if a[1].endswith(".sdk") else "1"
        if a==("pidof",APP):return PID
        if a==("dumpsys","window"):
            return f"mCurrentFocus=Window{{12ea u0 {APP}/.ui.activity.VideoActivity}}"
        if a==("dumpsys","media_session"):
            label=V["EPISODES"][0 if self.case=="entry_other_title" else 1]
            return (f"MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:\n"
                    f"    AtlasOwned {APP}/AtlasOwned (userId=0)\n"
                    f"      ownerPid={PID}, ownerUid={PKG[APP]}, userId=0\n"
                    f"      package={APP}\n      active=true\n"
                    f"      state=PlaybackState {{state=PLAYING(3), position=24000, speed=1.0, updated=92401}}\n"
                    f"      metadata: description={V['SHOW']}, {label}, null\n")
        if a[:3]==("input","dpad","keyevent"):
            name=a[3].removeprefix("KEYCODE_")
            assert name==KEYS[len(self.keys)] and check is False
            self.keys.append(name)
            if len(self.keys)==4:self.body=self.read(V["MEDIA"][1])
            return NS(returncode=0,stdout="")
        if a[:5]==("am","instrument","-w","-r","-e"):
            assert a[5]=="mode" and a[7]==O["INSTRUMENT"] and check is False
            mode=a[6]
            if mode=="VOD_DETAIL":
                return packet(f"VOD_DETAIL_READY;79;123;R;{FOCUS[min(3,len(self.keys))]};{BOX}")
            if mode=="OWNED_FULLSCREEN":
                assert tuple(self.keys)==KEYS
                return packet("OWNED_FULLSCREEN_READY")
            if mode=="ENGINE_CHECK_EXO":
                return NS(returncode=1,stdout="") if self.case=="entry_wrong_exo" else packet("ENGINE_REMOTE_WITNESSED")
        return super().shell(*a,timeout=timeout,check=check)
    def catalog_entry(self,tv,origin,journal,report):
        assert urlsplit(origin).hostname=="127.0.0.1"
        self.fixture_port=urlsplit(origin).port
        for path in (V["CONFIG"],V["API"],V["API"]+"?ac=detail&ids=atlas-series"):
            assert self.read(path)
        return V["DetailOwner"](PID,"12ea")
    def remote(self,*args,**kwargs):
        assert self.body==VLOCK and kwargs["popup_playing"]() is True
        self.reached_remote=True
        raise ValueError(END)

def real_entry(case,expected,keys,remote=False,legacy=False):
    with TemporaryDirectory(prefix="tv593-dual-real-entry-") as f:
        t=Path(f).resolve(); pair=stage(t); q=opened(t); device=EntryDevice(case)
        data=H["staged"](C,pair,WHO,SHA[APP],ROOT)
        runner=R|{"shell":device.shell,"adb":device.adb}
        def probe(tv,vod,proof,codec,controls,scope,base,report,**kw):
            if legacy: # Old double runpy: equal fields, different nominal type.
                old_scope=runpy.run_path(str(ROOT/"p08-dual"/"dual-case.py"))["Scope"]
                scope=old_scope(**vars(scope))
            return STOCK(tv,vod|{"show_catalog":device.catalog_entry},proof,codec,controls,scope,base,report,
                         **(kw|{"remote_ctor":device.remote,
                                "sleep":lambda s:setattr(device,"now",device.now+max(.1,s))}))
        out=io.StringIO()
        ifaces=[(1,"lo"),(2,"eth0")] if case=="entry_outside" else [(1,"lo")]
        with patch.object(socket,"if_nameindex",return_value=ifaces),redirect_stdout(out):
            result=H["batch"](C,M,runner,q,data.apk,ABI,SHA[APP],data,2100.,media_root=ROOT,clock=device.clock,
                              run=probe,isolated=lambda:True)
        assert result==[CASE] and not device.live and not device.rev
        assert expected in out.getvalue().split(),(case,out.getvalue())
        assert tuple(device.keys)==keys and device.reached_remote==remote
        assert not q.load()["tests"][ABI]["proof"]
        assert (device.body==VLOCK)==("DPAD_CENTER" in keys)
        if case in ("entry_outside","entry_pin") or legacy:assert not device.guest_started

real_entry("entry_valid",END,KEYS,True)
real_entry("entry_legacy","DUAL_STOCK_SCOPE_NOT_RUN",(),legacy=True)
real_entry("entry_outside","DUAL_STOCK_SCOPE_NOT_RUN",())
real_entry("entry_pin","DUAL_STOCK_RUNTIME_PIN",())
real_entry("entry_api28","DUAL_ANDROID11_NOT_RUN",())
real_entry("entry_other_title","DUAL_COMPLETE_NEW_H264_EPISODE_UNWITNESSED",KEYS[:4])
real_entry("entry_wrong_exo","DUAL_ACTUAL_EXO_NOT_WITNESSED",KEYS)
print("P08_DUAL_ACTUAL_ENTRY 7/7: real admission, MKV HTTP, stock parsers; fake Android only, zero subtitle passes")
