"""Only three synthetic localhost items; A and C have intentionally repeated URLs."""
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from contextlib import contextmanager
from threading import RLock,Thread
import re,time

TITLES=("Atlas Incognito A","Atlas Incognito B","Atlas Incognito C")
PATHS=tuple("/atlas-incognito-"+i+".mp4" for i in "abc")
PLAN=(0,1,0,2,2)
RANGE=re.compile(r"bytes=([0-9]{1,6})-([0-9]{0,6})")
SEALED=(217243,"c4007359ebc4a0b8ab51d7064aed7c18c0016ca16758234e2e00cb844023b80f")
def need(test,reason):
    if not test:raise ValueError("A06_INCOGNITO_"+reason)

@dataclass(frozen=True)
class Red:
    epoch:int
    path:str
    begin:float
    seq:int

class Clip:
    def __init__(self,mp4,pin=SEALED):
        need(type(mp4) is bytes and 16000<=len(mp4)<=800000 and mp4[4:8]==b"ftyp" and
             (len(mp4),sha256(mp4).hexdigest())==pin,"ASSET_BYTES")
        self.media=mp4;self.lock=RLock();self.n=0;self.active=None;self.allowed=None;self.bad=False
        self.requests={};self.write=[];self.serial=0
    def arm(self,n):
        with self.lock:
            if type(n) is not int or n!=self.n or not 0<=n<len(PLAN) or not self.quiet():return None
            self.n+=1;self.active=(n,PATHS[PLAN[n]]);self.write=[]
            return self.active[1]
    def permit(self,path):
        with self.lock:
            if self.active is None or self.active[1]!=path or self.allowed is not None or self.bad:return False
            self.allowed=time.monotonic()
            return True
    def request(self,path,body):
        with self.lock:
            if path not in PATHS:return None
            if self.active is None or self.active[1]!=path or self.allowed is None:
                if body:self.bad=True
                return None
            if not body:return True
            if self.bad or self.serial>=80 or len(self.requests)>=8:
                self.bad=True;return None
            self.serial+=1
            token=Red(self.active[0],path,time.monotonic(),self.serial)
            if token.begin<self.allowed:self.bad=True;return None
            self.requests[token.seq]=token
            return token
    def finish(self,read,lo,hi,complete):
        with self.lock:
            if type(read) is not Red or self.requests.pop(read.seq,None)!=read or self.active!=(read.epoch,read.path):
                self.bad=True;return
            if complete is True and self.allowed is not None and read.begin>=self.allowed:
                if len(self.write)>=24 or not 0<=lo<=hi<len(self.media):self.bad=True;return
                self.write.append((lo,hi))
    def witnessed(self,path):
        with self.lock:
            if self.bad or self.active is None or self.active[1]!=path or self.allowed is None:return False
            end=0
            for lo,hi in sorted(self.write):
                if lo>end:break
                end=max(end,hi+1)
            return end==len(self.media)
    def close(self,path,ordinary_stopped):
        with self.lock:
            if ordinary_stopped is not True or self.requests or not self.witnessed(path):return False
            self.active=self.allowed=None
            return True
    def quiet(self):
        with self.lock:
            return not self.bad and self.active is None and self.allowed is None and not self.requests

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_HEAD(self):self.send(False)
    def do_GET(self):self.send(True)
    def send(self,body):
        if self.client_address[0]!="127.0.0.1" or self.path not in PATHS:
            self.send_error(404);return
        c=self.server.clip
        headers=self.headers.get_all("Range") or []
        lo,hi=0,len(c.media)-1
        if headers:
            match=RANGE.fullmatch(headers[0]) if len(headers)==1 else None
            if not match or not 0<=int(match[1])<=hi or match[2] and int(match[2])<int(match[1]):
                self.send_error(416);return
            lo,hi=int(match[1]),min(hi,int(match[2])) if match[2] else hi
        current=c.request(self.path,body)
        if current is None:self.send_error(409);return
        sent=False
        try:
            self.send_response(206 if headers else 200)
            self.send_header("Content-Type","video/mp4")
            self.send_header("Cache-Control","no-store")
            self.send_header("Accept-Ranges","bytes")
            self.send_header("Content-Length",str(hi-lo+1))
            if headers:self.send_header("Content-Range",f"bytes {lo}-{hi}/{len(c.media)}")
            self.end_headers()
            if body:self.wfile.write(c.media[lo:hi+1]);self.wfile.flush();sent=True
        except OSError:return
        finally:
            if body:c.finish(current,lo,hi,sent)

@contextmanager
def listen(clip,reverse):
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as http:
        http.daemon_threads=True;http.clip=clip
        with reverse(http.server_port):
            t=Thread(target=http.serve_forever,kwargs={"poll_interval":.05},daemon=True);t.start()
            try:yield f"http://127.0.0.1:{http.server_port}"
            finally:
                http.shutdown();t.join(2);need(not t.is_alive(),"SERVER_RETIRE")
