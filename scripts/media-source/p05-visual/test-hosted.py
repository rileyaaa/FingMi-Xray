"""Execute the v64 receipt, staging and stock package path with an ADB double."""
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
H=run_path(str(HERE/"hosted.py"))
O,ST=H["O"],H["ST"]
C=run_path(str(ROOT/"tv-ci-receipt.py"))
L=run_path(str(ROOT/"tv-ci-lane.py"))
R=run_path(str(ROOT/"tv-emulator-test.py"))
ABI,CASE,APP,HELPER,STEPS=(H[k] for k in ("ABI","CASE","APP","HELPER","STEPS"))
WHO={"run":"54321","attempt":"1","source":"a"*40,"job":"android-test"}
PKG={APP:10142,HELPER:10143}
DATA={APP:b"PK\x03\x04stock fixture, not an actual APK",HELPER:b"PK\x03\x04helper fixture, not an actual APK"}
PIN={p:hashlib.sha256(v).hexdigest() for p,v in DATA.items()}

def put(path,data):
    path.write_bytes(data)
    path.chmod(0o600)

def rejected(action,code):
    try:action()
    except (ValueError,R["Stop"]) as e:assert str(e)==code,(str(e),code)
    else:raise AssertionError(code)

def stage(temp):
    work=ST["scratch"](C,temp,WHO)
    pair=work/"pair"
    pair.mkdir(mode=0o700)
    put(pair/(ABI+".apk"),DATA[APP])
    put(pair/"media-helper.apk",DATA[HELPER])
    put(pair/"signed-pair.json",C["canonical"]({"identity":WHO,"sha256":{ABI:PIN[APP]}}))
    put(pair/"media-helper.json",C["canonical"]({"identity":WHO,"sha256":PIN[HELPER],"size":len(DATA[HELPER])}))
    return pair

def report(temp):
    r=C["Receipt"](temp/"receipt",WHO)
    r.start(regression=True,p05_owned_visual=True)
    for k in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(k)
    return r

class Guest:
    def __init__(self,kind):
        self.kind=kind
        self.live={}
        self.maps=[]
        self.events=[]
        self.now=1000.

    def clock(self):return self.now

    def shell(self,*arg,timeout=20,check=True):
        assert .25<=timeout<=20 or arg[:3]==("am","install","--no-incremental"),arg
        self.events.append(arg)
        if arg[:6]==("pm","list","packages","-U","--user","0") and arg[6] in PKG:
            p=arg[6];return f"package:{p} uid:{self.live[p][0]}" if p in self.live else ""
        if arg==("pm","list","packages",APP):return f"package:{APP}" if APP in self.live else ""
        if arg[:2]==("pm","path") and arg[2] in self.live:return f"package:/data/app/~~fake/{arg[2]}/base.apk"
        if arg[0]=="sha256sum":return self.live[arg[1].split("/")[-2]][1]+"  "+arg[1]
        if arg==("dumpsys","package",APP):
            return f"  primaryCpuAbi={ABI if self.kind!='wrongabi' else 'armeabi-v7a'}\n  versionCode=593 minSdk=24\n  versionName=5.9.3"
        if arg==("pm","list","instrumentation",HELPER):
            return "instrumentation:"+O["INSTRUMENT"]+" (target="+(HELPER if self.kind!="wrongtarget" else APP)+")"
        if arg==("am","start","-W","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER","-f","0x10200000","-n",H["HOME"]):
            return "Starting: Synthetic\nStatus: ok"
        if arg==("am","instrument","-w","-r","-e","mode","ENGINE_CHECK_MPV",O["INSTRUMENT"]):
            return SimpleNamespace(returncode=0,stdout="bounded")
        raise AssertionError(arg)

    def adb(self,*arg,timeout=20,check=True):
        self.events.append(arg)
        assert .25<=timeout<=54
        def cmd(stdout="",rc=0):return SimpleNamespace(stdout=stdout,returncode=rc)
        if arg[:1]==("install",):
            p=HELPER if arg[1]=="-t" else APP
            assert arg[1:-1]==(("-t",) if p==HELPER else ())+("--streaming","--no-incremental")
            assert Path(arg[-1]).read_bytes()==DATA[p]
            assert p not in self.live
            uid=PKG[p] if not (self.kind=="sameuid" and p==HELPER) else PKG[APP]
            self.live[p]=(uid,PIN[p] if not (self.kind=="changedapk" and p==HELPER) else "2"*64)
            return cmd("Performing Streamed Install\nSuccess\n" if not (p==HELPER and self.kind=="badbanner") else
                       "Unexpected install result\nSuccess\n")
        if arg==("reverse","--list"):
            assert check
            return "\n".join("UsbFfs "+a+" "+b for a,b in self.maps)
        if arg==("reverse","--no-rebind","tcp:34567","tcp:34567"):
            assert not check and not self.maps
            self.maps=[(arg[-2],arg[-1])]
            if self.kind=="late":self.now=1435.01
            if self.kind=="unexpected-map":self.maps=[("tcp:34567","tcp:34568")]
            return cmd("34567\n")
        if arg==("reverse","--remove","tcp:34567"):
            assert not check and self.maps==[("tcp:34567","tcp:34567")]
            self.maps=[]
            return cmd()
        if arg[:1]==("uninstall",):
            assert not check and arg[1] in self.live and self.live[arg[1]][1]==PIN[arg[1]]
            if self.kind=="failedclean" and arg[1]==HELPER:return cmd("Failure",1)
            self.live.pop(arg[1])
            return cmd("Success\n")
        raise AssertionError(arg)

def one(kind):
    with TemporaryDirectory() as temp:
        t=Path(temp).resolve()
        pair=stage(t); receipt=report(t)
        d=H["staged"](C,pair,WHO,PIN[APP],ROOT)
        assert d.alt[4:8]==b"ftyp"
        g=Guest(kind)
        if kind=="foreign":g.maps=[("tcp:45678","tcp:45678")]
        runner=R|{"shell":g.shell,"adb":g.adb}
        called=[]
        def parse(mode,result):
            assert mode=="ENGINE_CHECK_MPV" and result.stdout=="bounded"
            return True
        def journey(tv,vod,proof,controls,emit,**opts):
            called.append(opts)
            assert opts["scope"]==O["SCOPE"] and opts["version"]==64 and opts["staged_same_job"] and opts["verify_once_signed"]
            assert opts["apk_sha"]==PIN[APP] and opts["helper_sha"]==PIN[HELPER] and opts["base_mp4"]==d.alt
            assert tv["REPORT"] is receipt and controls("ENGINE_CHECK_MPV",timeout=4) is True
            if kind=="forbidden":controls("GRID_DIAG_EARLY",timeout=4)
            tv["adb"]("reverse","--no-rebind","tcp:34567","tcp:34567",timeout=5)
            seq=STEPS[:1] if kind=="partial" else STEPS[1:2] if kind=="outoforder" else STEPS
            for phase in seq:emit(phase)
            return kind!="false-return"
        call=lambda: H["batch"](C,{"parse_control_output":parse},runner,receipt,d.apk,ABI,d.stock_sha,d,ROOT,
                                1552.0 if kind=="budget" else 1650.0,clock=g.clock,
                                run=journey,isolated=lambda:kind!="wrong-net")
        log=io.StringIO()
        with redirect_stdout(log):
            if kind=="foreign":
                rejected(call,"P05_PREEXISTING_PACKAGE_OR_REVERSE")
            elif kind=="wrong-net":
                rejected(call,"P05_HOSTED_SCOPE")
            else:
                assert call()==([] if kind=="normal" else [CASE])
        assert not any("GRID_DIAG_EARLY" in ev for ev in g.events)
        erased=[ev for ev in g.events if ev[:1]==("uninstall",)]
        assert all(ev[1] in PKG for ev in erased)
        expected={"failedclean":{HELPER},"changedapk":{HELPER}}.get(kind,set())
        assert set(g.live)==expected,(kind,g.live)
        if kind in ("budget","foreign","wrong-net"):
            assert not called and not any(ev[0]=="install" for ev in g.events)
        assert g.maps=={"foreign":[("tcp:45678","tcp:45678")],
                        "unexpected-map":[("tcp:34567","tcp:34568")]}.get(kind,[]),(kind,g.maps)
        receipt.finish()
        row=receipt.load()["tests"][ABI]
        assert (row["cases"].get(CASE)=="VERIFIED")== (kind=="normal")
        assert (STEPS[-1] in row["proof"].get(CASE,[]))==(kind=="normal")
        exported=receipt.export(t/"public-receipt","success")
        expected_final=C["completed_label"](exported) if kind=="normal" else "INCOMPLETE"
        assert exported["final"]==expected_final,(kind,exported)
        leaves=list((t/"public-receipt").iterdir())
        assert len(leaves)==1 and leaves[0].name=="receipt.json" and leaves[0].stat().st_size<=8192
        assert set(exported["tests"])=={ABI}
        if kind=="normal":
            assert tuple(row["proof"][CASE])==STEPS and row["apk_sha256"]==PIN[APP]
            assert len([x for x in g.events if x[0]=="install"])==2
            completed_size=leaves[0].stat().st_size
            assert receipt.export(t/"cancelled","cancelled")["final"]=="INCOMPLETE"
            return completed_size

names=("normal","budget","foreign","wrong-net","wrongabi","sameuid","badbanner","changedapk","wrongtarget",
       "forbidden","partial","outoforder","late","unexpected-map","failedclean","false-return")
size=one(names[0])
for name in names[1:]:one(name)
print(f"P05_V64_PACKAGE_TO_RECEIPT {len(names)}/{len(names)}; actual stock package_info and v64 receipt; one {size} B JSON; fake ADB only")

with TemporaryDirectory() as temp:
    t=Path(temp).resolve()
    pair=stage(t)
    rejected(lambda:H["staged"](C,pair,WHO,"f"*64,ROOT),"P05_STOCK_STAGE_PIN")
    wrong=dict(WHO,run="54322")
    rejected(lambda:H["staged"](C,pair,wrong,PIN[APP],ROOT),"L04_STAGE_OWNER")
    h=pair/"media-helper.apk"
    put(h,DATA[HELPER][:-1]+b"y")
    rejected(lambda:H["staged"](C,pair,WHO,PIN[APP],ROOT),"APK_INPUT_REFUSED")
    h.unlink()
    h.symlink_to(pair/(ABI+".apk"))
    try:H["staged"](C,pair,WHO,PIN[APP],ROOT)
    except (OSError,ValueError):pass
    else:raise AssertionError("APK symlink")
    marker=t/".ac"/"fingmi593-tv-test"
    marker.parent.mkdir()
    valid=b"mode=full\nscope=tv-p05-mpv-visual\nrun=20261220t070200z-01\n"
    marker.write_bytes(valid)
    assert L["select_mode"](t)=="full" and L["tv_stock_with_helper_pack"](t) and L["tv_p05_owned_visual"](t)
    for invalid in (valid+b"\n",valid.replace(b"scope=tv-",b"scope=tv--"),valid.replace(b"mode=full",b"mode=synthetic-media"),
                    valid.replace(b"\n",b"\r\n"),valid.replace(b"z-01",b"z;evil")):
        marker.write_bytes(invalid)
        assert not L["tv_p05_owned_visual"](t) and not L["tv_stock_with_helper_pack"](t)
        try:L["select_mode"](t)
        except ValueError:pass
        else:raise AssertionError("malformed P05 marker")
print("P05_EXACT_SCOPE_AND_STAGED_INPUT 10/10; byte pin, owner, symlink and malformed marker negatives")

# Actual AOSP uses (reverse) when the device-side serial is absent;
# the lead's normal API30 P06 run had a three-column exact mapping.
def reverse_control(row, later=None, attach_failure=None, retire_failure=None):
    port="tcp:34567"; live=False; actions=[]
    def call(final,*args,timeout=5,check=True):
        nonlocal live
        if args==("reverse","--list"):
            assert check
            return (row if not final or later is None else later) if live else ""
        if args==("reverse","--no-rebind",port,port):
            assert not final and not check and not live
            live=True;actions.append("attach")
            return SimpleNamespace(returncode=0,stdout="")
        if args==("reverse","--remove",port):
            assert final and not check and live
            live=False;actions.append("retire")
            return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(args)
    gate=H["Loopback"](lambda *a,**k:call(False,*a,**k),lambda *a,**k:call(True,*a,**k))
    invoke=lambda:gate("reverse","--no-rebind",port,port)
    if attach_failure:rejected(invoke,attach_failure)
    else:invoke()
    if retire_failure:rejected(gate.retire,retire_failure)
    else:gate.retire()
    return actions,live
pair="tcp:34567 tcp:34567"
for prefix in ("","(reverse) ","qemu/guest:3 ","UsbFfs "):
    assert reverse_control(prefix+pair)==(["attach","retire"],False)
assert reverse_control("(reverse) "+pair,later="UsbFfs "+pair,
                       retire_failure="P05_REVERSE_RETIRE_OWNER")==(["attach"],True)
assert reverse_control("(reverse) tcp:34567 tcp:34568",later="(reverse) "+pair,
                       attach_failure="P05_REVERSE_CREATE_UNWITNESSED",
                       retire_failure="P05_REVERSE_RETIRE_OWNER")==(["attach"],True)
for wrong in ("host another "+pair,"host! "+pair):
    assert reverse_control(wrong,later="(reverse) "+pair,
                           attach_failure="P05_REVERSE_ENDPOINT_UNWITNESSED",
                           retire_failure="P05_REVERSE_RETIRE_OWNER")==(["attach"],True)
assert reverse_control("(reverse) "+pair+"\n"+pair,later=pair,
                       attach_failure="P05_REVERSE_CREATE_UNWITNESSED",
                       retire_failure="P05_REVERSE_RETIRE_OWNER")==(["attach"],True)
print("P05_ANDROID30_REVERSE_DESCRIPTOR_OWNERSHIP 9/9; fake ADB; stable exact pair only")

# Execute the unchanged one-key signer algorithm and the new explicit branch,
# replacing only SDK/package observations and the external signing commands.
# No key generation and no signature occurs in this fixture.
import ast
import json
import os
import re
import tempfile

raw=ast.parse((ROOT/"tv-test-apk.py").read_bytes())
sign_func=next(n for n in raw.body if type(n) is ast.FunctionDef and n.name=="sign_pair")
sign_code=compile(ast.Module(body=[sign_func],type_ignores=[]),"<stock-sign-pair-projection>","exec")
def sign_one(kind):
    with TemporaryDirectory() as temp:
        t=Path(temp).resolve()
        p=t/"repo"
        bell=p/".ac"/"fingmi593-tv-test"
        bell.parent.mkdir(parents=True)
        bell.write_bytes(valid if kind!="old" else valid.replace(b"p05-mpv-visual",b"exo-audio-focus"))
        work=ST["scratch"](C,t,WHO)
        build=work/"proof/app/build/outputs/apk"
        build.mkdir(parents=True)
        put(build/"stock.apk",DATA[APP])
        put(build/"v7.apk",b"PK\x03\x04v7 unsigned fixture")
        helper=work/"helper/aligned.apk"
        helper.parent.mkdir()
        if kind=="link":helper.symlink_to(build/"stock.apk")
        elif kind!="missing":put(helper,DATA[HELPER])
        used=[]
        calls=[]
        certs=[]
        def external(args,**kwargs):
            assert args[0]=="/usr/bin/openssl"
            used.append((args[1],kwargs["cwd"]))
            if args[1]=="req":
                put(kwargs["cwd"]/"cert.der",b"not a real cert")
            else:
                put(kwargs["cwd"]/"key.pk8",b"not a real key")
        def gate_call(label,*arg):
            dest,source=arg[-2:]
            calls.append((arg[arg.index("--key")+1],arg[arg.index("--cert")+1],dest.name))
            put(dest,source.read_bytes() if kind!="changed" or source!=helper else b"PK\x03\x04 changed")
        def sdk_verify(p,cert):
            certs.append(cert)
        def assert_manifest(p,pkg,abi,vc,vn,stock):
            assert (pkg,abi,vc,vn,stock)==(APP,ABI,593,"5.9.3",True)
        env={"GITHUB_ACTIONS":"true","GITHUB_JOB":"android-test","GITHUB_RUN_ATTEMPT":"2" if kind=="rerun" else "1",
             "GITHUB_SHA":WHO["source"],"GITHUB_RUN_ID":WHO["run"]}
        sha=lambda d:hashlib.sha256(d).hexdigest()
        assembler={"ROOT":p,"apks":lambda *_:{ABI:PIN[APP],"armeabi-v7a":sha((build/"v7.apk").read_bytes())},
                   "split":lambda body,_:ABI if body["classes.dex"]==DATA[APP] else "armeabi-v7a",
                   "dex_types":lambda d:{"fixture"}}
        gate=SimpleNamespace(java=t/"jdk/bin/java",tools=t/"sdk/build-tools/37.0.0", call=gate_call,
                             verify_signature=sdk_verify,verify_alignment=lambda _:None,read_manifest=assert_manifest)
        def module(name):
            if name=="ci-lane":return L
            assert name=="ci-media-helper"
            return {"MAX_HELPER":128*1024,"build":lambda *_:(_ for _ in ()).throw(AssertionError("fallback"))}
        fake={"A":assembler,"O":{"archive":lambda data:{"classes.dex":data}},"runpy":SimpleNamespace(run_path=lambda _:C),
              "subprocess":SimpleNamespace(run=external),"TemporaryDirectory":tempfile.TemporaryDirectory,
              "os":SimpleNamespace(environ=env,path=os.path,open=os.open,fdopen=os.fdopen,O_WRONLY=os.O_WRONLY,
                                   O_CREAT=os.O_CREAT,O_EXCL=os.O_EXCL),
              "json":json,"sha":sha,"Path":Path,"read":Path.read_bytes,"PHONE":{"fixture"},
              "HERE":ROOT,"__file__":str(ROOT/"tv-test-apk.py"),"require":R["require"],"module":module}
        exec(sign_code,fake)
        finish=t/"verified-pair"
        f=lambda:fake["sign_pair"](work/"proof",work,gate,[(ABI,"a")],finish,media=True,p05_helper=True,
                                     p05_unsigned=helper, l05_helper=kind=="conflict")
        with redirect_stdout(io.StringIO()):
            if kind=="normal":f()
            else:
                rejected(f,{"old":"P05_SIGN_SCOPE","rerun":"P05_SIGN_SCOPE","conflict":"TEST_HELPER_SELECTION_CONFLICT",
                            "missing":"P05_SIGN_HELPER_UNAVAILABLE","link":"P05_SIGN_HELPER_UNAVAILABLE",
                            "changed":"Synthetic helper changed when signing"}[kind])
        if kind=="normal":
            assert len(used)==2 and tuple(v[0] for v in used)==("req","pkcs8") and used[0][1]==used[1][1]
            assert not used[0][1].exists() and len(calls)==2 and calls[0][:2]==calls[1][:2]
            assert set(v[2] for v in calls)=={ABI+".apk","media-helper.apk"} and len(certs)==2 and certs[0]==certs[1]
            assert C["staged_media"](finish,WHO)==(finish/(ABI+".apk"),PIN[APP])
            assert len(tuple(finish.iterdir()))==4
        elif kind=="changed":assert len(calls)==2 and not finish.exists() and not used[0][1].exists()
        else:assert not calls and not used and not finish.exists()

for k in ("normal","old","rerun","conflict","missing","link","changed"):sign_one(k)
print("P05_EXISTING_ONE_KEY_SIGN_PAIR 7/7; actual guarded sign_pair logic, fake SDK/openssl only; v7 never signed")
