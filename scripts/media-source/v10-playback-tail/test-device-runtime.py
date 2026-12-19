import http.client, pathlib, runpy, time, unittest
from contextlib import closing,contextmanager
from types import SimpleNamespace as N
from unittest.mock import patch
from urllib.parse import urlencode,urlsplit
ROOT=pathlib.Path(__file__).resolve().parent
BASE=ROOT.parent
D=runpy.run_path(str(ROOT/"device-runtime.py"))
V=runpy.run_path(str(BASE/"tv-ci-vod.py"))
P=runpy.run_path(str(BASE/"tv-ci-media-proof.py"))
PKG=V["PKG"];APK="/data/app/~~preload/com.fixture/base.apk";SHA="a"*64
SCOPE=(D["CASE"],"arm64-v8a",30,"1",SHA)
class Evidence:
 def __init__(self,value,reason):self.value,self.reason=value,reason
 def __bool__(self):return self.value

class Fake:
 def __init__(self,kind="normal"):
    self.kind=kind;self.t=100.;self.initial=None;self.next_at=None
    self.activity="VodActivity";self.full=False;self.keys=[];self.commands=[];self.events=[];self.marks=[]
    self.called_next=False;self.j=None
 def tick(self,s):self.t+=s
 def shell(self,*a,**kw):
    if a==("getprop","ro.kernel.qemu"):return "1"
    if a==("getprop","ro.build.version.sdk"):return "30"
    if a[:2]==("pm","path"):return "package:"+APK
    if a==("sha256sum",APK):return f"{'b'*64 if self.kind=='wrong_apk' else SHA}  {APK}"
    if a[:2]==("dumpsys","package"):return " versionCode=593\n versionName=5.9.3\n primaryCpuAbi=arm64-v8a"
    if a[0]=="pidof":return "42"
    if a[:3]==("dumpsys","activity","services"):
       return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  "+("another active service" if self.kind=="release" else "(nothing)")
    if a==("dumpsys","media_session"):
       if self.activity!="VideoActivity":return "OWNED_ABSENCE"
       if not self.called_next and self.t>=self.initial+16.:
          self.called_next=True
          self.fetch(self.origin,V["API"]+"?"+urlencode({"flag":"AtlasFixture","play":"atlas-v10-two"}))
          if self.kind!="no_body":
             self.fetch(self.origin,D["SITE"]["CLIP"][1])
          self.await_journal("play-2")
          if self.kind!="no_body":self.await_journal(D["SITE"]["CLIP"][1])
       ep=V["EPISODES"][self.next_at is not None]
       pos=(12000+(self.t-self.initial)*1000) if self.next_at is None else (self.t-self.next_at)*1000
       return (f"    Atlas {PKG}/Atlas (userId=0)\n"
               "      ownerPid=42, ownerUid=10020, userId=0\n"
               f"      package={PKG}\n      active=true\n"
               f"      metadata: size=2, description=Atlas Series 593, {ep}\n"
               f"      state=PlaybackState {{state=3, position={int(pos)}, speed=1, updated={int(self.t*1000)}}}\n")
    raise AssertionError(a)
 def wait(self,pred,code,seconds):
    end=self.t+seconds
    while self.t<end:
       out=pred()
       if out is not None and out is not False:return out
       self.tick(.55)
    raise ValueError(code)
 def key(self,k):
    assert self.activity=="VideoActivity"
    self.keys.append(k)
    self.tick(.35)
    if k=="DPAD_CENTER":
       assert not self.full;self.full=True
    elif k=="BACK":
       if self.full:self.full=False
       else:self.activity="VodActivity"
    else:raise AssertionError(k)
 def controls(self,name,timeout=4):
    if name=="OWNED_FULLSCREEN":return self.full
    assert name=="QUEUE_NEXT" and self.full and self.next_at is None
    self.commands.append(name)
    self.tick(.45);self.next_at=self.t
    return Evidence(True,"VERIFIED")
 def window(self,t,which):
    return {"VodActivity":"abc","VideoActivity":"ef1"}.get(which) if self.activity==which else None
 def verify(self,t,why):
    if self.activity!="VideoActivity":raise AssertionError(why)
 def fetch(self,origin,path):
    u=urlsplit(origin)
    with closing(http.client.HTTPConnection(u.hostname,u.port,timeout=2)) as c:
       c.request("GET",path)
       a=c.getresponse();assert a.status==200 and a.read()
 def await_journal(self,label):
    stop=time.monotonic()+.5
    while time.monotonic()<stop:
       if any(e.label==label for e in self.j.readback()):return
       time.sleep(.005)
    raise AssertionError("actual HTTP test body not journaled")
 def catalog(self,t,origin,j,note,before_catalog=None):
    self.events.append("CATALOG")
    self.origin,self.j=origin,j
    before_catalog()
    note("CATALOG_OPEN")
    self.initial=j.gate("detail")
    self.fetch(origin,V["API"]+"?ac=detail&ids=atlas-series")
    self.fetch(origin,V["API"]+"?"+urlencode({"flag":"AtlasFixture","play":"atlas-v10-one"}))
    self.fetch(origin,D["SITE"]["CLIP"][0])
    self.await_journal(D["SITE"]["CLIP"][0])
    self.activity="VideoActivity";self.t=self.initial+2.
    return N(pid="42",window="ef1",verify=self.verify)
 def direct(self,t,owner,controls):
    def inspect():
       self.verify(t,"not video")
       return None if self.full else N(order=V["EPISODES"],direction="→",focus=("episode",V["EPISODES"][0]))
    return inspect,self.key
 @contextmanager
 def reverse(self,t,p):
    self.events.append("REVERSE_OPEN")
    try:yield
    finally:self.events.append("REVERSE_REMOVED")
 @contextmanager
 def wrapped_server(self,vod,clips):
    with D["server"](vod,clips) as (addr,j):
       j.original.clock=j.clock=lambda:self.t
       yield addr,j
 def absence(self,body,user):
    assert user==0 and body=="OWNED_ABSENCE"
    return "COMPLETE_APP_ABSENT"
 def run(self,scope=SCOPE):
    deadline=self.t+555
    v={**V,"show_catalog":self.catalog,"direct_detail":self.direct,"current_window":self.window,
       "prime_detail":lambda *a:None,"choose_dpad":lambda t,inspect,*a:(None,inspect())}
    stored={"Driver":type("Driver",(),{"__init__":lambda self,*a:None})}
    setup={**D["SETUP"],"launch_and_verify":lambda *a:D["STEPS"][0]}
    with patch.dict(D["run"].__globals__,socket=N(if_nameindex=lambda:[(1,"lo")]),
                   time=N(monotonic=lambda:self.t,sleep=self.tick),server=self.wrapped_server,SETUP=setup):
       return D["run"]({"shell":self.shell,"wait":self.wait},v,P,stored,self.controls,self.marks.append,
           scope=scope,deadline=deadline,reverse=self.reverse,app_absence=self.absence)

class Test(unittest.TestCase):
 def test_true_tcp_exact_stock_parser_next_and_release(self):
    x=Fake()
    self.assertTrue(x.run())
    self.assertEqual(tuple(x.marks),D["STEPS"])
    self.assertEqual(x.commands,["QUEUE_NEXT"])
    self.assertEqual(x.keys,["DPAD_CENTER","BACK","BACK"])
    self.assertEqual(x.events,["REVERSE_OPEN","CATALOG","REVERSE_REMOVED"])
 def test_parse_only_skips_next_key_and_not_done(self):
    x=Fake("no_body")
    with self.assertRaisesRegex(ValueError,"TIMED_BODY_NOT_WITNESSED"):x.run()
    self.assertEqual(x.commands,[])
    self.assertEqual(x.marks,list(D["STEPS"][:2]))
    self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_service_retention_cannot_fake_release(self):
    x=Fake("release")
    with self.assertRaisesRegex(ValueError,"RELEASE_NOT_WITNESSED"):x.run()
    self.assertEqual(x.marks,list(D["STEPS"][:-1]))
    self.assertEqual(x.events[-1],"REVERSE_REMOVED")
 def test_wrong_apk_before_any_guest_fixture(self):
    x=Fake("wrong_apk")
    with self.assertRaisesRegex(ValueError,"APK_BYTES"):x.run()
    self.assertEqual((x.keys,x.commands,x.events,x.marks),([],[],[],[]))
if __name__=="__main__":unittest.main(verbosity=2)
