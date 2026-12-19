"""Real HTTP/MP4 plus fake Android. The test never dispatches adb."""
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as N
from unittest.mock import patch
from xml.etree import ElementTree as ET
import http.client,json,runpy,sys,tempfile,time,unittest
HERE=Path(__file__).resolve().parent
W=runpy.run_path(str(HERE/"profile-journey.py"))
SUPPORT=HERE.parent if (HERE.parent/"tv-ci-vod.py").is_file() else HERE.parent/"exact"
S=runpy.run_path(str(SUPPORT/"tv-ci-source-storage.py"))
V=runpy.run_path(str(SUPPORT/"tv-ci-vod.py"))
CLIPS=W["clips_from_checkout"](HERE.parent)
MEDIA=runpy.run_path(str(SUPPORT/"tv-ci-media.py"))
PROOF=MEDIA["MEDIA"]
WHO=W["PKG"]
ABI="arm64-v8a"
SHA="a"*64
APK="/data/app/~~fixture/owner/base.apk"
CASE=W["CASE"]
BAD=W["Refused"]

def req(port,route,headers={},method="GET"):
    with closing(http.client.HTTPConnection("127.0.0.1",port,timeout=3)) as con:
        con.request(method,route,headers=headers)
        res=con.getresponse()
        return res.status,res.read()

def media(j,which,port):
    c,b=req(port,f"/{which}/api.json?ac=detail&ids="+W["SAME_ID"])
    assert c==200
    row=json.loads(b)["list"][0]
    assert (row["vod_id"],row["vod_name"])==(W["SAME_ID"],W["MOVIE"])
    assert row["vod_play_url"].startswith(W["EPISODE"][which]+"$")
    c,b=req(port,f"/{which}/clip.mp4")
    assert c==200 and b==CLIPS[which]

class Stock:
    fault=""
    def __init__(self,tv,v,p,s,k,j,pid,cut,controls):
        self.port=None;self.pid=pid;self.w="north";self.fav={};self.hist={};self.events=[]
    def setup(self,address):
        from urllib.parse import urlsplit
        x=urlsplit(address);self.port=x.port
        code,body=req(self.port,x.path)
        assert code==200 and tuple(x["name"] for x in json.loads(body)["urls"])==tuple(W["NAMES"].values())
        self._switch("north")
    def _switch(self,to):
        status,raw=req(self.port,f"/{to}/config.json");assert status==200
        sites=json.loads(raw)["sites"];assert [s["key"] for s in sites]==[W["SAME_KEY"]]
        status,raw=req(self.port,f"/{to}/api.json");assert status==200
        self.w=to;self.events.append(("Settings profile chosen",to))
    def switch(self,before,after):
        assert self.w==before
        self._switch(before if self.fault=="stale_active" and before=="north" else after)
    def home(self,p):
        if self.w!=p:raise BAD("V06_PROFILE_HOME_SELECTED_PROFILE")
        return self.w
    def home_history(self,p):
        assert p in self.hist
        if self.fault=="foreign_history" and p=="south":raise BAD("V06_PROFILE_WRONG_PROFILE_IN_HISTORY")
        self.events.append(("History row exact",p))
        return p
    def fresh(self,p,lo,hi,gate):
        assert self.w==p and p not in self.hist
        active="north" if self.fault=="wrong_body" and p=="south" else p
        media(None,active,self.port)
        b=p=="south"
        first=17200 if b and self.fault=="inherited" else 620
        pos=5200 if b else 19400
        self.hist[p]=pos
        self.fav[p]=W["NAMES"][p]
        if b and self.fault=="collision":self.fav.pop("north")
        if b and self.fault=="overwrite":self.hist["north"]=pos
        return W["Playback"](self.pid,"2b" if b else "2a","media-record-"+p,p,W["EPISODE"][p],first,pos)
    def favorites(self,p):
        assert self.w==p
        return tuple(sorted(self.fav))
    def resume(self,p,gate):
        assert self.w==p
        media(None,p,self.port)
        pos=self.hist[p]
        return W["Playback"](self.pid,"2a" if self.fault=="old_window" else "2c","media-record-new",p,
                             W["EPISODE"][p],pos,pos+570)
    def finish(self,p):return self.w==p and self.fault!="unfinished_back"

class Harness:
    def __init__(self,mode="good",fault=""):
        self.calls=[];self.routes=[];self.mode=mode
        self.model=type("Disposable",(Stock,),{"fault":fault})
    def adb(self,*a,**kw):
        self.calls.append(a)
        if a==("reverse","--list"):return "" if not self.routes else "listener "+" ".join(self.routes)
        if a[:2]==("reverse","--no-rebind"):
            assert a[2]==a[3] and not self.routes
            self.routes.extend(a[2:]);return ""
        if a[:2]==("reverse","--remove"):
            assert self.routes==[a[2],a[2]];self.routes=[];return ""
        raise AssertionError(a)
    def shell(self,*a,**kw):
        self.calls.append(a)
        if a==("getprop","ro.kernel.qemu"):return "1"
        if a==("getprop","ro.build.version.sdk"):return "30"
        if a==("pm","path",WHO):return "package:"+APK
        if a==("sha256sum",APK):return ("0"*64 if self.mode=="wrong_sha" else SHA)+"  "+APK
        if a==("dumpsys","package",WHO):
            return "  versionCode=593 minSdk=24\n  versionName=5.9.3\n  primaryCpuAbi="+("armeabi-v7a" if self.mode=="wrong_abi" else ABI)
        if a==("pidof",WHO):return "613"
        raise AssertionError("unexpected device operation")
    def run(self,marks,seconds=940,clips=None,env=("lo",)):
        tv={"shell":self.shell,"adb":self.adb,"wait":lambda *_:None,
            "require":lambda *_:None,"Stop":BAD}
        with patch.dict(W["run"].__globals__,Normal=self.model),patch.object(W["socket"],"if_nameindex",lambda:list(enumerate(env,1))):
            return W["run"](tv,S,V,{},None,None,CLIPS if clips is None else clips,lambda *_:None,marks.append,
                            scope=(CASE,ABI,30,"1",SHA),deadline=time.monotonic()+seconds)

class Test(unittest.TestCase):
    def test_checkout_reads_only_existing_pinned_regular_bytes(self):
        loader=W["clips_from_checkout"]
        self.assertNotEqual(CLIPS["north"],CLIPS["south"])
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); local=root/"fixtures";local.mkdir()
            north,south=(local/W["PINS"][p][0] for p in W["PROFILES"])
            north.write_bytes(CLIPS["north"]);south.write_bytes(CLIPS["south"])
            self.assertEqual(CLIPS,loader(root))
            south.rename(local/"old.mp4")
            south.symlink_to("old.mp4")
            with self.assertRaisesRegex(BAD,"V06_PROFILE_FIXTURE_SOURCE"):loader(root)
            south.unlink();body=bytearray(CLIPS["south"]);body[-1]^=255;south.write_bytes(body)
            with self.assertRaisesRegex(BAD,"V06_PROFILE_FIXTURE_INPUT"):loader(root)
            south.unlink()
            with self.assertRaisesRegex(BAD,"V06_PROFILE_FIXTURE_SOURCE"):loader(root)
            old=root/"old-fixtures";local.rename(old);local.symlink_to(old,target_is_directory=True)
            with self.assertRaisesRegex(BAD,"V06_PROFILE_FIXTURE_SOURCE"):loader(root)

    def test_real_loopback_a_b_a(self):
        h=Harness();marks=[]
        self.assertTrue(h.run(marks))
        self.assertEqual(marks,list(W["STEPS"]))
        self.assertLess(len(json.dumps({"case":CASE,"proof":marks}).encode("ascii")),8192)
        self.assertFalse(h.routes)
        self.assertEqual(h.calls.count(("sha256sum",APK)),1)
        self.assertEqual(h.calls[-1],("reverse","--list"))
    def test_foreign_or_stale_owner_not_accepted(self):
        for f,reason,count in (("wrong_body","B_NOT_FRESH",1),("stale_active","HOME_SELECTED_PROFILE",1),
                              ("foreign_history","WRONG_PROFILE_IN_HISTORY",2),("inherited","B_NOT_FRESH",1),
                              ("collision","FAVORITES_SCOPE_UNWITNESSED",3),("overwrite","A_RESUME_UNWITNESSED",4),
                              ("old_window","A_RESUME_UNWITNESSED",4),("unfinished_back","NORMAL_EXIT_UNWITNESSED",5)):
            with self.subTest(f=f):
                h=Harness(fault=f);marks=[]
                with self.assertRaisesRegex(BAD,"V06_PROFILE_"+reason):h.run(marks)
                self.assertFalse(h.routes);self.assertEqual(len(marks),count)
    def test_scope_wrong_package_or_fixtures_are_refused_before_reverse(self):
        for mode,sec,clips,env,r in (("good",800,None,("lo",),"SCOPE"),
                  ("good",940,None,("lo","eth0"),"SCOPE"),
                  ("good",940,dict(CLIPS,north=CLIPS["north"]+b"changed"),("lo",),"FIXTURE_INPUT"),
                  ("wrong_sha",940,None,("lo",),"APK_BYTES"),("wrong_abi",940,None,("lo",),"APK_VERSION_ABI")):
            with self.subTest(r=r):
                h=Harness(mode);marks=[]
                with self.assertRaisesRegex(BAD,"V06_PROFILE_"+r):h.run(marks,seconds=sec,clips=clips,env=env)
                self.assertTrue(not marks and not h.routes and all(x[0]!="reverse" for x in h.calls))
    def test_get_only_fresh_wire_and_competing_profile_are_strict(self):
        with W["server"](V,CLIPS) as (_,port,j):
            c,b=req(port,W["BOOT"]);self.assertEqual(c,200)
            self.assertIn(b"/north/config.json",b);self.assertIn(b"/south/config.json",b)
            checkpoint=j.gate()
            code,_=req(port,"/north/clip.mp4",method="HEAD");self.assertEqual(code,405)
            self.assertFalse(j.observed("north","media",checkpoint))
            code,_=req(port,"/north/clip.mp4",{"Range":"bytes=0-1"});self.assertEqual(code,206)
            self.assertFalse(j.observed("north","media",checkpoint))
            c,b=req(port,"/north/clip.mp4",{"Range":"bytes=0-200"});self.assertEqual(c,206)
            self.assertEqual(b,CLIPS["north"][:201])
            self.assertTrue(j.settled("north","media",checkpoint))
            media(None,"south",port)
            self.assertFalse(j.observed("north","media",checkpoint))
            c,_=req(port,"/north/api.json?ids=atlas-series&ids=atlas-series&ac=detail");self.assertEqual(c,404)
    def test_owned_reverse_cleanup_and_preexisting_pair_are_strict(self):
        for kind in ("before","lost_ack","owned_late_failure"):
            routes=[];trace=[]
            if kind=="before":routes[:]=["tcp:44871","tcp:44871"]
            def adb(*a,**_):
                trace.append(a)
                if a==("reverse","--list"):return "own "+" ".join(routes) if routes else ""
                if a[:2]==("reverse","--no-rebind"):
                    routes[:]=a[2:]
                    if kind=="lost_ack":raise TimeoutError("owned test fence")
                    return ""
                if a==("reverse","--remove","tcp:47772"):
                    routes[:]=[]
                    return ""
                self.fail("unexpected reverse action")
            with self.assertRaises((BAD,TimeoutError)),W["reverse"]({"adb":adb},47772):
                raise TimeoutError("cut")
            if kind=="before":
                self.assertEqual(routes,["tcp:44871","tcp:44871"])
                self.assertEqual(trace,[("reverse","--list")])
            else:self.assertFalse(routes)
    def test_history_witness_exact_owner_title_episode_and_profile_no_duplicate(self):
        k=W["Normal"].history_row
        for bad in ("","foreign","dupe","weak"):
            with self.subTest(bad=bad):
                root=ET.Element("node")
                def add(p,id,label,b,**others):
                    return ET.SubElement(p,"node",{"resource-id":WHO+":id/"+id,"package":WHO,"enabled":"true",
                        "bounds":b,"text":label,**others})
                grid=add(root,"recycler","","[0,20][1000,600]",**{"class":"androidx.leanback.widget.VerticalGridView"})
                row=add(grid,"card","","[100,100][500,400]",clickable="true",focusable="true",focused="true")
                add(row,"name",W["MOVIE"],"[100,100][300,150]")
                add(row,"site",W["NAMES"]["north"] if bad!="weak" else W["NAMES"]["south"],"[100,155][300,200]")
                label=add(row,"remark",W["EPISODE"]["south" if bad=="foreign" else "north"],"[105,210][300,250]")
                if bad=="dupe":row.append(ET.fromstring(ET.tostring(label)))
                model=N(v=V,snap=lambda *_:N(nodes=list(root.iter("node"))),
                        field=lambda id:lambda n:V["belongs"](n,id))
                if bad=="foreign":
                    with self.assertRaisesRegex(BAD,"WRONG_PROFILE"):k(model,"north",("w",))
                elif bad:self.assertIsNone(k(model,"north",("w",)))
                else:self.assertTrue(k(model,"north",("w",)).focused)
class StockBoundaries(unittest.TestCase):
    @staticmethod
    def dump(ep=None,*,state=3,active=True,owner=613,tag="Atlas",index=0):
        head=("MEDIA SESSION SERVICE (dumpsys media_session)\n\n"
              "0 sessions listeners.\nGlobal priority session is null\n"
              "User Records:\nRecord for full_user=0\n  Media key listener: null\n")
        if ep is None:
            return head+"  Media button session is null\n  Sessions Stack - have 0 sessions:\nAudio playback (lastly played comes first)\n"
        return head+("  Media button session is "+(WHO+"/"+tag+" (userId=0)" if active else "null")+"\n"
                     "  Sessions Stack - have 1 sessions:\n"
                     f"    {tag} {WHO}/{tag} (userId=0)\n"
                     f"      ownerPid={owner}, ownerUid=10071, userId=0\n"
                     f"      package={WHO}\n      active={str(active).lower()}\n"
                     f"      state=PlaybackState {{state={state}, position={600+index*440}, speed=1, updated={30000+index*440}}}\n"
                     f"      metadata: size=2, description=Atlas Series 593, {ep}\n"
                     "Audio playback (lastly played comes first)\n")
    def test_android11_release_two_samples_must_include_the_real_end_of_the_stack(self):
        proof=W["Playback"]("613","ab","Atlas","north",W["EPISODE"]["north"],500,19100)
        read=lambda raw:W["release_snapshot"](raw,PROOF,proof)
        empty=self.dump()
        self.assertEqual(read(empty),("MISSING",))
        stopped=self.dump(W["EPISODE"]["north"],state=1,active=False)
        self.assertEqual(read(stopped),("STOPPED",(613,10071,0),"Atlas"))
        for raw in (empty.split("Audio playback")[0],stopped.split("Audio playback")[0],
                     empty.replace("Global priority session is null","Global priority session is service"),
                     empty.replace("Record for full_user=0","Record for full_user=0, profile_user=10"),
                     empty.replace("0 sessions:","1 sessions:"),empty+"      package="+WHO+"\n",
                     self.dump(W["EPISODE"]["north"],state=1,active=False,owner=614),
                     self.dump(W["EPISODE"]["north"],state=1,active=False,tag="Different"),
                     self.dump(W["EPISODE"]["north"],state=2,active=False),
                     self.dump(W["EPISODE"]["north"],state=3,active=False)):
            with self.subTest(case=raw.count("package=")):
                self.assertIsNone(read(raw))
    def test_stock_detail_helper_path_really_enters_both_named_default_episodes(self):
        for p in W["PROFILES"]:
            with self.subTest(p=p),W["server"](V,CLIPS) as (_,port,j):
                t=j.gate()
                status,raw=req(port,f"/{p}/api.json?ids={W['SAME_ID']}&ac=detail")
                self.assertEqual(status,200)
                paths=dict(x.split("$",1) for x in json.loads(raw)["list"][0]["vod_play_url"].split("#"))
                label=W["EPISODE"][p]
                sequence=tuple(paths)
                self.assertEqual(sequence[0],label)
                self.assertEqual(set(sequence),set(MEDIA["DETAIL_EPISODES"]))
                self.assertEqual(len(set(paths.values())),3)
                self.assertTrue(paths[label].endswith("/"+p+"/clip.mp4"))
                self.assertTrue(all("/unused-" in uri for name,uri in paths.items() if name!=label))
                first_alt=next(x for name,x in paths.items() if name!=label)
                self.assertEqual(req(port,first_alt.split(str(port),1)[1])[1],CLIPS[p])
                self.assertFalse(j.observed(p,"media",t),"a normal preload is not the chosen episode body")
                now=[60.]; sent=[]; shots=[]
                def shell(*a,**_):
                    if a==("pidof",WHO):return "613"
                    if a==("dumpsys","window"):return f"  mCurrentFocus=Window{{a9 u0 {WHO}/.ui.activity.VideoActivity}}\n"
                    if a==("dumpsys","media_session"):
                        if not sent:return self.dump()
                        shots.append(1)
                        return self.dump(label,index=len(shots)-1)
                    self.assertEqual(a,("input","dpad","keyevent","KEYCODE_DPAD_CENTER"))
                    sent.append(a)
                    self.assertEqual(req(port,"/"+p+"/clip.mp4")[1],CLIPS[p])
                    self.assertTrue(j.settled(p,"media",t))
                    return N(returncode=0,stdout="")
                def wait(fn,label,_):
                    for _ in range(14):
                        now[0]+=.44
                        ans=fn()
                        if ans:return ans
                    raise BAD(label)
                def controls(mode,**_):
                    self.assertEqual(mode,"VOD_DETAIL")
                    seq="".join(str(MEDIA["DETAIL_EPISODES"].index(e)+1) for e in sequence)
                    packet=("VOD_DETAIL_READY;10;"+seq+";R;episode,E"+seq[0]+",40,125,125,170;"
                            "35,35,295,85/20,110,500,200/20,210,500,280/35,220,95,240/"
                            "110,220,155,240/40,125,125,170/140,125,205,170/220,125,285,170")
                    return MEDIA["parse_control_output"](mode,N(returncode=0,stdout=(
                        "INSTRUMENTATION_STATUS: probe="+packet+"\n"
                        "INSTRUMENTATION_STATUS_CODE: 1\n"
                        "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")))
                def require(value,reason):
                    if not value:raise BAD(reason)
                d=N()
                tv={"profile_driver":d,"shell":shell,"wait":wait,"require":require,"Stop":BAD}
                flow=W["Normal"](tv,V,PROOF,None,None,j,"613",now[0]+900,controls)
                with patch.dict(W["Normal"].play.__globals__,time=N(monotonic=lambda:now[0],monotonic_ns=time.monotonic_ns,sleep=time.sleep)):
                    proof=flow.play(p,V["DetailOwner"]("613","a9"),t,0,0)
                self.assertTrue(W["record"](proof,p))
                self.assertEqual(len(sent),1)
                self.assertGreaterEqual(proof.position-proof.first,250)
                self.assertTrue(j.observed(p,"media",t))
def load_tests(loader,suite,pattern):
    focus=runpy.run_path(str(HERE/"test-profile-history-focus.py"))
    suite.addTests(loader.loadTestsFromTestCase(focus["Test"]))
    suite.addTests(loader.loadTestsFromTestCase(focus["ClockTest"]))
    return suite

if __name__=="__main__":unittest.main(verbosity=2)
