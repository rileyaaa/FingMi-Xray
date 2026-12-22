"""Isolated two-title Type-1 synthetic VOD fixture and fetch passage proof."""
import json,re,struct,threading,time,zlib
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

TITLE="Atlas card size"
ITEMS=("Atlas size one","Atlas size two")
CONFIG="/tv593-category.json"
CAT="/atlas-card-size/catalogue"
POSTERS={"/atlas-card-size/poster-one.png":(44,109,176),
         "/atlas-card-size/poster-two.png":(172,105,51)}

def still_poster(rgb):
    # Tiny, distinct valid RGB cards. Nonempty relative images keep a normal
    # Type-1 response on its recommendation path instead of empty-pic detail fallback.
    def chunk(name,data):
        return struct.pack("!I",len(data))+name+data+struct.pack("!I",zlib.crc32(name+data))
    width,height=24,32
    rows=(b"\0"+bytes(rgb)*width)*height
    return (b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack("!IIBBBBB",width,height,8,2,0,0,0))
            +chunk(b"IDAT",zlib.compress(rows))+chunk(b"IEND",b""))

IMAGES={path:still_poster(rgb) for path,rgb in POSTERS.items()}
PID=re.compile(r"[1-9][0-9]{0,8}\Z")
BODY=json.dumps({"class":[{"type_id":"layout","type_name":"Atlas test grouping"}],
    "list":[{"vod_id":"layout-"+str(i),"vod_name":name,"vod_pic":poster,
             "type_id":"layout"} for i,(name,poster) in enumerate(zip(ITEMS,POSTERS),1)],
    "page":1,"pagecount":1,"limit":10,"total":2},separators=(",",":")).encode("ascii")
PIN=sha256(BODY).hexdigest()
def need(ok,code):
    if not ok:raise ValueError("A06_LAYOUT_"+code)

@dataclass(frozen=True)
class Entry:
    kind:str
    sha:str
    start:float
    done:float

class Ledger:
    def __init__(self,*,warm_offline=False):
        need(type(warm_offline) is bool,"WARM_MODE")
        self.lock=threading.Lock();self.entries=[];self.epoch=-1
        self.fault=False;self.start=None;self.identity=None;self.attrib=None
        self.warm_offline=warm_offline
        self.warm_seed=None;self.warm_attempt=False;self.inflight=set()

    def begin(self,kind,start):
        if not self.warm_offline or kind is None:return None,True
        with self.lock:
            # Begin before headers or body. A cancelled or rejected fetch
            # is still a fetch and cannot certify a warm offline redraw.
            if self.epoch==1:
                self.warm_attempt=True
                return None,False
            need(kind in ("CONFIG","CARDS") and len(self.inflight)<8,"CATALOGUE_INFLIGHT")
            token=(kind,start,object())
            self.inflight.add(token)
            return token,True

    def complete(self,token,entry):
        with self.lock:
            if token is not None:self.inflight.remove(token)
            if entry is None:return
            self._record(entry)
    def arm(self,i,start):
        with self.lock:
            need(type(i) is int and i==self.epoch+1 and 0<=i<=3 and
                 type(start) is float and start>=0 and (self.start is None or start>self.start),
                 "CATALOGUE_EPOCH")
            if self.warm_offline and i==1:
                need(not self.fault and not self.inflight and self.identity is not None
                     and type(self.attrib) is Entry and self.attrib.kind=="CARDS"
                     and self.attrib.sha==PIN and self.attrib.done<start,"WARM_SEED")
                self.warm_seed=(self.identity,self.attrib)
            if self.warm_offline and i==2:
                need(self.warm_seed is not None and not self.warm_attempt and not self.inflight,
                     "WARM_OFFLINE_REQUEST")
            self.epoch,self.start,self.identity,self.attrib=i,start,None,None
    def _record(self,entry):
        if (type(entry) is not Entry or entry.kind not in ("CONFIG","CARDS") or len(self.entries)>=40 or
            entry.start>entry.done or entry.kind=="CARDS" and entry.sha!=PIN):
            self.fault=True;return
        self.entries.append(entry)
    def record(self,entry):
        with self.lock:self._record(entry)
    def bootstrap_seen(self,which):
        if which!="config":return False
        with self.lock:
            return (not self.fault and self.epoch==0 and self.start is not None and
                    any(e.kind=="CONFIG" and self.start<=e.start<=e.done<=time.monotonic()
                        for e in self.entries))
    def read(self,pid,before):
        with self.lock:
            if (self.fault or self.epoch<0 or type(pid) is not str or not PID.fullmatch(pid)
                 or type(before) is not float or before<self.start or
                 self.identity is not None and self.identity!=pid):return None
            if self.warm_offline and self.epoch==1:
                if self.warm_attempt:raise ValueError("A06_LAYOUT_WARM_OFFLINE_REQUEST")
                if self.warm_seed is None or self.warm_seed[0]!=pid or self.inflight:return None
                return 1,self.warm_seed[1]
            proof=[e for e in self.entries if self.start<=e.start<=e.done<=before]
            if not 1<=len(proof)<=5:return None
            config=[e for e in proof if e.kind=="CONFIG"]
            shows=[e for e in proof if e.kind=="CARDS"]
            if not shows or self.epoch==0 and (not config or min(e.done for e in config)>min(e.start for e in shows)):return None
            # Hold the earliest fully received witness identity across both
            # reads rather than bouncing a measurement to a new request.
            first=min(shows,key=lambda e:(e.start,e.done))
            if self.attrib is not None and self.attrib!=first:return None
            self.identity,self.attrib=pid,first
            return self.epoch,first

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_GET(self):
        start=time.monotonic()
        if self.client_address[0]!="127.0.0.1" or self.path not in (CONFIG,CAT,*IMAGES):
            self.send_response(404);self.send_header("Content-Length","0");self.end_headers();return
        if self.path==CONFIG:
            body=json.dumps({"sites":[{"key":"atlas-card-size","name":TITLE,"type":1,
                "api":"http://127.0.0.1:"+str(self.server.server_port)+CAT,"searchable":0,"quickSearch":0}]},
                separators=(",",":")).encode("ascii");kind="CONFIG"
        elif self.path in IMAGES:body,kind=IMAGES[self.path],None
        else:body,kind=BODY,"CARDS"
        token,admitted=self.server.ledger.begin(kind,start)
        if not admitted:
            self.send_response(503);self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length","0");self.end_headers();return
        entry=None
        try:
            self.send_response(200)
            self.send_header("Content-Type","image/png" if kind is None else "application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(body)));self.end_headers()
            self.wfile.write(body);self.wfile.flush()
            if kind is not None:entry=Entry(kind,sha256(body).hexdigest(),start,time.monotonic())
        except OSError:
            return
        finally:
            self.server.ledger.complete(token,entry)

@contextmanager
def fixture(*,warm_offline=False):
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        server.ledger=Ledger(warm_offline=warm_offline)
        t=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.04},daemon=True)
        t.start()
        try:yield f"http://127.0.0.1:{server.server_port}",server.ledger
        finally:
            server.shutdown();t.join(1)
            need(not t.is_alive(),"CATALOGUE_RETIRE")
