import http.client,json,runpy,sys,time,unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode,urlsplit
ROOT=Path(__file__).resolve().parent
VOD=runpy.run_path(str(ROOT.parent/"tv-ci-vod.py"))
SITE=runpy.run_path(str(ROOT/"type4-fixture.py"))

class Wire(unittest.TestCase):
 def request(self,url,route,method="GET",headers=None):
    q=urlsplit(url)
    with closing(http.client.HTTPConnection(q.hostname,q.port,timeout=3)) as c:
       c.request(method,route,headers=headers or {})
       r=c.getresponse()
       return r.status,r.getheaders(),r.read()
 def observed(self,j,table,key,cut):
    stop=time.monotonic()+1
    while time.monotonic()<stop:
       if j.after(table,key,cut):return True
       time.sleep(.005)
    return False
 def test_same_type_four_api_routes_and_episode_specific_markers(self):
    with SITE["server"](VOD,ROOT) as (url,j):
       g=j.clock()
       def get(path):
          code,_,body=self.request(url,path)
          self.assertEqual(code,200)
          return json.loads(body)
       p=VOD["API"]
       cfg=get(VOD["CONFIG"])
       self.assertEqual(cfg["sites"][0]["type"],4)
       self.assertEqual(cfg["sites"][0]["api"],url+p)
       self.assertEqual(get(p+"?filter=true")["list"][0]["vod_name"],VOD["SHOW"])
       self.assertEqual(get(p+"?ac=detail&t=1&pg=1&ext=e30%3D")["list"][0]["vod_pic"],url+VOD["CATEGORY_POSTER"])
       a=j.gate("detail")
       self.assertEqual(get(p+"?ac=detail&ids=atlas-series")["list"][0]["vod_play_url"],
            "#".join(l+"$"+i for l,i in zip(VOD["EPISODES"],SITE["IDS"])))
       self.assertTrue(self.observed(j,"finished","detail",a))
       self.assertTrue(j.follows("detail",a))
       with self.assertRaisesRegex(ValueError,"ALREADY_REQUESTED"):j.gate("detail")
       for i,(ident,clip) in enumerate(zip(SITE["IDS"],SITE["CLIP"])):
          out=get(p+"?"+urlencode({"play":ident,"flag":SITE["FLAG"]}))
          self.assertEqual(out["url"],url+clip)
          self.assertEqual(out["parse"],0)
          self.assertNotIn("position",out)
          self.assertEqual(out["skips"],[{"type":"opening","start":0,"end":12000},
                                        {"type":"ending","start":56000}] if i==0 else [])
       self.assertTrue(self.observed(j,"finished","play-1",g))
       self.assertTrue(self.observed(j,"finished","play-2",g))
       self.assertFalse(j.after("full",SITE["CLIP"][0],g))
 def test_unknown_queries_do_not_generate_player_or_media_evidence(self):
    with SITE["server"](VOD,ROOT) as (url,j):
       g=j.clock();p=VOD["API"]
       for path in (p,p+"?play=unknown&flag=AtlasFixture",p+"?play=atlas-v10-one&play=atlas-v10-one&flag=AtlasFixture",
                    p+"?play=atlas-v10-one&flag=other",p+"?play=atlas-v10-one&flag=AtlasFixture&extend=arbitrary",
                    p+"?ac=detail&t=1&pg=1&ext=invalid",SITE["CLIP"][0]+"?unexpected="+str(1)):
          with self.subTest(path=path):
             self.assertEqual(self.request(url,path)[0],404)
       self.assertFalse(j.after("finished","play-1",g))
       self.assertFalse(j.after("full",SITE["CLIP"][0],g))
 def test_head_partial_alternate_and_old_request_are_not_new_full_episode(self):
    with SITE["server"](VOD,ROOT) as (url,j):
       first,second,other=SITE["CLIP"];g=j.clock()
       code,_,body=self.request(url,first,method="HEAD")
       self.assertEqual((code,body),(200,b""))
       code,_,body=self.request(url,first,headers={"Range":"bytes=0-999"})
       self.assertEqual((code,len(body)),(206,1000))
       self.assertFalse(j.after("full",first,g))
       self.assertEqual(self.request(url,first,headers={"Range":"bytes=-200"})[0],416)
       self.assertEqual(self.request(url,other)[0],200)
       self.assertFalse(j.after("full",second,g))
       self.assertEqual(self.request(url,first,headers={"Range":"bytes=0-"})[0],206)
       self.assertTrue(self.observed(j,"full",first,g))
       later=j.clock()
       self.assertFalse(j.after("full",first,later))
       self.assertEqual(self.request(url,second)[0],200)
       self.assertTrue(self.observed(j,"full",second,later))
 def test_bind_and_clip_pin_reject_external_or_tampered(self):
    with self.assertRaisesRegex(ValueError,"LOCAL_ORIGIN"):
       SITE["Fixture"](VOD,"https://example.invalid:5930",SITE["clips"](ROOT))
    with self.assertRaisesRegex(ValueError,"CLIP_SCOPE"):
       SITE["clips"](ROOT/"classes")
if __name__=="__main__":unittest.main(verbosity=2)
