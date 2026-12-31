"""Two genuinely separate synthetic Type-1 provider paths, local only."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import time
from urllib.parse import parse_qsl,urlsplit

SITES=("V09 North","V09 South")
SITE_KEYS=("v09north","v09south")
QUERIES=("A","B","C")
CONFIG="/v09-catalog.json"
SAME_ID="v09-control-shared"
SAME_TITLE="V09 Shared Film"
OLD_CARD="V09 Retired Search"
NEW_CARD="V09 Current Search"
SEED_CARD="V09 Recent Seed"
DETAILS={
  "first":("V09 North Old Detail","V09 North Old Synopsis",("North old 1","North old 2")),
  "south":("V09 South Detail","V09 South Synopsis",("South 1","South 2","South 3")),
  "reopen":("V09 North Fresh Detail","V09 North Fresh Synopsis",("North fresh 1",)),
}
FRESH={"north_old":("south_detail",),"query_old":("north_new","south_new")}
LATCHES=frozenset(FRESH)

def need(ok,label):
    if not ok:raise ValueError(label)

@dataclass(frozen=True)
class Shot:
    # Only allowlisted values and owner facts from normal guest UI enter this type.
    pid:int
    window:str
    stage:str
    data:tuple
    at:float

@dataclass
class Journal:
    clock:object=time.monotonic
    lock:object=field(default_factory=threading.Lock)
    count:dict=field(default_factory=dict)
    complete:dict=field(default_factory=dict)
    gate:dict=field(default_factory=dict)
    expiry:dict=field(default_factory=dict)
    retired:dict=field(default_factory=dict)
    releases:dict=field(default_factory=lambda:{name:threading.Event() for name in LATCHES})
    seed_search:bool=False

    def claim(self,kind,hold=25.):
        with self.lock:
            ordinal=self.count.setdefault(kind,0)+1
            self.count[kind]=ordinal
            if kind=="detail_north":
                selected="north_old" if ordinal==1 else "north_reopen" if ordinal==2 else None
            elif self.seed_search and kind in ("north_new","south_new"):
                selected=kind.replace("_new","_seed") if ordinal==1 else (
                    kind if ordinal==2 and self.count.get("query_old",0)==1 else None)
            else:
                selected=kind if ordinal==1 or kind in ("config","home","poster") else None
            if selected in LATCHES:
                # Register under the same lock as release. An elapsed hold may not be
                # reopened simply because its HTTP worker has not yet retired it.
                self.expiry[selected]=self.clock()+hold
            return selected

    def started(self,kind):
        with self.lock:
            if kind=="north_old":kind="detail_north"
            return self.count.get(kind,0)>0

    def sent(self,kind):
        with self.lock:return kind in self.complete

    def ended(self,kind):
        with self.lock:return self.retired.get(kind)

    def finish(self,kind,ok):
        with self.lock:
            now=self.clock()
            if ok:self.complete[kind]=now
            if kind in LATCHES:self.retired[kind]=("BODY_AFTER_GATE" if ok and kind in self.gate
                else "TRANSPORT_UNWITNESSED",now)

    def serving(self,kind):
        with self.lock:
            # The event also wakes waiters during teardown. It is not authority to
            # send a delayed success body, whether set normally or after a timeout.
            if kind in self.gate:
                return True
            now=self.clock()
            if kind not in self.retired:
                reason="FIXTURE_TIMEOUT" if now>=self.expiry[kind] else "FIXTURE_SHUTDOWN"
                self.retired[kind]=(reason,now)
            return False

    def require_held(self,old):
        with self.lock:
            self._require_held(old,self.clock())

    def _require_held(self,old,now):
        need(old in FRESH,"V09_LATE_FIXTURE_SCOPE")
        retired=self.retired.get(old)
        need(retired is None or retired[0]!="FIXTURE_TIMEOUT","V09_OLD_BODY_FIXTURE_EXPIRED")
        need(old not in self.gate,"V09_OLD_BODY_ALREADY_RELEASED")
        need(retired is None,"V09_OLD_BODY_TRANSPORT_UNWITNESSED")
        need(old in self.expiry,"V09_OLD_BODY_NOT_REQUESTED")
        need(now<self.expiry[old],"V09_OLD_BODY_FIXTURE_EXPIRED")
        need(self.count.get("detail_north" if old=="north_old" else old,0)==1,"V09_OLD_REQUEST_AMBIGUOUS")

    def release_after(self,old,first:Shot,last:Shot,*,pid,window,stage,data,fresh):
        with self.lock:
            need(old in FRESH and fresh==FRESH[old],"V09_LATE_FIXTURE_SCOPE")
            now=self.clock()
            self._require_held(old,now)
            need(all(f in self.complete for f in fresh),"V09_NEW_BODY_NOT_COMPLETED")
            need(pair(first,last,pid,window,stage,data) and 0<=now-last.at<=3,"V09_NEW_SCREEN_NOT_STABLE")
            need(all(self.complete[f]<=first.at for f in fresh),"V09_NEW_BODY_NOT_BEFORE_UI")
            self.gate[old]=now
            self.releases[old].set()

    def still(self,old,first,last,*,pid,window,stage,data):
        with self.lock:
            end=self.retired.get(old)
            return (end is not None and end[0]=="BODY_AFTER_GATE" and old in self.gate and
                    self.gate[old]<=end[1]<=first.at and last.at-end[1]>=.70 and
                    pair(first,last,pid,window,stage,data))


def pair(first,last,pid,window,stage,data):
    return (isinstance(first,Shot) and isinstance(last,Shot) and type(pid) is int and pid>0 and
            0.15<=last.at-first.at<=8 and
            all((o.pid,o.window,o.stage,o.data)==(pid,window,stage,data) for o in (first,last)))


def bytes_of(obj):
    return json.dumps(obj,ensure_ascii=True,separators=(",",":")).encode("ascii")

def rows(*items):
    return dict(list=list(items),page=1,pagecount=1,limit=len(items),total=len(items))

def card(origin,title,site,*,kind=None):
    r=dict(vod_id=SAME_ID,vod_name=title,vod_pic=origin+"/v09-poster.png",vod_remarks="V09 Card")
    if kind is not None:
        label,description,episodes=DETAILS[kind]
        r.update(vod_name=label,vod_content=description,vod_play_from="v09synthetic",
                 vod_play_url="#".join(e+"$"+origin+"/v09-never-play.mp4" for e in episodes))
    return r


class Wire(BaseHTTPRequestHandler):
    def log_message(self,*_):pass

    def do_GET(self):
        p=urlsplit(self.path)
        if len(self.path)>256 or self.path.startswith("//") or p.netloc or p.scheme or p.fragment:
            self.reply(404,b"");return
        try:q=parse_qsl(p.query,strict_parsing=True,max_num_fields=4,keep_blank_values=True)
        except ValueError:
            self.reply(404,b"");return
        if len(q)!=len(dict(q)):
            self.reply(404,b"");return
        q=dict(q)
        origin=f"http://127.0.0.1:{self.server.server_port}"
        if p.path==CONFIG and not q:
            kind="config"
            obj={"sites":[{"key":key,"name":name,"api":origin+"/v09/"+str(i),"type":1,
                            "searchable":1,"quickSearch":0,"filterable":0,"changeable":0}
                           for i,(key,name) in enumerate(zip(SITE_KEYS,SITES,strict=True))]}
        elif p.path=="/v09-poster.png" and not q:
            self.reply(200,self.server.poster,"image/png");return
        elif p.path in ("/v09/0","/v09/1"):
            site=int(p.path[-1])
            if not q:
                kind="home";obj={"class":[{"type_id":"1","type_name":"V09 Private Fixture"}],**rows()}
            elif q.get("wd") in QUERIES and q=={"wd":q["wd"],"quick":"false","extend":""}:
                key=q["wd"]
                kind=(("north_card","south_card"),("north_old_card","query_old"),("north_new","south_new"))[QUERIES.index(key)][site]
                obj=rows(card(origin,(SAME_TITLE,OLD_CARD,NEW_CARD)[QUERIES.index(key)],site))
            elif q=={"ac":"detail","ids":SAME_ID}:
                kind=("detail_north","south_detail")[site]
                obj=None
            else:
                self.reply(404,b"");return
        else:
            self.reply(404,b"");return
        j=self.server.journal
        kind=j.claim(kind,self.server.hold)
        if kind is None:
            self.reply(409,b"");return
        if kind in LATCHES:
            j.releases[kind].wait(self.server.hold)
            if not j.serving(kind):
                self.reply(503,b"");return
        if kind in ("north_seed","south_seed"):
            obj=rows(card(origin,SEED_CARD,site))
        if obj is None:
            obj=rows(card(origin,SAME_TITLE,site,kind={"north_old":"first","south_detail":"south",
                                                      "north_reopen":"reopen"}[kind]))
        j.finish(kind,self.reply(200,bytes_of(obj)))

    def reply(self,code,body,mime="application/json"):
        try:
            self.send_response(code)
            self.send_header("Content-Type",mime)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            self.wfile.write(body);self.wfile.flush()
            return True
        except OSError:
            return False


@contextmanager
def catalog(poster,*,hold=25.,seed_search=False):
    need(isinstance(poster,bytes) and 0<len(poster)<=4096 and 0<hold<=25. and type(seed_search) is bool,
         "V09_FIXTURE_SCOPE")
    with ThreadingHTTPServer(("127.0.0.1",0),Wire) as server:
        server.journal=Journal(seed_search=seed_search);server.poster=poster;server.hold=hold
        worker=threading.Thread(target=server.serve_forever,daemon=True,kwargs={"poll_interval":.05})
        worker.start()
        try:yield f"http://127.0.0.1:{server.server_port}",server.journal
        finally:
            for gate in server.journal.releases.values():gate.set()
            server.shutdown();worker.join(2)
