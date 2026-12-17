"""Direct D07 proof only. Real runner/HTTP handler, fake ADB commands, no Android."""
import io
from pathlib import Path
import re
import runpy
from types import SimpleNamespace
from unittest.mock import patch

T=runpy.run_path(str(Path(__file__).resolve().with_name("tv-emulator-test.py")))
G=T["live_switch"].__globals__
ABI="arm64-v8a"
P0,P1=T["D07_CLIPS"]
PKG=T["PKG"]


def session(station, state=3, pos=550):
    return f" package={PKG}\n  metadata: size=2, description=Fixture{station}, channel\n  state=PlaybackState {{state=PLAYING({state}), position={pos}, speed=1.0}}\n"


class Wire:
    def __init__(self, method, path, extra="", broken=False):
        self.query=io.BytesIO(f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n{extra}\r\n".encode())
        self.reply=bytearray(); self.broken=broken
    def makefile(self,*_): return self.query
    def sendall(self,data):
        if self.broken and self.reply: raise BrokenPipeError()
        self.reply.extend(data)


def serve(server, method, path, headers="", broken=False):
    f=Wire(method,path,headers,broken)
    T["Clip"](f,("127.0.0.1",1234),server)
    return bytes(f.reply).split(b"\r\n",1)[0]

class Scene:
    def __init__(self,kind):
        self.kind=kind; self.now=4; self.key=[]; self.started=False; self.reads=0; self.prepared=False; self.rechecked=False
        self.server=SimpleNamespace(d07_requests=T["D07Requests"](), hits=set(),
          files={P0:b"synthetic left fixture payload",P1:b"synthetic right fixture payload",
                 "/live.m3u":b"#EXTM3U", "/clip2.mp4":b"control outside the two stations"})
    def time(self): return self.now
    def sleep(self,n):
        self.now+=n
        if self.kind=="DELAYED_FIRST_DISPATCH" and self.started and self.now>=7 and P1 not in self.server.hits:
            assert b" 200 " in serve(self.server,"GET",P1)
    def ui(self):
        if self.kind=="UI_MISSING": raise T["Stop"]("UI_DUMP_UNAVAILABLE")
        return [{"resource-id":PKG+":id/control"}] if self.kind=="PANEL_VISIBLE" else []
    def controls(self, mode, *, timeout):
        assert mode=="LNAV" and timeout==7 and not self.prepared
        self.prepared=True
        return self.kind not in ("UI_MISSING","PANEL_VISIBLE")
    def shell(self,*cmd,**kw):
        if cmd==("pidof",PKG):
            return "9922" if (self.kind=="LOST_PID" and self.started
                              or self.kind=="PRE_DISPATCH_PID_CHANGED" and self.rechecked) else "9921"

        if cmd==("dumpsys","window"):
            inactive=(self.kind=="LOST_FOREGROUND" and self.started
                      or self.kind=="INITIAL_FLAPS_FOCUS" and round(self.now*10)%2
                      or self.kind=="PRE_DISPATCH_FOREIGN" and self.rechecked)
            activity="HomeActivity" if inactive else "LiveActivity"
            return f"mCurrentFocus={PKG}/.ui.activity.{activity}"
        if cmd==("dumpsys","media_session"):
            if not self.started:
                if self.prepared:self.rechecked=True
                return session(1 if self.kind in ("WRONG_INITIAL_TITLE","INITIAL_WRONG_CHANNEL") else 0,
                               pos=int(1000*self.now) if self.kind.startswith("INITIAL_")
                               and self.kind!="INITIAL_STALLED" else 550)
            self.reads+=1
            title=0 if self.kind in ("OLD_TITLE","TOUCH_CONSUMED_NO_REPLAY") else 21 if self.kind=="LOOKALIKE_TITLE" else 1
            position=800 if self.kind=="STALLED" else -1 if self.kind=="UNKNOWN_POSITION" else 200*self.reads
            state=2 if self.kind=="PAUSED_AFTER" else 3
            sample=session(title,state,position)
            if self.kind=="DUPLICATE_SESSION": return sample+session(0,3,450)
            if self.kind=="WRONG_PACKAGE": return sample.replace(PKG,"other.package")+session(0,3,440)
            if self.kind=="OTHER_LINE_IS_NOT_METADATA": return sample.replace("metadata:","historical:")
            if self.kind=="LOOKALIKE_METADATA_KEY": return sample.replace("description=","extra-description=")
            if self.kind=="TITLE_BLINKS" and self.reads%2==0: return session(0)
            return sample
        assert cmd==("input","dpad","keyevent","KEYCODE_DPAD_DOWN") and kw=={"check":False,"timeout":6},cmd
        assert not self.started; self.started=True; self.key.append(cmd)
        if self.kind=="DPAD_INJECTION_ERROR":
            return SimpleNamespace(returncode=0,stdout="Error: synthetic injection failure")
        if self.kind in ("METADATA_ONLY","PREKEY_BODY_FINISHES_LATER","TOUCH_CONSUMED_NO_REPLAY",
                          "DELAYED_FIRST_DISPATCH"):
            if self.kind=="PREKEY_BODY_FINISHES_LATER":
                self.server.d07_requests.accept(P1,self.now-0.1)
        elif self.kind=="UNRELATED_GET": serve(self.server,"GET","/clip2.mp4")
        elif self.kind=="HEAD_ONLY": serve(self.server,"HEAD",P1)
        elif self.kind=="BAD_RANGE": serve(self.server,"GET",P1,"Range: bytes=999-1000\r\n")
        elif self.kind=="BROKEN_BODY": serve(self.server,"GET",P1,broken=True)
        else: assert b" 206 " in serve(self.server,"GET",P1,"Range: bytes=0-3\r\n")
        return SimpleNamespace(returncode=0,stdout="")
    def run(self):
      with patch.dict(G,time=SimpleNamespace(monotonic=self.time,sleep=self.sleep),shell=self.shell,ui=self.ui):
        assert b" 200 " in serve(self.server,"GET","/live.m3u")
        assert b" 200 " in serve(self.server,"GET",P0)
        if self.kind=="PREKEY_TARGET": assert b" 200 " in serve(self.server,"GET",P1)
        if self.kind=="OLD_INITIAL_WINDOW":self.now+=21
        try:T["live_switch"](ABI,self.server,self.controls)
        except T["Stop"] as err:return str(err)
        return "VERIFIED"


cases={"NORMAL":"VERIFIED","METADATA_ONLY":"LIVE_SWITCH","UNRELATED_GET":"LIVE_SWITCH",
       "HEAD_ONLY":"LIVE_SWITCH","BAD_RANGE":"LIVE_SWITCH","BROKEN_BODY":"LIVE_SWITCH",
       "PREKEY_BODY_FINISHES_LATER":"LIVE_SWITCH","OLD_TITLE":"LIVE_SWITCH",
       "LOOKALIKE_TITLE":"LIVE_SWITCH","OTHER_LINE_IS_NOT_METADATA":"LIVE_SWITCH","TITLE_BLINKS":"LIVE_SWITCH","STALLED":"LIVE_SWITCH",
       "UNKNOWN_POSITION":"LIVE_SWITCH","PAUSED_AFTER":"LIVE_SWITCH","DUPLICATE_SESSION":"LIVE_SWITCH",
       "LOOKALIKE_METADATA_KEY":"LIVE_SWITCH","TOUCH_CONSUMED_NO_REPLAY":"LIVE_SWITCH",
       "DELAYED_FIRST_DISPATCH":"VERIFIED",
       "WRONG_PACKAGE":"LIVE_SWITCH","LOST_FOREGROUND":"LIVE_ACTIVITY_LOST",
       "UI_MISSING":"LIVE_NAVIGATION_NOT_READY","PANEL_VISIBLE":"LIVE_NAVIGATION_NOT_READY",
       "LOST_PID":"LIVE_ACTIVITY_LOST","DPAD_INJECTION_ERROR":"LIVE_CHANNEL_KEY_REFUSED",
       "PRE_DISPATCH_FOREIGN":"LIVE_NAVIGATION_TARGET_CHANGED","PRE_DISPATCH_PID_CHANGED":"LIVE_NAVIGATION_TARGET_CHANGED",
       "WRONG_INITIAL_TITLE":"D07_INITIAL_STATION_UNPROVEN","PREKEY_TARGET":"D07_TARGET_ALREADY_REQUESTED",
       "OLD_INITIAL_WINDOW":"D07_INITIAL_REQUEST_WINDOW"}
no_key={"UI_MISSING","PANEL_VISIBLE","WRONG_INITIAL_TITLE","PREKEY_TARGET","OLD_INITIAL_WINDOW",
        "PRE_DISPATCH_FOREIGN","PRE_DISPATCH_PID_CHANGED"}
for scenario,want in cases.items():
    case=Scene(scenario); got=case.run()
    assert got==want,(scenario,want,got)
    assert len(case.key)==int(scenario not in no_key),(scenario,case.key)
    print("D07_LOCAL",scenario,got,"KEYS",len(case.key))
print("D07_DIRECT_PROOF_FIXTURE_CASES",len(cases),"TWO_TRUE_SYNTHETIC_MATCHES; NO_ANDROID_OR_OFF_TARGET_SUITES")


def initial(out, playlist, clip, expected):
    scene=Scene(out)
    def request(kind,path):
        if kind=="no": return
        if kind=="head": assert b" 200 " in serve(scene.server,"HEAD",path)
        else: assert b" 200 " in serve(scene.server,"GET",path,broken=(kind=="broken"))
    with patch.dict(G,time=SimpleNamespace(monotonic=scene.time,sleep=scene.sleep),shell=scene.shell,ui=scene.ui):
        request(playlist,"/live.m3u")
        request(clip,P0)
        try: T["d07_initial"](ABI,scene.server)
        except T["Stop"] as err: got=str(err)
        else: got="VERIFIED"
    assert got==expected,(out,playlist,clip,got)
    assert not scene.key
    print("D07_INITIAL_LOCAL",out,playlist,clip,got,"KEYS",len(scene.key))


initial("INITIAL_NORMAL","get","get","VERIFIED")
initial("INITIAL_STALLED","get","get","LIVE_NOT_PLAYING")
initial("INITIAL_FLAPS_FOCUS","get","get","LIVE_NOT_PLAYING")
initial("INITIAL_WRONG_CHANNEL","get","get","LIVE_NOT_PLAYING")
initial("INITIAL_MISSING_PLAYLIST","no","get","LIVE_NOT_PLAYING")
initial("INITIAL_HEAD_ONLY","head","get","LIVE_NOT_PLAYING")
initial("INITIAL_PLAYLIST_BROKEN","broken","get","LIVE_NOT_PLAYING")
initial("INITIAL_CLIP_BROKEN","get","broken","LIVE_NOT_PLAYING")
