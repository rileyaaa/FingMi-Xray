"""One new stock TV proof: repeat the same empty search and open fresh detail."""
from contextlib import contextmanager
from dataclasses import dataclass,field
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import hashlib
import json
from pathlib import Path
import re
import runpy
import socket
import threading
import time
from urllib.parse import parse_qsl,urlsplit

BASE=Path(__file__).resolve().parent.parent
N=runpy.run_path(str(BASE/"v09-local/normal.py"))
F=N["F"]
need=F["need"]
ABI="arm64-v8a"
CASE="V09_SAME_QUERY_RETRY"
SCOPE="tv-v09-search-retry"
VERSION="V09_SEARCH_RETRY_VERSION"
PHASES=("V09_RETRY_FIRST_TWO_EMPTY","V09_RETRY_TWO_FRESH_SAME_QUERY",
        "V09_RETRY_SOUTH_DETAIL_FIELDS","V09_RETRY_NORMAL_BACK_AND_RELEASE")
Q="A"
TITLE=f"Search results for {Q}"
ACTOR="Atlas South Retry Actor"
DIRECTOR="Atlas South Retry Director"
SITES=F["SITES"]
ROUND0=tuple(("initial",i) for i in range(2))
ROUND1=tuple(("retry",i) for i in range(2))
DETAIL=("detail",1)
PLAY_CASE="V09_PLAYABLE_SAME_QUERY_RETRY"
PLAY_PHASES=(*PHASES[:2],"V09_RETRY_SOUTH_DETAIL_AND_FIRST_BODY",PHASES[3])
FIRST="/v09-south-1.mp4"

def first_episode():
    path=BASE/"v04-vod-lines/sealed/atlas-v04-line-0.mp4"
    need(path.is_file() and not path.is_symlink() and path.stat().st_size==331385,"V09_FIRST_FILE")
    raw=path.read_bytes()
    need(hashlib.sha256(raw).hexdigest()=="8664c7c5303d041c6bd0f5b52b668b5b286686d5174d3d42a98950a0c5a8c0d4",
         "V09_FIRST_DIGEST")
    return raw

@dataclass
class WireState:
    clock:object=time.monotonic
    lock:object=field(default_factory=threading.Lock)
    started:dict=field(default_factory=dict)
    complete:dict=field(default_factory=dict)
    ready:float|None=None
    detail_gate:float|None=None
    dirty:bool=False
    playable:bool=False
    first_started:float|None=None
    first_complete:float|None=None
    def begin_first(self):
        with self.lock:
            if not self.playable or self.dirty or DETAIL not in self.complete or self.first_started is not None:
                self.dirty=True
                return False
            self.first_started=self.clock()
            return True
    def finish_first(self,ok):
        with self.lock:
            if not ok or self.first_started is None:self.dirty=True
            else:self.first_complete=self.clock()
    def delivered(self):
        with self.lock:
            return (not self.dirty and self.first_complete is not None and self.first_started is not None
                    and self.complete[DETAIL]<=self.first_started<=self.first_complete)
    def order(self,kind,first,last,start=0.):
        with self.lock:
            return not self.dirty and all(start<=self.started.get(k,-1)<=self.complete.get(k,-1)<=first
                       for k in kind) and 0.15<=last-first<=8.
    def claim(self,which,i):
        with self.lock:
            if which=="search":which="retry" if self.ready is not None else "initial"
            key=(which,i)
            if key not in (*ROUND0,*ROUND1,DETAIL) or key in self.started or (
               key==DETAIL and (self.detail_gate is None or not all(k in self.complete for k in ROUND1))):
                self.dirty=True;return None
            self.started[key]=self.clock()
            return key
    def done(self,key,ok):
        with self.lock:
            if ok:self.complete[key]=self.clock()
            else:self.dirty=True
    def home(self,kind):
        with self.lock:
            self.complete.setdefault((kind,None),self.clock())
    def sent(self,kind):
        with self.lock:
            if type(kind) is str:kind=(kind,None)
            return kind in self.complete
    def retry(self,when):
        with self.lock:
            need(not self.dirty and self.ready is None and all(
                self.started.get(k,1)>0 and self.complete.get(k,float("inf"))<=when for k in ROUND0),
                "V09_RETRY_FIRST_NOT_SETTLED")
            self.ready=self.clock()
            need(0<=self.ready-when<=3.,"V09_RETRY_OLD_EDITOR")
            return self.ready
    def allow_detail(self):
        with self.lock:
            need(not self.dirty and self.detail_gate is None and DETAIL not in self.started and
                 all(k in self.complete for k in ROUND1),"V09_RETRY_DETAIL_SELECTION_SCOPE")
            self.detail_gate=self.clock()
    def refuse(self):
        with self.lock:self.dirty=True
    def exact(self):
        with self.lock:
            return not self.dirty and (not self.playable or self.first_complete is not None) and set(self.started)==set((*ROUND0,*ROUND1,DETAIL)) and set(self.started)<=self.complete.keys()

class Server(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)
    def log_message(self,*args):pass
    def send_body(self,status,body,mime="application/json"):
        try:
            self.send_response(status)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(body);self.wfile.flush()
            return True
        except OSError:
            return False
    def serve_first(self):
        j=self.server.journal
        raw=self.server.first
        ranges=self.headers.get_all("Range",[])
        if ranges not in ([],["bytes=0-"],["bytes=0-"+str(len(raw)-1)]) or not j.begin_first():
            j.refuse();self.send_body(409,b"");return
        ok=False
        try:
            self.send_response(206 if ranges else 200)
            self.send_header("Content-Type","video/mp4")
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Accept-Ranges","bytes")
            self.send_header("Cache-Control","no-store")
            if ranges:self.send_header("Content-Range",f"bytes 0-{len(raw)-1}/{len(raw)}")
            self.end_headers()
            self.wfile.write(raw);self.wfile.flush()
            ok=True
        except OSError:
            pass
        finally:
            j.finish_first(ok)
    def rejected(self):
        if self.server.journal.playable:self.server.journal.refuse()
        self.send_body(404,b"")
    def do_GET(self):
        j=self.server.journal
        try:
            u=urlsplit(self.path)
            if len(self.path)>254 or self.path.startswith("//") or u.scheme or u.netloc or u.fragment:
                return self.rejected()
            q=parse_qsl(u.query,strict_parsing=True,keep_blank_values=True,max_num_fields=4)
        except ValueError:return self.rejected()
        if len(set(k for k,v in q))!=len(q):return self.rejected()
        q=dict(q);origin="http://127.0.0.1:"+str(self.server.server_port)
        tag=None; key=None
        if j.playable and self.path==FIRST:
            self.serve_first();return
        if u.path==F["CONFIG"] and q=={}:
            tag="config"
            obj={"sites":[{"key":F["SITE_KEYS"][i],"name":name,"api":origin+"/v09/"+str(i),
                          "type":1,"searchable":1,"quickSearch":0,"filterable":0,"changeable":0}
                          for i,name in enumerate(SITES)]}
        elif u.path=="/v09-poster.png" and not q:
            self.send_body(200,self.server.poster,"image/png");return
        elif u.path in ("/v09/0","/v09/1"):
            i=int(u.path[-1])
            if not q:
                tag="home";obj={"class":[{"type_id":"1","type_name":"V09 Private Fixture"}],**F["rows"]()}
            elif q=={"wd":Q,"quick":"false","extend":""}:
                key=j.claim("search",i)
                if key is None:self.send_body(409,b"");return
                obj=F["rows"]() if key[0]=="initial" else F["rows"](F["card"](origin,F["SAME_TITLE"],i))
            elif q=={"ac":"detail","ids":F["SAME_ID"]}:
                key=j.claim("detail",i)
                if key!=DETAIL:self.send_body(409,b"");return
                card=F["card"](origin,F["SAME_TITLE"],i,kind="south")
                card.update(vod_actor=ACTOR,vod_director=DIRECTOR)
                if j.playable:
                    card["vod_play_url"]="#".join(label+"$"+origin+f"/v09-south-{n}.mp4"
                        for n,label in enumerate(F["DETAILS"]["south"][2],1))
                obj=F["rows"](card)
            else:
                j.refuse();self.send_body(404,b"");return
        elif u.path=="/v09-never-play.mp4" or j.playable:
            j.refuse();self.send_body(404,b"");return
        else:
            self.send_body(404,b"");return
        ok=self.send_body(200,F["bytes_of"](obj))
        if tag and ok:j.home(tag)
        if key:j.done(key,ok)

@contextmanager
def catalog(poster,*,playable=False):
    need(type(poster) is bytes and poster.startswith(b"\x89PNG\r\n\x1a\n") and len(poster)<=4096,"V09_RETRY_POSTER")
    with ThreadingHTTPServer(("127.0.0.1",0),Server) as http:
        # Drain in-flight replies before validating the final ledger.
        if playable:http.daemon_threads=False
        http.poster=poster;http.journal=WireState(playable=playable)
        if playable:http.first=first_episode()
        worker=threading.Thread(target=http.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        try:yield "http://127.0.0.1:"+str(http.server_port),http.journal
        finally:
            http.shutdown();worker.join(2)
            need(not worker.is_alive(),"V09_RETRY_SERVER_NOT_STOPPED")

def empty(d):
    r=d.snap("CollectActivity")
    if r is None:return None
    win,nodes=r;n=N["resource"](nodes,"result")
    if n is None or N["named"](n) not in (TITLE,'「A」的搜尋結果','“A”的搜索结果'):
        return None
    pagers=[x for x in nodes if N["ident"](x)=="pager" and N["shown"](x)]
    if len(pagers)>1:return None
    pager=pagers[0] if pagers else None
    if any(N["shown"](v) and N["ident"](v)=="site" for v in nodes):
        return None
    if pager is not None and any(N["ident"](v) in ("name","card") for v in N["children"](pager)):
        return None
    tabs=[n for n in nodes if N["ident"](n)=="text" and N["shown"](n) and
          N["named"](n) in ("All","全部")]
    header=N["one"](x for x in nodes if N["ident"](x)=="recycler" and N["shown"](x)
                   and len(tabs)==1 and tabs[0] in N["children"](x))
    if len(tabs)!=1 or tabs[0].get("package")!=N["PKG"] or header is None:
        return None
    return win,("EMPTY_AFTER_BOTH",)

def field(nodes,name,expected,labels):
    node=N["resource"](nodes,name)
    return node is not None and N["named"](node) in {prefix+expected for prefix in labels}

def detail(d):
    r=d.snap("VideoActivity")
    if r is None:return None
    win,nodes=r
    title,_,episodes=F["DETAILS"]["south"]
    name,site,ids=(N["resource"](nodes,a) for a in ("name","site","episode"))
    if name is None or N["named"](name)!=title:return d.miss("V09_DETAIL_TITLE_UNWITNESSED")
    if site is None or not N["seen_site"](N["named"](site),SITES[1]):return d.miss("V09_DETAIL_SITE_UNWITNESSED")
    if ids is None:return d.miss("V09_DETAIL_LIST_UNWITNESSED")
    if not field(nodes,"actor",ACTOR,("Actor: ","演員：","演员：")):
        return d.miss("V09_DETAIL_ACTOR_UNWITNESSED")
    if not field(nodes,"director",DIRECTOR,("Director: ","導演：","导演：")):
        return d.miss("V09_DETAIL_DIRECTOR_UNWITNESSED")
    labels=tuple(N["named"](v) for v in sorted(N["children"](ids),key=lambda v:N["bounds"](v)[0])
                 if N["ident"](v) in ("text","name") and N["named"](v))
    if labels!=episodes:return d.miss("V09_DETAIL_EPISODES_UNWITNESSED")
    return win,(title,SITES[1],ACTOR,DIRECTOR,labels)

def unfocus(d,activity,window,target,label):
    d.key(activity,window,"BACK")
    return d.until(lambda:(x[1] if (x:=d.token()) and x[0]==target else None),label,7)

def trial(d,j,emit):
    d.home_search(j)
    search=d.until(lambda:(x[1] if (x:=d.token()) and x[0]=="SearchActivity" else None),"V09_RETRY_SEARCH_OWNER")
    first=d.query("",Q)
    need(first!=search,"V09_RETRY_COLLECT_SCOPE")
    d.until(lambda:all(j.sent(k) for k in ROUND0),"V09_RETRY_EMPTY_WIRE_NOT_WITNESSED",8)
    a,b=d.pair(lambda:empty(d),win=first,stage="EMPTY",data=("EMPTY_AFTER_BOTH",))
    need(j.order(ROUND0,a.at,b.at),"V09_RETRY_EMPTY_ORDER")
    emit(PHASES[0])
    seen=unfocus(d,"CollectActivity",first,"SearchActivity","V09_RETRY_FIRST_BACK")
    need(seen==search,"V09_RETRY_EDITOR_WINDOW_CHANGED")
    this=d.until(d.editor,"V09_RETRY_SAME_WORD_UNWITNESSED")
    need(this[0]==search and this[1][0]==Q,"V09_RETRY_SAME_WORD_CHANGED")
    start=j.retry(time.monotonic())
    d.choose_key("ICON4",Q)
    second=d.until(lambda:(x[1] if (x:=d.token()) and x[0]=="CollectActivity" else None),"V09_RETRY_SECOND_COLLECT")
    need(second not in (first,search),"V09_RETRY_COLLECT_WINDOW_REUSED")
    d.until(lambda:all(j.sent(k) for k in ROUND1),"V09_RETRY_NEW_WIRE_NOT_WITNESSED",8)
    cards=tuple((n,F["SAME_TITLE"]) for n in SITES)
    a,b=d.pair(lambda:d.collect(Q,F["SAME_TITLE"]),win=second,stage="RETRY",
               data=cards)
    need(j.order(ROUND1,a.at,b.at,start),"V09_RETRY_REORDER")
    emit(PHASES[1])
    ordinary_key=d.key
    def one_detail_key(activity,owner,key):
        if key=="DPAD_CENTER":
            need((activity,owner)==("CollectActivity",second),"V09_RETRY_DETAIL_INPUT_OWNER")
            j.allow_detail()
        return ordinary_key(activity,owner,key)
    d.key=one_detail_key
    try:video=d.select_card(SITES[1])
    finally:d.key=ordinary_key
    need(type(j.detail_gate) is float,"V09_RETRY_DETAIL_INPUT_NOT_WITNESSED")
    detail_started=j.detail_gate
    need(video not in (second,first,search),"V09_RETRY_DETAIL_WINDOW_REUSED")
    d.until(lambda:j.sent(DETAIL),"V09_RETRY_DETAIL_NO_BODY",8)
    target=(F["DETAILS"]["south"][0],SITES[1],ACTOR,DIRECTOR,F["DETAILS"]["south"][2])
    a,b=d.pair(lambda:detail(d),win=video,stage="DETAIL",data=target)
    if j.playable:
        with j.lock:
            need(not j.dirty,"V09_RETRY_DETAIL_UNEXPECTED_TRANSACTION")
            need(detail_started<=j.started[DETAIL]<=j.complete[DETAIL]<=a.at,"V09_RETRY_DETAIL_BODY_TIMING")
            need(0.15<=b.at-a.at<=8.,"V09_RETRY_DETAIL_PAIR_TIMING")
    need(j.order((DETAIL,),a.at,b.at,detail_started),"V09_RETRY_DETAIL_ORDER")
    d.synopsis("south",video)
    if j.playable:
        d.until(j.delivered,"V09_RETRY_FIRST_EPISODE_BODY_UNWITNESSED",8)
        emit(PLAY_PHASES[2])
    else:emit(PHASES[2])
    need(unfocus(d,"VideoActivity",video,"CollectActivity","V09_RETRY_DETAIL_BACK")==second,"V09_RETRY_DETAILS_OVERRAN_OWNER")
    need(unfocus(d,"CollectActivity",second,"SearchActivity","V09_RETRY_RESULTS_BACK")==search,"V09_RETRY_RESULTS_OWNER_CHANGED")
    home=unfocus(d,"SearchActivity",search,"HomeActivity","V09_RETRY_HOME_BACK")
    need(j.exact(),"V09_RETRY_UNEXPECTED_NETWORK")
    return home

def playable_runtime(*args,**kwargs):
    return runtime(*args,**kwargs,playable=True)

def runtime(tv,vod,report,abi,sha,deadline,*,confirmed_isolated,package_verified,playable=False):
    need(confirmed_isolated is package_verified is True and abi==ABI
         and re.fullmatch(r"[a-f0-9]{64}",sha) is not None and {n for _,n in socket.if_nameindex()}=={"lo"}
         and type(deadline) is float and 440<=deadline-time.monotonic()<=1120,"V09_RETRY_INSTALL_SCOPE")
    sh=tv["shell"]; adb=tv["adb"]
    need(tuple(sh("getprop",n,timeout=3) for n in ("ro.build.version.sdk","ro.kernel.qemu",
         "ro.dalvik.vm.native.bridge","sys.boot_completed"))==("30","1","libndk_translation.so","1"),"V09_RETRY_DEVICE_SCOPE")
    pid=sh("pidof",N["PKG"],timeout=3)
    need(re.fullmatch(r"[1-9][0-9]{0,7}",pid) is not None,"V09_RETRY_OWNED_PID")
    release=runpy.run_path(str(BASE/"v06-profile/session-release.py"))
    service=runpy.run_path(str(BASE/"l05-channel/release.py"))
    v06=runpy.run_path(str(BASE/"v06-profile/profile-journey.py"))
    need(adb("reverse","--list",timeout=4)=="","V09_RETRY_ROUTE_NOT_FRESH")
    driver=N["Normal"](tv,vod,int(pid),deadline)
    with catalog(vod["synthetic_poster"](),playable=playable) as (origin,j):
        need(re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) is not None,"V09_RETRY_LOOPBACK_SCOPE")
        with v06["reverse"](tv,int(origin.rsplit(":",1)[1])):
            N["start_config"](tv,origin,j)
            home=trial(driver,j,report)
            two=None
            def quiet():
                nonlocal two
                if (driver.token()!=("HomeActivity",home) or
                    not release["complete_stack_absent"](sh("dumpsys","media_session",timeout=5),0) or
                    service["service_status"](sh("dumpsys","activity","services",N["PKG"]+"/.service.PlaybackService",timeout=5))!="RELEASED"):
                    two=None
                    return None
                t=time.monotonic()
                if two is None:two=t;return None
                return .3<=t-two<=9.
            driver.until(quiet,"V09_RETRY_HOME_SESSION_UNWITNESSED",16)
    need(j.exact(),"V09_RETRY_LATE_NETWORK")
    need(adb("reverse","--list",timeout=4)=="","V09_RETRY_NOT_CLEAN")
    report(PHASES[3])
    return True
