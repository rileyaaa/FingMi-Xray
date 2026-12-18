"""Real synthetic HTTP socket and strict finite recovery baselines; no Android or network outside loopback."""
from contextlib import nullcontext
import http.client
import json
from pathlib import Path
import runpy
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

DIR=Path(__file__).resolve().parent
L=runpy.run_path(str(DIR/"tv-ci-recovery.py"))
V=runpy.run_path(str(DIR/"tv-ci-vod.py"))
HELD,REOPENED,CONFIG,API,SOURCE,INITIAL,RECOVERED=(L[k] for k in ("HELD","REOPENED","CONFIG","API","SOURCE","INITIAL","RECOVERED"))
PKG=L["PKG"]


class Stop(Exception):
    pass


def req(ok,label):
    if not ok:raise Stop(label)


def await_check(fn,label,seconds=1):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=fn()
        if value:return value
        time.sleep(.005)
    raise Stop(label)


def request(origin,path,method="GET",headers=None):
    with_port=urlsplit(origin)
    # Test the fixture handler from its actual host loopback socket, not
    # the Android emulator's virtual host alias.
    conn=http.client.HTTPConnection("127.0.0.1",with_port.port,timeout=2)
    try:
        conn.request(method,path,headers=headers or {})
        answer=conn.getresponse()
        return answer.status,answer.read()
    finally:
        conn.close()


adb=[]
def adb_fake(*args,**_):
    adb.append(args)
    return ""


env={"require":req,"adb":adb_fake,"vod_fixture":V}
mp4=b"\x00\x00\x00\x20ftyp"+b"Atlas"*80
with L["server"](env,mode="cancel",clip=mp4) as (origin,j):
    assert request(origin,HELD,"HEAD")== (200,b"")
    assert not j.view("entered")
    assert request(origin,"/unknown.mp4")[0]==404
    old=[]
    th=threading.Thread(target=lambda:old.append(request(origin,HELD)),daemon=True)
    th.start()
    await_check(lambda:HELD in j.view("entered"),"MISSING")
    assert not j.view("complete") and not old
    j.restore()
    th.join(timeout=4)
    assert old==[(200,mp4)] and not j.view("fresh"),"Old pending traffic cannot count as restoration"
    assert request(origin,REOPENED,headers={"Range":"bytes=0-16"})==(206,mp4[:17])
    assert await_check(lambda:REOPENED in j.view("fresh"),"NEW_MISSING")
    assert request(origin,REOPENED,headers={"Range":"bytes=901-"})[0]==416
    reverse_port=f"tcp:{urlsplit(origin).port}"
assert adb==[("reverse","--no-rebind",reverse_port,reverse_port),("reverse","--remove",reverse_port)]

adb.clear()
with L["server"](env,mode="wifi_home") as (origin,j):
    assert origin.startswith("http://10.0.2.2:")
    assert json.loads(request(origin,CONFIG)[1])["sites"][0]["api"]==origin+API
    assert json.loads(request(origin,API)[1])["list"][0]["vod_name"]==INITIAL
    j.restore()
    assert json.loads(request(origin,API)[1])["list"][0]["vod_name"]==RECOVERED
    assert await_check(lambda:API in j.view("fresh"),"HOME_NEW_MISSING")
    cat=API+"?pg=1&t=2&ac=detail"
    assert json.loads(request(origin,cat)[1])["class"][0]["type_name"]==L["CATEGORY_AFTER"]
    assert await_check(lambda:L["CATEGORY_BODY"] in j.view("fresh"),"SYNTHETIC_CATEGORY_MISSING")
    assert request(origin,cat+"&ac=detail")[0]==404
    assert request(origin,L["CATEGORY_BODY"])[0]==404
assert adb==[("reverse","--list")]

adb.clear()
files={"/index.m3u8":b"#EXTM3U\n",**{p:(p*6).encode("ascii") for p in L["SEGMENTS"]}}
first=sorted(L["FIRST"])[0]; later=sorted(L["REST"])[0]
with L["server"](env,mode="wifi_player",hls=files) as (origin,j):
    site=json.loads(request(origin,CONFIG)[1])["sites"][0]
    assert site["changeable"]==0 and site["searchable"]==0 and site["quickSearch"]==0
    assert json.loads(request(origin,API+"?ac=detail&t=1&pg=1")[1])["class"][0]["type_name"]==L["PLAYER_CATEGORY"]
    detail=API+"?ac=detail&ids="+L["PLAYER_VOD_ID"]
    assert json.loads(request(origin,detail)[1])["list"][0]["vod_play_url"].endswith("$"+origin+L["PLAYLIST"])
    assert request(origin,L["PLAYER_DETAIL_BODY"])[0]==404 and request(origin,detail+"&ids=other")[0]==404
    assert request(origin,L["PLAYLIST"])[1]==files["/index.m3u8"]
    assert request(origin,first)[1]==files[first]
    old=[]
    th=threading.Thread(target=lambda:old.append(request(origin,later)),daemon=True)
    th.start()
    await_check(lambda:later in j.view("entered"),"SEGMENT_MISSING")
    assert later not in j.view("complete")
    j.restore(release=False)
    assert not j.view("post_body") and not old
    j.release()
    th.join(timeout=4)
    assert old==[(200,files[later])] and not j.view("fresh") and later in j.view("post_body")
    assert request(origin,later,headers={"Range":"bytes=0-2"})==(206,files[later][:3])
    assert not j.view("fresh"),"An incomplete segment is not evidence"
    assert request(origin,later)[1]==files[later]
    assert await_check(lambda:later in j.view("fresh"),"NEW_SEGMENT_MISSING")
assert adb==[("reverse","--list")]
print("RECOVERY_SYNTHETIC_HTTP 3/3 old starts, later partial and fresh complete separated; no reverse for Wi-Fi")

WIFI=("Active default network: 105\nCurrent Networks:\n NetworkAgentInfo{ ni{[type: WIFI[], state: CONNECTED/CONNECTED]}  "
      "network{105}  nethandle{450} lp{{InterfaceName: wlan0 LinkAddresses: [10.0.2.16/24]}} "
      "nc{[ Transports: WIFI Capabilities: INTERNET&TRUSTED]}}\n")
for raw,verdict in ((WIFI,"WIFI"),("Active default network: none\n","OFFLINE"),
                    (WIFI.replace("network{105}","network{106}"),None),
                    (WIFI.replace("wlan0","eth0"),"OTHER"),(WIFI.replace("Transports: WIFI","Transports: CELLULAR"),"OTHER"),
                    (WIFI.replace("CONNECTED/CONNECTED","DISCONNECTED/DISCONNECTED"),"OTHER"),
                    (WIFI+"Active default network: none\n",None),("",None),
                    (WIFI+WIFI.splitlines()[2]+"\n",None),
                    (WIFI.replace("WIFI Capabilities:","WIFI|CELLULAR Capabilities:"),"OTHER"),
                    ("Active default network: null",None),(WIFI+"x"*(256*1024),None)):
    assert L["default_network"](raw)==verdict


def link_relation(raw_first,raw_second):
    return L["relation"](L["_default_link"](raw_first),L["_default_link"](raw_second))

for raw,status in ((WIFI,"DEFAULT_WIFI_SAME_NETWORK"),
                   (WIFI.replace("105","107"),"DEFAULT_WIFI_NEW_NETWORK"),
                   ("Active default network: none\n","DEFAULT_NETWORK_ID_UNWITNESSED"),
                   (WIFI.replace("wlan0","eth0"),"DEFAULT_NETWORK_ID_UNWITNESSED"),
                   ("","DEFAULT_NETWORK_ID_UNWITNESSED")):
    assert link_relation(WIFI,raw)==status
print("RECOVERY_DEFAULT_RELATION 5/5 finite outcomes; no raw Android Network IDs")

class Radios:
    def __init__(self,data="1",wifi="1",loses=True):
        self.data=data;self.wifi=wifi;self.loses=loses;self.actions=[]

    def shell(self,*args,**opts):
        if args==("dumpsys","connectivity"):
            return WIFI if self.wifi=="1" or not self.loses else "Active default network: none\n"
        if args==("settings","get","global","wifi_on"):return self.wifi
        if args==("settings","get","global","mobile_data"):return self.data
        assert args[0]=="svc" and opts=={"check":False,"timeout":6}
        self.actions.append(args[1:])
        if args[1]=="wifi":self.wifi="1" if args[2]=="enable" else "0"
        else:
            assert args[1]=="data"
            self.data="1" if args[2]=="enable" else "0"
        return SimpleNamespace(returncode=0,stdout="")


def instant(fn,label,_):
    answer=fn();req(answer,label);return answer


for data in ("0","1"):
    radios=Radios(data=data);events=[]
    with patch.object(time,"sleep",lambda _:None),L["only_wifi"]({"require":req,"wait":instant,"shell":radios.shell}) as c:
        c.drop();assert radios.wifi=="0"
        c.connect(lambda:events.append(radios.wifi));assert radios.wifi=="1"
    expected=([("data","disable")] if data=="1" else [])+[("wifi","disable"),("wifi","enable")]+([("data","enable")] if data=="1" else [])
    assert events==["0"] and radios.actions==expected and radios.data==data and radios.wifi=="1"
for radios,reason in ((Radios(wifi="0"),"RECOVERY_RADIO_PREFLIGHT_UNAVAILABLE"),
                      (Radios(loses=False),"RECOVERY_NO_DEFAULT_LOSS")):
    try:
        with L["only_wifi"]({"require":req,"wait":instant,"shell":radios.shell}) as c:c.drop()
    except Stop as err:assert str(err)==reason
    else:raise AssertionError("Unknown or unchanged network treated as real loss")
    if radios.loses:assert not radios.actions
    else:assert radios.wifi=="1" and radios.data=="1"
print("RECOVERY_WIFI_PREFLIGHT 16/16 exact default, controls only in a typed guest scope, restored even on refusal")

Owner=L["Owner"]
video=Owner(78,"20aa","VideoActivity");replacement=Owner(78,"20ab","VideoActivity");home=Owner(78,"11aa","HomeActivity")


def cancel_trial(miss):
    j=L["Journal"]();state={"window":home,"open":0,"keys":0,"time":0.0};events=[]
    def step():state["time"]+=1;return state["time"]
    def opened(_tv, _origin, path, title):
        assert title==L["MEDIA_TITLE"]
        state["open"]+=1
        stamp,_=j.begin(path)
        if path==REOPENED:
            assert state["window"]==home and j.fence is not None
            j.delivered(path,stamp)
            state["window"]=replacement
        else:
            assert path==HELD
            if miss=="OLD_REQUEST_ALREADY_COMPLETE":j.delivered(path,stamp)
            state["window"]=video
        return state["window"]
    def playback(_tv,_title):
        if j.fence is not None and miss=="LATE_OLD":return SimpleNamespace(status="PLAYING")
        return SimpleNamespace(status="BUFFERING" if state["window"].kind=="VideoActivity" else "SESSION_MISSING")
    def back(_tv,name):
        assert name=="BACK" and state["window"].kind=="VideoActivity"
        state["keys"]+=1
        state["window"]=home
    def progress(_tv, who, _title, criterion):
        assert who==replacement and criterion()
    def wait(fn,reason,_=None):
        for i in range(4):
            good=fn()
            if good:return good
        raise Stop(reason)
    tv={"require":req,"wait":wait,"proof":{"same_control_target":lambda p:p.status=="PLAYING"}}
    with patch.dict(L["cancel_buffer"].__globals__,server=lambda *_,**__:nullcontext(("http://127.0.0.1:4177",j)),
                    window=lambda tv,kind:state["window"] if state["window"].kind==kind else None,
                    open_media=opened,key=back,media_read=playback,prove_progress=progress),patch.object(time,"monotonic",step):
        try:L["cancel_buffer"](tv,mp4,events.append)
        except Stop as err:return str(err),state,events
    return "VERIFIED",state,events

for miss,reason,open_count,key_count in ((None,"VERIFIED",2,2),("OLD_REQUEST_ALREADY_COMPLETE","RECOVERY_HOLD_NOT_ISOLATED",1,0),
                                       ("LATE_OLD","RECOVERY_LATE_OLD_PLAYBACK",1,1)):
    actual,state,events=cancel_trial(miss)
    assert (actual,state["open"],state["keys"])==(reason,open_count,key_count)
    if miss is None:assert events==["HELD_REQUEST","CANCEL_RETURNED_HOME","STALE_REPLY_NO_PLAYBACK","REOPEN_PLAYBACK_ADVANCED","FINAL_STOP"]
print("RECOVERY_CANCEL_ORCHESTRATION 3/3 normal recovered, premature media and late old player fail closed")

# Exercise exact recovery entry points with a virtual guest. Missing fresh
# evidence on either surface cannot look like recovered playback/the same home.
def two_surfaces(which,missing):
    import xml.etree.ElementTree as ET
    j=L["Journal"]();state={"radio":"WIFI","keys":0,"progress":0,"events":[],"notes":[],"catalog":False}
    body=L["CATEGORY_BODY"]
    proof=SimpleNamespace(position=1950,updated=12000)
    playpath=sorted(L["REST"])[0]
    stamped=j.clock()-1
    class Network:
        def drop(self):
            assert state["radio"]=="WIFI" and not j.fence
            state["radio"]="OFFLINE"
        def connect(self,cut):
            assert state["radio"]=="OFFLINE" and not j.fence
            cut();state["radio"]="WIFI"
            if which=="home":j.delivered(API,stamped if missing=="stale" else j.clock())
            else:assert not j.gate.is_set()
    def mock_wait(fn,label,seconds):
        if label=="RECOVERY_POST_WIFI_BODY_UNDELIVERED" and missing!="undelivered":
            assert j.gate.is_set() and state["radio"]=="WIFI"
            # Permit an existing GET to deliver only after the virtual radio
            # is back; a new request is distinguishable but not mandatory.
            if missing=="old_connection":j.delivered(playpath,stamped)
            else:
                stamp,_=j.begin(playpath)
                j.delivered(playpath,stamp)
        return instant(fn,label,seconds)
    def act(_tv,action,_why):
        assert action=="DPAD_CENTER" and not state["catalog"]
        state["catalog"]=True
        if missing!="no_category":j.delivered(body,j.clock())
    def ui():
        if not state["catalog"]:return []
        return [ET.Element("node",{"resource-id":PKG+":id/text","text":L["CATEGORY_AFTER"] if missing!="home_picture" else "old tab",
                                   "bounds":"[40,40][160,80]","package":PKG})]
    def confirm(_tv,read,verify,_report):
        verify();assert read()
    env={"require":req,"wait":mock_wait,"Stop":Stop,"ui":ui,"focus":lambda kind:kind=="VodActivity" and state["catalog"],
         "shell":lambda *args,**opts:"78",
         "vod_fixture":{**V,"home_state":lambda nodes,source:source==SOURCE,
                        "acquire_home_vod":confirm,"dpad_key":act,
                        "current_window":lambda tv,kind:"fa11" if kind=="VodActivity" and state["catalog"] else None}}
    def opened(_tv,origin,journal,report):
        assert journal is j
        for item in [L["PLAYLIST"],*sorted(L["FIRST"])]:j.delivered(item,stamped)
        j.begin(playpath)
        report("DIRECT_NO_FALLBACK_SOURCE_OPEN")
        return video
    def next_media(_tv,who,title,received,*,min_pos=0,after=None,note=None):
        state["progress"]+=1
        assert who==video and title==L["WIFI_TITLE"]
        req(received(),"RECOVERY_PLAY_CLOCK_UNWITNESSED")
        assert min_pos==(0 if state["progress"]==1 else 1150)
        assert after==(None if state["progress"]==1 else 13000)
        return proof
    def sample(*_):
        if state["radio"]=="OFFLINE":
            return SimpleNamespace(title="TITLE_MATCH",owner=(78,10001,0),updated=13000,
                                   status="PLAYING" if missing=="no_stall" else "BUFFERING")
        return SimpleNamespace(status="SESSION_MISSING")
    def back(_tv,name):
        assert name=="BACK"
        state["keys"]+=1
    with patch.dict(L["wifi_home"].__globals__,only_wifi=lambda _:nullcontext(Network()),
                    server=lambda _,**kw:nullcontext(("http://10.0.2.2:4123",j)),
                    show_source=lambda *_:home,configured_player=opened,prove_progress=next_media,key=back,media_read=sample,
                    window=lambda _tv,kind:home if kind in ("HomeActivity","VodActivity") and not state["catalog"] else video):
        try:
            if which=="home":L["wifi_home"](env,state["events"].append)
            else:L["wifi_player"](env,files,state["events"].append,note=state["notes"].append)
        except Stop as error:return str(error),state
    return "VERIFIED",state

for which,missing,verdict,last in (("home",None,"VERIFIED","HOME_REPUBLISHED_NEW_CATEGORY"),
                                  ("home","stale","RECOVERY_HOME_NOT_REFETCHED","ANDROID_WIFI_RETURNED"),
                                  ("home","no_category","RECOVERY_NO_REPUBLISHED_CATEGORY_REQUEST","SAME_HOME_PROVIDER_REFETCHED"),
                                  ("home","home_picture","RECOVERY_NEW_CATEGORY_NOT_VISIBLE","SAME_HOME_PROVIDER_REFETCHED"),
                                  ("player",None,"VERIFIED","FINAL_STOP"),
                                  ("player","old_connection","VERIFIED","FINAL_STOP"),
                                  ("player","undelivered","RECOVERY_POST_WIFI_BODY_UNDELIVERED","ANDROID_WIFI_RETURNED"),
                                  ("player","no_stall","RECOVERY_PLAYER_DID_NOT_REPORT_NETWORK_STALL","BASELINE_PLAYER_ADVANCING")):
    actual,state=two_surfaces(which,missing)
    assert actual==verdict and state["events"][-1]==last,(which,missing,actual,state)
    assert state["keys"]==(1 if which=="player" and verdict=="VERIFIED" else 0)
    if which=="player" and missing=="old_connection":assert state["notes"]==["AT_LOSS_STATUS_BUFFERING","POST_WIFI_NO_NEW_GET"]
    if which=="player" and missing is None:assert state["notes"]==["AT_LOSS_STATUS_BUFFERING","POST_WIFI_NEW_GET"]
print("RECOVERY_WIFI_ORCHESTRATION 8/8 fake guest; new category, delayed body, new/reused requests and same-player continuity")

# Reject an initial resumed rewind rather than waiting until playback catches up.
def verify_time(positions,expected):
    proof={"same_control_target":lambda d:d.status=="PLAYING","publication_pair":lambda *_:"POSITION_ADVANCED"}
    seq=iter(positions)
    def sample(*_):
        pos,updated=next(seq)
        return SimpleNamespace(position=pos,updated=updated,active=True,owner=(78,10001,0),record_tag="atlas",status="PLAYING")
    try:
        with patch.dict(L["prove_progress"].__globals__,media_read=sample,window=lambda *_:video):
            out=L["prove_progress"]({"require":req,"wait":await_check,"Stop":Stop,"proof":proof},video,"Atlas",
                                    lambda:True,min_pos=1200,after=12000)
            assert out.position>1200 and expected=="VERIFIED"
    except Stop as e:
        assert str(e)==expected
verify_time(((2000,11999),(1800,12001),(2100,12500)),"VERIFIED")
verify_time(((950,12001),(1800,12300),(2100,12600)),"RECOVERY_POSITION_RESET_ON_FIRST_PLAYING")
print("RECOVERY_RESUME_EDGE 2/2 true first new playing publication; a rewind cannot catch up into success")

# Two independent defenses: known synthetic source/label and exact old-vs-new
# HTTP witnesses; unknown text stays entirely out of CI logs.
j=L["Journal"]();direct=L["DirectCatalogJournal"](j)
cut=direct.gate("category")
stamp,_=j.begin(L["PLAYER_CATEGORY_BODY"])
assert not direct.follows("category",cut)
j.delivered(L["PLAYER_CATEGORY_BODY"],stamp)
assert direct.follows("category",cut)
try:direct.gate("category")
except ValueError as e:assert str(e)=="RECOVERY_CATEGORY_PREEXISTING"
else:raise AssertionError("Already-fetched category must not count as a new response")
from xml.etree.ElementTree import Element,SubElement
for label,code in (("Network Connection Failed","IO_NETWORK_CONNECTION_FAILED"),
                   ("Network Connection Timeout","IO_NETWORK_CONNECTION_TIMEOUT"),
                   ("HTTP 503","BAD_HTTP_STATUS"),("unknown url or text","ERROR_OTHER")):
    box=Element("node",{"resource-id":PKG+":id/error"})
    SubElement(box,"node",{"resource-id":PKG+":id/text","package":PKG,"text":label})
    with patch.dict(L["player_error_class"].__globals__,window=lambda *_:video):
        assert L["player_error_class"]({"ui":lambda:[box],"Stop":Stop},video)==code
print("RECOVERY_CONFIGURED_AND_ERROR_WIRE only scoped provider, fresh replies, fixed error codes; no raw text")

# A distinct public entry and Back destination. Unlike a configured catalog,
# no direct catalog function may run under this scenario. Synthetic callbacks
# below never open a socket, device, network interface or Android app.
def external_view_trial(variant):
    j=L["Journal"]()
    state=dict(events=[],radio="WIFI",progress=0,pressed=False,starts=0)
    def opened(_tv,origin,path,title):
        assert origin=="http://127.0.0.1:4123" and (path,title)==(L["PLAYLIST"],L["WIFI_TITLE"])
        state["starts"]+=1
        if variant=="other_process":return L["Owner"](99,video.token,video.kind)
        for item in [L["PLAYLIST"],*sorted(L["FIRST"])]:j.delivered(item,j.clock())
        j.begin(next(iter(L["REST"])))
        return video
    def continuing(_tv,who,title,received,**kwargs):
        assert (who,title)==(video,L["WIFI_TITLE"])
        req(received(),"RECOVERY_PLAY_CLOCK_UNWITNESSED")
        state["progress"]+=1
        if state["progress"]==2 and variant=="no_progress":
            raise Stop("RECOVERY_PLAY_CLOCK_UNWITNESSED")
        return SimpleNamespace(position=2000,updated=12000)
    class Wireless:
        def drop(self):state["radio"]="OFFLINE"
        def connect(self,callback):
            callback();state["radio"]="WIFI"
    def check(probe,reason,seconds):
        if reason=="RECOVERY_POST_WIFI_BODY_UNDELIVERED":
            item=next(iter(L["REST"]))
            j.delivered(item,j.clock())
        return await_check(probe,reason,seconds)
    def read(*_):
        if state["radio"]=="OFFLINE":
            return SimpleNamespace(title="TITLE_MATCH",owner=(video.pid,10001,0),updated=13000,status="BUFFERING")
        return SimpleNamespace(status="SESSION_MISSING")
    def owned(_tv, kind):
        if (not state["starts"] or state["pressed"]) and kind=="HomeActivity":
            return home if variant!="wrong_exit" or not state["pressed"] else None
        return video if kind=="VideoActivity" else None
    def back(_tv,key):
        assert key=="BACK"
        state["pressed"]=True
    with patch.dict(L["wifi_player"].__globals__,only_wifi=lambda _:nullcontext(Wireless()),
                    server=lambda _,**kw:nullcontext(("http://127.0.0.1:4123",j)),
                    configured_player=lambda *_:(_ for _ in ()).throw(AssertionError("catalog not requested")),
                    open_media=opened,prove_progress=continuing,media_read=read,window=owned,key=back):
        try:
            L["wifi_player"]({"require":req,"wait":check,"Stop":Stop},files,state["events"].append,external=True)
        except Stop as e:
            return str(e),state
        return "VERIFIED",state

for which,want in (("ok","VERIFIED"),("other_process","RECOVERY_VIEW_PLAYER_OWNER_UNWITNESSED"),
                   ("no_progress","RECOVERY_PLAY_CLOCK_UNWITNESSED"),("wrong_exit","RECOVERY_WIFI_PLAYER_EXIT_MISSING")):
    observed, fixture=external_view_trial(which)
    assert observed==want and fixture["starts"]==1,(which,observed,fixture)
    assert ("FINAL_STOP" in fixture["events"]) == (which=="ok")
    assert ("SAME_PLAYER_POST_RECONNECT_MEDIA" in fixture["events"]) == (which in ("ok","wrong_exit"))
    assert "DIRECT_NO_FALLBACK_SOURCE_OPEN" not in fixture["events"]
print("RECOVERY_EXTERNAL_VIEW 4/4 fake ADB; distinct normal entry, reject foreign process, no progress and wrong Back destination")
