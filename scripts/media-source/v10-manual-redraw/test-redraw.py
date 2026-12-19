from concurrent.futures import ThreadPoolExecutor
import http.client,json,pathlib,runpy,time,unittest
from urllib.parse import urlsplit
from xml.etree import ElementTree as E
ROOT=pathlib.Path(__file__).resolve().parent
V=runpy.run_path(str(ROOT.parent/"tv-ci-vod.py"))
F=runpy.run_path(str(ROOT/"redraw-fixture.py"))
W=runpy.run_path(str(ROOT/"redraw-witness.py"))
T=("593","5ba6fc3")
EP=W["EP"]
PKG=W["PKG"]
API=V["API"]
SET=F["F"]

def view(count,focus="video",sel=EP[0],bad=""):
 def node(parent,id,rect,text="",can=False,f=False,s=False,pkg=PKG):
    a={"class":"android.widget.TextView" if can else "android.widget.FrameLayout","package":pkg,
        "enabled":"true","bounds":"[%s,%s][%s,%s]"%rect,"visible-to-user":"true",
        "focusable":"true" if can else "false","clickable":"true" if can else "false",
        "focused":"true" if f else "false","selected":"true" if s else "false","text":text}
    if id is not None:a["resource-id"]=PKG+":id/"+id
    return E.SubElement(parent,"node",a)
 h=E.Element("hierarchy",{"rotation":"0"})
 root=node(h,None,(0,0,1280,720))
 node(root,"video",(0,0,500,280),can=True,f=focus=="video")
 flag=node(root,"flag",(8,280,1250,338))
 node(flag,"text",(22,282,182,335),"AtlasFixture",True,focus=="flag")
 row=node(root,"episode",(8,344,1250,425))
 if bad=="duplicate_grid":node(root,"episode",(8,344,1250,425))
 for i,label in enumerate(EP[:count]):
    x=35+214*i
    if bad=="overlap" and i==1:x=150
    if bad=="unknown_text" and i==1:label="Another Episode"
    node(row,"text",(x,348,x+201,412),label,True,focus==label,sel==label)
 if bad=="twin_focus":node(root,"play",(30,440,160,500),"Play",True,True)
 if bad=="other_pkg":node(root,None,(10,550,30,570),"",True,True,pkg="com.android.settings")
 return E.tostring(h,encoding="unicode")

def get(origin,path,method="GET"):
 u=urlsplit(origin)
 con=http.client.HTTPConnection(u.hostname,u.port,timeout=3)
 try:
    con.request(method,path)
    r=con.getresponse()
    return r.status,r.read()
 finally:con.close()
def route(i):return API+"?play="+SET["IDS"][i]+"&flag="+SET["FLAG"]

class Test(unittest.TestCase):
 def test_real_tcp_ends_only_after_old_same_owned_row_then_bounded_new_body(self):
    with F["run"](V) as (addr,j),ThreadPoolExecutor(max_workers=1) as pool:
       r,data=get(addr,API+"?ac=detail&ids=atlas-series")
       self.assertEqual(r,200)
       self.assertEqual(json.loads(data)["list"][0]["vod_play_url"],EP[0]+"$"+SET["IDS"][0])
       response=pool.submit(get,addr,route(0))
       self.assertTrue(j.once_started.wait(.75))
       self.assertFalse(response.done())
       before=W["read"](T,view(1),EP[:1])
       gate=j.baseline_then_release()
       r,data=response.result(2)
       staged=json.loads(data)
       self.assertEqual((r,staged["url"],staged["skips"]),(200,addr+F["FIRST"],[]))
       self.assertEqual(staged["list"][0]["vod_play_url"],"#".join(a+"$"+b for a,b in zip(EP,SET["IDS"])))
       self.assertEqual(get(addr,F["FIRST"])[0],200)
       first=W["read"](T,view(3),EP)
       self.assertEqual(W["redraw"](before,first,W["read"](T,view(3),EP)),"ACTIVE_SOURCE_REDREW_OWN_NEW_ROWS")
       # Simulated UI changes only; assert the exact normal navigation sequence.
       k=first
       for key,next_f in (("DPAD_DOWN","flag"),("DPAD_DOWN",EP[0]),("DPAD_RIGHT",EP[1]),("DPAD_RIGHT",EP[2])):
          model=W["next_key"](k,EP[2])
          self.assertEqual(model[0],key)
          k=W["progress"](k,W["read"](T,view(3,next_f),EP),model[1])
       self.assertEqual(W["next_key"](k,EP[2])[0],"DPAD_CENTER")
       select=j.select_third();self.assertGreaterEqual(select,gate)
       self.assertEqual(get(addr,route(2))[0],200)
       self.assertEqual(get(addr,F["THIRD"])[0],200)
       self.assertTrue(j.healthy())
 def test_early_lookup_does_not_count_as_normal_selection(self):
    with F["run"](V) as (addr,j):
       self.assertEqual(get(addr,route(2))[0],404)
       self.assertFalse(j.healthy())
       with self.assertRaisesRegex(ValueError,"UNEXPECTED_THIRD"):j.select_third()
 def test_ambiguous_rows_unspecified_focused_role_and_wrong_window_rejected(self):
    for bad in ("duplicate_grid","overlap","unknown_text","twin_focus","other_pkg"):
       with self.subTest(bad=bad),self.assertRaises(ValueError):
          W["read"](T,view(3,bad=bad),EP)
    old=W["read"](T,view(1),EP[:1]);new=W["read"](("593","5ba6fc4"),view(3),EP)
    with self.assertRaisesRegex(ValueError,"RENDER_CHANGED_OWNER_OR_SELECTION"):
       W["redraw"](old,new,new)
 def test_old_episode_not_pass_if_new_selection_hides_redraw(self):
    old=W["read"](T,view(1),EP[:1]);new=W["read"](T,view(3,sel=EP[2]),EP)
    with self.assertRaisesRegex(ValueError,"RENDER_CHANGED_OWNER_OR_SELECTION"):W["redraw"](old,new,new)
    with self.assertRaisesRegex(ValueError,"TARGET_NOT_FRESH"):W["next_key"](new,EP[2])
 def test_one_resolver_per_window_no_leaked_expanded_body_on_abort(self):
    with F["run"](V) as (addr,j),ThreadPoolExecutor(max_workers=1) as pool:
       response=pool.submit(get,addr,route(0))
       self.assertTrue(j.once_started.wait(.75))
       self.assertEqual(get(addr,route(0))[0],404)
       self.assertFalse(j.healthy())
       j.abandon()
       self.assertEqual(response.result(2)[0],404)
if __name__=="__main__":unittest.main(verbosity=2)
