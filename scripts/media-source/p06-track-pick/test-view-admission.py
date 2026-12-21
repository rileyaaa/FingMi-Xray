"""Real pinned-scope fixture + TCP; only the public Android action and state reads use doubles."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import runpy
import sys
import time
from types import SimpleNamespace
import unittest
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler

D=Path(__file__).resolve().parent
M=runpy.run_path(str(D/"view_admission.py"))
ASSET=Path(sys.argv.pop(1)).read_bytes()
SHA=hashlib.sha256(ASSET).hexdigest()
O=build_opener(ProxyHandler({}))
P=M["PKG"]; TAG=M["RECORD"]
ABSENT="\n".join((M["HEADER"],"","0 sessions listeners.","Global priority session is null",
   "User Records:","Record for full_user=0","  Volume key long-press listener: null",
   "  Volume key long-press listener package: null","  Media key listener: null",
   "  Media key listener package: null","  OnMediaKeyEventDispatchedListener: added 0 listener(s)",
   "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)",
   "  Last MediaButtonReceiver: null","  Media button session is null",
   "  Sessions Stack - have 0 sessions:","Audio playback (lastly played comes first)",""))
def snapshot(*,pid=456,title=M["TITLE"],tag=TAG,count=1,uid=10234,pub=None,pos=None):
    return "\n".join((M["HEADER"],"","User Records:",f"    {tag} {P}/{tag} (userId=0)",
            f"      ownerPid={pid}, ownerUid={uid}, userId=0",f"      package={P}","      active=true",
            f"      metadata: description={title}, null, null",
            f"      state=PlaybackState {{state=3, position={count*500 if pos is None else pos}, speed=1.0, updated={count*510+100 if pub is None else pub}}}",
            ""))
@dataclass
class Clock:
    t:float=40.
    def now(self):return self.t
    def sleep(self,d):self.t+=d
class Device:
    def __init__(self,url,clock,mode="normal"):
        self.url=url;self.clock=clock;self.mode=mode
        self.video=False;self.sends=[];self.pubs=0;self.body=None
    def media(self,kind):
        ahead=kind=="full"
        header={"Range":"bytes=0-"+str(M["A"]["INITIAL_BYTES"]-1 if ahead else 4096)}
        request=Request(self.url+M["PATH"],headers=header,method="HEAD" if kind=="head" else "GET")
        with O.open(request,timeout=2) as z:
            return z.read()
    def shell(self,*a,timeout=3,check=True):
        self.clock.t+=.045
        if a==( "dumpsys","window"):
            owner,frame=("VideoActivity","b10") if self.video else ("HomeActivity","f23")
            if self.video and self.mode=="changed_window" and self.pubs>1:frame="66d"
            if not self.video and self.sends==["VIEW","BACK"] and self.mode=="changed_home":frame="666"
            return f" mCurrentFocus=Window{{{frame} u0 {P}/.ui.activity.{owner}}}\n"
        if a==("pidof",P):return "456"
        if a==("dumpsys","media_session"):
            if not self.video:
                if self.mode=="old_session" or (self.mode=="session_after_back" and "BACK" in self.sends):
                    return snapshot()
                if self.mode=="partial_stack":return ABSENT.rsplit("Audio playback",1)[0]
                return ABSENT
            self.pubs+=1;n=self.pubs
            return snapshot(pid=(785 if self.mode=="wrong_process" else 456),
                    uid=(10988 if self.mode=="changed_record" and n>1 else 10234),
                    title=("Other Synthetic" if self.mode=="wrong_title" else M["TITLE"]),
                    pub=(701 if self.mode=="stale" else None),count=n,
                    pos=(100 if self.mode=="no_position" else None))
        if a==("dumpsys","activity","services",M["SERVICE"]):
            if self.mode=="service_after_back" and "BACK" in self.sends:
                return M["SERVICE_ABSENT"][0]+"\nServiceRecord fixture"
            return "\n".join(M["SERVICE_ABSENT"])
        if a[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
            assert not self.sends
            assert a[5:]==("-d",self.url+M["PATH"],"-t",M["MIME"],"--es","title",M["TITLE"],"-n",M["EXTERNAL"])
            assert check is False
            self.sends+=["VIEW"]
            if self.mode=="negative_ack":return SimpleNamespace(returncode=0,stdout="Error: not launched")
            self.video=True
            self.clock.t+=.045
            if self.mode!="early_body":
                tag=self.mode if self.mode in ("head","partial") else "full"
                data=self.media(tag)
                if tag=="full":
                    assert data==ASSET[:M["A"]["INITIAL_BYTES"]] and self.body is not None
                    for _ in range(120):
                        if self.body.proved_initial_body():break
                        time.sleep(.002)
                    assert self.body.proved_initial_body(), "real HTTP producer has not recorded this span"
            return SimpleNamespace(returncode=0,stdout="Starting: Intent\nStatus: ok\nComplete\n")
        if a==("input","dpad","keyevent","KEYCODE_BACK"):
            assert check is False;self.sends+=["BACK"];self.video=False
            return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(a)

class Verify(unittest.TestCase):
    def call(self,mode="normal",*,keys=(),error=None,exit_ok=None):
        c=Clock()
        with M["local_asset"](ASSET,len(ASSET),SHA,clock=c.now) as (url,body):
            click=Device(url,c,mode); click.body=body
            if mode=="early_body":
                click.media("full")
                # Synchronize on the journal, not an arbitrary stdout message.
                for _ in range(100):
                    if body.mistimed:break
                    time.sleep(.005)
            entry=M["Entry"]({"shell":click.shell},url,body,float(150),clock=c.now,sleep=c.sleep)
            if error is not None:
                with self.assertRaisesRegex(ValueError,error):entry.open_once()
            else:
                owner=entry.open_once()
                self.assertEqual((owner.pid,owner.home,owner.video,owner.tag),(456,"f23","b10",TAG))
                self.assertTrue(body.proved_initial_body())
                self.assertIsNotNone(entry.same_player())
                with self.assertRaisesRegex(ValueError,"P06_VIEW_ALREADY_SENT"):entry.open_once()
                if exit_ok is not None:self.assertIs(entry.normal_exit(lambda mode,**_:mode=="OWNED_FULLSCREEN"),exit_ok)
            self.assertEqual(click.sends,list(keys))
    def test_real_mkv_body_and_two_advancing_publications_and_normal_back(self):
        self.call(keys=("VIEW","BACK"),exit_ok=True)
    def test_head_or_partial_is_not_body(self):
        for m in ("head","partial"):
            with self.subTest(m=m):self.call(m,keys=("VIEW",),error="P06_VIEW_BODY_UNWITNESSED")
    def test_wrong_title_or_pid_or_frozen_clock_cannot_gate_track_action(self):
        for m in ("wrong_title","wrong_process","stale","no_position"):
            with self.subTest(m=m):self.call(m,keys=("VIEW",),error="P06_VIEW_CLOCK_UNWITNESSED")
    def test_new_unknown_window_or_session_is_not_a_match(self):
        self.call("changed_window",keys=("VIEW",),error="P06_VIEW_VIDEO_CHANGED")
        self.call("changed_record",keys=("VIEW",),error="P06_VIEW_SESSION_CHANGED")
    def test_old_session_and_incomplete_baseline_dump_block_view(self):
        for m in ("old_session","partial_stack"):
            with self.subTest(m=m):self.call(m,error="P06_VIEW_COLD_HOME")
    def test_pre_key_response_or_missing_launch_ack_no_resend(self):
        self.call("early_body",error="P06_AUDIO_EARLY_MEDIA")
        self.call("negative_ack",keys=("VIEW",),error="P06_VIEW_DISPATCH_UNWITNESSED")
    def test_home_without_release_or_different_home_is_not_completion(self):
        for m in ("service_after_back","session_after_back","changed_home"):
            with self.subTest(m=m):self.call(m,keys=("VIEW","BACK"),exit_ok=False)
    def test_only_exact_asset_and_loopback_are_safe(self):
        for addr in ("http://localhost:4200","http://127.0.0.1:67512","https://127.0.0.1:4512","http://127.0.0.1:4411/a"):
            self.assertFalse(M["safely_routed"](addr))
        with self.assertRaisesRegex(ValueError,"P06_VIEW_ASSET_IDENTITY"):
            M["Asset"](ASSET,len(ASSET),"0"*64)
        with M["local_asset"](ASSET,len(ASSET),SHA) as (url,proof):
            for suffix in ("/atlas-source.json","/atlas-ep01.mp4",M["PATH"]+"?bad=0"):
                with self.assertRaises(HTTPError) as ctx:O.open(url+suffix,timeout=2)
                self.assertEqual(ctx.exception.code,404)
            self.assertEqual(proof.starts,0)
if __name__=="__main__":unittest.main(verbosity=2)
