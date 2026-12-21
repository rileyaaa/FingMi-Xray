import pathlib, runpy, time, unittest
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from urllib.parse import urlencode

root=pathlib.Path(__file__).resolve().parent
T=runpy.run_path(str(root/"detail-tail.py"))
B=runpy.run_path(str(root.parent/"v09-retry/test-journey.py"))
PNG=B["PNG"]; O=T["OLD"]
Q="?"+urlencode(T["Q"]); D="?"+urlencode(T["DETAIL"])
class Driver(B["Driver"]):
 def __init__(self,origin,fault,mp4):
  super().__init__(origin,fault); self.mp4=mp4
 def query(self,old,new):
  self.focus="ALL";super().query(old,new);self.window="ee";return self.window
 def key(self,act,win,k):
  super().key(act,win,k)
  if (act,k)==("VideoActivity","BACK") and self.fault=="wrong-return" and self.page=="CollectActivity":self.window="d8"
  if (act,k)==("CollectActivity","DPAD_CENTER"):
   if self.fault!="no-media":
    assert self.detail_data is not None
    target=self.detail_data["vod_play_url"].split("#")[0].split("$",1)[1]
    assert target==self.origin+T["CLIPS"][0]
    if self.fault=="partial":
     self.got=read(target,{"Range":"bytes=0-9"})
    elif self.fault=="head":
     self.got=read(target,head=True)
    else:
     cut=len(self.mp4)//2
     self.got=read(target,{"Range":f"bytes={cut}-"})+read(target,{"Range":f"bytes=0-{cut-1}"})
     assert self.got==self.mp4[cut:]+self.mp4[:cut]
   if self.fault=="unexpected-provider":
    try:read(self.origin+"/v09/0?wd=B")
    except HTTPError as e:assert e.code==404
    else:raise AssertionError()
def read(url,headers=None,head=False):
 with urlopen(Request(url,headers=headers or {},method="HEAD" if head else "GET"),timeout=2) as f:return f.read()

class Test(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.mp4=runpy.run_path(str(root/"stock-tail.py"))["checked_clip"]()
 def test_tail_accepts_normal_stock_autoplay_without_retesting_retry(self):
  with T["fixture"](PNG,self.mp4) as (o,j):
   d=Driver(o,None,self.mp4); facts=[]
   def play(w,title,episode):
    return (w,title,episode)==("0d","V09 South Detail","South 1") and d.token()==("VideoActivity",w)
   self.assertEqual(T["trial"](d,j,len(self.mp4),play,lambda h:d.token()==("HomeActivity",h),facts.append),"a5")
   self.assertEqual(facts,list(T["OUTPUT"][:2]))
   self.assertEqual(set(j.done),set(T["WIRE"]))
   self.assertNotIn("SAME_SEARCH",d.keys)
 def test_unproven_playback_or_transport_preserves_only_genuine_prior_fact(self):
  for flaw,label,count in (("head","V09_TAIL_MEDIA_COVERAGE",1),("partial","V09_TAIL_MEDIA_COVERAGE",1),
      ("no-media","V09_TAIL_MEDIA_COVERAGE",1),("wrong-actor","V09_FIRST_FRAME",0),
      ("unexpected-provider","V09_TAIL_UNEXPECTED_PROVIDER_QUERY",0),
      ("clock-unseen","V09_TAIL_NO_OWNED_FORWARDS_POSITION",1),("release-unseen","V09_TAIL_EXIT_UNWITNESSED",2),("wrong-return","V09_TAIL_COLLECT_WRONG_WINDOW",2)):
   with self.subTest(f=flaw),T["fixture"](PNG,self.mp4) as(o,j):
    d=Driver(o,flaw,self.mp4); facts=[]
    with self.assertRaisesRegex(ValueError,label):
     T["trial"](d,j,len(self.mp4),lambda *x:flaw!="clock-unseen",lambda *x:flaw!="release-unseen",facts.append)
    self.assertEqual(facts,list(T["OUTPUT"][:count]))
 def test_early_or_wrong_routes_and_server_ledger(self):
  with T["fixture"](PNG,self.mp4) as (o,j):
   with self.assertRaises(HTTPError) as r:read(o+T["CLIPS"][0])
   self.assertEqual(r.exception.code,409);self.assertEqual(j.fault,"V09_TAIL_MEDIA_BEFORE_DETAIL_COMPLETE")
  with T["fixture"](PNG,self.mp4) as (o,j):
   for p in (o+T["CLIPS"][1],o+T["CLIPS"][2],o+"/v09-unknown.mp4"):
    with self.assertRaises(HTTPError) as r:read(p)
    self.assertEqual(r.exception.code,404)
   self.assertFalse(j.fully_playable(len(self.mp4),time.monotonic()))
   self.assertIsNone(j.fault)
  with T["fixture"](PNG,self.mp4) as (o,j):
   for n in (0,1):read(o+"/v09/"+str(n)+Q)
   with self.assertRaises(HTTPError) as r:read(o+"/v09/1"+D)
   self.assertEqual(r.exception.code,409);self.assertEqual(j.fault,"V09_TAIL_DETAIL_BEFORE_CONFIRM")
 def test_known_wrong_media_range_not_body_or_playing(self):
  with T["fixture"](PNG,self.mp4) as (o,j):
   for n in (0,1):read(o+"/v09/"+str(n)+Q)
   j.arm();read(o+"/v09/1"+D)
   for r in ("bytes=-3","bytes=0-1,4-7","bytes=99-98","bytes=0-"+str(len(self.mp4))):
    with self.assertRaises(HTTPError) as e:read(o+T["CLIPS"][0],{"Range":r})
    self.assertEqual(e.exception.code,416)
   self.assertEqual(j.media,[])
if __name__=="__main__":unittest.main(verbosity=2)
