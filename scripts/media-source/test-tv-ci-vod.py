"""Offline checks of the proposed TV-only fixture and exact focus/readback proof."""
from pathlib import Path
import runpy
L = runpy.run_path(str(Path(__file__).with_name("tv-ci-vod.py")))
CONFIG,API,EPISODES,MEDIA,SHOW,PKG=(L[k] for k in ("CONFIG","API","EPISODES","MEDIA","SHOW","PKG"))
Fixture,Handler,Journal,Rehearsal,Detail=(L[k] for k in ("Fixture","Handler","Journal","Rehearsal","Detail"))
synthetic_poster,inspect_detail,observed_episode,choose_dpad=(L[k] for k in
    ("synthetic_poster","inspect_detail","observed_episode","choose_dpad"))
SORT=L["SORT"]


from contextlib import closing
import http.client
import http.server
import json
import threading
import time
from urllib.parse import urlencode

clock=[0.0]
j=Journal(clock=lambda:clock[0])
data=(b"\0\0\0\x20ftyp"+b"S"*400,b"\x1a\x45\xdf\xa3"+b"T"*390,synthetic_poster())
with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
    server.journal=j
    server.fixture=Fixture(f"http://127.0.0.1:{server.server_port}",*data)
    runner=threading.Thread(target=server.serve_forever,daemon=True)
    runner.start()
    def request(path,method="GET",headers=None):
        with closing(http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=3)) as conn:
            conn.request(method,path,headers=headers or {})
            result=conn.getresponse()
            return result.status,result.getheader("Content-Type"),result.read()
    def recorded(kind):
        until=time.monotonic()+1.0
        while not j.has(kind) and time.monotonic()<until:
            time.sleep(.005)
        return j.has(kind)
    try:
        category_query=API+"?ac=detail&t=1&pg=1"
        assert request(category_query,"HEAD")[0]==200 and not j.has("category")
        assert j.gate("category")==clock[0]  # HEAD is not a GET/prefetch.
        for path,kind in ((CONFIG,"config"),(API,"home"),(API+"?ac=detail&t=1&pg=1","category"),
                          (API+"?ac=detail&ids=atlas-series","detail"),
                          (API+"?"+urlencode({"wd":SHOW,"pg":1}),"search")):
            code,mime,body=request(path)
            assert (code,mime)==(200,"application/json") and isinstance(json.loads(body),dict) and recorded(kind)
            if kind=="detail":
                urls=json.loads(body)["list"][0]["vod_play_url"].split("#")
                assert [p.split("$",1)[0] for p in urls]==list(EPISODES)
                assert [p.split("$",1)[1].rsplit("/",1)[1] for p in urls]==[x[1:] for x in MEDIA]
        home=json.loads(request(API)[2])
        cat=json.loads(request(API+"?ac=detail&t=1&pg=1")[2])
        assert home["list"][0]["vod_pic"].endswith(L["POSTER"]) and cat["list"][0]["vod_pic"].endswith(L["CATEGORY_POSTER"])
        assert request(L["POSTER"])[0]==200 and not j.has("category_poster")
        assert request(L["CATEGORY_POSTER"],"HEAD")[0]==200 and not j.has("category_poster")
        assert request(L["CATEGORY_POSTER"])[0]==200 and recorded("category_poster")
        for path in (API+"?ids=wrong",API+"?ids=atlas-series&ids=other",API+"?ac=detail&ids=../test",
                     "/%2e%2e/atlas-ep02.mkv","//127.0.0.1/atlas-api.json","/atlas-ep02.mkv?unexpected=1"):
            assert request(path)[0]==404,path
        assert request(MEDIA[1],"HEAD")[0]==200 and not j.has(MEDIA[1])
        assert request(MEDIA[1],headers={"Range":"bytes=999999-"})[0]==416 and not j.has(MEDIA[1])
        clock[0]=1.0
        gate=j.gate(MEDIA[1])
        clock[0]=2.0
        code,mime,body = request(MEDIA[1],headers={"Range":"bytes=0-15"})
        assert (code,mime,body)==(206,"video/x-matroska",data[1][:16]) and recorded(MEDIA[1]) and j.follows(MEDIA[1],gate)
        try:j.gate(MEDIA[1])
        except ValueError:pass
        else: raise AssertionError("preloaded media not rejected")
        j.complete(MEDIA[0],.9)
        assert not j.follows(MEDIA[0],gate)
        late=Journal(clock=lambda:5)
        ready=late.gate("category")
        late.start_catalog("category",6)
        late.complete("category",6)
        assert late.follows("category",ready)
        late.start_catalog("category",4)
        assert not late.follows("category",ready) # old in-flight GET cannot be credited
        print("VOD_LOOPBACK_FIXTURE_CHECKED business routes, exact catalog/episodes, range, no HEAD/preloaded credit")
    finally:
        server.shutdown()
        runner.join(timeout=3)

from xml.etree.ElementTree import Element,SubElement

def build(order=EPISODES,direction="→",focus=("array","→"),*,ambiguous=False,lookalike=False):
    root=Element("hierarchy")
    def node(parent,res,rect,text="",f=False,pkg=PKG):
        a,b,c,d=rect
        return SubElement(parent,"node",{"package":pkg,"resource-id":pkg+":id/"+res,"bounds":f"[{a},{b}][{c},{d}]",
                          "text":text,"focused":"true" if f else "false","enabled":"true"})
    node(root,"name",(12,8,280,32),SHOW)
    ep=node(root,"episode",(3,60,620,105))
    for i,title in enumerate(order):
        node(ep,"text",(5+170*i,64,160+170*i,100),title,focus==("episode",title))
    box=node(root,"array",(3,110,620,155))
    node(box,"text",(7,115,80,150),"倒序",focus==("array","倒序"))
    node(box,"text",(82,115,120,150),direction,focus==("array",direction),
         pkg="org.synthetic.elsewhere" if lookalike else PKG)
    if ambiguous:
        node(root,"array",(3,110,620,155))
    return inspect_detail(list(root.iter("node")))

a=build()
assert a is not None and a.order==EPISODES and a.focus[:2]==("array","→")
r=Rehearsal(a)
assert r.match(a,a) and not r.match(a,build(focus=("episode",EPISODES[0])))
r.authorize(a,a)
try:r.accept(a)
except ValueError:pass
else:raise AssertionError("old unchanged row counted as arrow transition")
assert r.retired
r=Rehearsal(a);r.authorize(a,a)
left=build(direction="←",focus=("array","←"));r.accept(left)
assert r.match(left,left)
r.authorize(left,left)
right=build(focus=("array","倒序"));r.accept(right)
assert r.match(right,right)
rev=build(order=tuple(reversed(EPISODES)),focus=("array","倒序"))
r.authorize(right,right);r.accept(rev)
assert r.match(rev,rev)
r.authorize(rev,rev);r.accept(a)
ep2=build(focus=("episode",EPISODES[1]))
assert r.match(ep2,ep2) and not r.match(build(focus=("episode",EPISODES[0])),ep2)
assert build(ambiguous=True) is None and build(lookalike=True) is None
assert build(order=(EPISODES[0],EPISODES[0],EPISODES[2])) is None
print("VOD_DETAIL_OWNER_CHECKED stable owned focus, arrow each way, reversed/restored order, exact second episode, ambiguous/foreign node rejected")

from types import SimpleNamespace
meta=f"metadata: size=2, description={SHOW}, {EPISODES[1]}, {EPISODES[1]}"
raw=f"package={PKG}\n{meta}\n"
f=SimpleNamespace(owner=(1,2,0),active=True,record_tag="fixture",position=9,updated=9)
proof={"parse":lambda r,e:f,"same_control_target":lambda a:True}
assert observed_episode(raw,EPISODES[1],proof) is f
for bad in (raw.replace(EPISODES[1],EPISODES[1]+" lookalike"),raw+raw,
            raw.replace(PKG,"different.app"),raw+"package=different.app\n"+
            meta.replace(EPISODES[1],EPISODES[2]),raw.replace(meta,meta.replace(SHOW,"Other Show"))):
    actual=observed_episode(bad,EPISODES[1],proof)
    # A second package with unrelated metadata cannot contaminate the valid record.
    assert (actual is f)==("package=different.app\n"+meta.replace(EPISODES[1],EPISODES[2]) in bad and bad.startswith(raw))
class Stop(ValueError):pass
def require(ok,why):
    if not ok:raise Stop(why)
shape=((0,0,2,2),(0,2,2,4),(0,4,2,6),(0,4,1,5),(1,4,2,5),*((0,0,2,2),)*3)
def node(row,name,x):return Detail(EPISODES,"→",(row,name,(x,0,x+1,1)),shape)
def harness(rows):
    seq=iter(rows);keys=[]
    return lambda:next(seq),keys,{"require":require,"Stop":Stop,"key":keys.append}
ep=node("episode",EPISODES[0],0);arrow=node("array","→",1);sort=node("array","倒序",0)
inspect,keys,tv=harness((ep,arrow,arrow,sort,sort,sort))
a,b=choose_dpad(tv,inspect,"array",SORT)
assert a==b==sort and keys==["DPAD_DOWN","DPAD_LEFT"]
inspect,keys,tv=harness((arrow,arrow))
try:choose_dpad(tv,inspect,"array",SORT)
except Stop as err:assert str(err)=="VOD_NAVIGATION_UNCONFIRMED"
else:raise AssertionError("Stale focus leads to blind movement")
assert keys==["DPAD_LEFT"]
print("VOD_TRIAL_BOUNDARIES_CHECKED same package episode metadata and explicit, bounded, non-replayed D-pad")

# Execute show_catalog itself using the same synthetic tree structure as
# HomeActivity/VodActivity and the real timestamp journal. No Android/UI dump.
SOURCE,CATEGORY,MENU=(L[k] for k in ("SOURCE","CATEGORY","MENU"))
ORIGIN="http://127.0.0.1:4123"

def catalog_node(root, ident, rect, *, text="", pkg=PKG, click=False, enabled=True):
    a,b,c,d=rect
    return SubElement(root,"node",{"package":pkg,"resource-id":PKG+":id/"+ident if ident else "",
        "bounds":f"[{a},{b}][{c},{d}]","text":text,"clickable":str(click).lower(),
        "enabled":str(enabled).lower()})

class Scene:
    def __init__(self,kind,lang="Vod"):
        self.kind=kind;self.lang=lang;self.now=1;self.activity="SettingActivity"
        self.journal=Journal(clock=lambda:self.now)
        self.actions=[];self.report=[];self.home_reads=0;self.category_reads=0
    def settings(self):
        self.activity="SettingActivity"
    def open_option(self,name):
        assert self.activity=="SettingActivity"
        if name=="vod":return
        assert name=="positive"
        self.journal.complete("config",self.now)
    def entry(self,stage):
        assert stage in ("VOD_BEFORE_INPUT","VOD_AFTER_INPUT")
        return {"text":ORIGIN+CONFIG}
    def key(self,key):
        assert key=="BACK" and not self.actions
        self.activity="HomeActivity"
        self.journal.complete("home",self.now)
        if self.kind=="CATEGORY_PREEXISTING":self.journal.complete("category",self.now)
        if self.kind=="CATEGORY_INFLIGHT":self.journal.start_catalog("category",self.now)
    def focus(self,activity):
        return activity==self.activity
    def shell(self,*args):
        assert args==("pidof",PKG)  # source was already the exact disposable URL.
        return "88" if self.kind=="OWNER_CHANGED" and self.home_reads>=2 else "42"
    def read(self):
        root=Element("hierarchy")
        if self.activity=="HomeActivity":
            self.home_reads+=1
            title="unexpected source" if self.kind=="WRONG_SOURCE" else SOURCE
            catalog_node(root,"title",(30,12,440,65),text=title)
            grid=catalog_node(root,"recycler",(0,70,1920,1080))
            card=catalog_node(grid,"",(50,88,190,200),click=self.kind!="MENU_NOT_CLICKABLE")
            shift=4 if self.kind=="MENU_MOVED" and self.home_reads>=2 else 0
            catalog_node(card,"text",(80+shift,156,150+shift,188),text=self.lang,
                         pkg="fake.owner" if self.kind=="FOREIGN_MENU" else PKG)
            if self.kind=="DUPLICATE_MENU":
                catalog_node(catalog_node(grid,"",(205,88,340,200),click=True),"text",(230,156,300,188),text=self.lang)
            # The expected feature entry is visible, but the Home
            # recommendation deliberately is not in the viewport/model.
        elif self.activity=="VodActivity":
            self.category_reads+=1
            tabs=catalog_node(root,"recycler",(0,0,1920,70))
            catalog_node(tabs,"text",(65,18,230,60),text=CATEGORY if self.kind!="WRONG_CATEGORY" else "Different category")
            pager=catalog_node(root,"pager",(0,70,1920,1080))
            body=catalog_node(pager,"progressLayout",(0,70,1920,1080))
            if self.kind=="EMPTY_CATEGORY":
                catalog_node(body,"text",(500,340,940,670),text="Nothing here 👀")
            else:
                grid=catalog_node(body,"recycler",(0,95,1920,1080))
                card=catalog_node(grid if self.kind!="CARD_OUTSIDE_PAGER" else root,
                                  "",(35,120,320,510),click=True)
                shift=9 if self.kind=="CARD_MOVED" and self.category_reads>=2 else 0
                if self.kind not in ("POSTER_NO_CARD","CARD_MISSING"):
                    catalog_node(card,"name",(55+shift,430,290+shift,488),text=SHOW,
                                 pkg="fake.owner" if self.kind=="FOREIGN_CARD" else PKG)
                if self.kind=="DUPLICATE_CARD":
                    second=catalog_node(grid,"",(350,120,600,510),click=True)
                    catalog_node(second,"name",(360,430,595,488),text=SHOW)
        else:
            raise AssertionError("snapshot attempted in unknown activity")
        return list(root.iter("node"))
    def tap(self,node):
        title=node.get("text")
        assert node.get("package")==PKG and title in (MENU|{SHOW}),"untargeted or foreign click"
        self.actions.append(title)
        self.now+=1
        if title in MENU:
            assert self.activity=="HomeActivity"
            if self.kind=="ACK_UNKNOWN":raise Stop("VOD_SYNTHETIC_ACK_UNKNOWN")
            if self.kind=="CATALOG_NOT_OPEN":return
            self.activity="VodActivity"
            if self.kind!="CATEGORY_NOT_FETCHED":
                self.journal.complete("category",self.now)
            if self.kind=="DETAIL_PREEXISTING":
                self.journal.complete("detail",self.now)
            if self.kind=="DETAIL_INFLIGHT":
                self.journal.start_catalog("detail",self.now)
            if self.kind=="POSTER_NO_CARD":
                self.journal.complete("category_poster",self.now)
        else:
            assert self.activity=="VodActivity"
            if self.kind=="DETAIL_UNCONFIRMED":
                return
            self.activity="VideoActivity"
            self.journal.complete("detail",self.now)
    def wait(self,predicate,label,_seconds):
        for _ in range(3):
            self.now+=1
            got=predicate()
            if got:return got
        raise Stop(label)
    def drive(self):
        tv=dict(require=require,Stop=Stop,settings=self.settings,open_option=self.open_option,
                playlist_entry=self.entry,key=self.key,focus=self.focus,shell=self.shell,ui=self.read,tap=self.tap,wait=self.wait)
        try:
            L["show_catalog"](tv,ORIGIN,self.journal,self.report.append)
        except Stop as err:
            return str(err)
        return "VERIFIED"

success=["HOME_SOURCE_MENU","CATALOG_OPEN","CATEGORY_RESPONSE","CATEGORY_EXACT_CARD"]
cases=(
    ("NORMAL","VERIFIED",2),("CONFIG_ZH_TW","VERIFIED",2),("CONFIG_ZH_CN","VERIFIED",2),
    ("WRONG_SOURCE","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("DUPLICATE_MENU","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("MENU_NOT_CLICKABLE","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("FOREIGN_MENU","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("MENU_MOVED","VOD_HOME_MENU_CHANGED",0),("OWNER_CHANGED","VOD_CATALOG_OWNER_CHANGED",0),
    ("CATEGORY_PREEXISTING","VOD_CATEGORY_PREEXISTING",0),("CATEGORY_INFLIGHT","VOD_CATEGORY_PREEXISTING",0),
    ("ACK_UNKNOWN","VOD_SYNTHETIC_ACK_UNKNOWN",1),
    ("CATALOG_NOT_OPEN","VOD_CATALOG_NOT_OPEN",1),
    ("CATEGORY_NOT_FETCHED","VOD_CATEGORY_RESPONSE_UNWITNESSED",1),
    ("WRONG_CATEGORY","VOD_CATEGORY_TAB_UNWITNESSED",1),
    ("EMPTY_CATEGORY","VOD_CATEGORY_APP_EMPTY",1),
    ("POSTER_NO_CARD","VOD_CATEGORY_POSTER_REQUESTED_CARD_UNWITNESSED",1),
    ("CARD_MISSING","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("CARD_OUTSIDE_PAGER","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("DUPLICATE_CARD","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("FOREIGN_CARD","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("CARD_MOVED","VOD_CATEGORY_CARD_CHANGED",1),
    ("DETAIL_PREEXISTING","VOD_DETAIL_PREEXISTING",1),("DETAIL_INFLIGHT","VOD_DETAIL_PREEXISTING",1),
    ("DETAIL_UNCONFIRMED","VOD_DETAIL_NOT_OPEN",2),
)
for kind,expected,count in cases:
    lang={"CONFIG_ZH_TW":"點播","CONFIG_ZH_CN":"点播"}.get(kind,"Vod")
    scene=Scene(kind,lang)
    assert scene.drive()==expected,(kind,scene.actions,scene.report)
    assert scene.actions==[lang,SHOW][:count],(kind,scene.actions)
    assert scene.report==success[:len(scene.report)] and (expected!="VERIFIED" or scene.report==success)
    if expected=="VERIFIED":
        assert scene.journal.has("detail") and scene.activity=="VideoActivity"
    print("VOD_CATALOG_NAV",kind,expected,"NAMED_TAPS",count)
print(f"VOD_CATALOG_ENTRY_FIXTURES {len(cases)}/{len(cases)}; actual clocked harness, fake TV only")
