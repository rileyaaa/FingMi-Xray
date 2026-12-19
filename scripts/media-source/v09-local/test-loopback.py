"""True two-provider loopback + normal flow witness negatives; UI is a test double."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import runpy
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler,build_opener
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
N=runpy.run_path(str(HERE/"normal.py")); F=N["F"]
PKG=N["PKG"]
PROXY_FREE=build_opener(ProxyHandler({}))

def recv(origin,path):
    assert origin.startswith("http://127.0.0.1:") and 0<len(path)<=256 and path.startswith("/") and not path.startswith("//")
    with PROXY_FREE.open(origin+path,timeout=7) as response:
        if response.headers["Content-Type"]=="image/png":return response.read(4097)
        return json.loads(response.read(8193))

def req(site,q):
    return f"/v09/{site}?wd={q}&quick=false&extend="

DETAIL="?ac=detail&ids="+F["SAME_ID"]
POSTER=b"synthetic-picture-bytes"
SITES=F["SITES"]

def wait(fun,limit=2.):
    until=time.monotonic()+limit
    while time.monotonic()<until:
        a=fun()
        if a:return a
        time.sleep(.01)
    raise AssertionError("wire observation unavailable")

def samples(pid,win,stage,data,delay=.19):
    a=time.monotonic()
    time.sleep(delay)
    return F["Shot"](pid,win,stage,data,a),F["Shot"](pid,win,stage,data,time.monotonic())


class DriverDouble:
    def __init__(self,origin,executor,*,wrong_late=False):
        self.origin,self.pool=origin,executor
        self.pid=1056;self.traces=[];self.page=None;self.win=None
        self.offered={};self.wrong_late=wrong_late
    def until(self,func,label,seconds=8):
        return wait(func,min(seconds,2))
    def home_search(self,j):
        self.traces.append("HOME_SEARCH");self.page="SearchActivity";self.win="11"
    def query(self,old,new):
        assert self.page=="SearchActivity"
        self.traces.append(("KEYBOARD_SEARCH",old,new))
        self.page="CollectActivity";self.win={"A":"aa","B":"bb","C":"cc"}[new]
        for i in (0,1):
            self.offered[new,i]=self.pool.submit(recv,self.origin,req(i,new))
        return self.win
    def token(self):return self.page,self.win
    def collect(self,which,expected):
        want=tuple((site,self.offered[which,i].result(timeout=1)["list"][0]["vod_name"]) for i,site in enumerate(SITES))
        if any(x[1]!=expected for x in want):return None
        return self.win,want,"ALL",()
    def select_card(self,site):
        assert self.page=="CollectActivity" and self.win=="aa"
        self.traces.append(("SELECT",site))
        if site==SITES[1]:self.win="22"
        elif not any(item=="21" for item in self.offered): self.win="21"
        else:self.win="23"
        self.page="VideoActivity"
        self.offered[self.win]=self.pool.submit(recv,self.origin,f"/v09/{int(site==SITES[1])}"+DETAIL)
        return self.win
    def detail(self,kind):
        item=self.offered[self.win].result(timeout=1)["list"][0]
        eps=tuple(x.split("$",1)[0] for x in item["vod_play_url"].split("#"))
        if self.wrong_late and kind=="south" and self.offered.get("21") and self.offered["21"].done():
            item=self.offered["21"].result(timeout=1)["list"][0]
        return self.win,(item["vod_name"],SITES[int(kind=="south")],eps)
    def synopsis(self,kind,win):
        assert self.win==win and self.offered[win].result(timeout=1)["list"][0]["vod_content"]==F["DETAILS"][kind][1]
        self.traces.append(("SYNOPSIS",kind))
        return True
    def key(self,activity,win,key):
        assert self.token()==(activity,win) and key=="BACK"
        self.traces.append(("BACK",self.page,win))
        self.page,self.win={"VideoActivity":("CollectActivity","aa"),
                            "CollectActivity":("SearchActivity","11"),
                            "SearchActivity":("HomeActivity","ee")}[activity]
    def pair(self,reader,*,win,stage,data):
        first=reader()
        if first is None or first[:2]!=(win,data):
            raise ValueError("V09_FRAME_WRONG")
        seq=samples(self.pid,win,stage,data)
        second=reader()
        if second is None or second[:2]!=(win,data):
            raise ValueError("V09_FRAME_CHANGED")
        return seq


class Cases(unittest.TestCase):
    def test_normal_trial_real_wire_one_id_two_sites_then_new_epoch(self):
        with F["catalog"](POSTER,hold=5) as (origin,j),ThreadPoolExecutor(6) as pool:
            cfg=recv(origin,F["CONFIG"])
            self.assertEqual([s["key"] for s in cfg["sites"]],list(F["SITE_KEYS"]))
            self.assertEqual(recv(origin,"/v09-poster.png"),POSTER)
            self.assertEqual(recv(origin,"/v09/0")["class"][0]["type_name"],"V09 Private Fixture")
            d=DriverDouble(origin,pool);checks=[]
            N["trial"](d,j,checks.append)
            self.assertEqual(checks,list(N["FROZEN"][:-1]))
            self.assertEqual([e for e in d.traces if e[0]=="SELECT"],
                             [("SELECT",SITES[0]),("SELECT",SITES[1]),("SELECT",SITES[0])])
            self.assertEqual(d.token(),("HomeActivity","ee"))
            for key in (("A",0),("A",1),"21","22","23",("B",1),("C",0),("C",1)):
                self.assertEqual(d.offered[key].result(timeout=2)["list"][0]["vod_id"],F["SAME_ID"])
            self.assertTrue(all(j.ended(k)[0]=="BODY_AFTER_GATE" for k in ("north_old","query_old")))
    def test_after_late_wrong_detail_cannot_count(self):
        with F["catalog"](POSTER,hold=3) as (origin,j),ThreadPoolExecutor(6) as pool:
            d=DriverDouble(origin,pool,wrong_late=True);checks=[]
            with self.assertRaisesRegex(ValueError,"FRAME_WRONG"):N["trial"](d,j,checks.append)
            self.assertEqual(checks,list(N["FROZEN"][:1]))
    def test_wrong_owner_repeated_sample_late_unproved_never_grants(self):
        j=F["Journal"]()
        self.assertEqual(j.claim("detail_north"),"north_old")
        self.assertEqual(j.claim("south_detail"),"south_detail")
        j.finish("south_detail",True)
        a,b=samples(44,"abcd","DETAIL",("DATA",))
        kw=dict(pid=44,window="abcd",stage="DETAIL",data=("DATA",))
        for change in (dict(pid=45),dict(window="ef"),dict(data=("OLD",)),dict(stage="COLLECT")):
            with self.assertRaisesRegex(ValueError,"NOT_STABLE"):
                j.release_after("north_old",a,b,fresh=("south_detail",),**{**kw,**change})
        with self.assertRaisesRegex(ValueError,"NOT_STABLE"):
            j.release_after("north_old",a,a,fresh=("south_detail",),**kw)
        self.assertFalse(j.releases["north_old"].is_set())
        j.release_after("north_old",a,b,fresh=("south_detail",),**kw)
        j.finish("north_old",False)
        c,d=samples(44,"abcd","DETAIL",("DATA",))
        self.assertFalse(j.still("north_old",c,d,**kw))
    def test_true_http_new_body_after_first_or_second_shot_never_releases_old(self):
        for receive_after in ("first","second"):
            with self.subTest(receive_after=receive_after), F["catalog"](POSTER,hold=4) as (origin,j),                     ThreadPoolExecutor(2) as pool:
                old=pool.submit(recv,origin,"/v09/0"+DETAIL)
                wait(lambda:j.started("north_old"))
                expected=("new known detail","V09 South",("South 1",))
                scope=dict(pid=32,window="bd",stage="DETAIL",data=expected)
                a=F["Shot"](32,"bd","DETAIL",expected,time.monotonic())
                time.sleep(.18)
                if receive_after=="first":
                    recv(origin,"/v09/1"+DETAIL)
                    wait(lambda:j.sent("south_detail"))
                b=F["Shot"](32,"bd","DETAIL",expected,time.monotonic())
                if receive_after=="second":
                    time.sleep(.02)
                    recv(origin,"/v09/1"+DETAIL)
                    wait(lambda:j.sent("south_detail"))
                seen=j.complete["south_detail"]
                self.assertTrue(a.at<seen<=b.at if receive_after=="first" else b.at<seen)
                try:
                    with self.assertRaisesRegex(ValueError,"V09_NEW_BODY_NOT_BEFORE_UI"):
                        j.release_after("north_old",a,b,fresh=("south_detail",),**scope)
                    self.assertFalse(j.releases["north_old"].is_set())
                    self.assertFalse(old.done())
                    self.assertNotIn("north_old",j.gate)
                finally:
                    # Mere event wakeup is teardown, not an accepted release.
                    j.releases["north_old"].set()
                    with self.assertRaises(HTTPError) as error:
                        old.result(timeout=2)
                    self.assertEqual(error.exception.code,503)
                    error.exception.close()
                    self.assertFalse(j.sent("north_old"))

    def test_server_timeout_and_unapproved_query_are_not_late_evidence(self):
        with F["catalog"](POSTER,hold=.15) as (origin,j):
            for p,result in ((req(1,"B"),503),("/v09/1?ids=bad",404),
                             ("/v09/0?wd=A&wd=C&quick=false&extend=",404),
                             ("/v09/0?wd=C&quick=true&extend=",404),
                             ("/v09-never-play.mp4",404)):
                with self.subTest(path=p),self.assertRaises(HTTPError) as err:recv(origin,p)
                self.assertEqual(err.exception.code,result)
                err.exception.close()
            self.assertEqual(j.ended("query_old")[0],"FIXTURE_TIMEOUT")
            self.assertFalse(j.sent("query_old"))
    def test_search_tail_can_run_without_replaying_detail_or_query_a(self):
        with F["catalog"](POSTER,hold=5) as (origin,j),ThreadPoolExecutor(6) as pool:
            d=DriverDouble(origin,pool);d.home_search(j);checks=[]
            N["late_search"](d,j,checks.append)
            self.assertEqual(checks,[N["FROZEN"][3]])
            self.assertEqual(d.token(),("HomeActivity","ee"))
            self.assertEqual(d.traces,["HOME_SEARCH",("KEYBOARD_SEARCH","","B"),
                             ("BACK","CollectActivity","bb"),("KEYBOARD_SEARCH","B","C"),
                             ("BACK","CollectActivity","cc"),("BACK","SearchActivity","11")])
            self.assertEqual(j.ended("query_old")[0],"BODY_AFTER_GATE")
            self.assertFalse(any(j.started(k) for k in ("north_card","south_card","detail_north","south_detail")))

    def test_expired_real_request_with_new_body_does_not_reach_late_proof(self):
        class SlowNormal(DriverDouble):
            def query(self,old,new):
                out=super().query(old,new)
                if new=="C":
                    wait(lambda:j.ended("query_old"))
                    self.offered["C",0].result(timeout=1);self.offered["C",1].result(timeout=1)
                return out
        with F["catalog"](POSTER,hold=.3) as (origin,j),ThreadPoolExecutor(6) as pool:
            d=SlowNormal(origin,pool);d.home_search(j);checks=[]
            with self.assertRaisesRegex(ValueError,"^V09_OLD_BODY_FIXTURE_EXPIRED$"):
                N["late_search"](d,j,checks.append)
            self.assertEqual(checks,[])
            self.assertEqual(j.ended("query_old")[0],"FIXTURE_TIMEOUT")
            self.assertEqual(d.token(),("CollectActivity","cc"))
            self.assertNotIn("query_old",j.gate)
            self.assertTrue(j.sent("north_new") and j.sent("south_new"))
            with self.assertRaises(HTTPError) as error:
                d.offered["B",1].result(timeout=1)
            error.exception.close()

    def test_gate_snapshot_reasons_keep_missing_duplicate_or_expired_work_unverified(self):
        def run(which):
            clock=[100.]
            j=F["Journal"](clock=lambda:clock[0]);a,b=None,None
            scope=dict(pid=44,window="cc",stage="COLLECT",data=("owned evidence",),
                       fresh=("north_new","south_new"))
            if which!="NOT_REQUESTED":j.claim("query_old", .6 if which=="EXPIRED" else 25.)
            if which=="DUPLICATE":j.claim("query_old")
            if which=="RETIRED":j.finish("query_old",False)
            if which!="MISSING_FRESH":
                j.finish("north_new",True);j.finish("south_new",True)
            a=F["Shot"](44,"cc","COLLECT",scope["data"],100.3)
            b=F["Shot"](44,"cc","COLLECT",scope["data"],100.5)
            clock[0]=100.6
            if which=="ALREADY_RELEASED":j.release_after("query_old",a,b,**scope)
            cases={"NOT_REQUESTED":"V09_OLD_BODY_NOT_REQUESTED",
                   "EXPIRED":"V09_OLD_BODY_FIXTURE_EXPIRED",
                   "DUPLICATE":"V09_OLD_REQUEST_AMBIGUOUS",
                   "MISSING_FRESH":"V09_NEW_BODY_NOT_COMPLETED",
                   "RETIRED":"V09_OLD_BODY_TRANSPORT_UNWITNESSED",
                   "ALREADY_RELEASED":"V09_OLD_BODY_ALREADY_RELEASED"}
            with self.assertRaisesRegex(ValueError,"^"+cases[which]+"$"):
                j.release_after("query_old",a,b,**scope)
            self.assertEqual("query_old" in j.gate,which=="ALREADY_RELEASED")
            self.assertEqual(j.releases["query_old"].is_set(),which=="ALREADY_RELEASED")
        for which in ("NOT_REQUESTED","EXPIRED","DUPLICATE","MISSING_FRESH","RETIRED","ALREADY_RELEASED"):
            with self.subTest(which=which):run(which)

    def test_tail_scope_cannot_use_old_whole_case_identity_or_pass_without_cleanup(self):
        mocked_socket=SimpleNamespace(if_nameindex=lambda:[(1,"lo")])
        end=time.monotonic()+400
        target=("V09_TAIL","arm64-v8a",30,"1",True,True)
        prior=("V09",*target[1:])
        trace=[]
        leaked=False
        def adb(*args,**_):
            trace.append(args[:2])
            if args[:2]==("reverse","--list") and leaked and trace.count(args[:2])==2:return "remaining adapter"
            return ""
        def shell(*a,**_):
            return {("pidof",PKG):"22",("getprop","ro.kernel.qemu"):"1",
                    ("getprop","ro.build.version.sdk"):"30"}[a]
        class OpenNormally:
            def __init__(self,*_):pass
            def home_search(self,_):trace.append("HOME_SEARCH")
        reports=[]
        def tail(driver,journal,report):
            self.assertIsInstance(driver,OpenNormally)
            report(N["FROZEN"][3])
        def whole(*_):raise AssertionError("replayed previously accepted detail phases")
        tv=dict(adb=adb,shell=shell)
        p={"synthetic_poster":lambda:POSTER}
        g=N["_run"].__globals__
        with patch.dict(g,socket=mocked_socket,Normal=OpenNormally,start_config=lambda *_:None,
                        late_search=tail,trial=whole):
            with self.assertRaisesRegex(ValueError,"^V09_SCOPE_NOT_RUN$"):
                N["run_tail"](tv,p,prior,reports.append,deadline=end)
            with self.assertRaisesRegex(ValueError,"^V09_SCOPE_NOT_RUN$"):
                N["run"](tv,p,target,reports.append,deadline=end)
            self.assertEqual(trace,[])
            self.assertTrue(N["run_tail"](tv,p,target,reports.append,deadline=end))
            self.assertEqual(reports,list(N["FROZEN"][3:]))
            self.assertEqual(trace,[("reverse","--list"),("reverse","--no-rebind"),"HOME_SEARCH",
                                    ("reverse","--remove"),("reverse","--list")])
            trace.clear();reports.clear();leaked=True
            with self.assertRaisesRegex(ValueError,"^V09_REVERSE_RESTORE$"):
                N["run_tail"](tv,p,target,reports.append,deadline=end)
            self.assertEqual(reports,[N["FROZEN"][3]])

    def test_scope_and_reverse_restoration_keep_final_receipt_honest(self):
        state=[]
        def adb(*a,**kw):
            state.append(a)
            return ""
        def shell(*a,**kw):
            if a==("pidof",PKG):return "22"
            if a==("getprop","ro.kernel.qemu"):return "1"
            if a==("getprop","ro.build.version.sdk"):return "30"
            raise AssertionError(a)
        tv=dict(adb=adb,shell=shell)
        report=[]
        g=N["run"].__globals__
        target=("V09","arm64-v8a",30,"1",True,True)
        def stopped(*_):raise ValueError("V09_LATE_CASE_REFUSED")
        with patch.dict(g,socket=SimpleNamespace(if_nameindex=lambda:[(1,"lo")]),start_config=lambda *_:None,trial=stopped):
            with self.assertRaisesRegex(ValueError,"V09_SCOPE_NOT_RUN"):
                N["run"](tv,{},(*target[:4],1,True),report.append,deadline=time.monotonic()+400)
            self.assertFalse(state)
            with self.assertRaisesRegex(ValueError,"V09_LATE_CASE_REFUSED"):
                N["run"](tv,{"synthetic_poster":lambda:POSTER},target,report.append,deadline=time.monotonic()+400)
        self.assertEqual([a[:2] for a in state],[("reverse","--list"),("reverse","--no-rebind"),
                                                 ("reverse","--remove"),("reverse","--list")])
        self.assertEqual(state[1][2],state[2][2])
        self.assertFalse(report)
    def test_real_selector_rejects_ambiguous_cards_and_wrong_detail_fields(self):
        tv=N["Normal"]({}, {}, 23, time.monotonic()+400)
        board=ET.Element("hierarchy")
        def node(root,tag,bb,label="",focus=False,click=False):
            return ET.SubElement(root,"node",{"resource-id":PKG+":id/"+tag if tag else "","package":PKG,
                "bounds":bb,"text":label,"enabled":"true","focusable":str(bool(focus or click)).lower(),
                "clickable":str(click).lower(),"focused":str(focus).lower()})
        title=node(board,"result","[16,12][340,39]","Search results for A")
        pager=node(board,"pager","[5,95][900,400]")
        for i,site in enumerate(SITES):
            x=40+i*300
            card=node(pager,"",f"[{x},110][{x+240},380]",focus=i==0,click=True)
            node(card,"name",f"[{x},330][{x+240},353]",F["SAME_TITLE"])
            node(card,"site",f"[{x},355][{x+240},378]",site)
        tv.snap=lambda _kind:("a1",tuple(board.iter("node")))
        self.assertEqual(tv.collect("A",F["SAME_TITLE"])[1:3],
                         (tuple((site,F["SAME_TITLE"]) for site in SITES),SITES[0]))
        self.assertIsNone(tv.collect("C",F["SAME_TITLE"]))
        title.set("text","Unrelated A screen")
        self.assertIsNone(tv.collect("A",F["SAME_TITLE"]))
        title.set("text","Search results for A")
        next(n for n in board.iter("node") if n.get("text")==SITES[1]).set("text",SITES[0])
        self.assertIsNone(tv.collect("A",F["SAME_TITLE"]))
        details=ET.Element("hierarchy")
        expected,_,episodes=F["DETAILS"]["south"]
        node(details,"name","[400,35][880,68]",expected)
        src=node(details,"site","[410,76][680,99]","Site: "+SITES[1])
        row=node(details,"episode","[390,150][1000,211]")
        for i,episode in enumerate(episodes):
            node(row,"text",f"[{400+i*100},171][{480+i*100},197]",episode)
        tv.snap=lambda _kind:("ef",tuple(details.iter("node")))
        self.assertEqual(tv.detail("south"),("ef",(expected,SITES[1],episodes)))
        node(row,"text","[780,171][870,198]","unrelated episode")
        self.assertIsNone(tv.detail("south"))
        src.set("text","Site: "+SITES[0])
        self.assertIsNone(tv.detail("south"))

    def test_keyboard_requires_exact_row_and_exact_moved_neighbor(self):
        ui=ET.Element("hierarchy")
        def node(parent,name,box,txt="",focus="false"):
            return ET.SubElement(parent,"node",{"resource-id":PKG+":id/"+name,"package":PKG,"bounds":box,
                "enabled":"true","focusable":"true","clickable":"true","text":txt,"focused":focus})
        node(ui,"keyword","[0,0][300,39]","Keywords…","true")
        row=node(ui,"keyboard","[0,40][500,200]")
        for i in range(7):node(row,"icon",f"[{i*50},50][{i*50+40},90]")
        for i,v in enumerate("ABCDEFG"):node(row,"text",f"[{i*50},100][{i*50+40},140]",v)
        nodes=list(ui.iter("node"))
        self.assertEqual(N["shapes"](nodes)[:2],("Keywords…","EDIT"))
        self.assertEqual(N["advance"](dict(N["shapes"](nodes)[2]),"ICON3","C"),("DPAD_DOWN","TEXT_D"))
        self.assertEqual(N["advance"](dict(N["shapes"](nodes)[2]),"ICON2","C"),("DPAD_DOWN","C"))
        node(row,"icon","[360,50][400,90]")
        self.assertIsNone(N["shapes"](list(ui.iter("node"))))

if __name__=="__main__":unittest.main(verbosity=2)
