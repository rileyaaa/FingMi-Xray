"""Real installer, owner-stamped envelope and receipt; isolated fake ADB only."""
from pathlib import Path
from types import SimpleNamespace
import ast, contextlib, hashlib, io, os, runpy, subprocess, tempfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
PROJECT=BASE.parents[1]
P=runpy.run_path(str(HERE/"hosted.py"))
D=P["import_stock"](BASE)
C=runpy.run_path(str(BASE/"tv-ci-receipt.py"))
R=runpy.run_path(str(BASE/"tv-emulator-test.py"))
TC=runpy.run_path(str(HERE/"test-companion.py"))
L=R["LANES"]
S=runpy.run_path(str(BASE/"tv-ci-local-sources-stage.py"))
APP,HELPER,P09=D["APP"],D["HELPER"],P["C"]["PKG"]
ABI,CASE,STEPS=P["ABI"],P["CASE"],P["STEPS"]
WHO={"run":"543215","attempt":"1","source":"b"*40,"job":"android-test"}
DATA={APP:b"PK\x03\x04only synthetic app",HELPER:b"PK\x03\x04 only synthetic test companion"}
PIN={k:hashlib.sha256(v).hexdigest() for k,v in DATA.items()}

def put(path,data):
    path.write_bytes(data)
    path.chmod(0o600)
def reject(call):
    try:call()
    except (ValueError,R["Stop"],OSError):return
    raise AssertionError("unexpected acceptance")

def setup(tmp):
    owned=S["scratch"](C,tmp,WHO)
    pair=owned/"pair";pair.mkdir(mode=0o700)
    put(pair/(ABI+".apk"),DATA[APP])
    put(pair/"signed-pair.json",C["canonical"]({"identity":WHO,"sha256":{ABI:PIN[APP]}}))
    put(pair/"media-helper.apk",DATA[HELPER])
    put(pair/"media-helper.json",C["canonical"]({"identity":WHO,"sha256":PIN[HELPER],"size":len(DATA[HELPER])}))
    unsigned=owned/"synthetic-input";unsigned.mkdir(mode=0o700)
    work=unsigned/"p09-controller";work.mkdir(mode=0o700)
    fake=work/"unsigned.apk"
    pin=TC["archive"](fake,resources=b"only an authored dummy table")
    seal=P["C"]["apk"](fake,pin)[1]
    trace=[]
    def sign(label,*cmd):
        trace.append(cmd)
        assert cmd[-1]==fake and cmd[3]=="sign"
        assert [cmd[cmd.index("--v"+str(v)+"-signing-enabled")+1] for v in range(1,5)]==["false","true","false","false"]
        put(cmd[-2],fake.read_bytes())
    def sig(p,c):assert c=="1"*64
    gate=SimpleNamespace(java=Path("/dummy/bin/java"),tools=Path("/dummy/sdk/build-tools"),call=sign,
                         verify_signature=sig,verify_alignment=lambda p:None)
    assert P["stage"](C,gate,unsigned,owned,WHO,PIN[APP],Path("/fake/key"),Path("/fake/cer"),"1"*64,(fake,pin,seal))==pin
    assert len(trace)==1
    pkg=owned/P["COMPANION_DIR"]/"helper.apk"
    assert pkg.read_bytes()==fake.read_bytes()
    sealed=P["staged"](C,pair,WHO,PIN[APP],BASE)
    assert sealed.digest==pin and len(sealed.stock.alt)==16654
    return pair,sealed

class Guest:
    def __init__(self,mode,sealed):
        self.mode=mode;self.live={};self.events=[];self.maps=[]
        self.fixed={**PIN,P09:sealed.digest};self.now=1000.
        self.uid={APP:10142,HELPER:10143,P09:10144}
        if mode=="preexisting":
            self.live[P09]="9"*64
    def clock(self):return self.now
    def shell(self,*a,timeout=20,check=True):
        self.events.append(a)
        p=a[-1]
        if a[:3]==("pm","list","packages"):
            return "package:"+p+(" uid:"+str(self.uid[p]) if "-U" in a else "") if p in self.live else ""
        if a[:2]==("pm","path"):
            return f"package:/data/app/~~fake/{p}/base.apk" if p in self.live else ""
        if a[:1]==("sha256sum",):return self.live[p.split("/")[-2]]+"  "+p
        if a==("dumpsys","package",APP):
            return f"  primaryCpuAbi={ABI if self.mode!='wrongabi' else 'armeabi-v7a'}\n  versionCode=593 minSdk=24\n  versionName=5.9.3"
        if a==("pm","list","instrumentation",HELPER):
            return f"instrumentation:{D['O']['INSTRUMENT']} (target={HELPER})"
        if a==("pm","list","instrumentation",P09):
            return f"instrumentation:{P['C']['COMPONENT']} (target={APP if self.mode=='wrongtarget' else P09})"
        if a[:3]==("am","start","-W"):return "Starting: Synthetic\nStatus: ok"
        if a[:4]==("am","instrument","-w","-r"):
            assert a[-2] in (P["C"]["MODES"]+("OWNED_FULLSCREEN","VOD_DETAIL"))
            return SimpleNamespace(returncode=0,stdout="bounded")
        raise AssertionError(a)
    def adb(self,*a,timeout=20,check=True):
        self.events.append(a)
        ret=lambda out="",rc=0:SimpleNamespace(returncode=rc,stdout=out)
        if a[0]=="install":
            p=P09 if Path(a[-1]).name=="helper.apk" else HELPER if a[1]=="-t" else APP
            assert p not in self.live and hashlib.sha256(Path(a[-1]).read_bytes()).hexdigest()==self.fixed[p]
            self.live[p]="f"*64 if self.mode=="wrongcompanionbytes" and p==P09 else self.fixed[p]
            if self.mode=="latecompanion" and p==P09:self.now=1949.
            return ret("Performing Streamed Install\nSuccess\n")
        if a[0]=="uninstall":
            p=a[1]
            assert self.live[p]==self.fixed[p]
            if self.mode=="badclean" and p==HELPER:return ret("Failure",1)
            del self.live[p];return ret("Success\n")
        if a==("reverse","--list"):return "\n".join("UsbFfs "+x+" "+y for x,y in self.maps)
        if a[:2]==("reverse","--no-rebind"):
            assert a[2:]==("tcp:34567","tcp:34567") and not self.maps
            self.maps=[a[2:]];return ret("34567\n")
        if a==("reverse","--remove","tcp:34567"):
            assert len(self.maps)==1
            self.maps=[];return ret()
        raise AssertionError(a)

def one(kind):
    with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp).resolve();pair,data=setup(t);g=Guest(kind,data)
        # Confirm the actual network guard remains the entry condition. This
        # test substitutes only network inventory since no AVD is launched.
        o=D["O"]["only_loopback"].__globals__
        real=o["socket"]
        o["socket"]=SimpleNamespace(if_nameindex=lambda: [(1,"lo")] if kind!="badnet" else [(1,"lo"),(2,"eth0")])
        receipt=C["Receipt"](t/"receipt",WHO)
        receipt.start(regression=True,p09_management=True)
        for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):receipt.advance(phase)
        seen=[]
        def run(tv,v,p,c,controls,signal,settings,storage,v06,*,version,apk_sha,mkv,deadline,emit,clock):
            seen.append(True)
            assert version==71 and apk_sha==PIN[APP] and tv["REPORT"] is receipt and len(mkv)==16654
            assert controls("OWNED_FULLSCREEN",timeout=2) is True
            assert signal("P09_MGMT_UI",timeout=2).stdout=="bounded"
            tv["adb"]("reverse","--no-rebind","tcp:34567","tcp:34567",timeout=5)
            for phase in STEPS[:2] if kind=="partial" else STEPS[1:] if kind=="badorder" else STEPS:
                emit(phase)
            if kind=="late":g.now=1960.
            return kind!="false-return"
        with contextlib.redirect_stdout(io.StringIO()) as log:
            try:
                action=lambda:P["batch"](C,{"parse_control_output":lambda *a:True},
                   R|{"shell":g.shell,"adb":g.adb},receipt,data.stock.apk,ABI,PIN[APP],data,BASE,
                   1900. if kind=="budget" else 2100.,clock=g.clock,play=run)
                if kind in ("badnet","preexisting"):reject(action)
                else:
                    result=action()
                    # A stage which completed before the cutoff isn't rejected merely because
                    # the bounded ownership cleanup consumed the remaining active time.
                    assert result==([] if kind in ("normal","late") else [CASE]),(kind,result,log.getvalue())
            finally:o["socket"]=real
        tail=receipt.load()["tests"][ABI]; passed=kind in ("normal","late")
        assert (tail["cases"].get(CASE)=="VERIFIED")==passed
        assert (STEPS[-1] in tail["proof"].get(CASE,[]))==passed
        assert not g.maps and set(g.live)=={"preexisting":{P09},"badclean":{HELPER},
                                           "wrongcompanionbytes":{P09}}.get(kind,set()),(kind,g.live)
        if kind in ("badnet","preexisting","budget"):
            assert not seen and all(i[0]!="install" for i in g.events)
        if kind in ("wrongabi","wrongcompanionbytes","wrongtarget","latecompanion"):
            assert not seen and all(i[:2]!=("am","instrument") for i in g.events)
        receipt.finish()
        view=receipt.export(t/"one","success")
        assert view["final"]==("VERIFIED_TV_ARM64_COMMENT_MANAGEMENT" if passed else "INCOMPLETE"),view
        count=set(i.name for i in (t/"one").iterdir())
        assert count=={"receipt.json"}
        size=(t/"one/receipt.json").stat().st_size
        assert size<=8192
        return size

def workflow():
    import yaml
    f=PROJECT/".github/workflows/fingmi593-tv-test.yml"
    d=yaml.safe_load(f.read_text())
    assert d["on"]=={"push":{"branches":["FingMi-Xray_5.9.3-clean"],"paths":[".ac/fingmi593-tv-test"]}}
    assert d["permissions"]=={"contents":"read"} and set(d["jobs"])=={"android-test"}
    steps=d["jobs"]["android-test"]["steps"]
    target=[]
    for step in steps:
        script=step.get("run","")
        if "comment-management" in script:
            subprocess.run(["bash","-n"],input=script,text=True,check=True,timeout=4)
            target.append(step["name"])
    assert len(target)==7,target
    baseline_path=os.environ.get("P09_COMPARE_ORIGINAL_WORKFLOW")
    baseline=yaml.safe_load(Path(baseline_path).read_text()) if baseline_path else d
    # This comparison is a local reviewer aid, not needed inside the live
    # job's independent P09 receipt/companion test selection.
    assert {k:v for k,v in d.items() if k!="jobs"}=={k:v for k,v in baseline.items() if k!="jobs"}
    original=baseline["jobs"]["android-test"]
    current=d["jobs"]["android-test"]
    assert {k:v for k,v in original.items() if k!="steps"}=={k:v for k,v in current.items() if k!="steps"}
    artifact=[x for x in steps if "upload-artifact@" in x.get("uses","")]
    assert len(artifact)==1 and artifact[0]["with"]["path"].endswith("/receipt.json")
    with tempfile.TemporaryDirectory() as tmp:
        t=Path(tmp); path=t/".ac"/"fingmi593-tv-test"
        path.parent.mkdir()
        mark=b"mode=full\nscope=tv-comment-management\nrun=20261221t023802z-01\n"
        path.write_bytes(mark)
        assert L["select_mode"](t)=="full" and L["tv_p09_management"](t) and L["tv_stock_with_helper_pack"](t)
        scope_outputs=t/"outputs"
        selector=next(x["run"] for x in steps if x.get("id")=="lane")
        selector=selector.replace("scripts/media-source/tv-ci-lane.py",str(BASE/"tv-ci-lane.py"))
        env={"PATH":os.environ["PATH"],"GITHUB_OUTPUT":str(scope_outputs),"GITHUB_RUN_ATTEMPT":"1"}
        subprocess.run(["bash","-c",selector],cwd=t,env=env,check=True,timeout=5,capture_output=True)
        assert scope_outputs.read_text().splitlines()==["local_sources=true","v04_prepare_first=true","mode=full"]
        env["GITHUB_RUN_ATTEMPT"]="2"
        assert subprocess.run(["bash","-c",selector],cwd=t,env=env,timeout=5,capture_output=True).returncode!=0
        for wrong in (mark+b"\n",mark.replace(b"mode=full",b"mode=synthetic-media"),mark.replace(b"z-01",b"z;priv"),mark.replace(b"\n",b"\r\n")):
            path.write_bytes(wrong)
            assert not L["tv_p09_management"](t)
        return len(target)

if __name__=="__main__":
    options=("normal","budget","preexisting","badnet","wrongabi","wrongcompanionbytes","wrongtarget",
             "latecompanion","partial","badorder","false-return","badclean","late")
    sizes=[one(kind) for kind in options]
    print(f"P09_ACTUAL_STOCK_TO_BOUNDED_RECEIPT {len(options)}/{len(options)}; JSON {sizes[0]} B; Android and signing substitutes")
    print("P09_EXISTING_WORKFLOW_SELECT_AND_BASH",workflow())
