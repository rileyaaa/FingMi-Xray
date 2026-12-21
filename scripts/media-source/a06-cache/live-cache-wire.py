"""Same-source XML epoch and full local-media response witness for A06 only."""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import re
import threading
import time
import xml.etree.ElementTree as ET

Range=re.compile(r"bytes=([0-9]{1,7})-([0-9]{0,7})\Z")
NONCE=re.compile(r"[a-f0-9]{16}\Z")
PORT=re.compile(r"tcp:[1-9][0-9]{3,4}\Z")
GUIDE="/atlas-guide.xml"
CLIP="/clip0.mp4"
LIMIT=120

def need(ok,code):
    if not ok:raise ValueError(code)

def variant(base):
    root=ET.fromstring(base)
    changed=0
    for p in root.findall("programme"):
        t=p.find("title")
        need(t is not None and t.text in {"Atlas One Current","Atlas One Next","Atlas Two Current","Atlas Two Next"},
             "A06_CACHE_EPG_FIXTURE_UNKNOWN")
        if p.get("channel")=="atlas-593-one":
            t.text=t.text.replace("Atlas One ","Atlas Two ",1)
            changed+=1
        else:
            t.text=t.text.replace("Atlas Two ","Atlas Reserve ",1)
    need(changed==2,"A06_CACHE_EPG_FIXTURE_UNKNOWN")
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)

@dataclass(frozen=True)
class Exchange:
    path:str
    epoch:int
    method:str
    begin:float
    end:float
    code:int
    span:tuple
    complete:bool
    digest:str

class Ledger:
    def __init__(self,fixture,clock=time.monotonic):
        self.fixture,self.clock=fixture,clock
        self.lock=threading.Lock()
        self.rows=[];self.pending={};self.overflow=False
        self.epoch=0;self.armed=None
        guides=[fixture[0][GUIDE],fixture[1][GUIDE]]
        self.guidepins=tuple(hashlib.sha256(x).hexdigest() for x in guides)
        need(self.guidepins[0]!=self.guidepins[1],"A06_CACHE_NON_DISTINCT_XML")
    def arm(self,epoch):
        with self.lock:
            need(type(epoch) is int and epoch in (0,1) and self.epoch==0
                 and ((self.armed is None) if epoch==0 else (self.armed is not None))
                 and not any(x.path in (GUIDE,CLIP) for x in self.pending.values()),
                 "A06_CACHE_HTTP_ARM")
            if epoch==0:need(not any(x.path in (GUIDE,CLIP) for x in self.rows),"A06_CACHE_EARLY_MEDIA")
            else:
                prior=[x for x in self.rows if x.path==GUIDE]
                need(len(prior)==1 and prior[0].complete is True and prior[0].digest==self.guidepins[0],
                     "A06_CACHE_EARLY_EPG")
            self.epoch=epoch
            self.armed=self.clock()
            return self.armed

    def begin(self,path,method):
        with self.lock:
            now=self.clock()
            token=object()
            allowed=(path not in (GUIDE,CLIP) or self.armed is not None)
            value=self.fixture[self.epoch].get(path) if allowed and method=="GET" else None
            digest=self.guidepins[self.epoch] if path==GUIDE and value is not None else ""
            if len(self.rows)+len(self.pending)>=LIMIT:
                self.overflow=True
                return None,None
            self.pending[token]=Exchange(path,self.epoch,method,now,now,0,(),False,digest)
            return token,value

    def finish(self,token,code,span,complete):
        if token is None:return
        with self.lock:
            x=self.pending.pop(token)
            self.rows.append(Exchange(x.path,x.epoch,x.method,x.begin,self.clock(),code,span,complete,x.digest))

    def snapshot(self):
        with self.lock:
            need(not self.overflow,"A06_CACHE_HTTP_LEDGER_LIMIT")
            return tuple(sorted((*self.rows,*self.pending.values()),key=lambda x:x.begin))

    def guide(self,receipt_type):
        return tuple(receipt_type(r.begin,r.end,r.digest,r.complete and r.method=="GET" and r.code==200)
                     for r in self.snapshot() if r.path==GUIDE)

def covered(rows,path,epoch,begin,size):
    intervals=sorted(x.span for x in rows if x.path==path and x.epoch==epoch and x.begin>=begin and
                     x.end>=x.begin and x.complete is True and x.method=="GET" and x.code in (200,206) and
                     len(x.span)==2 and 0<=x.span[0]<x.span[1]<=size)
    end=0
    for a,b in intervals:
        if a>end:return False
        end=max(end,b)
    return end==size

def segment(value,size):
    if value is None:return (200,0,size)
    m=Range.fullmatch(value)
    if m is None:return (416,0,0)
    first,last=m.groups()
    start=int(first)
    end=size if not last else min(size,int(last)+1)
    return (206,start,end) if 0<=start<end<=size else (416,0,0)

@contextmanager
def serve(tv,guide,clip,nonce,*,epoch,zone,clock=time.monotonic):
    need(NONCE.fullmatch(nonce),"A06_CACHE_FIXTURE_ID")
    pl="/atlas-import-"+nonce+"/atlas.m3u"
    class Wire(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def transfer(self):
            key,payload=ledger.begin(self.path,self.command)
            code,span,done=404,(),False
            try:
                if payload is None:
                    self.send_response(404);self.send_header("Content-Length","0");self.end_headers();return
                if self.path==CLIP:
                    code,a,b=segment(self.headers.get("Range"),len(payload))
                elif self.headers.get("Range") is None:
                    code,a,b=200,0,len(payload)
                else:
                    code,a,b=416,0,0
                kind="application/xml" if self.path==GUIDE else "video/mp4" if self.path==CLIP else (
                     "image/png" if self.path in guide["LOGOS"] else "application/vnd.apple.mpegurl")
                self.send_response(code)
                self.send_header("Cache-Control","no-store")
                self.send_header("Content-Type",kind)
                self.send_header("Content-Length",str(b-a))
                if code==206:self.send_header("Content-Range",f"bytes {a}-{b-1}/{len(payload)}")
                if self.path==CLIP:self.send_header("Accept-Ranges","bytes")
                self.end_headers()
                if code in (200,206) and self.command=="GET":
                    self.wfile.write(payload[a:b]);self.wfile.flush()
                    done=True;span=(a,b)
            except (BrokenPipeError,ConnectionResetError,TimeoutError):
                pass
            finally:
                ledger.finish(key,code,span,done)
        do_GET=do_HEAD=do_POST=transfer
    with ThreadingHTTPServer(("127.0.0.1",0),Wire) as s:
        s.timeout=.5
        port=f"tcp:{s.server_port}"
        need(PORT.fullmatch(port) and 1024<=s.server_port<=65535,"A06_CACHE_HTTP_BIND")
        origin=f"http://127.0.0.1:{s.server_port}"
        a=dict(guide["fixture"](origin,epoch,(clip,clip),tuple(guide["synthetic_logo"](i) for i in range(2)),
                                zone_offset_minutes=zone).bodies)
        a[pl]=a.pop("/live.m3u")
        # Same exact station, M3U, metadata identifiers, origin and image.
        # B's different programme labels use the existing read-only Rows proof.
        b={**a,GUIDE:variant(a[GUIDE])}
        ledger=Ledger((a,b),clock)
        thread=threading.Thread(target=s.serve_forever,kwargs={"poll_interval":.08},daemon=True)
        alive=False; owned=False
        try:
            # line_gateway records the owned reversible map; nothing preexisting is touched.
            tv["adb"]("reverse","--no-rebind",port,port,timeout=5)
            owned=True
            thread.start();alive=True
            yield origin+pl,pl,ledger
        finally:
            if alive:s.shutdown();thread.join(timeout=2)
            if owned:
                ret=tv["adb"]("reverse","--remove",port,timeout=5,check=False)
                need(ret.returncode==0,"A06_CACHE_REVERSE_CLEANUP")
            need(not alive or not thread.is_alive(),"A06_CACHE_HTTP_CLEANUP")
