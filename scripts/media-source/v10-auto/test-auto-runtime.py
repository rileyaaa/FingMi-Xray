import http.client,runpy,sys,time,unittest
from contextlib import closing,contextmanager
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
from urllib.parse import urlencode,urlsplit
HOME=Path(__file__).resolve().parent
D=runpy.run_path(str(HOME/"auto-runtime.py"))
P=runpy.run_path(str(HOME.parent/"tv-ci-media-proof.py"))
V=runpy.run_path(str(HOME.parent/"tv-ci-vod.py"))
EP=V["EPISODES"];APK="/data/app/~~synthetic/org/base.apk";SHA="a"*64
CASE=("V10_SKIP_AUTO","arm64-v8a",30,"1",SHA)
class FakeTrace:
 def __init__(self,kind="normal"):
    self.kind=kind
    self.t=time.monotonic()
    self.detail=None
    self.activity="VodActivity"
    self.full=kind=="fullscreen"
    self.keys=[];self.events=[];self.marks=[]
 def tick(self,n):self.t+=n
 def sh(self,*a,timeout=4,**opts):
    if a==("getprop","ro.kernel.qemu"):return "1"
    if a==("getprop","ro.build.version.sdk"):return "30"
    if a[:2]==("pm","path"):return "package:"+APK
    if a==("sha256sum",APK):return f"{'b'*64 if self.kind=='wrong_apk' else SHA}  {APK}"
    if a[:2]==("dumpsys","package"):return " versionCode=593\n versionName=5.9.3\n primaryCpuAbi=arm64-v8a"
    if a[0]=="pidof":return "42"
    if a[:3]==("dumpsys","activity","services"):
       return "ACTIVITY MANAGER SERVICES (dumpsys activity services)\n  "+("still running" if self.kind=="service_stays" else "(nothing)")
    if a==("dumpsys","media_session"):
       if self.activity!="VideoActivity":return "APP_ABSENCE_FIXTURE"
       since=self.t-self.detail
       ep=0 if since<44 or self.kind=="no_cut" else 1
       pos=int((12000+1000*since) if ep==0 else 1000*(since-44))
       return (f"    Atlas com.fongmi.android.tv/Atlas (userId=0)\n"
               "      ownerPid=42, ownerUid=10020, userId=0\n"
               "      package=com.fongmi.android.tv\n      active=true\n"
               f"      metadata: size=2, description=Atlas Series 593, {EP[ep]}\n"
               f"      state=PlaybackState {{state=3, position={pos}, speed=1, updated={int(self.t*1000)}}}\n")
    raise AssertionError(a)
 def wait(self,check,code,max_seconds):
    stop=self.t+max_seconds
    while self.t<stop:
       if (result:=check()) is not None and result is not False:return result
       self.tick(1.)
    raise ValueError(code)
 def window(self,t,w):return {"VodActivity":"abc","VideoActivity":"ef1"}.get(w) if self.activity==w else None
 def detail_owner(self,t,why):
    if self.activity!="VideoActivity":raise AssertionError("lost details")
 def http(self,url,route):
    u=urlsplit(url)
    with closing(http.client.HTTPConnection(u.hostname,u.port,timeout=3)) as c:
       c.request("GET",route)
       r=c.getresponse();p=r.read()
       assert r.status==200 and p
 def catalog(self,t,origin,j,note):
    self.events.append("NORMAL_CATALOG_OWNER")
    note("CATALOG_OPEN")
    a=j.gate("category")
    self.http(origin,V["API"]+"?ac=detail&t=1&pg=1&ext=e30")
    self.detail=j.gate("detail")
    self.http(origin,V["API"]+"?ac=detail&ids=atlas-series")
    self.activity="VideoActivity"
    n=1 if self.kind=="no_next_body" else 2
    for i in range(n):
       self.http(origin,V["API"]+"?"+urlencode({"flag":"AtlasFixture","play":D["SITE"]["IDS"][i]}))
       self.http(origin,D["SITE"]["CLIP"][i])
    deadline=time.monotonic()+.8
    while time.monotonic()<deadline and any(not j.after("full",D["SITE"]["CLIP"][i],self.detail) for i in range(n)):
       time.sleep(.005)
    if not j.follows("category",a) or not j.follows("detail",self.detail):raise AssertionError("catalog bodies not attested")
    self.t=self.detail+1.
    return N(pid="42",window="ef1",verify=self.detail_owner)
 def direct_detail(self,t,owner,controls):
    def read():
       self.detail_owner(t,"")
       return None if self.full else N(order=EP)
    def key(k):
       self.detail_owner(t,"")
       if self.full:self.full=False
       else:self.activity="VodActivity"
       assert k=="BACK"
       self.keys.append(k)
    return read,key
 def controls(self,m,timeout=5):
    assert m=="OWNED_FULLSCREEN"
    return self.full
 @contextmanager
 def reverse(self,t,port):
    self.events.append("REVERSE_OPEN")
    assert 1024<port<65536
    try:yield
    finally:self.events.append("REVERSE_REMOVED")
 def absence(self,body,user):
    assert body=="APP_ABSENCE_FIXTURE" and user==0
    return "COMPLETE_APP_ABSENT"
 def run(self,scope):
    end=self.t+320
    marks=self.marks
    with patch.dict(D["run"].__globals__,time=N(monotonic=lambda:self.t,sleep=self.tick),
                    socket=N(if_nameindex=lambda:[(1,"lo")])):
       return D["run"]({"shell":self.sh,"wait":self.wait},
         {**V,"show_catalog":self.catalog,"direct_detail":self.direct_detail,"current_window":self.window},
          P,self.controls,marks.append,scope=scope,deadline=end,
          reverse=self.reverse,app_absence=self.absence,clips_at=HOME)
class Test(unittest.TestCase):
 def test_normal_owned_detail_and_fullscreen_exit(self):
    for kind,keyseq in (("normal",["BACK"]),("fullscreen",["BACK","BACK"])):
       with self.subTest(kind=kind):
          f=FakeTrace(kind)
          self.assertTrue(f.run(CASE))
          self.assertEqual(f.marks,list(D["STEPS"]))
          self.assertEqual(f.keys,keyseq)
          self.assertEqual(f.events,["REVERSE_OPEN","NORMAL_CATALOG_OWNER","REVERSE_REMOVED"])
 def test_incomplete_video_or_service_kept_separate_from_final(self):
    for kind,last in (("no_next_body",1),("service_stays",2),("no_cut",1)):
       with self.subTest(kind=kind):
          f=FakeTrace(kind)
          with self.assertRaisesRegex(ValueError,"V10_AUTO_.*"):f.run(CASE)
          self.assertEqual(f.marks,list(D["STEPS"][:last]))
          if last==1:self.assertEqual(f.keys,[])
          self.assertEqual(f.events[-1],"REVERSE_REMOVED")
 def test_invalid_package_gates_io(self):
    for kind,scope in (("wrong_apk",CASE),("normal",(*CASE[:3],"2",SHA))):
       with self.subTest(kind=kind):
          f=FakeTrace(kind)
          with self.assertRaisesRegex(ValueError,"V10_AUTO_(APK_BYTES|DEVICE_SCOPE)"):f.run(scope)
          self.assertEqual((f.marks,f.keys,f.events),([],[],[]))

if __name__=="__main__":unittest.main(verbosity=2)
