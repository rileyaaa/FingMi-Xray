"""Genuine FFmpeg/HTTP and existing receipt plus fake Android, no real signatures."""
from unittest.mock import patch
from hashlib import sha256
import ast
import os
import time
from pathlib import Path
import re
import runpy
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from urllib.request import Request,urlopen
from xml.etree import ElementTree as E

HERE=Path(__file__).resolve().parent
CI=runpy.run_path(str(HERE.parent/"tv-ci-receipt.py"))
L=runpy.run_path(str(HERE.parent/"tv-ci-lane.py"))
H=runpy.run_path(str(HERE/"hosted.py"))
N,F,FX=H["N"],H["N"]["F"],H["FX"]
ST=H["ST"]
U=runpy.run_path(str(HERE/"test-focus-evidence.py"))
K=runpy.run_path(str(HERE/"build_helper.py"))
ABI,APP,HELPER,CASE,STEPS=H["ABI"],H["APP"],H["PULSE"],H["CASE"],H["STEPS"]
STOCK=b"PK\x03\x04P06 fixture package bytes";PROBE=b"PK\x03\x04P06 fixture helper bytes"
PIN=sha256(STOCK).hexdigest();HELP=sha256(PROBE).hexdigest()
WHO=dict(job="android-test",run="1900",attempt="1",source="a"*40)
MARK=b"mode=full\nscope=tv-exo-audio-focus\nrun=20261220t020908z-01\n"
PACKAGE=APP+":id/"
ACT=".ui.activity."
ABS=json_absent='\n'.join((
 "MEDIA SESSION SERVICE (dumpsys media_session)","","0 sessions listeners.",
 "Global priority session is null","User Records:","Record for full_user=0",
 "  Volume key long-press listener: null","  Volume key long-press listener package: null",
 "  Media key listener: null","  Media key listener package: null",
 "  OnMediaKeyEventDispatchedListener: added 0 listener(s)",
 "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)",
 "  Last MediaButtonReceiver: PendingIntent{old com.fongmi.android.tv}",
 "  Media button session is null","  Sessions Stack - have 0 sessions:",
 "Audio playback (lastly played comes first)","  uid=10051 packages=com.fongmi.android.tv"))

class Stop(Exception):pass
def proc(code=0,out=""):return SimpleNamespace(returncode=code,stdout=out)
def refusal(work,why):
    try:work()
    except (Stop,OSError,ValueError) as error:
        assert str(error)==why,(why,error)
    else:raise AssertionError(why)

def boot(root,who=WHO):
    r=CI["Receipt"](root,who)
    r.start(regression=True,p06_audio_focus=True)
    for p in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(p)
    return r

def fixed_pair(dst):
    dst.mkdir(mode=0o700)
    work=ST["scratch"](CI,dst,WHO)
    pair=work/"pair";pair.mkdir(mode=0o700)
    leaves={"arm64-v8a.apk":STOCK,"media-helper.apk":PROBE,
            "signed-pair.json":CI["canonical"](dict(identity=WHO,sha256={ABI:PIN})),
            "media-helper.json":CI["canonical"](dict(identity=WHO,size=len(PROBE),sha256=HELP))}
    # Hosted preflight ordinarily starts with umask 0022; fake files must
    # obey the same private shape as the real one-shot test signature.
    for name,data in leaves.items():
        with (pair/name).open("xb") as out:
            os.fchmod(out.fileno(),0o600)
            out.write(data)
    return work,pair

def preflight(root):
    p=root/"project";p.mkdir();m=p/".ac";m.mkdir();f=m/"fingmi593-tv-test"
    f.write_bytes(MARK)
    assert L["select_mode"](p)=="full" and L["tv_exo_audio_focus"](p) and L["tv_stock_with_helper_pack"](p)
    assert not L["xray_probe"](p) and not L["tv_stock_only_pack"](p)
    for bad in (MARK.replace(b"full",b"synthetic-media"),MARK+b"\n",MARK.replace(b"20261220",b"20260230"),
                MARK.replace(b"z-01",b"z-00"),MARK.replace(b"\n",b"\r\n"),MARK.replace(b"=tv-",b"= tv-")):
        f.write_bytes(bad); assert not L["tv_exo_audio_focus"](p)
        refusal(lambda:L["select_mode"](p),"TV_TEST_MODE_REQUIRED")
    for old in (b"tv-live-guide-late",b"tv-home-history-view",b"tv-local-lines",b"tv-vod-profiles"):
        f.write_bytes(MARK.replace(b"tv-exo-audio-focus",old))
        assert L["select_mode"](p)=="full" and not L["tv_exo_audio_focus"](p)
    print("P06_MARKER_ONLY 11/11")

def staged(root):
    work,pair=fixed_pair(root/"pack")
    H["stage_assets"](CI,work,WHO,PIN)
    got=H["staged"](CI,pair,WHO,PIN)
    REF=work/"p06-media"/H["MEDIA"]
    saved=REF.read_bytes()
    assert got.clip==saved and got.stock_sha==PIN and got.helper_sha==HELP
    REF.write_bytes(saved[:-1]+bytes((saved[-1]^1,)))
    refusal(lambda:H["staged"](CI,pair,WHO,PIN),"P06_FIXTURE_DIGEST")
    REF.write_bytes(saved)
    wrong=dict(WHO,source="b"*40)
    refusal(lambda:H["staged"](CI,pair,wrong,PIN),"L04_STAGE_OWNER")
    helper=pair/"media-helper.apk"
    helper.write_bytes(PROBE+b"x")
    refusal(lambda:H["staged"](CI,pair,WHO,PIN),"RECEIPT_FILE")
    helper.write_bytes(PROBE)
    assert H["staged"](CI,pair,WHO,PIN)==got
    return work,pair,got

def node(parent,rid="",text="",box=(0,0,1000,1000),focus=False,action=False,cls="android.view.View"):
    a,b,c,d=box
    return E.SubElement(parent,"node",{"resource-id":PACKAGE+rid if rid else "","text":text,
        "package":APP,"class":cls,"bounds":f"[{a},{b}][{c},{d}]","enabled":"true",
        "focusable":"true" if action else "false","focused":"true" if focus else "false",
        "clickable":"true" if action else "false"})

class Child:
    def __init__(self,d):
        self.d=d;self.returncode=None;self.stdout=None
    def communicate(self,timeout):
        d=self.d
        if d.arm+8.5>d.t+timeout:raise AssertionError("fixture scheduler violated pulse time")
        d.t=max(d.t,d.arm+8.5)
        d.freed=d.t
        self.returncode=0
        return ("INSTRUMENTATION_RESULT: focus593=REQUEST_GRANTED_AND_ABANDONED\nINSTRUMENTATION_CODE: -1\n"
                if d.variant!="bad_ack" else "INSTRUMENTATION_CODE: 0\n",None)
    def poll(self):return self.returncode
    def kill(self):self.returncode=-9;self.d.kills+=1
    def wait(self,timeout):return self.returncode

class Guest:
    def __init__(self,variant,clip):
        self.variant,self.clip,self.t=variant,clip,100.
        self.pkg={};self.calls=[];self.host=None;self.static={}
        self.screen="boot";self.focus="vod";self.origin=None;self.editor="";self.arm=self.freed=None
        self.menu_at=None;self.start=None;self.pulses=0;self.kills=0;self.back_video=0
        if variant=="preexisting":self.pkg[HELPER]=(10073,HELP)
    def clock(self):return self.t

    def wait(self,fn,why,budget):
        end=self.t+budget
        while self.t<end:
            out=fn()
            if out:return out
            self.t+=.25
            time.sleep(.001)  # bounded, allow real HTTP worker completion
        raise Stop(why)

    def fetch(self,relative, expected=None):
        req=Request(self.origin+relative,headers={"Range":expected} if expected else {})
        with urlopen(req,timeout=2) as response:
            assert response.status==(206 if expected else 200)
            data=response.read()
        time.sleep(.015)  # body delivery is genuinely journaled by another thread
        return data

    def xml(self):
        root=E.Element("hierarchy")
        if self.screen=="home":
            node(root,"title",FX["SOURCE"] if self.origin else "FongMi-Xray",(0,0,170,35))
            grid=node(root,"recycler",box=(0,50,1000,700))
            row=node(grid,"row_content",box=(4,60,400,130),cls="androidx.leanback.widget.HorizontalGridView")
            for label,role,x in (("Vod","vod",10),("Setting","setting",100)):
                tile=node(row,"card",box=(x,65,x+79,125),focus=self.focus==role,action=True)
                node(tile,"text",label,(x+4,75,x+55,108))
        elif self.screen=="setting":
            node(root,"player",box=(15,100,600,150),focus=self.focus=="player",action=True)
            vod=node(root,"vod",box=(15,180,600,240),focus=self.focus=="vod",action=True)
            node(vod,"vodUrl",FX["SOURCE"] if self.origin else "",(30,186,232,220))
        elif self.screen=="engine":
            eng=node(root,"engine",box=(15,100,600,150),action=True,focus=True)
            node(eng,"engineText","MPV" if self.variant=="wrong_engine" else "EXO",(100,102,250,144))
        elif self.screen=="editor":
            node(root,"text",self.editor,(15,110,570,165),focus=self.focus=="text",action=True,cls="android.widget.EditText")
            node(root,"positive","OK",(20,190,190,230),focus=self.focus=="positive",action=True)
        elif self.screen=="catalog":
            tabs=node(root,"recycler",box=(0,8,950,60))
            node(tabs,"text",N["V"]["CATEGORY"],(12,11,155,57),focus=self.focus=="tab",action=True)
            pg=node(root,"pager",box=(0,65,1000,950))
            grid=node(pg,"recycler",box=(6,75,950,940))
            card=node(grid,"card",box=(14,100,245,345),focus=self.focus=="card",action=True)
            node(card,"name",FX["TITLE"],(24,310,234,340))
        else:raise AssertionError("unexpected XML request for "+self.screen)
        return E.tostring(root,encoding="unicode")

    def next(self,key):
        z=self.screen
        if z=="home":
            if key=="DPAD_RIGHT":assert self.focus=="vod";self.focus="setting"
            elif key=="DPAD_LEFT":assert self.focus=="setting";self.focus="vod"
            elif key=="DPAD_CENTER":
                if self.focus=="setting":self.screen="setting";self.focus="player"
                else:
                    assert self.focus=="vod" and self.origin
                    self.fetch(FX["API"]+"?ac=detail&t=1&pg=1")
                    self.screen="catalog";self.focus="tab"
        elif z=="setting":
            if key=="DPAD_DOWN":assert self.focus=="player";self.focus="vod"
            elif key=="BACK":self.screen="home";self.focus="setting"
            elif key=="DPAD_CENTER":
                self.screen="engine" if self.focus=="player" else "editor"
                self.focus="engine" if self.screen=="engine" else "text"
        elif z=="engine":
            assert key=="BACK";self.screen="setting";self.focus="player"
        elif z=="editor":
            if key=="DPAD_DOWN":assert self.focus=="text";self.focus="positive"
            else:
                assert key=="DPAD_CENTER" and self.focus=="positive" and self.editor.endswith(FX["CONFIG"])
                self.origin=self.editor.removesuffix(FX["CONFIG"])
                self.fetch(FX["CONFIG"]);self.fetch(FX["API"])
                if self.variant=="early_fetch":self.fetch(FX["CLIP"],"bytes=0-1023")
                self.screen="setting";self.focus="vod"
        elif z=="catalog":
            if key=="DPAD_DOWN":assert self.focus=="tab";self.focus="card"
            elif key=="BACK":self.screen="home";self.focus="vod"
            else:
                assert key=="DPAD_CENTER" and self.focus=="card"
                self.fetch(FX["API"]+"?ac=detail&ids=atlas-audio-focus")
                self.screen="preview"
                if self.variant=="no_repeat_already_playing":
                    assert self.fetch(FX["CLIP"])==self.clip
                    self.start=self.t
        elif z=="preview":
            if key=="DPAD_DOWN":self.screen="line"
            else:assert key=="BACK";self.screen="catalog";self.focus="card"
        elif z=="line":
            assert key=="DPAD_DOWN";self.screen="episode"
        elif z=="episode":
            assert key=="DPAD_CENTER"
            if self.variant=="no_repeat_already_playing":
                assert self.calls.count("episode:KEYCODE_DPAD_CENTER")==1
                return
            if self.start is None:
                a=self.fetch(FX["CLIP"],"bytes=0-1023")
                if self.variant!="partial_body":
                    b=self.fetch(FX["CLIP"],"bytes=1024-")
                    assert a+b==self.clip
                self.start=self.t
                if self.variant=="starts_before_fullscreen":return
            self.screen="full"
        elif z=="full":
            if key=="MENU":
                assert self.menu_at is None
                self.menu_at=self.t
                return
            assert key=="BACK"
            self.back_video+=1
            self.screen="preview"
        else:raise AssertionError((z,key))

    def media(self):
        if self.screen not in ("full","preview","line","episode") or self.start is None:return ABS
        pos=max(200,int(1000*(self.t-self.start)))
        stamp=int(self.t*1000)
        state="PLAYING(3)"
        if self.arm is not None and self.freed is None:
            if self.variant!="not_paused":state="PAUSED(2)"
            pos=int(1000*(self.arm-self.start))
            stamp=int((self.arm+.015)*1000)
        if self.freed is not None:
            pos=int(1000*(self.t-self.start-8.5))
            if self.variant=="seek_after":pos+=8000
        return U["raw"](state,pos,stamp,episode="Wrong Episode" if self.variant=="wrong_episode" else F["EPISODE"])

    def audio(self):
        line=U["line"]
        if self.screen!="full":
            return U["dump"](line(APP,10051,"GAIN")) if self.variant=="lingering_focus" else U["dump"]()
        if self.arm is not None and self.freed is None:
            return U["dump"](line(APP,10051,"GAIN","LOSS_TRANSIENT"),line(HELPER,10073,"GAIN_TRANSIENT",client="Helper@p"))
        return U["dump"](line(APP,10051,"GAIN"))

    def adb(self,*a,timeout,check=False):
        self.t+=.03
        if a==("reverse","--list"):
            serial="host" if self.variant=="starts_before_fullscreen" else "(reverse)"
            return proc(out=serial+" "+self.host+" "+self.host+"\n" if self.host else "")
        if a[:2]==("reverse","--no-rebind"):
            assert not self.host and a[2]==a[3]
            self.host=a[2];self.calls.append("ATTACH_REVERSE")
            return proc()
        if a[:2]==("reverse","--remove"):
            assert self.host==a[2];self.host=None;self.calls.append("REMOVE_REVERSE");return proc()
        if a[0]=="install":
            self.pkg[HELPER]=(10073,HELP if self.variant!="wrong_hash" else "c"*64)
            self.calls.append("INSTALL_HELPER")
            if self.variant=="late_install":raise Stop("TIMEOUT")
            return proc(out="Performing Streamed Install\nSuccess\n")
        if a[0]=="uninstall":
            self.calls.append("REMOVE_HELPER" if a[1]==HELPER else "REMOVE_STOCK")
            if self.variant=="cleanup_fails" and a[1]==HELPER:return proc(1)
            self.pkg.pop(a[1]);return proc(out="Success\n")
        raise AssertionError(a)

    def sh(self,*a,timeout=16,check=True):
        assert timeout>0
        self.t+=.044
        if a[:2]==("sh","-c"):
            slot=N["SHOT"]
            assert a==("sh","-c",slot["SCRIPT"]) and check is False and timeout<=3
            chunks=[f"\n{tag}\n"+self.sh(*args) for tag,args in slot["SLOTS"]]
            return proc(out="".join(chunks)+"\n"+slot["END"]+"\n")
        if a[:3]==("pm","list","packages"):
            item=a[6]
            return f"package:{item} uid:{self.pkg[item][0]}" if item in self.pkg else ""
        if a[:2]==("pm","path"):
            return f"package:/data/app/{a[2]}/base.apk" if a[2] in self.pkg else ""
        if a[0]=="sha256sum":return self.pkg[a[1].split("/")[3]][1]+"  "+a[1]
        if a[:3]==("pm","list","instrumentation"):
            n=f"instrumentation:{HELPER}/.FocusPulse (target={HELPER})"
            return n+"\n"+n if self.variant=="double_probe" else n
        if a[:2]==("getprop","ro.build.version.sdk"):return "28" if self.variant=="wrong_sdk" else "30"
        if a[:2]==("am","start"):
            self.screen="home"
            return "Status: ok"
        if a==("pidof",APP):return "62" if APP in self.pkg else ""
        if a==("dumpsys","window"):
            choice={"home":("aa","HomeActivity"),"setting":("bb","SettingActivity"),"editor":("bb1","SettingActivity"),
                    "engine":("bb2","SettingPlayerActivity"),"catalog":("cc","VodActivity")}
            token,act=choice.get(self.screen,("abc123","VideoActivity"))
            if self.variant=="lost_owner" and self.arm is not None:token="abc222"
            return "  mCurrentFocus=Window{"+token+" u0 "+APP+"/"+ACT+act+"}"
        if a[:2]==("test","-e"):return proc(1 if a[2] not in self.static else 0)
        if a[:2]==("uiautomator","dump"):
            self.static[a[2]]=self.xml();return proc()
        if a[0]=="cat":return proc(out=self.static[a[1]])
        if a[:2]==("rm","-f"):
            self.static.pop(a[2],None);return proc()
        if a[:2]==("input","text"):
            assert self.screen=="editor" and self.focus=="text"
            self.editor="http://" if a[2]=="h" else self.editor+a[2]
            return ""
        if a[:3]==("input","dpad","keyevent"):
            self.calls.append(self.screen+":"+a[3])
            self.next(a[3].removeprefix("KEYCODE_"));return proc()
        if a[:2]==("am","instrument"):
            assert a[-2:]==("P06_STOCK_TV_READ",N["TARGET"])
            reply=self.screen.upper()
            if self.screen=="full" and self.menu_at is not None and self.t-self.menu_at<=3.:
                reply="RAIL_OTHER" if self.variant=="wrong_active_engine" else "RAIL_EXO"
            return proc(out=f"INSTRUMENTATION_RESULT: focusUi593={reply}\nINSTRUMENTATION_CODE: -1\n")
        if a==("dumpsys","media_session"):return self.media()
        if a==("dumpsys","audio"):return self.audio()
        if a[:3]==("dumpsys","activity","services"):
            return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  (nothing)"
        raise AssertionError(a)

    def install(self,abi,apk,expected,*,install_timeout):
        assert abi==ABI and apk.read_bytes()==STOCK and expected==PIN and install_timeout==54
        self.pkg[APP]=(10051,PIN);self.calls.append("INSTALL_STOCK")

    def spawn(self,r):
        assert self.screen=="full" and self.pulses==0
        self.pulses+=1;self.arm=self.t
        return Child(self)

    def run(self):
        return dict(shell=self.sh,adb=self.adb,wait=self.wait,Stop=Stop,package_info=self.install,
                    HOME=APP+"/"+ACT+"HomeActivity")

def end_to_end(root,pair,data):
    for variant in ("clean","starts_before_fullscreen","no_repeat_already_playing","wrong_engine","wrong_active_engine","early_fetch","partial_body","wrong_episode","not_paused",
                    "bad_ack","seek_after","lost_owner","lingering_focus","double_probe","wrong_sdk",
                    "late_install","wrong_hash","cleanup_fails","insufficient","preexisting"):
        guest=Guest(variant,data.clip);r=boot(root/("receipt-"+variant))
        actual=lambda: H["batch"](CI,guest.run(),r,pair/(ABI+".apk"),ABI,PIN,data,
                 guest.t+(400. if variant=="insufficient" else 760.),clock=guest.clock,isolated=lambda:True,
                 run=lambda *a,**kw:N["run"](*a,**kw,spawn=guest.spawn))
        if variant=="preexisting":
            refusal(actual,"P06_PREEXISTING_PACKAGE")
            assert guest.calls==[]
        else:
            out=actual()
            body=r.load();row=body["tests"][ABI]
            passed=variant in ("clean","starts_before_fullscreen")
            assert (out==[])==passed,(variant,out,body,guest.calls)
            assert row.get("proof",{}).get(CASE,[])==(list(STEPS) if variant in ("clean","starts_before_fullscreen","cleanup_fails")
                   else [STEPS[0]] if variant in ("not_paused","bad_ack","seek_after","lost_owner","lingering_focus") else []), (variant,row)
            wanted=1 if variant in ("clean","starts_before_fullscreen","not_paused","bad_ack","seek_after","lost_owner","lingering_focus","cleanup_fails") else 0
            assert guest.pulses==wanted,(variant,guest.calls)
            assert guest.back_video==(1 if variant in ("clean","starts_before_fullscreen","lingering_focus","cleanup_fails") else 0)
            assert not guest.static and not guest.host and APP not in guest.pkg
            assert (HELPER in guest.pkg)==(variant in ("cleanup_fails","wrong_hash"))
            if variant in ("cleanup_fails","wrong_hash"):assert "REMOVE_STOCK" in guest.calls
            if variant=="late_install":assert guest.calls[-2:]==["REMOVE_HELPER","REMOVE_STOCK"]
            if variant in ("starts_before_fullscreen","no_repeat_already_playing"):
                assert guest.calls.count("episode:KEYCODE_DPAD_CENTER")== (2 if passed else 1)
            r.finish()
            final=r.export(root/("export-"+variant),"success" if passed else "failure")
            assert 0<len(CI["encode"](final))<=8192 and (final["final"]!="INCOMPLETE")==passed
        print("P06_REAL_HTTP_FAKE_GUEST",variant,"NORMAL_PASS" if variant in ("clean","starts_before_fullscreen") else "REFUSED",guest.pulses)
    print("P06_HOSTED_END_TO_END 20/20; HTTP and media are real, Android NOT_RUN")

def reverse_rows(clip):
    def run(allow, present="", cleanup=None,ack=0,reason=None,*,body_fail=False,remove_fail=False):
        calls=[]; port=None
        def dispatch(final,*a,timeout,check=False):
            nonlocal port
            calls.append((final,a[1]))
            if a==("reverse","--list"):
                if port is None:return proc(out=present)
                shape=allow if not final or cleanup is None else cleanup
                return proc(out=shape.format(port=port))
            if a[:2]==("reverse","--no-rebind"):
                assert a[2]==a[3] and not final and port is None
                if ack==0:port=a[2]
                return proc(ack)
            assert a==("reverse","--remove",port) and final
            if remove_fail:return proc(1)
            port=None
            return proc()
        def adb(*a,**k):return dispatch(False,*a,**k)
        def retire(*a,**k):return dispatch(True,*a,**k)
        yielded=[]
        def exercise():
            with FX["serve"](adb,retire,clip,time.monotonic) as (origin,_):
                assert origin.startswith("http://127.0.0.1:");yielded.append(True)
                if body_fail:raise ValueError("P06_ORIGINAL_PLAY_GATE")
        if reason is None:exercise()
        else:refusal(exercise,reason)
        return calls,yielded
    canonical="(reverse) {port} {port}\n"
    old="host {port} {port}\n"
    two="{port} {port}\n"
    for row in (canonical,old,two,"local-transport {port} {port}\n"):
        calls,y=run(row)
        assert y==[True] and calls.count((True,"--remove"))==1
    for row,reason in (("","EMPTY"),("host extra {port} {port}\n","ARITY"),
                       ("untrusted! {port} {port}\n","PREFIX"),
                       ("(reverse) {port} /not-a-port\n","ENDPOINT_FORMAT"),
                       ("(reverse) {port} tcp:27\n","ENDPOINT_MISMATCH"),
                       ("(reverse) {port} {port}\n(reverse) tcp:26 tcp:26\n","MULTIPLE")):
        calls,y=run(row,cleanup=canonical,reason="P06_REVERSE_FIRST_"+reason)
        assert not y and all(not final for final,_ in calls)
    calls,y=run(canonical,cleanup=old,reason="P06_REVERSE_RETIRE_CHANGED")
    assert y==[True] and (True,"--remove") not in calls
    calls,y=run(canonical,cleanup="",reason=None)
    assert y==[True] and (True,"--remove") not in calls
    calls,y=run(canonical,remove_fail=True,reason="P06_REVERSE_NOT_RETIRED")
    assert y==[True] and calls.count((True,"--remove"))==1
    calls,y=run(canonical,cleanup=old,body_fail=True,reason="P06_ORIGINAL_PLAY_GATE")
    assert y==[True] and (True,"--remove") not in calls
    calls,y=run(canonical,ack=1,reason="P06_REVERSE_ATTACH")
    assert not y and all(not final for final,_ in calls)
    calls,y=run(canonical,present="(reverse) tcp:27 tcp:27\n",reason="P06_REVERSE_NOT_PRISTINE")
    assert not y and calls==[(False,"--list")]
    print("P06_REVERSE_DESCRIPTOR_AND_RETIRE 16/16; exact Runner scope, Android NOT_RUN")


def sign_scope(root):
    p=HERE.parent/"tv-test-apk.py"
    fn=next(x for x in ast.parse(p.read_text()).body if isinstance(x,ast.FunctionDef) and x.name=="sign_pair")
    def outside(*a,**k):raise ValueError("P06_HOST_SYNTHETIC_UNSIGNED_BOUNDARY")
    g=dict(require=N["need"],A={"apks":outside,"ROOT":root/"project"},os=os,
           module=lambda _ :{"tv_exo_audio_focus":L["tv_exo_audio_focus"]})
    exec(compile(ast.Module(body=[fn],type_ignores=[]),str(p),"exec"),g)
    f=root/"project/.ac/fingmi593-tv-test"
    f.write_bytes(MARK)
    inv=lambda **kw:g["sign_pair"](None,None,None,None,None,p06_helper=True,**kw)
    with patch.dict(os.environ,dict(GITHUB_ACTIONS="true",GITHUB_JOB="android-test",GITHUB_RUN_ATTEMPT="1"),clear=True):
        refusal(lambda:inv(media=True),"P06_HOST_SYNTHETIC_UNSIGNED_BOUNDARY")
        for extra in ({},{"media":True,"xray_probe":True},{"media":True,"hls_only":True},
                     {"media":True,"p10_test_companion":True},{"media":True,"stock_only":True}):
            refusal(lambda:inv(**extra),"P06_SIGN_SCOPE")
        f.write_bytes(MARK.replace(b"exo-audio-focus",b"live-guide-late"))
        refusal(lambda:inv(media=True),"P06_SIGN_SCOPE")
        f.write_bytes(MARK)
        with patch.dict(os.environ,dict(GITHUB_RUN_ATTEMPT="2")):
            refusal(lambda:inv(media=True),"P06_SIGN_SCOPE")
    source=ast.get_source_segment(p.read_text(),fn)
    assert source.count('openssl("req"')==1 and 'k / "key.pk8"' in source and 'k/"key.pk8"' in source
    assert 'archive"](blob)==O["archive"](read(helper_unsigned))' in source
    print("P06_DISPOSABLE_SIGN_ENTRY 8/8; no signing")

def helper_scope():
    XML_URI="http://schemas.android.com/apk/res/android"
    tree=f"""N: android={XML_URI} (line=1)
  E: manifest (line=1)
    A: package="org.fingmi593.audiofocus" (Raw: "org.fingmi593.audiofocus")
      E: uses-sdk (line=2)
        A: {XML_URI}:minSdkVersion(0x0101020c)=30
        A: {XML_URI}:targetSdkVersion(0x01010270)=30
      E: application (line=3)
        A: {XML_URI}:testOnly(0x01010272)=true
        A: {XML_URI}:allowBackup(0x01010280)=false
        A: {XML_URI}:usesCleartextTraffic(0x010104ec)=false
      E: instrumentation (line=4)
        A: {XML_URI}:name(0x01010003)=".FocusPulse" (Raw: ".FocusPulse")
        A: {XML_URI}:targetPackage(0x01010021)="org.fingmi593.audiofocus" (Raw: "org.fingmi593.audiofocus")
"""
    names=["AndroidManifest.xml","classes.dex","resources.arsc"]
    K["verify"](tree,names)
    for x in (tree.replace(".FocusPulse",".WholeProof"),tree+"\n E: uses-permission",
              tree.replace('testOnly(0x01010272)=true','testOnly(0x01010272)=false'),
              tree+f"\n A: {XML_URI}:useEmbeddedDex(0x01010591)=true",
              tree.replace(XML_URI+":","android:"),tree.replace("targetSdkVersion(0x01010270)=30","targetSdkVersion(0x01010270)=31"),
              tree.replace('(Raw: ".FocusPulse")','(Raw: ".Other")'),
              tree.replace(XML_URI+":targetPackage", "https://invalid.example:targetPackage")):
        refusal(lambda:K["verify"](x,names),"P06_HELPER_MANIFEST_SCOPE")
    refusal(lambda:K["verify"](tree,names+["classes.dex"]),"P06_HELPER_MANIFEST_SCOPE")
    bits=b"dex\norg/fingmi593/audiofocus/FocusPulse REQUEST_GRANTED_AND_ABANDONED P06_STOCK_TV_READ"
    K["verify_code"](bits,bits)
    for supplied,wanted in ((bits+b" injectInputEvent",bits+b" injectInputEvent"),(bits,bits+b" extra")):
        refusal(lambda:K["verify_code"](supplied,wanted),"P06_HELPER_DEX_SCOPE")
    assert N["no_media"](ABS) and not N["no_media"](ABS.split("Audio playback")[0])
    print("P06_HELPER_AND_CLEAN_STACK 14/14; archive/signature device NOT_RUN")

if __name__=="__main__":
    with TemporaryDirectory(prefix="p06-host-only-") as d:
        p=Path(d)
        preflight(p)
        sign_scope(p)
        work,pair,data=staged(p)
        end_to_end(p,pair,data)
        reverse_rows(data.clip)
        helper_scope()
        sibling=p/"pack"/"sibling";sibling.write_text("keep")
        ST["cleanup"](CI,p/"pack",WHO)
        assert not work.exists() and sibling.read_text()=="keep"
        print("P06_WORK_OWNER_REMOVAL VERIFIED; sibling retained")
