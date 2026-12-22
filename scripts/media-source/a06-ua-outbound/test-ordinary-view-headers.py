"""Host evidence only: stock parsers, real private TCP and normal ADB shape, fake guest."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace
from urllib.request import Request,build_opener,ProxyHandler
import http.client
import subprocess
import sys
import time
import unittest

H=run_path(str(Path(__file__).with_name("ordinary-view-headers.py")))
R=H["deps"](); PKG=H["PKG"]; P=H["PATHS"]; USER=H["USER"]; OVERRIDE=H["OVERRIDE"]
FALLBACK=PKG+"/5.9.3 (Linux;Android 11) AndroidXMedia3/1.11.1"
MEDIA=Path(sys.argv.pop(1)).read_bytes(); PIN=sha256(MEDIA).hexdigest()
ABSENT="\n".join((R.runtime["MEDIA_HEAD"],"","0 sessions listeners.","Global priority session is null",
   "User Records:","Record for full_user=0","  Volume key long-press listener: null",
   "  Volume key long-press listener package: null","  Media key listener: null",
   "  Media key listener package: null","  OnMediaKeyEventDispatchedListener: added 0 listener(s)",
   "  OnMediaKeyEventSessionChangedListener: added 0 listener(s)",
   "  Last MediaButtonReceiver: null","  Media button session is null",
   "  Sessions Stack - have 0 sessions:","Audio playback (lastly played comes first)",""))
SERVICE=("ACTIVITY MANAGER SERVICES (dumpsys activity services)","(nothing)")

@contextmanager
def reverse(port):
    assert 1024<=port<=65535
    yield # explicit ADB double, actual test listener still IPv4 loopback

class Guest:
    def __init__(self,base,clip,fault=""):
        self.base,self.clip,self.fault=base,clip,fault
        self.t=100.;self.tick=0.;self.pid="555";self.at=None;self.labels=[]
        self.retired=0;self.spec=False;self.home_id="1234";self.wrong_home_after=1
    def now(self):return self.t
    def sleep(self,t):self.t+=t
    def age(self):return self.t-self.tick
    def deliver(self,path,kind,header):
        host,port=self.base[7:].split(":")
        try:
            with_conn=http.client.HTTPConnection(host,int(port),timeout=3)
            with_conn.putrequest("HEAD" if kind=="head" else "GET",path)
            if kind=="range":with_conn.putheader("Range","bytes=0-2047")
            if kind=="duplicate":with_conn.putheader("user-agent",header+"-duplicate")
            if kind!="missing":with_conn.putheader("User-Agent",header)
            with_conn.endheaders()
            r=with_conn.getresponse()
            data=r.read()
            assert r.status in (200,206,409,404),(r.status,path)
            return r.status,data
        finally:with_conn.close()
    def shell(self,*args,timeout=3,check=True):
        self.t+=.025
        if args==("dumpsys","window"):
            n,role=("45e","VideoActivity") if self.at is not None else (self.home_id,"HomeActivity")
            if self.at is not None and self.fault=="changed-window" and self.age()>.5:n="abc"
            if self.at is None and self.fault=="changed-home" and self.retired>=self.wrong_home_after:n="dbc"
            return f"  mCurrentFocus=Window{{{n} u0 {PKG}/.ui.activity.{role}}}\n"
        if args==("pidof",PKG):return self.pid
        if args==("cat","/proc/uptime"):return f"{self.t:.2f} 0.00"
        if args==("dumpsys","media_session"):
            if self.at is None:
                if (self.fault=="truncated" and self.retired) or self.fault=="truncated-before":return ABSENT.rsplit("Audio playback",1)[0]
                return ABSENT
            tag="androidx.media3.session.id."
            title="Wrong clip" if self.fault=="wrong-title" else "Atlas593"
            t_=0 if self.fault=="frozen" else int(self.age()*1000)
            stamp=101000 if self.fault=="stale" else int(self.t*1000)-38
            pid="427" if self.fault=="wrong-pid" else self.pid
            return "\n".join((R.runtime["MEDIA_HEAD"],"","User Records:",f"    {tag} {PKG}/{tag} (userId=0)",
              f"      ownerPid={pid}, ownerUid=10168, userId=0",f"      package={PKG}","      active=true",
              f"      metadata: description={title}, null, null",
              f"      state=PlaybackState {{state=3, position={1200+t_}, speed=1.0, updated={stamp}}}",""))
        if args==("dumpsys","activity","services",H["SERVICE"]):
            return "\n".join(SERVICE if not (self.fault=="service" and self.retired or self.fault=="service-before")
                            else (SERVICE[0],"  ServiceRecord retained"))
        if args[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
            path=args[6].removeprefix(self.base)
            assert not check and self.at is None and path in P
            self.labels.append("VIEW"); self.at=path
            i=P.index(path); self.spec=(i==1)
            tail=("-t","video/mp4","--es","title","Atlas593")
            crafted=("--esa","headers","User-Agent,"+OVERRIDE) if self.spec else ()
            assert args[7:]==(*tail,*crafted,"-n",R.runtime["EXTERNAL"])
            kind=self.fault if self.fault in ("head","range","duplicate","missing") else "get"
            tok=((USER,OVERRIDE,FALLBACK)[i] if self.fault!="wrong-header" else "OtherAgent593")
            status,data=self.deliver(path,kind,tok)
            if kind in ("get","duplicate","missing"):assert status==200 and data==MEDIA
            if self.fault=="wrong-later":
                assert self.deliver(path,"get","OtherAgent593")== (200,MEDIA)
            if self.fault=="bad-launch":return SimpleNamespace(returncode=1,stdout="intent refused")
            self.tick=self.t
            if kind in ("get","duplicate","missing"):
                for _ in range(30):
                    if self.clip.witnessed(path):break
                    time.sleep(.004)
            return SimpleNamespace(returncode=0,stdout="Status: ok\nComplete")
        if args==("input","dpad","keyevent","KEYCODE_BACK"):
            assert self.at is not None and not check
            self.labels.append("BACK");self.at=None;self.retired+=1
            return SimpleNamespace(returncode=0,stdout="")
        raise AssertionError(args)

class Cases(unittest.TestCase):
    def voyage(self,fault,want,keyorder):
        clip,handler=H["fixture"](R,MEDIA,PIN)
        with H["listener"](R,clip,handler,reverse) as base:
            g=Guest(base,clip,fault)
            io=H["actor"](R,{"shell":g.shell},clip,base,330.,clock=g.now,sleep=g.sleep)
            if fault=="before":assert g.deliver(P[0],"get",USER)[0]==409
            if want is not None:
                with self.assertRaisesRegex(ValueError,"^A06_UA_WIRE_"+want+"$"):H["ordinary_once"](io,R,0)
            else:
                for i in range(3):self.assertTrue(H["ordinary_once"](io,R,i))
                self.assertTrue(clip.quiet());self.assertEqual(clip.next,3)
            self.assertEqual(g.labels,keyorder)
    def test_entire_loopback_with_three_real_gets_and_owned_dpad(self):
        self.voyage("",None,["VIEW","BACK"]*3)
    def test_plain_body_does_not_prove_even_correct_apparent_state(self):
        for f,err in (("head","BODY_OR_PLAYING"),("range","BODY_OR_PLAYING"),
            ("wrong-header","PAIR_OR_HEADER"),("wrong-later","PAIR_OR_HEADER"),
            ("duplicate","PAIR_OR_HEADER"),("missing","PAIR_OR_HEADER"),
            ("frozen","PAIR_OR_HEADER"),("stale","PAIR_OR_HEADER"),
            ("changed-window","PAIR_OR_HEADER"),("wrong-title","BODY_OR_PLAYING"),
            ("wrong-pid","BODY_OR_PLAYING"),("bad-launch","VIEW_ACK")):
            with self.subTest(f):self.voyage(f,err,["VIEW"])
    def test_early_or_non_ordinary_release_never_increments(self):
        for f,err,ks in (("before","HOME_OWNER",[]),("truncated-before","UNRELEASED_BASELINE",[]),
              ("service-before","UNRELEASED_BASELINE",[]),("service","FIRST_RELEASE",["VIEW","BACK"]),
              ("truncated","FIRST_RELEASE",["VIEW","BACK"]),("changed-home","FIRST_RELEASE",["VIEW","BACK"])):
            with self.subTest(f):self.voyage(f,err,ks)
    def test_synthetic_only_parsing_and_port(self):
        for m,head in (("STORED",(OVERRIDE,)),("AUTHORING",(USER,)),("CLEARED",(USER,)),
                  ("CLEARED",("Dalvik",)),("STORED",(USER,USER)),("STORED",(USER+"\t",))):
            self.assertFalse(H["matches"](m,head))
        for url in ("http://example.invalid:21666","http://127.0.0.1:8","https://127.0.0.1:65501"):
            with self.assertRaisesRegex(ValueError,"ORIGIN_SCOPE"):
                H["actor"](R,{},None,url,100.,clock=lambda:0.,sleep=lambda _:None)
        with self.assertRaisesRegex(ValueError,"ASSET_BYTES"):H["fixture"](R,MEDIA,"0"*64)
if __name__=="__main__":
    unittest.main(verbosity=2)
