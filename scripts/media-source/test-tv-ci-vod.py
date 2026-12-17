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
        for path,kind in ((CONFIG,"config"),(API,"home"),(API+"?ac=detail&t=1&pg=1","category"),
                          (API+"?ac=detail&ids=atlas-series","detail"),
                          (API+"?"+urlencode({"wd":SHOW,"pg":1}),"search")):
            code,mime,body=request(path)
            assert (code,mime)==(200,"application/json") and isinstance(json.loads(body),dict) and recorded(kind)
            if kind=="detail":
                urls=json.loads(body)["list"][0]["vod_play_url"].split("#")
                assert [p.split("$",1)[0] for p in urls]==list(EPISODES)
                assert [p.split("$",1)[1].rsplit("/",1)[1] for p in urls]==[x[1:] for x in MEDIA]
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
