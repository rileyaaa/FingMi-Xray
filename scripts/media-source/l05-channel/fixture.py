"""Local synthetic HTTP only. All catalog, bytes, paths and request metadata remain private."""
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import json
import re
import subprocess
import threading
import time

MEDIA={"N":"/north.mp4","S":"/south.mp4","A":"/anchor.mp4","P":"/spare.mp4",
       "B":"/other.mp4","Q":"/beacon.mp4"}
NAMES={"N":"Atlas Twin","S":"Atlas Twin","A":"Atlas Anchor","P":"Atlas Spare",
       "B":"Atlas Twin","Q":"Atlas Beacon"}
CLIPS=frozenset(MEDIA)
FILES=("catalog.json", "provider-a.json", "provider-b.json")


@dataclass(frozen=True)
class Transfer:
    path:str
    at:float
    end:float
    first:int
    after:int
    total:int


class Book:
    def __init__(self):
        self.mu=threading.Lock()
        self.events=[]
        self.starts=[]
        self.invalid=False
    def begin(self,path):
        with self.mu:
            now=time.monotonic()
            if len(self.starts)<500:self.starts.append((path,now))
            else:self.invalid=True
            return now
    def got(self,path,at,first,after,total):
        with self.mu:
            if len(self.events)<500:
                self.events.append(Transfer(path,at,time.monotonic(),first,after,total))
            else:self.invalid=True
    def started(self,path,cut):
        with self.mu:
            return any(p==path and at>=cut for p,at in self.starts)
    def release_activity(self,cut):
        with self.mu:
            if self.invalid:return "MEDIA_TRACE_UNWITNESSED"
            return ("MEDIA_REQUEST_AFTER_ABSENCE" if any(
                p in MEDIA.values() and start>=cut for p,start in self.starts) else "QUIET")
    def count(self,path):
        with self.mu:return sum(p==path for p,_ in self.starts)
    def whole(self,path,cut,until=None):
        # Host write/flush scope. Starts older than the physical key cannot
        # rescue a new short/cached playback. A client's range union is valid.
        until=time.monotonic() if until is None else until
        with self.mu:
            if self.invalid:return False
            spans=[x for x in self.events if x.path==path and cut<=x.at<=x.end<=until]
        if not spans or len(spans)>128:return False
        cursor=0
        total=spans[0].total
        for a in sorted(spans,key=lambda x:x.first):
            if not (0<=a.first<a.after<=a.total==total) or a.first>cursor:return False
            cursor=max(cursor,a.after)
        return cursor==total


def document(origin, clips):
    if re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) is None:
        raise ValueError("L05_FIXTURE_ORIGIN")
    if set(clips)!=CLIPS or any(type(c) is not bytes or not 2048<=len(c)<=1024*1024 or c[4:8]!=b"ftyp" for c in clips.values()):
        raise ValueError("L05_FIXTURE_MP4")
    if len({hashlib.sha256(c).digest() for c in clips.values()})!=len(CLIPS):
        raise ValueError("L05_FIXTURE_CLIPS_REPEAT")
    def enc(x):return json.dumps(x,ensure_ascii=True,separators=(",",":")).encode("ascii")
    def chan(k,number):
        return {"name":NAMES[k],"number":str(number),"urls":[origin+MEDIA[k]],"tvgId":"atlas-l05-"+k.lower()}
    a=[{"name":"Atlas North","channel":[chan("N",11),chan("A",12)]},
       {"name":"Atlas South","channel":[chan("S",21),chan("P",22)]}]
    b=[{"name":"Atlas Other","channel":[chan("B",31),chan("Q",32)]}]
    return {"/catalog.json":enc({"lives":[
        {"name":"Atlas Provider A","type":0,"url":origin+"/provider-a.json"},
        {"name":"Atlas Provider B","type":0,"url":origin+"/provider-b.json"}]}),
        "/provider-a.json":enc(a),"/provider-b.json":enc(b),
        **{p:clips[k] for k,p in MEDIA.items()}}


def generate(directory, ffmpeg, ffprobe):
    """Fixed local fixture generation; caller passes its existing verified binaries."""
    if not directory.is_dir() or any(directory.iterdir()):
        raise ValueError("L05_CLIP_DIRECTORY_NOT_FRESH")
    pack={}
    for k,color in zip(sorted(MEDIA),("red","green","blue","yellow","magenta","cyan")):
        p=directory/(k+".mp4")
        subprocess.run([str(ffmpeg),"-nostdin","-v","error","-f","lavfi","-i",
                        f"color=c={color}:s=160x90:r=8","-t","90","-c:v","libx264",
                        "-threads","1","-pix_fmt","yuv420p","-g","16","-movflags","+faststart",str(p)],
                       check=True,timeout=16)
        dump=subprocess.run([str(ffprobe),"-v","error","-select_streams","v:0","-show_entries",
                             "stream=codec_name,duration","-of","json",str(p)],
                            text=True,capture_output=True,check=True,timeout=5)
        video=json.loads(dump.stdout)["streams"]
        if (len(video)!=1 or video[0].get("codec_name")!="h264" or
            not 89.9<=float(video[0].get("duration",0))<=90.1 or not 2048<=p.stat().st_size<=1024*1024):
            raise ValueError("L05_MEDIA_DURATION_CODEC_OR_CAP")
        pack[k]=p.read_bytes()
    return pack


@contextmanager
def serve(clips, mirror):
    # The runner supplies its existing same-guest, owned ADB reverse context.
    # Neither this module nor the APK can configure external routes.
    book=Book()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_HEAD(self):self.reply(False)
        def do_GET(self):self.reply(True)
        def reply(self,body):
            payload=files.get(self.path)
            if payload is None:
                self.send_error(404);return
            media=self.path in MEDIA.values()
            r=self.headers.get_all("Range",[])
            low,high=0,len(payload)-1
            if r:
                m=re.fullmatch(r"bytes=([0-9]{1,8})-([0-9]{0,8})",r[0]) if media and len(r)==1 else None
                if not m:
                    self.send_error(416);return
                low=int(m[1]); high=min(high,int(m[2]) if m[2] else high)
                if low>high:
                    self.send_error(416);return
            started=book.begin(self.path) if body else None
            try:
                self.send_response(206 if r else 200)
                self.send_header("Content-Type","video/mp4" if media else "application/json")
                self.send_header("Cache-Control","no-store")
                self.send_header("Content-Length",str(high-low+1))
                if r:self.send_header("Content-Range",f"bytes {low}-{high}/{len(payload)}")
                self.end_headers()
                if body:
                    self.wfile.write(payload[low:high+1]);self.wfile.flush()
                    book.got(self.path,started,low,high+1,len(payload))
            except (BrokenPipeError,ConnectionResetError):
                pass
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        origin=f"http://127.0.0.1:{server.server_port}"
        files=document(origin,clips)
        with mirror(server.server_port):
            worker=threading.Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:yield origin,book
            finally:
                server.shutdown();worker.join(4)
                if worker.is_alive():raise ValueError("L05_LOCAL_SERVER_NOT_CLOSED")
