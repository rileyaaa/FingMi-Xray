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

# Actual video source assigns preview input focus on opening. With the
# explicit XML nextFocusDown, one guarded key moves to the owned flag row.
video=node("video","",0);flag=node("flag","",0)
for name,states,initial,expected,moves in (
    ("PREVIEW_TO_FLAG",(video,flag,flag),video,None,1),
    ("UNKNOWN_OUTSIDE_ROWS",(),node("foreign","",0),None,0),
    ("PREVIEW_REPLACED",(flag,),video,"VOD_DETAIL_PREVIEW_CHANGED",0),
    ("DOWN_WRONG_ROW",(video,ep),video,"VOD_DETAIL_FLAG_FOCUS_UNWITNESSED",1),
    ("FLAG_REPLACED",(video,flag,ep),video,"VOD_DETAIL_FLAG_FOCUS_UNWITNESSED",1),
):
    seen=[]
    inspect,keys,tv=harness(states)
    got=None
    try:L["prime_detail"](tv,initial,inspect,keys.append,seen.append)
    except Stop as error:got=str(error)
    assert got==expected and keys==["DPAD_DOWN"]*moves,(name,got,keys)
    assert seen==(["DETAIL_FLAG_FOCUS"] if name=="PREVIEW_TO_FLAG" else [])
inspect,keys,tv=harness((flag,node("quick","",1)))
try:choose_dpad(tv,inspect,"array",SORT)
except Stop as err:assert str(err)=="VOD_NAVIGATION_UNCONFIRMED" and keys==["DPAD_DOWN"]
else:raise AssertionError("Unexpected row must not authorize another input")
print("VOD_TRIAL_BOUNDARIES_CHECKED same package episode metadata and explicit, bounded, non-replayed D-pad")

# Execute show_catalog itself using the same synthetic tree structure as
# HomeActivity/VodActivity and the real timestamp journal. No Android/UI dump.
SOURCE,CATEGORY,MENU=(L[k] for k in ("SOURCE","CATEGORY","MENU"))
ORIGIN="http://127.0.0.1:4123"

def catalog_node(root, ident, rect, *, text="", pkg=PKG, click=False, enabled=True, focusable=False, focused=False, cls=""):
    a,b,c,d=rect
    return SubElement(root,"node",{"package":pkg,"resource-id":PKG+":id/"+ident if ident else "",
        "bounds":f"[{a},{b}][{c},{d}]","text":text,"clickable":str(click).lower(),
        "enabled":str(enabled).lower(),"focusable":str(focusable).lower(),"focused":str(focused).lower(),"class":cls})

class Scene:
    def __init__(self,kind,lang="Vod"):
        self.kind=kind;self.lang=lang;self.now=1;self.activity="SettingActivity"
        self.journal=Journal(clock=lambda:self.now)
        self.actions=[];self.report=[];self.home_reads=0;self.category_reads=0;self.detail_reads=0;self.dpad=[];self.card_keys=[]
        self.card_focus={"CARD_ALREADY_FOCUSED":"card","CARD_FOCUS_UNKNOWN":"unknown"}.get(kind,"tab")
        self.role={"FROM_SETTING":"setting","FROM_FULL_MENU":"setting","FROM_TITLE":"title","TITLE_DOWN_IGNORED":"title",
            "MOVE_WRONG_NEIGHBOUR":"setting","MOVE_IGNORED":"setting","MOVE_ACK_UNKNOWN":"setting",
            "FOCUS_UNKNOWN":"missing","UNNAMED_SIBLING":"setting","FOCUS_IN_FOREIGN_ROW":"other"}.get(kind,"vod")
        self.roles=(("vod","live","search","keep","connect","setting") if kind=="FROM_FULL_MENU" else
                    ("vod","search","setting"))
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
    def shell(self,*args,**kw):
        if args==("pidof",PKG):
            changed=(self.kind=="OWNER_CHANGED" and self.home_reads>=2) or (self.kind=="DETAIL_PID_REPLACED" and self.detail_reads>=2)
            return "88" if changed else "42"
        if args==("dumpsys","window"):
            if self.activity=="HomeActivity":
                token="249a" if self.kind=="WINDOW_CHANGED" and self.home_reads>=2 else "48ab"
            elif self.activity=="VodActivity":
                token="33a1" if self.kind=="CATEGORY_WINDOW_CHANGED" and self.category_reads>=2 else "33a0"
            else:
                self.detail_reads+=1
                token="12eb" if self.kind=="DETAIL_WINDOW_REPLACED" and self.detail_reads>=2 else "12ea"
            app=PKG+"/.ui.activity."+self.activity
            if self.kind=="WRONG_WINDOW":
                app=PKG+"/.ui.activity.HomeActivityLookalike"
            rows=f"mCurrentFocus=Window{{{token} u0 {app}}}"
            if self.kind=="AMBIGUOUS_WINDOW":
                rows+="\nmCurrentFocus=Window{8ffd u0 android/.PermissionActivity}"
            return rows
        assert kw=={"timeout":6,"check":False} and args[:3]==("input","dpad","keyevent"),args
        key=args[3].removeprefix("KEYCODE_")
        if self.activity=="VodActivity":
            self.card_keys.append(key)
            self.now+=1
            if key=="DPAD_DOWN":
                assert self.card_focus=="tab" and self.card_keys.count(key)==1
                if self.kind=="CARD_DOWN_ACK_UNKNOWN":return SimpleNamespace(returncode=0,stdout="unrecognized ack")
                if self.kind!="CARD_DOWN_STAYS_TAB":self.card_focus="card"
            else:
                assert key=="DPAD_CENTER" and self.card_focus=="card" and self.card_keys.count(key)==1
                self.actions.append(SHOW)
                if self.kind=="CARD_CENTER_ACK_UNKNOWN":return SimpleNamespace(returncode=0,stdout="unrecognized ack")
                if self.kind!="DETAIL_UNCONFIRMED":self.activity="VideoActivity"
                if self.kind not in ("DETAIL_UNCONFIRMED","DETAIL_NOT_FETCHED"):
                    if self.kind=="DETAIL_STALE_AFTER_CENTER":self.journal.start_catalog("detail",self.now-2)
                    self.journal.complete("detail",self.now)
            return SimpleNamespace(returncode=0,stdout="")
        self.dpad.append(key)
        assert self.activity=="HomeActivity"
        if key=="DPAD_DOWN":
            assert self.role=="title"
            if self.kind!="TITLE_DOWN_IGNORED":self.role="setting"
        elif key=="DPAD_LEFT":
            assert self.role not in ("title","vod")
            if self.kind=="MOVE_ACK_UNKNOWN":return SimpleNamespace(returncode=0,stdout="synthetic unrecognized ack")
            if self.kind=="MOVE_WRONG_NEIGHBOUR":self.role="vod"
            elif self.kind!="MOVE_IGNORED":self.role=self.roles[self.roles.index(self.role)-1]
        else:
            assert key=="DPAD_CENTER" and self.role=="vod" and self.dpad.count(key)==1
            self.actions.append(self.lang)
            self.now+=1
            if self.kind=="ACK_UNKNOWN":return SimpleNamespace(returncode=0,stdout="synthetic unrecognized ack")
            if self.kind=="CATALOG_NOT_OPEN":return SimpleNamespace(returncode=0,stdout="")
            self.activity="VodActivity"
            if self.kind not in ("CATEGORY_NOT_FETCHED","CATEGORY_STALE_AFTER_CENTER"):
                self.journal.complete("category",self.now)
            if self.kind=="CATEGORY_STALE_AFTER_CENTER":
                self.journal.start_catalog("category",self.now-2)
                self.journal.complete("category",self.now)
            if self.kind=="DETAIL_PREEXISTING":
                self.journal.complete("detail",self.now)
            if self.kind=="DETAIL_INFLIGHT":
                self.journal.start_catalog("detail",self.now)
            if self.kind=="POSTER_NO_CARD":
                self.journal.complete("category_poster",self.now)
        return SimpleNamespace(returncode=0,stdout="")
    def read(self):
        root=Element("hierarchy")
        if self.activity=="HomeActivity":
            self.home_reads+=1
            title="unexpected source" if self.kind=="WRONG_SOURCE" else SOURCE
            catalog_node(root,"title",(30,12,440,65),text=title,focusable=True,focused=self.role=="title")
            grid=catalog_node(root,"recycler",(0,70,1920,1080))
            alias=self.kind=="ALIAS_WRAPPED"
            row=catalog_node(grid,"row_content" if alias else "",(0,84,1920,208),
                             cls="androidx.recyclerview.widget.RecyclerView" if alias else L["MENU_ROW"])
            labels={"vod":self.lang,"live":"Live","keep":"Keep","connect":"Connect",
                    "search":{"點播":"搜尋","点播":"搜索"}.get(self.lang,"Search"),
                    "setting":{"點播":"設定","点播":"设置"}.get(self.lang,"Setting")}
            for i,role in enumerate(self.roles):
                label=labels[role]
                x=50+170*i
                parent=catalog_node(row,"",(x,88,x+140,200)) if alias else row
                card=catalog_node(parent,"",(x,88,x+140,200),click=not (i==0 and self.kind=="MENU_NOT_CLICKABLE"),
                                  focusable=True,focused=self.role==role)
                shift=4 if i==0 and self.kind=="MENU_MOVED" and self.home_reads>=2 else 0
                catalog_node(card,"text",(x+30+shift,156,x+100+shift,188),text=label,
                             pkg="fake.owner" if i==0 and self.kind=="FOREIGN_MENU" else PKG)
            if self.kind in ("DUPLICATE_MENU","UNNAMED_SIBLING"):
                card=catalog_node(row,"",(560,88,700,200),click=True,focusable=True)
                if self.kind=="DUPLICATE_MENU":
                    catalog_node(card,"text",(590,156,670,188),text=self.lang)
            if self.kind in ("FOCUS_IN_FOREIGN_ROW","FOCUS_AMBIGUOUS"):
                catalog_node(grid,"name",(50,240,400,580),text=SHOW,focused=True,focusable=True)
            # The expected feature entry is visible, but the Home
            # recommendation deliberately is not in the viewport/model.
        elif self.activity=="VodActivity":
            self.category_reads+=1
            tabs=catalog_node(root,"recycler",(0,0,1920,70))
            catalog_node(tabs,"text",(65,18,230,60),text=CATEGORY if self.kind!="WRONG_CATEGORY" else "Different category",
                         focusable=True,focused=self.card_focus=="tab")
            pager=catalog_node(root,"pager",(0,70,1920,1080))
            body=catalog_node(pager,"progressLayout",(0,70,1920,1080))
            if self.kind=="EMPTY_CATEGORY":
                catalog_node(body,"text",(500,340,940,670),text="Nothing here 👀")
            else:
                grid=catalog_node(body,"recycler",(0,95,1920,1080))
                card=catalog_node(grid if self.kind!="CARD_OUTSIDE_PAGER" else root,
                                  "",(35,120,320,510),click=True,focusable=self.kind!="CARD_NOT_FOCUSABLE",
                                  focused=self.card_focus=="card" or self.kind=="CARD_FOCUS_AMBIGUOUS")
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
        raise AssertionError("No coordinate tap on this synthetic TV path")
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
            who=L["show_catalog"](tv,ORIGIN,self.journal,self.report.append)
            assert (who.pid,who.window)==("42","12ea")
        except Stop as err:
            return str(err)
        return "VERIFIED"

success=["HOME_SOURCE_MENU","HOME_VOD_FOCUS","CATALOG_OPEN","CATEGORY_RESPONSE","CATEGORY_EXACT_CARD",
         "CATEGORY_CARD_FOCUS","DETAIL_OPEN","DETAIL_RESPONSE"]
cases=(
    ("NORMAL","VERIFIED",2),("CONFIG_ZH_TW","VERIFIED",2),("CONFIG_ZH_CN","VERIFIED",2),
    ("FROM_SETTING","VERIFIED",2),("FROM_FULL_MENU","VERIFIED",2),("FROM_TITLE","VERIFIED",2),
    ("ALIAS_WRAPPED","VERIFIED",2),
    ("FOCUS_UNKNOWN","VOD_HOME_FOCUS_UNWITNESSED",0),("FOCUS_AMBIGUOUS","VOD_HOME_FOCUS_UNWITNESSED",0),
    ("FOCUS_IN_FOREIGN_ROW","VOD_HOME_FOCUS_UNWITNESSED",0),
    ("UNNAMED_SIBLING","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("TITLE_DOWN_IGNORED","VOD_HOME_FOCUS_MOVE_UNWITNESSED",0),
    ("MOVE_WRONG_NEIGHBOUR","VOD_HOME_FOCUS_MOVE_UNWITNESSED",0),
    ("MOVE_IGNORED","VOD_HOME_FOCUS_MOVE_UNWITNESSED",0),("MOVE_ACK_UNKNOWN","VOD_HOME_KEY_ACK_UNAVAILABLE",0),
    ("WINDOW_CHANGED","VOD_CATALOG_OWNER_CHANGED",0),
    ("WRONG_WINDOW","VOD_HOME_WINDOW_UNWITNESSED",0),("AMBIGUOUS_WINDOW","VOD_HOME_WINDOW_UNWITNESSED",0),
    ("WRONG_SOURCE","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("DUPLICATE_MENU","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("MENU_NOT_CLICKABLE","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("FOREIGN_MENU","VOD_HOME_SOURCE_OR_MENU_UNWITNESSED",0),
    ("MENU_MOVED","VOD_HOME_MENU_CHANGED",0),("OWNER_CHANGED","VOD_CATALOG_OWNER_CHANGED",0),
    ("CATEGORY_PREEXISTING","VOD_CATEGORY_PREEXISTING",0),("CATEGORY_INFLIGHT","VOD_CATEGORY_PREEXISTING",0),
    ("ACK_UNKNOWN","VOD_HOME_KEY_ACK_UNAVAILABLE",1),
    ("CATALOG_NOT_OPEN","VOD_CATALOG_NOT_OPEN",1),
    ("CATEGORY_NOT_FETCHED","VOD_CATEGORY_RESPONSE_UNWITNESSED",1),
    ("CATEGORY_STALE_AFTER_CENTER","VOD_CATEGORY_RESPONSE_UNWITNESSED",1),
    ("WRONG_CATEGORY","VOD_CATEGORY_TAB_UNWITNESSED",1),
    ("EMPTY_CATEGORY","VOD_CATEGORY_APP_EMPTY",1),
    ("POSTER_NO_CARD","VOD_CATEGORY_POSTER_REQUESTED_CARD_UNWITNESSED",1),
    ("CARD_MISSING","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("CARD_OUTSIDE_PAGER","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("DUPLICATE_CARD","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("FOREIGN_CARD","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("CARD_MOVED","VOD_CATEGORY_CARD_CHANGED",1),
    ("DETAIL_PREEXISTING","VOD_DETAIL_PREEXISTING",1),("DETAIL_INFLIGHT","VOD_DETAIL_PREEXISTING",1),
    ("CARD_ALREADY_FOCUSED","VERIFIED",2),
    ("CARD_NOT_FOCUSABLE","VOD_CATEGORY_CARD_UNWITNESSED",1),
    ("CARD_FOCUS_UNKNOWN","VOD_CATEGORY_CARD_FOCUS_UNWITNESSED",1),
    ("CARD_FOCUS_AMBIGUOUS","VOD_CATEGORY_CARD_FOCUS_UNWITNESSED",1),
    ("CARD_DOWN_STAYS_TAB","VOD_CATEGORY_CARD_FOCUS_MOVE_UNWITNESSED",1),
    ("CARD_DOWN_ACK_UNKNOWN","VOD_CARD_KEY_ACK_UNAVAILABLE",1),
    ("CATEGORY_WINDOW_CHANGED","VOD_CATALOG_OWNER_CHANGED",1),
    ("CARD_CENTER_ACK_UNKNOWN","VOD_CARD_KEY_ACK_UNAVAILABLE",2),
    ("DETAIL_UNCONFIRMED","VOD_DETAIL_SCREEN_UNWITNESSED",2),
    ("DETAIL_PID_REPLACED","VOD_DETAIL_OWNER_CHANGED_PID",2),
    ("DETAIL_WINDOW_REPLACED","VOD_DETAIL_OWNER_CHANGED_WINDOW",2),
    ("DETAIL_NOT_FETCHED","VOD_DETAIL_RESPONSE_UNWITNESSED",2),
    ("DETAIL_STALE_AFTER_CENTER","VOD_DETAIL_RESPONSE_UNWITNESSED",2),
)
for kind,expected,count in cases:
    lang={"CONFIG_ZH_TW":"點播","CONFIG_ZH_CN":"点播"}.get(kind,"Vod")
    scene=Scene(kind,lang)
    assert scene.drive()==expected,(kind,scene.actions,scene.report)
    assert scene.actions==[lang,SHOW][:count],(kind,scene.actions)
    known_moves={"FROM_TITLE":["DPAD_DOWN","DPAD_LEFT","DPAD_LEFT"],"FROM_SETTING":["DPAD_LEFT","DPAD_LEFT"],
        "FROM_FULL_MENU":["DPAD_LEFT"]*5,
        "TITLE_DOWN_IGNORED":["DPAD_DOWN"],"MOVE_WRONG_NEIGHBOUR":["DPAD_LEFT"],
        "MOVE_IGNORED":["DPAD_LEFT"],"MOVE_ACK_UNKNOWN":["DPAD_LEFT"]}
    assert scene.dpad==known_moves.get(kind,[])+["DPAD_CENTER"]*bool(count),(kind,scene.dpad)
    assert scene.report==success[:len(scene.report)] and (expected!="VERIFIED" or scene.report==success)
    if expected=="VERIFIED":
        assert scene.journal.has("detail") and scene.activity=="VideoActivity"
    expected_card=[]
    if count==2 or kind in {"CARD_DOWN_STAYS_TAB","CARD_DOWN_ACK_UNKNOWN","DETAIL_PREEXISTING","DETAIL_INFLIGHT"}:
        if kind!="CARD_ALREADY_FOCUSED":expected_card.append("DPAD_DOWN")
    if count==2:expected_card.append("DPAD_CENTER")
    assert scene.card_keys==expected_card,(kind,scene.card_keys)
    print("VOD_HOME_DPAD",kind,expected,"CENTER",scene.dpad.count("DPAD_CENTER"),"MOVES",
          len(scene.dpad)-scene.dpad.count("DPAD_CENTER"),"CARD_KEYS",len(scene.card_keys))
print(f"VOD_CATALOG_ENTRY_FIXTURES {len(cases)}/{len(cases)}; actual clocked harness, fake TV only")

# The real active detail path consumes a finite read-only result; not an
# XML fallback. App PID/Window stay fixed, while independently verified
# accessibility registrations can legitimately be renewed.
class Snapshot:
    def __init__(self, detail=None, reason="VOD_DETAIL_NOT_READY"):
        self.detail,self.reason=detail,reason
    def __bool__(self):return self.detail is not None

def finite(window):
    return Snapshot(SimpleNamespace(window=window,order=EPISODES,direction="→",focus=ep.focus,shape=ep.shape))

def detail_adapter(snapshots):
    look=iter(snapshots);state={"app":"12ea","pid":"42","keys":[],"notes":[]}
    def shell(*args,**kw):
        if args==("pidof",PKG):return state["pid"]
        if args==("dumpsys","window"):
            return f"mCurrentFocus=Window{{{state['app']} u0 {PKG}/.ui.activity.VideoActivity}}"
        assert args[:3]==("input","dpad","keyevent") and kw=={"timeout":6,"check":False}
        state["keys"].append(args[3]);return SimpleNamespace(returncode=0,stdout="")
    def helper(mode,timeout):
        assert mode=="VOD_DETAIL" and timeout==8
        item=next(look)
        return item(state) if callable(item) else item
    tv={"require":require,"Stop":Stop,"shell":shell,"ui":lambda: (_ for _ in ()).throw(AssertionError("forbidden detail XML fallback"))}
    return (*L["direct_detail"](tv,L["DetailOwner"]("42","12ea"),helper,state["notes"].append),state)

inspect,send,state=detail_adapter((Snapshot(),finite(91),finite(91)))
assert inspect() is None and inspect()==inspect()==ep and not state["keys"]
send("DPAD_DOWN");assert state["keys"]==["KEYCODE_DPAD_DOWN"]
inspect,send,state=detail_adapter((finite(91),finite(92),finite(93)))
assert inspect()==inspect()==inspect()==ep and state["notes"]==["ACCESSIBILITY_REGISTRATION_CHANGED"]
assert not state["keys"]
def different_app_window(state):
    state["app"]="12ed"
    return finite(91)
inspect,send,state=detail_adapter((different_app_window,))
try:inspect()
except Stop as error:assert str(error)=="VOD_DETAIL_OWNER_CHANGED_WINDOW" and not state["keys"] and not state["notes"]
else:raise AssertionError("Replacement of the real app window accepted")
def replaced(state):
    state["pid"]="99"
    return finite(91)
inspect,send,state=detail_adapter((replaced,))
try:inspect()
except Stop as error:assert str(error)=="VOD_DETAIL_OWNER_CHANGED_PID" and not state["keys"]
else:raise AssertionError("Different process accepted after readback")
inspect,send,state=detail_adapter((Snapshot(reason="do not echo arbitrary helper output"),))
try:inspect()
except Stop as error:assert str(error)=="VOD_DETAIL_HELPER_REFUSED" and not state["keys"]
else:raise AssertionError("Non-finite failure accepted")
print("VOD_DIRECT_READBACK_BOUNDARIES 5/5 no raw XML fallback or replacement of the real app Window/PID")

# Execute the actual production-independent VOD harness with finite reads in
# one continuous trial, not just isolated transition methods. The catalog
# entry and MediaSession parser each have separate actual entry-point tests.
from contextlib import nullcontext
from unittest.mock import patch

focus_model={"row":"video","index":0,"order":EPISODES,"direction":"→","now":0}
tests_journal=Journal(clock=lambda:focus_model["now"])
sent=[]; reported=[]; closed=[]
rects=((650,80,1000,122),(20,500,850,570),(20,600,850,675),(30,610,140,670),
       (165,610,215,670),(30,510,210,560),(235,510,415,560),(440,510,620,560))
preview=(10,40,600,420)

def remote_state(mode,timeout):
    assert mode=="VOD_DETAIL" and timeout==8
    f=focus_model; row=f["row"];idx=f["index"]
    if row=="video": focus=(row,"",preview)
    elif row=="flag":focus=(row,"",(30,440,180,490))
    elif row=="episode":focus=(row,f["order"][idx],rects[5+idx])
    else:focus=(row,"倒序" if idx==0 else f["direction"],rects[3+idx])
    return Snapshot(SimpleNamespace(window=91,order=f["order"],direction=f["direction"],focus=focus,shape=rects))

def detail_shell(*args,**kw):
    if args==("pidof",PKG):return "42"
    if args==("dumpsys","window"):return f"mCurrentFocus=Window{{12ea u0 {PKG}/.ui.activity.VideoActivity}}"
    assert args[:3]==("input","dpad","keyevent") and kw=={"timeout":6,"check":False}
    name=args[3].removeprefix("KEYCODE_")
    f=focus_model;f["now"]+=1; row=f["row"];idx=f["index"]
    sent.append((row,idx,name))
    if name=="DPAD_CENTER":
        if row=="episode":
            assert idx==1 and f["order"]==EPISODES
            tests_journal.complete(MEDIA[1],f["now"])
        elif idx==0:
            assert row=="array"
            f["order"]=tuple(reversed(f["order"]))
        else:
            assert row=="array" and idx==1
            f["direction"]="←" if f["direction"]=="→" else "→"
    elif name in ("DPAD_DOWN","DPAD_UP"):
        rows=("video","flag","episode","array")
        f["row"]=rows[rows.index(row)+(1 if name=="DPAD_DOWN" else -1)]
        f["index"]=0
    else:
        assert name in ("DPAD_LEFT","DPAD_RIGHT") and row in ("episode","array")
        f["index"]+=1 if name=="DPAD_RIGHT" else -1
    return SimpleNamespace(returncode=0,stdout="")

def bounded_wait(fn,why,_):
    result=fn()
    require(result,why)
    return result

def prove_episode(_tv,_proof,label,owner,requested):
    assert (label,owner.pid,owner.window)==(EPISODES[1],"42","12ea") and requested()

with patch.dict(L['run'].__globals__,
                catalog_server=lambda *_:nullcontext((ORIGIN,tests_journal)),
                show_catalog=lambda *_:L['DetailOwner']("42","12ea"),advance_episode=prove_episode):
    L['run'](dict(require=require,Stop=Stop,shell=detail_shell,wait=bounded_wait,exit_player=lambda *x:closed.append(x)),
             None,data[0],data[1],reported.append,controls=remote_state)
assert [(row,idx) for row,idx,name in sent if name=="DPAD_CENTER"]==[
    ("array",1),("array",1),("array",0),("array",0),("episode",1)]
assert reported==["CATALOG_DETAIL","DETAIL_FLAG_FOCUS","PLAY_REVERSE","PLAY_FORWARD","SORT_REVERSE",
                  "SORT_FORWARD","EPISODE_TWO_PLAYING"] and closed==[("TV","VOD_DETAIL")]
print("VOD_CONTINUOUS_TRIAL 1/1 guarded preview, four singular changes, exact second-episode request")
