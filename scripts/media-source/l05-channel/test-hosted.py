"""Hosted scope + signing route + install/receipt contracts; no real key/ADB/Actions/Android."""
from contextlib import redirect_stdout,redirect_stderr
import ast
from hashlib import sha256
import io
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import zipfile
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace as NS
from unittest.mock import patch

D=Path(__file__).resolve().parent
CI=runpy.run_path(str(D.parent/"tv-ci-receipt.py"))
LANE=runpy.run_path(str(D.parent/"tv-ci-lane.py"))
H=runpy.run_path(str(D/"hosted.py"))
ST=H["STAGE"]
J=H["J"]
K=runpy.run_path(str(D/"build_helper.py"))
ABI=H["ABI"]
PKG=H["PKG"]
HELPER=H["HELPER"]
CASE=H["CASE"]
ID={"run":"1234","attempt":"1","source":"a"*40,"job":"android-test"}
MODE=b"mode=full\nscope=tv-live-channel-journey\nrun=20261220t011911z-01\n"
STEPS=H["STEPS"]
STOCK=b"PK\x03\x04L05 synthetic host APK surrogate"
TESTER=b"PK\x03\x04L05 synthetic host helper surrogate"
GOOD=sha256(STOCK).hexdigest()
HP=sha256(TESTER).hexdigest()


class Stop(Exception):pass
def fail(fn,why):
    try:fn()
    except (Stop,ValueError,OSError) as err:
        assert str(err)==why,(why,str(err))
    else:raise AssertionError("expected guarded refusal "+why)
def mark(p,data):
    (p/".ac").mkdir(exist_ok=True)
    (p/".ac/fingmi593-tv-test").write_bytes(data)


def markers(tmp):
    p=tmp/"mode";p.mkdir();mark(p,MODE)
    assert LANE["select_mode"](p)=="full"
    assert LANE["tv_live_channel_journey"](p) and LANE["tv_stock_with_helper_pack"](p)
    assert not LANE["tv_stock_only_pack"](p) and not LANE["xray_probe"](p)
    for bad in [MODE.replace(b"scope=tv-",b"scope= tv-"),MODE.replace(b"20261220",b"20260231"),
                MODE.replace(b"z-01",b"z-00"),MODE+b"mode=full\n",MODE.replace(b"\n",b"\r\n"),
                MODE.replace(b"mode=full",b"mode=synthetic-media")]:
        mark(p,bad);assert not LANE["tv_live_channel_journey"](p)
        fail(lambda:LANE["select_mode"](p),"TV_TEST_MODE_REQUIRED")
    for name in ("tv-home-history-view","tv-live-guide-late","tv-live-replay-edges","tv-local-lines","tv-vod-profiles"):
        mark(p,MODE.replace(b"tv-live-channel-journey",name.encode()))
        assert LANE["tv_stock_with_helper_pack"](p) and not LANE["tv_live_channel_journey"](p)
    mark(p,b"mode=full\n")
    assert LANE["select_mode"](p)=="full" and not LANE["tv_live_channel_journey"](p)
    print("L05_MARKER exact date/single-lane and existing lanes 13/13, no native lane")


def preflight(root,who=ID):
    r=CI["Receipt"](root,who)
    r.start(regression=True,l05_channel=True)
    for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(phase)
    return r


def receipt(tmp):
    r=preflight(tmp/"receipt-plain")
    assert r.load()["v"]==60 and CI["expected_abis"](60)==(ABI,) and CI["case_order"](60)==(CASE,)
    r.install(ABI,"STARTED");r.install(ABI,"VERIFIED",apk_sha256=GOOD);r.case(ABI,CASE,"STARTED")
    fail(lambda:r.local_phase(ABI,CASE,STEPS[1]),"LOCAL_REPLAY_PROOF_ORDER")
    fail(lambda:r.local_phase(ABI,CASE,"not-a-public-phase"),"LOCAL_REPLAY_PROOF_ORDER")
    r.local_phase(ABI,CASE,STEPS[0])
    fail(lambda:r.case(ABI,CASE,"VERIFIED"),"LOCAL_REPLAY_PROOF_ORDER")
    r.case(ABI,CASE,"ASSERTION_NOT_MET");r.finish()
    out=r.export(tmp/"receipt-partial","failure")
    assert out["final"]=="INCOMPLETE" and out["tests"][ABI]["proof"]=={CASE:[STEPS[0]]}
    assert len(CI["encode"](out))<=8192
    legacy=CI["Receipt"](tmp/"legacy",ID);legacy.start(regression=True,home_history_view=True)
    assert legacy.load()["v"]==58 and "L05_CHANNEL_JOURNEY" not in CI["case_order"](58)
    print("L05_RECEIPT_CHAIN partial retained, false and foreign passes rejected, old v58 unchanged")


def stage(tmp):
    t=tmp/"pack";t.mkdir()
    work=ST["scratch"](CI,t,ID)
    pair=work/"pair";pair.mkdir(mode=0o700)
    for name,payload in {"arm64-v8a.apk":STOCK,"media-helper.apk":TESTER,
                         "signed-pair.json":CI["canonical"](dict(identity=ID,sha256={ABI:GOOD})),
                         "media-helper.json":CI["canonical"](dict(identity=ID,size=len(TESTER),sha256=HP))}.items():
        with os.fdopen(os.open(pair/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:f.write(payload)
    H["stage_assets"](CI,work,ID,GOOD) # real fixed FFmpeg, real on-disk manifest, no SDK/keys
    item=H["staged"](CI,pair,ID,GOOD)
    assert item.stock_sha==GOOD and item.helper_sha==HP and set(item.clips)==set(H["CLIPS"])
    f=work/"l05-media/N.mp4"
    saved=f.read_bytes()
    f.write_bytes(saved[:-1]+bytes((saved[-1]^1,)))
    fail(lambda:H["staged"](CI,pair,ID,GOOD),"L05_ASSET_DIGEST")
    f.write_bytes(saved)
    f.rename(f.with_name("early.mp4"));f.symlink_to(f.with_name("early.mp4"))
    fail(lambda:H["staged"](CI,pair,ID,GOOD),"L05_ASSET_LEAVES")
    f.unlink();f.with_name("early.mp4").rename(f)
    fp=pair/"media-helper.apk"
    fp.write_bytes(TESTER+b"x")
    fail(lambda:H["staged"](CI,pair,ID,GOOD),"RECEIPT_FILE")
    fp.write_bytes(TESTER)
    first=H["staged"](CI,pair,ID,GOOD)
    fail(lambda:H["staged"](CI,pair,ID,"b"*64),"L05_STAGE_STOCK_PIN")
    other=tmp/"other-work";other.mkdir();(other/"untouched").write_text("sibling")
    ST["cleanup"](CI,t,ID)
    assert not work.exists() and (other/"untouched").read_text()=="sibling"
    print("L05_STAGE real H264 six-file owner envelope, wrong SHA/helper/stale leaves refused, sibling preserved")
    return first


class FakePackage:
    def __init__(self,case):
        self.case=case;self.calls=[];self.pkgs={}
        self.exit=[];self.home=PKG+"/.ui.activity.HomeActivity"
        if case=="preexisting":self.pkgs[HELPER]=HP
    def sh(self,*p,**kw):
        if p[:3]==("pm","list","packages"):
            pkg=p[3];return "package:"+pkg if pkg in self.pkgs else ""
        if p[:2]==("pm","path"):
            return f"package:/data/app/{p[2]}/base.apk"
        if p[0]=="sha256sum":
            pkg=p[1].split("/")[3]
            return self.pkgs[pkg]+"  "+p[1]
        if p[:3]==("pm","list","instrumentation"):
            wire=f"instrumentation:{HELPER}/.L05Probe (target={HELPER})"
            return wire+(f"\ninstrumentation:{HELPER}/.Else (target={HELPER})" if self.case=="duplicate_probe" else "")
        if p[:2]==("am","start"):
            assert p[-1]==self.home
            self.calls.append("HOME");return "Status: ok"
        raise AssertionError(p)
    def adb(self,*p,**kw):
        if p[0]=="install":
            assert p[1:4]==("-t","--streaming","--no-incremental") and p[-1].endswith("/media-helper.apk")
            self.pkgs[HELPER]=HP if self.case!="wrong_hash" else "b"*64
            self.calls.append("HELPER_INSTALL")
            if self.case=="late_install":raise Stop("ADB_INSTALL_TIMEOUT")
            if self.case=="streamed_platform_reject":
                self.pkgs.pop(HELPER)
                return NS(returncode=1,stdout="Performing Streamed Install\nadb: failed to install /fixture/private/media-helper.apk: Failure [INSTALL_FAILED_TEST_ONLY]\n")
            if self.case=="vague_success":
                return NS(returncode=0,stdout="Performing Streamed Install\n/fixture/private/raw diagnostic\nSuccess\n")
            if self.case=="simple_success":
                return NS(returncode=0,stdout="Success\n")
            return NS(returncode=0,stdout="Performing Streamed Install\nSuccess\n")
        if p[0]=="uninstall":
            self.calls.append("UNINSTALL_"+p[-1])
            if self.case=="uninstall_fail" and p[-1]==HELPER:
                return NS(returncode=1,stdout="not verified")
            assert p[-1] in self.pkgs
            self.pkgs.pop(p[-1])
            return NS(returncode=0,stdout="Success\n")
        raise AssertionError(p)
    def package_info(self,abi,apk,expected,*,install_timeout):
        assert abi==ABI and expected==GOOD and install_timeout==54
        self.pkgs[PKG]=expected;self.calls.append("STOCK_INSTALL")
    def runner(self):
        return {"shell":self.sh,"adb":self.adb,"package_info":self.package_info,"Stop":Stop,"HOME":self.home}


def batch(tmp,inp):
    labs=J
    def no_guest(name):
        f=FakePackage(name)
        rc=preflight(tmp/("trial-"+name),ID if name!="attempt2" else {**ID,"attempt":"2"})
        return rc,f
    for name,seen,status,exit_count in [
        ("positive",8,"VERIFIED",2),("simple_success",8,"VERIFIED",2),("partial",4,"ASSERTION_NOT_MET",2),
        ("streamed_platform_reject",0,"NOT_RUN",1),("vague_success",0,"NOT_RUN",2),
        ("expired",0,None,0),("late_install",0,"NOT_RUN",2),
        ("duplicate_probe",0,"NOT_RUN",2),("wrong_hash",0,"ASSERTION_NOT_MET",1),
        ("uninstall_fail",8,"ASSERTION_NOT_MET",2),("preexisting",0,None,0),("attempt2",0,None,0)
    ]:
        rc,f=no_guest(name)
        def drive(tv,clips,report,**args):
            assert args["abi"]==ABI and args["verified"] is True and 124.999<=args["cleanup_deadline"]-args["deadline"]<=125.001
            assert args["recheck_stock"]() and callable(args["cleanup_adb"]) and clips==inp.clips
            for step in STEPS[:4 if name=="partial" else 8]:report(step)
            if name=="partial":raise Stop("L05_COLD_PID_NOT_NEW")
            return True
        with patch.dict(labs,isolated_loopback=lambda:True,run_stock=drive):
            end=time.monotonic()+(800 if name=="expired" else 1080)
            target=lambda:H["batch"](CI,f.runner(),rc,Path("/fake/arm64-v8a.apk"),ABI,GOOD,inp,end)
            if name in ("attempt2","preexisting"):
                fail(target,"L05_HOSTED_SCOPE" if name=="attempt2" else "L05_PREEXISTING_PACKAGE")
            else:
                answer=target();assert answer==([] if name in ("positive","simple_success") else [CASE])
        row=rc.load()["tests"][ABI]
        assert row["cases"].get(CASE)==status and tuple(row["proof"].get(CASE,()))==STEPS[:seen],(name,row)
        assert len([c for c in f.calls if c.startswith("UNINSTALL")])==exit_count,(name,f.calls)
        if name not in ("preexisting","uninstall_fail","wrong_hash"):assert not f.pkgs
        if name in ("expired","preexisting","attempt2"):assert not f.calls
        rc.finish()
        final=rc.export(tmp/("export-"+name),"success" if name in ("positive","simple_success") else "failure")
        assert len(CI["encode"](final))<=8192
        if name in ("positive","simple_success"):
            assert final["final"]=="VERIFIED_TV_ARM64_LIVE_CHANNEL_JOURNEY"
            downgraded=rc.export(tmp/("export-late-job-error-"+name),"failure")
            assert downgraded["final"]=="INCOMPLETE" and downgraded["cause"]=="PRIOR_STEP_FAILED"
        else:assert final["final"]!="VERIFIED_TV_ARM64_LIVE_CHANNEL_JOURNEY"
    print("L05_REAL_BATCH_RECEIPT 12/12 with fake ADB, positive and partial/probe+SHA/late cleanup/budget refusals")


def tail_batch(material):
    # In production the shared lane/receipt owner must provide an explicit
    # new schema. This contract simulation does not change that schema.
    tail=H["TAIL_STEPS"]
    cfg={**CI,"L05_CHANNEL_TAIL_VERSION":901,"L05_CHANNEL_TAIL_STEPS":{CASE:tail}}
    for name,version,choice,want,counts in (
        ("positive",901,True,"VERIFIED",6),("partial",901,True,"ASSERTION_NOT_MET",2),
        ("old-prefix",901,True,"ASSERTION_NOT_MET",0),("budget",901,True,None,0),
        ("legacy-claim",60,True,None,0),("missing-narrow-mode",901,False,None,0),
        ("truthy-mode",901,"tail",None,0),("map-mismatch",901,True,None,0),
        ("no-new-schema",901,True,None,0)):
        class Ticket:
            who=ID
            def __init__(self):
                self.status=None;self.steps=[]
                self.obj=dict(identity=ID,phase="ANDROID_READY",v=version,tests={ABI:dict(install="NOT_RUN")})
            def load(self):return self.obj
            def install(self,abi,value,**kw):
                assert abi==ABI
                self.obj["tests"][ABI]["install"]=value
            def case(self,abi,case,value):
                assert (abi,case)==(ABI,CASE)
                self.status=value
            def local_phase(self,abi,case,step):
                assert (abi,case)==(ABI,CASE) and step==tail[len(self.steps)]
                self.steps.append(step)
        r=Ticket();g=FakePackage("positive")
        def pathway(tv,clips,record,**kw):
            assert kw["tail"] is True and kw["verified"] is True and clips==material.clips
            if name=="old-prefix":record(STEPS[0])
            for step in tail[:2 if name=="partial" else 6]:record(step)
            if name=="partial":raise Stop("L05_EXIT_SERVICE_RETAINED")
            return True
        local=dict(cfg)
        if name=="map-mismatch":local["L05_CHANNEL_TAIL_STEPS"]={CASE:STEPS}
        if name=="no-new-schema":local.pop("L05_CHANNEL_TAIL_VERSION")
        end=time.monotonic()+(800 if name=="budget" else 1080)
        with patch.dict(J,isolated_loopback=lambda:True,run_stock=pathway):
            dest=lambda:H["batch"](local,g.runner(),r,Path("/fake/arm64-v8a.apk"),ABI,GOOD,material,end,tail=choice)
            if name in ("legacy-claim","missing-narrow-mode","truthy-mode","map-mismatch","no-new-schema"):
                fail(dest,"L05_HOSTED_SCOPE")
            else:assert dest()==([] if name=="positive" else [CASE])
        assert (r.status,r.steps)==(want,list(tail[:counts])) and not g.pkgs,(name,r.status,r.steps)
        assert len([c for c in g.calls if c.startswith("UNINSTALL")])==(0 if want is None else 2)
        if want is None:assert not g.calls
    print("L05_TAIL_EXPLICIT_SCHEMA_BATCH 9/9; denied before install for missing/wrong scope and verified same package cleanup")


XML_URI="http://schemas.android.com/apk/res/android"
# Android 17 XmlPrinter emits element line numbers, full attribute namespace
# and optional raw values. This is an offline projection, not a tool receipt.
MANIFEST=f"""N: android={XML_URI} (line=1)
  E: manifest (line=1)
    A: package="org.fingmi593.l05proof" (Raw: "org.fingmi593.l05proof")
      E: uses-sdk (line=2)
        A: {XML_URI}:minSdkVersion(0x0101020c)=30
        A: {XML_URI}:targetSdkVersion(0x01010270)=30
      E: application (line=3)
        A: {XML_URI}:testOnly(0x01010272)=true
        A: {XML_URI}:allowBackup(0x01010280)=false
        A: {XML_URI}:usesCleartextTraffic(0x010104ec)=false
      E: instrumentation (line=4)
        A: {XML_URI}:name(0x01010003)=".L05Probe" (Raw: ".L05Probe")
        A: {XML_URI}:targetPackage(0x01010021)="org.fingmi593.l05proof" (Raw: "org.fingmi593.l05proof")
"""
DEX=b"dex\n035\0Lorg/fingmi593/l05proof/L05Probe; L05_LONG_DISPATCHED L05_SHORT_DISPATCHED L05_UNWITNESSED L05_ACTIVATION_SHAPE_INCOMPLETE"
TREE=["AndroidManifest.xml","classes.dex"]

def current_tail_receipt(tmp,material):
    path=tmp/"tail-mode"
    path.mkdir()
    mark(path,MODE.replace(b"live-channel-journey",b"live-channel-tail"))
    assert LANE["select_mode"](path)=="full" and LANE["tv_live_channel_tail"](path)
    assert LANE["tv_stock_with_helper_pack"](path) and not LANE["tv_live_channel_journey"](path)
    assert not LANE["xray_probe"](path)
    tail=H["TAIL_STEPS"]
    assert CI["L05_CHANNEL_TAIL_VERSION"]==63 and CI["L05_CHANNEL_TAIL_STEPS"]=={CASE:tail}
    assert CI["case_order"](63)==(CASE,) and CI["expected_abis"](63)==(ABI,)
    for kind in ("complete","stops_before_warm","legacy_phase"):
        r=CI["Receipt"](tmp/("real-tail-"+kind),ID)
        r.start(regression=True,l05_channel_tail=True)
        for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(stage)
        p=FakePackage("positive")
        def drive(_tv,clips,report,**kwargs):
            assert kwargs["tail"] is True and clips==material.clips and kwargs["recheck_stock"]()
            if kind=="stops_before_warm":raise Stop("L05_EXIT_SESSION_PAUSED_RETAINED")
            if kind=="legacy_phase":report(STEPS[0])
            for step in tail:report(step)
            return True
        with patch.dict(J,isolated_loopback=lambda:True,run_stock=drive):
            done=H["batch"](CI,p.runner(),r,Path("/fake/arm64-v8a.apk"),ABI,GOOD,material,time.monotonic()+1080.,tail=True)
        assert not p.pkgs and len([c for c in p.calls if c.startswith("UNINSTALL")])==2
        r.finish()
        final=r.export(tmp/("export-real-tail-"+kind),"success" if kind=="complete" else "failure")
        facts=final["tests"][ABI].get("proof",{}).get(CASE,[])
        if kind=="complete":assert not done and facts==list(tail) and final["final"]=="VERIFIED_TV_ARM64_LIVE_CHANNEL_TAIL"
        else:assert done==[CASE] and not facts and final["final"]!="VERIFIED_TV_ARM64_LIVE_CHANNEL_TAIL"
    both=CI["Receipt"](tmp/"tail-cannot-claim-prior",ID)
    fail(lambda:both.start(regression=True,l05_channel_tail=True,l05_channel=True),"RECEIPT_LANE_MISMATCH")
    print("L05_V63_ACTUAL_RECEIPT_LANE 9/9; tail six only, old proof refused and no warm evidence if release sticks")

def current_keep_receipt(tmp,material):
    path=tmp/"keep-mode";path.mkdir()
    mark(path,MODE.replace(b"live-channel-journey",b"live-channel-keep"))
    assert LANE["select_mode"](path)=="full" and LANE["tv_live_channel_keep"](path)
    assert LANE["tv_stock_with_helper_pack"](path) and not LANE["tv_live_channel_tail"](path)
    assert not LANE["xray_probe"](path) and not LANE["tv_p05_owned_visual"](path)
    steps=H["KEEP_STEPS"]; v=CI["L05_CHANNEL_KEEP_VERSION"]
    assert v==65 and CI["L05_CHANNEL_KEEP_STEPS"]=={CASE:STEPS[4:]} and steps==STEPS[4:]
    assert CI["case_order"](v)==(CASE,) and CI["expected_abis"](v)==(ABI,)
    cfg=dict(CI)
    for kind in ("complete","old-proof","seed-failure","wrong-schema","scope-off"):
        r=CI["Receipt"](tmp/("real-keep-"+kind),ID)
        r.start(regression=True,l05_channel_tail=kind=="wrong-schema",l05_channel_keep=kind!="wrong-schema")
        for k in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(k)
        p=FakePackage("positive")
        def drive(_tv,clips,report,**kwargs):
            assert kwargs["tail"] is True and kwargs["keep_only"] is True and clips==material.clips
            assert kwargs["recheck_stock"]()
            if kind=="old-proof":report(STEPS[2])
            if kind=="seed-failure":raise Stop("L05_COLD_KEEP_NOT_RESTORED")
            for step in steps:report(step)
            return True
        with patch.dict(J,isolated_loopback=lambda:True,run_stock=drive):
            call=lambda:H["batch"](cfg,p.runner(),r,Path("/fake/arm64-v8a.apk"),ABI,GOOD,material,
                                    time.monotonic()+1080.,tail=kind!="scope-off",keep_only=True)
            if kind in ("wrong-schema","scope-off"):
                fail(call,"L05_HOSTED_SCOPE")
                assert not p.calls and not p.pkgs
                continue
            done=call()
        assert not p.pkgs and len([c for c in p.calls if c.startswith("UNINSTALL")])==2
        r.finish()
        exported=r.export(tmp/("keep-export-"+kind),"success" if kind=="complete" else "failure")
        proofs=exported["tests"][ABI]["proof"].get(CASE,[])
        passed=exported["final"]=="VERIFIED_TV_ARM64_LIVE_CHANNEL_KEEP_TAIL"
        assert passed==(kind=="complete")
        assert proofs==(list(steps) if passed else []) and done==([] if passed else [CASE])
    for other in ("l05_channel","l05_channel_tail","p05_owned_visual"):
        receipt=CI["Receipt"](tmp/"keep-refuse-double",ID)
        fail(lambda:receipt.start(regression=True,l05_channel_keep=True,**{other:True}),"RECEIPT_LANE_MISMATCH")
    print("L05_V65_ACTUAL_KEEP_RECEIPT 8/8; new four phases, refuse legacy credit or second scope")

def helper(tmp):
    stream=H["INSTALL"]
    cases=[(0,"Performing Streamed Install\\nSuccess\\n","STREAM_ACKNOWLEDGED"),
           (0,"Performing Streamed Install\\r\\nSuccess\\r\\n","STREAM_ACKNOWLEDGED"),
           (0,"Success\\n","STREAM_ACKNOWLEDGED"),
           (0,"Performing Push Install\\nSuccess\\n","ACK_UNRECOGNIZED"),
           (0,"Performing Streamed Install\\nSuccess maybe","ACK_UNRECOGNIZED"),
           (0,"Performing Streamed Install\\nSuccess\\nSuccess\\n","ACK_UNRECOGNIZED"),
           (0,"Performing Streamed Install\\nFailure [INSTALL_FAILED_TEST_ONLY]\\nSuccess\\n","ACK_UNRECOGNIZED"),
           (1,"Performing Streamed Install\\nSuccess\\n","ADB_REJECTED"),
           (1,"private/paths [INSTALL_FAILED_TEST_ONLY]","INSTALL_FAILED_TEST_ONLY"),
           (1,"private/paths [INSTALL_FAILED_WITH_PRIVATE_TOKEN]","ADB_REJECTED"),
           (1,"[INSTALL_FAILED_INVALID_APK] [INSTALL_FAILED_TEST_ONLY]","ADB_REJECTED"),
           (0,"Performing Streamed Install\vSuccess","ACK_UNRECOGNIZED"),
           (0," "*8193,"RESPONSE_INVALID")]
    for rc,stdout,answer in cases:
        assert stream["status"](NS(returncode=rc,stdout=stdout.replace("\\n","\n").replace("\\r","\r")))==answer
    print("L05_EXACT_STREAM_ACK 13/13 including real protocol banner, errors and no private stdout")
    K["verify"](MANIFEST,TREE)
    for bad in (MANIFEST.replace(".L05Probe",".WholeProof"),MANIFEST.replace("testOnly(0x01010272)=true","testOnly(0x01010272)=false"),
                MANIFEST.replace("targetPackage(0x01010021)=\"org.fingmi593.l05proof\"",
                                 "targetPackage(0x01010021)=\"com.fongmi.android.tv\""),MANIFEST+" E: uses-permission\n",
                MANIFEST+" E: instrumentation\n",MANIFEST.replace("allowBackup","useEmbeddedDex")):
        fail(lambda:K["verify"](bad,TREE),"L05_HELPER_MANIFEST_SCOPE")
    missing,wrong_slot=MANIFEST.split("      E: instrumentation",1)
    testflag=next(line for line in missing.splitlines(keepends=True) if ":testOnly(" in line)
    for bad in (MANIFEST.replace(XML_URI+":", "android:"),
                MANIFEST.replace(XML_URI+":name", "https://wrong.invalid:name"),
                MANIFEST.replace('(Raw: ".L05Probe")','(Raw: ".Other")'),
                MANIFEST.replace("targetSdkVersion(0x01010270)=30","targetSdkVersion(0x01010270)=29"),
                MANIFEST.replace(testflag,testflag*2),
                missing.replace(testflag,"")+"      E: instrumentation"+wrong_slot+testflag,
                MANIFEST+"      E: abc:activity (line=5)\n"):
        fail(lambda:K["verify"](bad,TREE),"L05_HELPER_MANIFEST_SCOPE")
    fail(lambda:K["verify"](MANIFEST,TREE+["classes.dex"]),"L05_HELPER_MANIFEST_SCOPE")
    fail(lambda:K["verify"](MANIFEST,TREE+["lib/arm64-v8a/out.so"]),"L05_HELPER_MANIFEST_SCOPE")
    fail(lambda:K["verify_code"](DEX+b" ACTION_SET_TEXT",DEX+b" ACTION_SET_TEXT"),"L05_HELPER_DEX_SCOPE")
    bad=DEX.replace(b"L05_SHORT_DISPATCHED",b"L05_STALE_HELPER")
    fail(lambda:K["verify_code"](bad,bad),"L05_HELPER_DEX_SCOPE")
    K["verify_code"](DEX,DEX)
    print("L05_HELPER_MANIFEST_DALVIK_POLICY 17/17, official format projection; no compiler or signer pass claimed")


def exact_helper_pipeline(tmp):
    prefix=tmp/"fake-sdk37"
    gate=NS(java=prefix/"jbr/bin/java",tools=prefix/"build-tools/37.0.0")
    private=b"HIDDEN_COMPILER_OUTPUT_MUST_NOT_ESCAPE"
    Ksp=K["build"].__globals__["sp"]
    order=("JAVAC","JAR","D8","MANIFEST_LINK","ALIGN","MANIFEST_DUMP")
    for number,fault in enumerate((None,)+order):
        work=tmp/f"pack-proof-{number}"
        work.mkdir()
        visited=[]
        def subprocess_fixture(args,*,check,timeout,stdout,stderr,env):
            assert check and timeout==40 and stdout==stderr==subprocess.PIPE
            at=len(visited)
            name=order[at]
            binary=Path(args[0])
            assert binary.name=={"JAVAC":"javac","JAR":"jar","D8":"d8","MANIFEST_LINK":"aapt2","ALIGN":"zipalign","MANIFEST_DUMP":"aapt2"}[name]
            visited.append(name)
            if name==fault:
                raise subprocess.CalledProcessError(2,[binary.name],output=private,stderr=private)
            if name=="D8":(Path(args[args.index("--output")+1])/"classes.dex").write_bytes(DEX)
            if name=="MANIFEST_LINK":
                with zipfile.ZipFile(args[args.index("-o")+1],"w") as z:z.writestr("AndroidManifest.xml","fixture-only")
            if name=="ALIGN":shutil.copyfile(args[-2],args[-1])
            return NS(stdout=MANIFEST.encode() if name=="MANIFEST_DUMP" else b"")
        with patch.object(Ksp,"run",subprocess_fixture):
            if fault is None:
                output=K["build"](gate,prefix,work)
                assert output==work/"l05-helper"/"aligned.apk"
                assert visited==list(order)
                with zipfile.ZipFile(output) as z:assert z.read("classes.dex")==DEX
            else:
                fail(lambda:K["build"](gate,prefix,work),"L05_HELPER_"+fault)
                assert visited==list(order[:number])
    print("L05_HELPER_PIPELINE 7/7 fake tools; exact failed stage stops, no raw details or real signing")


def signing_guard(tmp):
    p=D.parent/"tv-test-apk.py"
    module=ast.parse(p.read_text())
    func=next(x for x in module.body if isinstance(x,ast.FunctionDef) and x.name=="sign_pair")
    def require(cond,why):
        if not cond:raise ValueError(why)
    def no_source(*a,**k):
        raise ValueError("L05_SYNTHETIC_BUILDER_BOUNDARY")
    a={"apks":no_source,"ROOT":tmp}
    g=dict(require=require,A=a,os=os,module=lambda _:{name:LANE[name] for name in
           ("tv_live_channel_journey","tv_live_channel_tail","tv_live_channel_keep")})
    exec(compile(ast.Module(body=[func],type_ignores=[]),str(p),"exec"),g)
    mark(tmp,MODE)
    env={"GITHUB_ACTIONS":"true","GITHUB_RUN_ATTEMPT":"1","GITHUB_JOB":"android-test"}
    with patch.dict(os.environ,env,clear=True):
        invoke=lambda **opts:g["sign_pair"](None,None,None,None,None,**opts)
        fail(lambda:invoke(media=True,l05_helper=True),"L05_SYNTHETIC_BUILDER_BOUNDARY")
        for scope in (b"live-channel-tail",b"live-channel-keep"):
            mark(tmp,MODE.replace(b"live-channel-journey",scope))
            fail(lambda:invoke(media=True,l05_helper=True),"L05_SYNTHETIC_BUILDER_BOUNDARY")
        mark(tmp,MODE)
        for options in ({},{ "media":True,"xray_probe":True},{"media":True,"hls_only":True},
                        {"media":True,"p10_test_companion":True}):
            fail(lambda:invoke(l05_helper=True,**options),"L05_SIGN_SCOPE")
        mark(tmp,MODE.replace(b"live-channel-journey",b"home-history-view"))
        fail(lambda:invoke(media=True,l05_helper=True),"L05_SIGN_SCOPE")
        mark(tmp,MODE)
        with patch.dict(os.environ,{"GITHUB_RUN_ATTEMPT":"2"}):
            fail(lambda:invoke(media=True,l05_helper=True),"L05_SIGN_SCOPE")
    text=p.read_text()
    source=ast.get_source_segment(text,func)
    assert source.count('openssl("req"')==1 and 'k / "key.pk8"' in source and 'k/"key.pk8"' in source
    assert 'archive"](blob)==O["archive"](read(helper_unsigned))' in source
    print("L05_EXISTING_SIGN_ENTRY 9/9 scoped guard; one temporary signer in exact code; signing NOT_RUN")


def modal():
    pkg=J["PKG"];comp=pkg+"/.ui.activity.LiveActivity"
    ms=lambda token,label,rec,uid=10142,package=pkg,display=0:(
        f"  Window #0 Window{{{token} u0 {label}}}:\n"
        f"    mDisplayId={display} task=44\n"
        f"    mOwnerUid={uid} showForAllUsers=false package={package} appop=NONE\n"
        f"    mActivityRecord=ActivityRecord{{{rec} u0 {comp} t20}}\n")
    labels=J["modal_token"].__globals__
    w=labels["WMS_WINDOWS"]
    def dump(tag):
        return (labels["WMS_DISPLAYS"]+f"\n  mCurrentFocus=Window{{b1 u0 {tag}}}\n"+labels["WMS_TOKENS"]+"\n"+w+
                "\n"+ms("b1",tag,"dd")+ms("a1",comp,"dd")+"  mTopFocusedDisplayId=0\n")
    for tag in ("Live Source title not canonical","this is not a TV activity name"):
        raw=dump(tag)
        assert J["modal_token"](raw,"a1")=="b1"
    raw=dump("Source")
    for bad in (raw.replace("package="+pkg,"package=android",1),raw.replace("Record{dd","Record{ee",1),
                raw.replace("mOwnerUid=10142","mOwnerUid=110142",1),raw.replace("mDisplayId=0","mDisplayId=1",1),
                raw.replace("mTopFocusedDisplayId=0","mTopFocusedDisplayId=1"),raw.replace("Window #0 Window{a1","Window #0 Window{b1"),
                raw.replace(w,w+"\n"+w)):
        assert J["modal_token"](bad,"a1") is None
    assert J["modal_token"](raw,"b1") is None
    print("L05_WMS_SOURCE 10/10 same live ActivityRecord/task/UID/display, not dialog title")


with TemporaryDirectory(prefix="l05-host-contract-") as directory:
    tmp=Path(directory)
    markers(tmp)
    receipt(tmp)
    material=stage(tmp)
    batch(tmp,material)
    tail_batch(material)
    current_tail_receipt(tmp,material)
    current_keep_receipt(tmp,material)
    helper(tmp)
    exact_helper_pipeline(tmp)
    signing_guard(tmp)
    modal()
