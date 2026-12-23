# SPDX-License-Identifier: GPL-3.0-only
"""Independent host contract for the exact synthetic-mkv lane; never touches a device."""
import argparse
import ast
import contextlib
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock, patch

MODE = "synthetic-mkv"
SUITE = "TV593_ANDROID11_SYNTHETIC_MKV_VISUAL"
FINAL = "VERIFIED_MKV_VISUAL"
ABI = "arm64-v8a"
PKG = "com.fongmi.android.tv"
WHO = dict(run="501", attempt="1", source="a"*40, job="android-test")
PREFIX = "MEDIA_MKV_"
CUE = PREFIX+"SUBTITLE_CUE"
CUE_CHAIN=("CUE_TRACK","CUE_LEAD","CUE_ACTIVE","CUE_TAIL")
PAUSE = PREFIX+"PAUSE"
RESUME = PREFIX+"RESUME"
OPS = ["FULL","AUDIO","ASELECT","AUDIO","ACHECK","ACLOSE",
       "TEXT","TARM","TEXT","TCHECK","TCLOSE"]
MARKER = b"mode=synthetic-mkv\nrun=20261216t093457z-01\n"

def install_trace(t):
    return t[:2]==("adb","install")

def view_trace(t):
    return t[:6]==("shell","am","start","-W","-a","android.intent.action.VIEW")

def instrument_trace(t):
    return t[:3]==("shell","am","instrument")

def operations(traces):
    out=[]
    for row in traces:
        if row[0]=="adb" and row[1]=="get-state":
            continue
        if row[0]=="shell" and (row[1] in ("getprop","dumpsys","pidof","sha256sum")
                or row[1:3] in (("pm","path"),("pm","list"),("settings","get"))):
            continue
        out.append(row)
    return out

def reject(action, errors=(ValueError, AssertionError)):
    try:
        action()
    except errors:
        return
    raise AssertionError("failed open")

def scope(trace, product, helper):
    allowed = {
        ("shell","getprop","sys.boot_completed"),("shell","getprop","ro.build.version.sdk"),
        ("shell","getprop","ro.product.cpu.abilist"),("shell","getprop","ro.product.cpu.abi"),
        ("shell","getprop","ro.dalvik.vm.native.bridge"),("adb","get-state"),
        ("shell","dumpsys","window"),("shell","dumpsys","activity","activities"),
        ("shell","dumpsys","media_session"),("shell","dumpsys","package",product),
        ("shell","pm","list","packages",product),("shell","pm","path",product),
        ("shell","sha256sum","/data/app/fixture-app/base.apk"),("shell","pidof",product),
        ("shell","settings","get","secure","show_ime_with_hard_keyboard"),
        ("shell","pm","list","packages",helper),("shell","pm","path",helper),
        ("shell","sha256sum","/data/app/fixture-helper/base.apk"),
    }
    statements=operations(trace)
    assert set(trace)-set(statements)<=allowed,set(trace)-set(statements)-allowed
    for row in statements:
        assert row[:3]!=("shell","input","keyevent"),row  # explicit media transport is out of scope
        if view_trace(row):
            assert row[6:]==("-d","http://127.0.0.1:4123/tracks.mkv","-t","video/x-matroska",
                              "--es","title","AtlasMKVProof","-n",product+"/.ui.activity.ExternalActivity"),row
        if instrument_trace(row):
            assert len(row)==9 and row[7] in OPS and row[8]==helper+"/.WholeProof",row
        if install_trace(row):
            assert row[-1] in (ABI+".apk","media-helper.apk"),row
    return statements

def expected_controls(helper, ctl):
    return [("shell","am","instrument","-w","-r","-e","mode",p,helper+"/.WholeProof") for p in ctl]

def exact_mutation_trace(view, home, product, helper):
    port="tcp:4123"
    stop=("shell","am","force-stop",product)
    return [
        ("adb","start-server"),("shell","wm","dismiss-keyguard"),
        ("shell","settings","put","secure","show_ime_with_hard_keyboard","0"),
        ("shell","settings","put","system","screen_off_timeout","1800000"),
        ("adb","install","--streaming","--no-incremental",ABI+".apk"),
        ("shell","am","start","-W","-a","android.intent.action.MAIN","-c",
            "android.intent.category.LAUNCHER","-f","0x10200000","-n",home),
        ("adb","install","-t","--streaming","--no-incremental","media-helper.apk"),
        stop,("adb","reverse","--no-rebind",port,port),("shell",*view("MKV")),
        *expected_controls(helper, OPS),
        ("adb","reverse","--remove",port),stop,("adb","uninstall",helper),
        ("adb","uninstall",product),("adb","emu","kill"),("adb","kill-server"),
    ]

def verified_fields(body):
    assert body["v"]==8 and body["suite"]==SUITE and set(body["tests"])=={ABI},body
    assert body["environment"]=="ANDROID11_X86_64_ARM_TRANSLATION",body
    row=body["tests"][ABI]
    assert set(row["cases"])<= {"MEDIA_HOME","MEDIA_MKV"},row
    obs=row["observations"]
    assert all(k.startswith(PREFIX) for k in obs) and PAUSE not in obs and RESUME not in obs,obs
    if body["final"]==FINAL:
        assert row["install"]=="VERIFIED" and row["cases"]==dict(MEDIA_HOME="VERIFIED",MEDIA_MKV="VERIFIED")
        for k,v in (("FOREGROUND","VERIFIED"),("REQUESTS","VERIFIED"),("POSITION","POSITION_ADVANCED"),
                    ("PLAYBACK","VERIFIED"),("AUDIO","VERIFIED"),("TEXT","VERIFIED"),
                    ("AUDIO_SELECT","VERIFIED"),("AUDIO_READBACK","VERIFIED"),
                    ("TEXT_SELECT","VERIFIED"),("TEXT_READBACK","VERIFIED"),("SUBTITLE_CUE","VERIFIED")):
            assert obs[PREFIX+k]==v,(k,obs)
    return row,obs

def model_only():
    # Test the checker itself; this is not a replacement for the real isolated runner.
    fixed=lambda family:("am","start","-W","-a","android.intent.action.VIEW","-d",
              "http://127.0.0.1:4123/tracks.mkv","-t","video/x-matroska","--es","title",
              "AtlasMKVProof","-n",PKG+"/.ui.activity.ExternalActivity")
    helper="org.fingmi593.wholeproof"
    full=exact_mutation_trace(fixed,PKG+"/.ui.activity.HomeActivity",PKG,helper)
    assert scope(full,PKG,helper)==full
    for bad in [
        ("shell","input","keyevent","KEYCODE_MEDIA_PAUSE"),("shell","input","keyevent","KEYCODE_MEDIA_PLAY"),
        ("shell","am","instrument","-w","-r","-e","mode","SUBCUE",helper+"/.WholeProof"),
        ("adb","install","--streaming","--no-incremental","armeabi-v7a.apk"),
        ("shell",*fixed("MKV")[:6],"http://127.0.0.1:4123/index.m3u8",*fixed("MKV")[7:]),
        ("shell",*fixed("MKV")[:6],"http://127.0.0.1:4123/manifest.mpd",*fixed("MKV")[7:]),
        ("shell","getprop","persist.user.profile"),
    ]:
        reject(lambda:scope(full+[bad],PKG,helper))
    print("V8_TEST_CHECKER_SELF_CONTROL 7/7; NO_ANDROID / NO_PRODUCTION_CLAIM")

def load(project):
    s=project/"scripts/media-source"
    T=runpy.run_path(str(s/"tv-emulator-test.py"))
    G,C=T["MEDIA"],T["CI"]
    original=ast.parse((s/"test-tv-ci-media.py").read_bytes())
    names={"status","Scenario","view"}
    tree=ast.Module(body=[p for p in original.body if getattr(p,"name",None) in names],type_ignores=[])
    assert len(tree.body)==3
    f=ModuleType("existing_tv_fixture_projection")
    f.__dict__.update(globals(),T=T,G=G,C=C,ABI=ABI)
    exec(compile(tree,"<official fake ADB fixture projection>","exec"),f.__dict__)
    return s,T,G,C,f

def marker_checks(T, baseline=False):
    selector=T["LANES"]["select_mode"]
    with tempfile.TemporaryDirectory() as d:
        root=Path(d); p=root/".ac/fingmi593-tv-test"; p.parent.mkdir()
        p.write_bytes(MARKER)
        if baseline:
            reject(lambda:selector(root), (ValueError,))
        else:
            assert selector(root)==MODE
        for value in (b"mode=synthetic-mkv\n",MARKER.replace(b"synthetic-mkv",b"unrecognized"),
                MARKER+b"x\n",MARKER.replace(b"t093457",b"t993457"),
                MARKER.replace(b"-01",b"-00"),MARKER.replace(b"\n",b"\r\n")):
            p.write_bytes(value)
            reject(lambda:selector(root), (ValueError,))
    print("V8_EXPLICIT_MARKER", "NOT_IMPLEMENTED" if baseline else "VERIFIED", "six invalid refused")

def start_receipt(C, p):
    store=C["Receipt"](p,WHO)
    store.start(media=True,mkv_only=True,mkv_visual=True)
    assert store.load()["v"]==8 and store.load()["suite"]==SUITE
    for phase in ("RUNNER_READY","AVD_READY"):
        store.advance(phase)
    return store

def hosted_cases(s,T,G,C,F,staged):
    mkv=T["MEDIA_ASSETS"]["load_assets"](staged,WHO,mkv_only=True)
    assert set(mkv)=={"MKV"} and set(mkv["MKV"])=={"/tracks.mkv"}
    runpy.run_path(str(s/"tv-ci-pinned-media.py"))["attest_staged"](mkv,mkv_only=True)
    helper=G["PACKAGE"]
    recoveries=("AUDIO_REBUFFER_RECOVERS","AUDIO_ZERO_RATE_RECOVERS")
    waits=("AUDIO_REBUFFER_PERSISTS","AUDIO_REBUFFER_REPLACES_OWNER","AUDIO_REBUFFER_REPLACES_RECORD","AUDIO_PAUSED_AFTER_SELECT",
           "AUDIO_STALE_OWNER_PID","AUDIO_FOREIGN_FOREGROUND")
    class Narrow(F.Scenario):
        modal=None
        audio=False
        text=False
        active=None
        audio_transition=None
        audio_snapshots=0
        def shell(self,*a,**kw):
            if self.audio_snapshots==3 and ((a==("pidof",PKG) and self.name=="AUDIO_STALE_OWNER_PID") or
                (a==("dumpsys","window") and self.name=="AUDIO_FOREIGN_FOREGROUND")):
                self.trace.append(("shell",*a))
                return "9090" if a[0]=="pidof" else "mCurrentFocus=Window{1 u0 android/.PermissionActivity}"
            if a==("dumpsys","media_session") and self.audio_transition:
                self.trace.append(("shell",*a))
                self.audio_snapshots+=1
                n=self.audio_snapshots
                scenario=self.audio_transition
                if scenario=="AUDIO_PAUSED_AFTER_SELECT":
                    return F.status("AtlasMKVProof",7000,"PAUSED(2)","0.0")
                if n==2 and scenario=="AUDIO_REBUFFER_REPLACES_OWNER":
                    return F.status("AtlasMKVProof",7100,"BUFFERING(6)","0.0",owner=(34502,19876,0))
                if n==2 and scenario=="AUDIO_REBUFFER_REPLACES_RECORD":
                    return F.status("AtlasMKVProof",7100,"BUFFERING(6)","0.0").replace(
                            "androidx.media3.session.id.synthetic","androidx.media3.session.id.replacement")
                if scenario=="AUDIO_REBUFFER_PERSISTS" or n<=2:
                    state="PLAYING(3)" if scenario=="AUDIO_ZERO_RATE_RECOVERS" else "BUFFERING(6)"
                    return F.status("AtlasMKVProof",7000,state,"0.0")
                self.audio_transition=None
                return F.status("AtlasMKVProof",7600)
            if a==("getprop","ro.build.version.sdk") and self.name=="WRONG_API":
                self.trace.append(("shell",*a))
                return "28"
            if a==("getprop","ro.dalvik.vm.native.bridge") and self.name=="WRONG_BRIDGE":
                self.trace.append(("shell",*a))
                return ""
            if a[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
                assert a==F.view("MKV"),a
            if a[:6]!=("am","instrument","-w","-r","-e","mode"):
                return super().shell(*a,**kw)
            assert self.active and self.active[0]=="MKV" and a[7]==helper+"/.WholeProof",a
            op=a[6]; assert op in OPS,op
            self.trace.append(("shell",*a));self.controls.append(op)
            ok=True
            if op in ("AUDIO","TEXT"):
                ok=self.modal is None
                if ok:self.modal=op
            elif op in ("ASELECT","TARM"):
                target="AUDIO" if op.startswith("A") else "TEXT"
                assert self.modal==target,(self.modal,op)
                if self.name==target+"_CLICK_REFUSED":
                    ok=False
                else:
                    setattr(self,target.lower(),self.name!=target+"_ACK_NO_READBACK")
                    self.modal=None
                    if self.name=="TITLE_LOST_AFTER_AUDIO_SELECT" and op=="ASELECT":
                        self.switch_away=True
                    if op=="ASELECT" and self.name in (*recoveries,*waits):
                        self.audio_transition=self.name
            elif op in ("ACHECK","TCHECK"):
                target="AUDIO" if op.startswith("A") else "TEXT"
                assert self.modal==target
                ok=getattr(self,target.lower())
            elif op in ("ACLOSE","TCLOSE"):
                assert self.modal==("AUDIO" if op=="ACLOSE" else "TEXT")
                ok=self.name!=self.modal+"_CLOSE_REFUSED"
                if ok:self.modal=None
            finish = ("INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"
                      if ok else "INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n")
            opening = ""
            if ok and op in ("AUDIO","TEXT"):
                opening = "INSTRUMENTATION_STATUS: probe=TRACK_CHIP_CLICKED\nINSTRUMENTATION_STATUS_CODE: 1\n"
            if ok and op in ("ACLOSE","TCLOSE"):
                opening="INSTRUMENTATION_STATUS: probe=TRACK_CLOSE_WITNESSED\nINSTRUMENTATION_STATUS_CODE: 1\n"
            if self.name == "AUDIO_RESULT_WITHOUT_OPEN" and op == "AUDIO":
                opening=""
            if self.name == "TEXT_RESULT_BEFORE_OPEN" and op == "TEXT":
                return SimpleNamespace(returncode=0,stdout=finish+opening)
            if self.name == "TEXT_RESULT_WRONG_STATUS" and op == "TEXT":
                opening=opening.replace("STATUS_CODE: 1","STATUS_CODE: 0")
            if self.name == "TEXT_RESULT_WITH_CRASH" and op == "TEXT":
                finish="INSTRUMENTATION_RESULT: shortMsg=Process crashed.\n"+finish
            if self.name == "MKV_CRASH_AND_OWNER_CHANGE" and op == "AUDIO":
                assert self.modal=="AUDIO"
                self.modal=None  # The fixture's earlier window no longer exists.
                finish="INSTRUMENTATION_RESULT: shortMsg=Process crashed.\n"+finish
            return SimpleNamespace(returncode=0,stdout=opening+finish)
    successful=None
    modes=("EXPECTED","PIXELS_NOT_WITNESSED","WRONG_API","WRONG_BRIDGE","WRONG_INSTALLED_APK","WRONG_INSTALLED_ABI",
           "OLD_APK","MKV_LAST_POLL_ONE_UPDATE","AUDIO_ACK_NO_READBACK","TEXT_ACK_NO_READBACK",
           "AUDIO_CLOSE_REFUSED","TEXT_CLOSE_REFUSED","AUDIO_CLICK_REFUSED","TITLE_LOST_AFTER_AUDIO_SELECT",
           "AUDIO_RESULT_WITHOUT_OPEN","TEXT_RESULT_BEFORE_OPEN","TEXT_RESULT_WRONG_STATUS","TEXT_RESULT_WITH_CRASH",
           "MKV_OWNER_CHANGED_BEFORE_CONTROLS","MKV_TRANSIENT_DURING_NARROW","MKV_CRASH_AND_OWNER_CHANGE",
           *recoveries,*waits)
    for label in modes:
        with tempfile.TemporaryDirectory() as d:
            p=Path(d).resolve();pair=p/"media-pair";pair.mkdir(mode=0o700)
            fake=b"PK\3\4negative control: fake adb fixture only"
            helper_stub=b"PK\x03\x04test-only fake helper"
            n=Narrow(label,fake)
            (pair/(ABI+".apk")).write_bytes(fake)
            pack={**WHO,"run":"752"} if label=="OLD_APK" else WHO
            (pair/"signed-pair.json").write_text(json.dumps(dict(identity=pack,sha256={ABI:n.sha})))
            (pair/"media-helper.apk").write_bytes(helper_stub)
            (pair/"media-helper.json").write_text(json.dumps(dict(identity=WHO,size=len(helper_stub),sha256=n.helper_pin)))
            receipt=start_receipt(C,p/"receipt"); forbid=Mock(side_effect=AssertionError("NON_MKV_JOB_FORBIDDEN"))
            def visual_double(_env,_server,_controls,observe,_sleep,_clock,*,explain,catalog):
                assert label in ("EXPECTED","PIXELS_NOT_WITNESSED",*recoveries)
                for step in CUE_CHAIN:
                    if step=="CUE_ACTIVE" and label=="PIXELS_NOT_WITNESSED":
                        observe(step,"ASSERTION_NOT_MET")
                        return False
                    observe(step,"VERIFIED")
                return True
            visual=Mock(side_effect=visual_double)
            gl=T["isolated"].__globals__
            with patch.dict(gl,REPORT=receipt,adb=n.adb,shell=n.shell,wait=n.wait,
                probe=Mock(),sdk_tools=Mock(),call=Mock(),time=SimpleNamespace(monotonic=n.clock,sleep=n.sleep),
                **dict.fromkeys(("batch","manifest","resume_suite","qr_suite","media_suite","draft_suite",
                                 "xray_setup","xray_switch","one_worker","core_state","make_clip"),forbid)), \
                patch.dict(G,loopback=n.server), patch.dict(T["CUE"],run=visual), \
                patch.dict(T["MEDIA_ASSETS"],load_assets=Mock(return_value=mkv)), \
                patch.object(T["sp"],"Popen",return_value=n.proc) as spawn,contextlib.redirect_stdout(io.StringIO()) as transcript:
                failure=None
                try:T["isolated"](p/"phone-avd",p,pair,mode=MODE)
                except T["Stop"] as err:failure=C["failure"](str(err))
                forbid.assert_not_called()
                if label=="OLD_APK":
                    spawn.assert_not_called()
                    assert not n.trace,n.trace
            receipt.finish(failure);body=receipt.load()
            row,obs=verified_fields(body)
            acts=scope(n.trace,PKG,helper)
            views=[t for t in acts if view_trace(t)]
            controls=[t[7] for t in acts if instrument_trace(t)]
            assert visual.call_count==int(label in ("EXPECTED","PIXELS_NOT_WITNESSED",*recoveries))
            if label in ("EXPECTED",*recoveries):
                assert obs.get(CUE)=="VERIFIED" and all(obs.get(PREFIX+k)=="VERIFIED" for k in CUE_CHAIN)
                assert body["final"]==FINAL and controls==OPS
                assert acts==exact_mutation_trace(F.view,T["HOME"],PKG,helper),(acts,exact_mutation_trace(F.view,T["HOME"],PKG,helper))
                assert views==[("shell",*F.view("MKV"))]
                if label=="EXPECTED":
                    successful=body
                else:
                    log=transcript.getvalue()
                    assert n.audio_snapshots==3 and log.count("MEDIA MKV AUDIO_REOPEN PLAYING_RECOVERED")==1
                    assert "MEDIA MKV AUDIO_REOPEN "+("BUFFERING" if label==recoveries[0] else "RATE_UNAVAILABLE") in log
            else:
                assert body["final"]!=FINAL,(label,body)
                if label=="PIXELS_NOT_WITNESSED":
                    assert body["final"]=="INCOMPLETE" and controls==OPS
                    assert obs.get(PREFIX+"CUE_LEAD")=="VERIFIED" and obs.get(PREFIX+"CUE_ACTIVE")=="ASSERTION_NOT_MET"
                    assert PREFIX+"CUE_TAIL" not in obs and obs.get(CUE)=="ASSERTION_NOT_MET"
                elif label in ("WRONG_API","WRONG_BRIDGE","WRONG_INSTALLED_APK","WRONG_INSTALLED_ABI","OLD_APK"):
                    assert len(views)==0 and not controls and not row["cases"] and row["install"]!="VERIFIED"
                    assert len([x for x in acts if install_trace(x)])==int(label.startswith("WRONG_INSTALLED_"))
                elif label=="MKV_LAST_POLL_ONE_UPDATE":
                    assert not controls and obs.get(PREFIX+"PLAYBACK")!="VERIFIED"
                elif label.endswith("_ACK_NO_READBACK"):
                    kind=label.split("_",1)[0]
                    assert obs.get(PREFIX+kind+"_SELECT")=="VERIFIED" and obs.get(PREFIX+kind+"_READBACK")=="ASSERTION_NOT_MET"
                    assert obs.get(PREFIX+kind)=="ASSERTION_NOT_MET",obs
                elif label.endswith("_CLOSE_REFUSED"):
                    kind=label.split("_",1)[0]
                    assert obs.get(PREFIX+kind+"_SELECT")==obs.get(PREFIX+kind+"_READBACK")=="VERIFIED"
                    assert obs.get(PREFIX+kind)=="ASSERTION_NOT_MET",obs
                    if kind=="AUDIO":assert "TARM" not in controls,controls
                elif label in ("AUDIO_RESULT_WITHOUT_OPEN","TEXT_RESULT_BEFORE_OPEN","TEXT_RESULT_WRONG_STATUS","TEXT_RESULT_WITH_CRASH"):
                    kind=label.split("_",1)[0]
                    expected = ["FULL","AUDIO","TEXT"] if kind=="AUDIO" else OPS[:7]
                    assert controls==expected,controls
                    assert body["final"]=="INCOMPLETE"
                    assert obs.get(PREFIX+"PLAYBACK")=="VERIFIED" and obs.get(CUE)=="NOT_RUN",obs
                    assert obs.get(PREFIX+kind)=="ASSERTION_NOT_MET",obs
                    assert obs.get(PREFIX+kind+"_SELECT")==obs.get(PREFIX+kind+"_READBACK")=="NOT_RUN",obs
                elif label in ("MKV_OWNER_CHANGED_BEFORE_CONTROLS","MKV_TRANSIENT_DURING_NARROW"):
                    expected=[] if label=="MKV_OWNER_CHANGED_BEFORE_CONTROLS" else ["FULL","AUDIO"]
                    assert body["final"]=="INCOMPLETE" and controls==expected,controls
                    assert obs.get(PREFIX+"PLAYBACK")=="VERIFIED" and obs.get(CUE)=="NOT_RUN",obs
                    for case in ("TEXT","AUDIO_SELECT","AUDIO_READBACK","TEXT_SELECT","TEXT_READBACK"):
                        assert obs.get(PREFIX+case)=="NOT_RUN",obs
                    assert obs.get(PREFIX+"AUDIO")==("ASSERTION_NOT_MET" if expected else "NOT_RUN"),obs
                    assert "34501" not in json.dumps(body) and "19876" not in json.dumps(body)
                elif label=="MKV_CRASH_AND_OWNER_CHANGE":
                    assert body["final"]=="INCOMPLETE" and controls==["FULL","AUDIO"],controls
                    assert obs.get(PREFIX+"PLAYBACK")=="VERIFIED" and obs.get(CUE)=="NOT_RUN",obs
                    assert obs.get(PREFIX+"AUDIO")=="ASSERTION_NOT_MET",obs
                    for key in ("TEXT","AUDIO_SELECT","AUDIO_READBACK","TEXT_SELECT","TEXT_READBACK"):
                        assert obs.get(PREFIX+key)=="NOT_RUN",obs
                    log=transcript.getvalue()
                    assert "MEDIA MKV AUDIO_GATE OPEN:PROTOCOL" in log
                    assert log.count("MEDIA MKV SESSION_OWNER CHANGED")==1
                elif label in waits:
                    log=transcript.getvalue()
                    assert controls==["FULL","AUDIO","ASELECT"],controls
                    assert obs.get(PREFIX+"AUDIO_SELECT")=="VERIFIED" and obs.get(PREFIX+"AUDIO_READBACK")=="NOT_RUN"
                    assert obs.get(PREFIX+"TEXT")=="NOT_RUN" and obs.get(CUE)=="NOT_RUN",obs
                    expected={waits[0]:("AUDIO_REOPEN RECOVERY_NOT_WITNESSED",7),
                              waits[1]:("SESSION_OWNER CHANGED",2),
                              waits[2]:("SESSION_CONTINUITY RECORD_CHANGED",2),
                              waits[3]:("AUDIO_REOPEN NON_TRANSIENT_STATE",3),
                              waits[4]:("SESSION_OWNER PID_MISMATCH",3),
                              waits[5]:("SESSION_CONTINUITY FOREGROUND_CHANGED",3)}[label]
                    assert "MEDIA MKV "+expected[0] in log and n.audio_snapshots==expected[1],(log,n.audio_snapshots,expected)
                elif label=="TITLE_LOST_AFTER_AUDIO_SELECT":
                    assert controls==["FULL","AUDIO","ASELECT"],controls
                    assert obs.get(PREFIX+"AUDIO_SELECT")=="VERIFIED" and obs.get(PREFIX+"AUDIO_READBACK")=="NOT_RUN"
                    assert obs.get(PREFIX+"TEXT")=="NOT_RUN",obs
                else:
                    assert label=="AUDIO_CLICK_REFUSED"
                    assert obs.get(PREFIX+"AUDIO_SELECT")=="ASSERTION_NOT_MET" and "ACHECK" not in controls
            receipt.export(p/"export","success" if label in ("EXPECTED",*recoveries) else "failure")
            fp=p/"export/receipt.json";assert [x.name for x in fp.parent.iterdir()]==[fp.name]
            assert 0<fp.stat().st_size<=8192
            assert C["Receipt"](fp.parent,WHO).load()==body
            print("V8_ACTUAL_RUNNER_DOUBLE",label,body["final"],len(views),"VIEW",','.join(controls) or "NO_CONTROLS",fp.stat().st_size)
    assert successful
    return successful

def corrupted_receipts(C, success):
    mutations = [
        lambda b,r,o:o.pop(PREFIX+"CUE_ACTIVE"),
        lambda b,r,o:o.__setitem__(PREFIX+"CUE_LEAD","ASSERTION_NOT_MET"),
        lambda b,r,o:o.__setitem__(CUE,"NOT_RUN"),
        lambda b,r,o:o.__setitem__(PAUSE,"VERIFIED"),
        lambda b,r,o:o.__setitem__(RESUME,"VERIFIED"),
        lambda b,r,o:r["cases"].__setitem__("MEDIA_DASH","VERIFIED"),
        lambda b,r,o:r["cases"].__setitem__("MEDIA_HLS","VERIFIED"),
        lambda b,r,o:r["cases"].pop("MEDIA_HOME"),
        lambda b,r,o:r.__setitem__("install","NOT_RUN"),
        lambda b,r,o:o.pop(PREFIX+"AUDIO_READBACK"),
        lambda b,r,o:o.__setitem__(PREFIX+"TEXT_READBACK","ASSERTION_NOT_MET"),
        lambda b,r,o:o.__setitem__(PREFIX+"TEXT_SELECT","NOT_RUN"),
        lambda b,r,o:b.__setitem__("final","VERIFIED_MEDIA"),
        lambda b,r,o:b["tests"].__setitem__("armeabi-v7a",deepcopy(r)),
    ]
    for mutate in mutations:
        body=deepcopy(success);row=body["tests"][ABI]
        mutate(body,row,row["observations"])
        reject(lambda:C["check"](body),(ValueError,))
    print("V8_RECEIPT_TAMPER_CONTROLS",len(mutations),"NO_ACK_AS_READBACK_OR_LEGACY_PASS")

if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("staged_fixtures",type=Path,nargs="?")
    a.add_argument("--project",type=Path,default=Path(__file__).resolve().parents[2])
    mode=a.add_mutually_exclusive_group()
    mode.add_argument("--self-test",action="store_true")
    mode.add_argument("--baseline",action="store_true")
    c=a.parse_args()
    os.umask(0o077)
    model_only()
    if not c.self_test:
        s,T,G,C,F=load(c.project.resolve())
        if os.environ.get("GITHUB_ACTIONS")=="true":
            WHO=C["identity"](os.environ)
        marker_checks(T,c.baseline)
        if c.baseline:
            forbid=Mock(side_effect=AssertionError("baseline must reject mode before probing"))
            with patch.dict(T["isolated"].__globals__,probe=forbid):
                reject(lambda:T["isolated"](Path("."),Path("."),Path("."),mode=MODE),(T["Stop"],))
            forbid.assert_not_called()
            print("V6_RUNNER_REJECTS_UNIMPLEMENTED_V8_BEFORE_PROBE")
        else:
            assert C["version_for_mode"](MODE)==123
            for gate in (C, T["CI"]):
                prior=gate["version_for_mode"]
                gate["version_for_mode"]=lambda m,prior=prior: 8 if m==MODE else prior(m)
            assert c.staged_fixtures is not None, "supply the previously staged MKV-only folder"
            corrupted_receipts(C,hosted_cases(s,T,G,C,F,c.staged_fixtures.resolve(strict=True)))
            additional=s/"mkv-controls"
            runpy.run_path(str(additional/"test-tail.py"))["check"]()
            runpy.run_path(str(additional/"test-runner.py"))["check"](c.staged_fixtures.resolve(strict=True),WHO)
