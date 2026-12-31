"""V02 local candidate: a user-visible TV grid, pageable only on loopback."""
from contextlib import contextmanager
from dataclasses import dataclass
import http.server
import json
import re
import threading
import time
from urllib.parse import parse_qsl, urlsplit

SAFE_PORT=re.compile(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}")
PAGES=(1,2,3,4)
ROWS=36
CONFIG="/atlas-source.json"
POSTER="/atlas-cover.png"
NAMES={p:tuple(f"AtlasPage{p}Card{i:02}" for i in range(ROWS)) for p in (1,2)}
TAIL=NAMES[2][-1]
ROOT="Atlas Pagination"

class Provider:
    def __init__(self,url,poster):
        if SAFE_PORT.fullmatch(url) is None or int(url.rsplit(":",1)[-1])>65535:
            raise ValueError("V02_FIXTURE_SCOPE")
        if poster is not None and (type(poster) is not bytes or not 8<=len(poster)<=4096 or not poster.startswith(b"\x89PNG\r\n\x1a\n")):
            raise ValueError("V02_FIXTURE_POSTER")
        self.url=url
        self.poster=poster
    def cards(self,page):
        return [{"vod_id":n,"vod_name":n,"vod_pic":self.url+POSTER,"vod_remarks":"Synthetic V02",
                 "type_id":"1","type_name":ROOT} for n in NAMES[page]]

    def get(self,route):
        if type(route) is not str or not 1<=len(route)<=120 or not route.startswith("/") or route.startswith("//"):
            return None
        try:
            u=urlsplit(route)
            pairs=parse_qsl(u.query,max_num_fields=3,strict_parsing=True)
        except ValueError:return None
        if u.scheme or u.netloc or u.fragment or len(pairs)!=len(dict(pairs)):
            return None
        q=dict(pairs)
        if u.path==POSTER and not q and self.poster is not None:
            return "poster",self.poster
        if u.path==CONFIG and not q:
            return "config",{"sites":[{"key":"atlas-page","name":ROOT,"type":1,"api":self.url+"/category.json"}]}
        if u.path!="/category.json":
            return None
        if not q:
            return "home",{"class":[{"type_id":"1","type_name":ROOT}],"list":self.cards(1)[:3]}
        if set(q)!={"ac","t","pg"} or q["ac"]!="detail" or q["t"]!="1" or not re.fullmatch("[1-4]",q["pg"]):
            return None
        p=int(q["pg"])
        # Count page 4 starts as an error, even a declined response. A terminal
        # page has a finite declaration rather than an ambiguous transport error.
        doc={"page":p,"pagecount":3,"limit":ROWS,"total":ROWS*2,"list":[]}
        if p<=2: doc["list"]=self.cards(p)
        return p,doc

class Journal:
    def __init__(self):
        self._lock=threading.Lock()
        self._rows=[]
        self._done=[]
        self._resources=set()
    def seen(self,page):
        if type(page) is int:
            with self._lock:self._rows.append((page,time.monotonic()))
    def sent(self,page):
        with self._lock:
            if type(page) is int:self._done.append((page,time.monotonic()))
            elif page in ("config","home","poster"):self._resources.add(page)
    def has(self,what):
        with self._lock:return what in self._resources
    def snapshot(self):
        with self._lock:return tuple(self._rows),tuple(self._done)


@contextmanager
def loopback(tv=None,poster=None):
    class Route(http.server.BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_HEAD(self): self.get(False)
        def do_GET(self): self.get(True)
        def get(self,body):
            received=self.server.provider.get(self.path)
            if received is None:
                self.send_error(404);return
            n,d=received
            if body and n is not None:self.server.qa.seen(n)
            blob=d if n=="poster" else json.dumps(d,separators=(",",":")).encode("ascii")
            self.send_response(200)
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Type","image/png" if n=="poster" else "application/json")
            self.send_header("Content-Length",str(len(blob)))
            self.end_headers()
            if not body:return
            try:self.wfile.write(blob)
            except (OSError,BrokenPipeError):return
            if n is not None:self.server.qa.sent(n)
    with http.server.ThreadingHTTPServer(("127.0.0.1",0),Route) as web:
        url=f"http://127.0.0.1:{web.server_port}"
        web.provider=Provider(url,poster)
        web.qa=Journal()
        bg=threading.Thread(target=web.serve_forever,daemon=True)
        port=f"tcp:{web.server_port}"
        if tv is not None:tv["adb"]("reverse","--no-rebind",port,port,timeout=5)
        try:
            bg.start()
            yield url,web.qa
        finally:
            try:
                if bg.is_alive():
                    web.shutdown();bg.join(timeout=2)
            finally:
                if tv is not None:tv["adb"]("reverse","--remove",port,check=False,timeout=4)


@dataclass(frozen=True)
class Focus:
    owner:tuple
    label:str
    same_surface:bool
    user_input:bool
    observed:float


def classify(journal,first,second,tail,gestures,*,anchor):
    starts,done=journal.snapshot()
    if (any(type(x) is not Focus or x.same_surface is not True for x in (first,second,tail)) or
            len({x.owner for x in (first,second,tail)})!=1):
        return "V02_VIEW_CHANGED"
    if (first.label not in NAMES[1] or second.label not in NAMES[2] or
            tail.label!=TAIL or not anchor<first.observed<second.observed<=tail.observed):
        return "V02_NEW_ROWS_NOT_WITNESSED"
    if starts and any(p==4 for p,_ in starts):
        return "V02_EXTRA_PAGE_AFTER_TERMINAL"
    if tuple(p for p,t in starts if t>=anchor)!=(1,2,3) or tuple(p for p,t in done if t>=anchor)!=(1,2,3):
        return "V02_HTTP_ORDER_OR_FULL_BODIES_UNWITNESSED"
    required=((1,first),(2,second))
    if any([t for p,t in done if p==n and anchor<=t<view.observed]==[] for n,view in required):
        return "V02_STALE_VISIBLE_ROWS"
    if len(gestures)!=3 or any(type(x) is not Focus or x.label!=TAIL or x.owner!=tail.owner or
             x.same_surface is not True or x.user_input is not True for x in gestures):
        return "V02_TERMINAL_ATTEMPTS_UNWITNESSED"
    end=done[-1][1]
    times=tuple(x.observed for x in gestures)
    if not max(tail.observed,end)<times[0]<times[1]<times[2]:
        return "V02_TERMINAL_TIMING_UNWITNESSED"
    return "V02_EXACT_VISIBLE_PAGES_AND_EMPTY_TERMINAL"
