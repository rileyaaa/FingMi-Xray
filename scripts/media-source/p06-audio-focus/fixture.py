"""Only this run's generated AF_INET loopback focus fixture; no generic source/URLs."""
from contextlib import contextmanager
from dataclasses import dataclass,field
import http.server
import json
from pathlib import Path
import re
import runpy
import socket
import subprocess
import threading
from urllib.parse import parse_qsl,urlsplit

ROOT=Path(__file__).resolve().parent
V=runpy.run_path(str(ROOT.parent/"tv-ci-vod.py"))
TITLE="Atlas Audio Focus 593"
SOURCE="Atlas TV Source"
EP="Atlas Episode One"
LINE="AtlasFocus"
CLIP="/atlas-focus-clip.mp4"
API=V["API"]
CONFIG=V["CONFIG"]
CAP=3*1024*1024

def need(ok,code):
    if not ok:raise ValueError(code)

def assert_media(data):
    need(type(data) is bytes and 1024<=len(data)<=CAP and data[4:8]==b"ftyp","P06_CLIP_BYTES")
    return data

def create(path,ffmpeg,ffprobe):
    def run(*args):
        return subprocess.run(args,check=True,timeout=38,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              env={"PATH":"/usr/bin:/bin","LANG":"C","LC_ALL":"C"}).stdout
    run(ffmpeg,"-v","error","-nostdin","-f","lavfi","-i","testsrc2=size=320x180:rate=10",
        "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","70","-map","0:v:0",
        "-map","1:a:0","-c:v","libx264","-threads","2","-preset","ultrafast","-pix_fmt","yuv420p",
        "-b:v","150k","-maxrate","170k","-bufsize","340k","-movflags","+faststart",
        "-c:a","aac","-b:a","48k","-ac","1","-map_metadata","-1","-n",path)
    meta=json.loads(run(ffprobe,"-v","error","-show_entries",
        "stream=codec_name,codec_type,width,height,channels,sample_rate,nb_frames:format=duration",
        "-of","json",path))
    st=meta.get("streams")
    need(type(st) is list and len(st)==2 and st[0].get("codec_type")=="video" and st[0].get("codec_name")=="h264"
         and (st[0].get("width"),st[0].get("height"),st[0].get("nb_frames"))==(320,180,"700")
         and st[1].get("codec_type")=="audio" and st[1].get("codec_name")=="aac"
         and (st[1].get("channels"),st[1].get("sample_rate"))==(1,"48000")
         and 69.99<=float(meta["format"]["duration"])<=70.01,"P06_CLIP_CODECS_OR_DURATION")
    return assert_media(path.read_bytes())

class Catalog:
    def __init__(self,origin,video):
        need(type(origin) is str and V["HOST"].fullmatch(origin) and int(origin.rsplit(":",1)[1])<=65535,"P06_HOST_ORIGIN")
        self.video=assert_media(video)
        self.origin=origin
        self.image=V["synthetic_poster"]()
        self.config={"sites":[{"key":"atlas593-focus","name":SOURCE,"type":1,"api":origin+API,
                              "searchable":0,"quickSearch":0}]}
        self.item=dict(vod_id="atlas-audio-focus",vod_name=TITLE,vod_pic=origin+V["POSTER"],
                       vod_remarks="Synthetic audio focus",type_id="1",type_name=V["CATEGORY"])
        self.rows={"class":[{"type_id":"1","type_name":V["CATEGORY"]}],
                   "page":1,"pagecount":1,"limit":1,"total":1}
        self.detail={**self.item,"vod_content":"Ordinary synthetic focus sample",
                     "vod_play_from":LINE,"vod_play_url":EP+"$"+origin+CLIP}

    def route(self,request):
        if not (type(request) is str and request.startswith("/") and not request.startswith("//") and len(request)<=250):
            return None
        try:
            u=urlsplit(request)
            pairs=parse_qsl(u.query,strict_parsing=True,keep_blank_values=False,max_num_fields=3)
        except ValueError:return None
        q=dict(pairs)
        if u.scheme or u.netloc or u.fragment or len(q)!=len(pairs):return None
        if u.path==API:
            if not q: kind,rows="home",[self.item]
            elif q=={"ac":"detail","t":"1","pg":"1"}:kind,rows="category",[{**self.item,"vod_pic":self.origin+V["CATEGORY_POSTER"]}]
            elif q=={"ac":"detail","ids":"atlas-audio-focus"}:kind,rows="detail",[self.detail]
            else:return None
            return kind,"application/json",V["wire"]({**self.rows,"list":rows}),False
        if q:return None
        if u.path==CONFIG:return "config","application/json",V["wire"](self.config),False
        if u.path in {V["POSTER"],V["CATEGORY_POSTER"]}:
            return ("poster" if u.path==V["POSTER"] else "category_poster"),"image/png",self.image,False
        if u.path==CLIP:return CLIP,"video/mp4",self.video,True
        return None

@dataclass
class Journal(V["Journal"]):
    spans:list=field(default_factory=list)
    def start_media(self,kind,begin):
        if kind==CLIP:
            with self.lock:self.latest_media_start.setdefault(kind,begin)
    def complete_span(self,kind,begin,start,end,size):
        with self.lock:
            if kind==CLIP and 0<=start<end<=size and len(self.spans)<72:
                self.spans.append((begin,start,end,size))
    def media_gate(self):
        with self.lock:
            need(CLIP not in self.latest_media_start,"P06_EARLY_BODY_REQUEST")
            return self.clock()
    def full_since(self,gate,total):
        with self.lock:
            starts=self.latest_media_start.get(CLIP,-1)
            spans=sorted((a,b) for at,a,b,n in self.spans if at>=gate and n==total)
        if starts<gate:return False
        last=0
        for a,b in spans:
            if a>last:return False
            last=max(last,b)
        return last==total

def isolated(network=Path("/sys/class/net")):
    return {x.name for x in network.iterdir()}=={"lo"}

@contextmanager
def serve(adb,cleanup,clip,clock,*,bind=http.server.ThreadingHTTPServer):
    with bind(("127.0.0.1",0),V["Handler"]) as server:
        port="tcp:"+str(server.server_port)
        origin="http://127.0.0.1:"+str(server.server_port)
        server.fixture=Catalog(origin,clip)
        journal=server.journal=Journal(clock=clock)
        mine=False; thread=None; observed=()
        def current(call):
            raw=call("reverse","--list",check=False,timeout=4)
            need(raw.returncode==0 and type(raw.stdout) is str and len(raw.stdout)<=4000,"P06_REVERSE_LIST")
            return tuple(tuple(line.split()) for line in raw.stdout.splitlines() if line.strip())
        try:
            need(not current(adb),"P06_REVERSE_NOT_PRISTINE")
            got=adb("reverse","--no-rebind",port,port,check=False,timeout=6)
            # Record verified command completion before subsequent deadline/read.
            mine=got.returncode==0 and got.stdout.strip() in ("",port[4:])
            need(mine,"P06_REVERSE_ATTACH")
            def pair(rows):
                # Android 11 adbd writes "(reverse)" if the device-side
                # transport has no serial. It is not the host -s selector.
                return (len(rows)==1 and len(rows[0])==3 and
                        rows[0][0] in ("(reverse)","host","emulator-5554","UsbFfs","usb")
                        and rows[0][1:]==(port,port))
            observed=current(adb)
            need(pair(observed),"P06_REVERSE_NOT_OWNED")
            thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.08},daemon=True)
            thread.start()
            yield origin,journal
        finally:
            if thread is not None:
                server.shutdown()
                thread.join(2)
                need(not thread.is_alive(),"P06_HTTP_NOT_RETIRED")
            if mine:
                rows=current(cleanup)
                if rows:
                    need(pair(rows) and (not pair(observed) or rows==observed),"P06_REVERSE_OWNER_CHANGED")
                    got=cleanup("reverse","--remove",port,check=False,timeout=5)
                    need(got.returncode==0 and not current(cleanup),"P06_REVERSE_NOT_RETIRED")
