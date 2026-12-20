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
