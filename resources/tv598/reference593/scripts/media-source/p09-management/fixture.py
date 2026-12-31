"""Owned synthetic film, clock and plain comments; never use a user's input."""
from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from threading import Lock,Thread
from urllib.parse import quote
import json
import hashlib
import os
from pathlib import Path
import stat
import re
import subprocess
import time
import xml.etree.ElementTree as ET

W,H,FPS,SECONDS=320,180,4,192
FIRST,SPACING=5,24
# Three independent ordinary 5-second comments at each slot. Each still
# expires exactly as the app's default dictates; never change a TV preference.
PULSE_SECONDS=5
PULSES=3
COLOURS=(0x1EE940,0xF22C7C,0x29D5F2,0xFFBD25)
TEXT=("ATLAS TOP GLOW","ATLAS TOP WAVE","ATLAS TOP TIDE","ATLAS BOTTOM BEAM")
XML_PATHS={i:f"/atlas-p09-owned-628-{i}.xml" for i in (1,2)}
BANDS=(131,147)
X,STEP=73,10
MAX_BYTES=4*1024*1024

def bits(sec):
    a=tuple(sec>>i&1 for i in range(7,-1,-1))
    return (1,0,1,0,0,1,*a,sum(a)&1,1,0)

def raster(sec):
    b=bytearray(bytes([80])*W*H)
    for y in range(82,87):b[y*W:(y+1)*W]=bytes([143])*W
    for y in BANDS:
        for i,v in enumerate(bits(sec)):
            span=bytes([230 if v else 28])*9
            for h in range(y,y+7):
                off=h*W+X+i*STEP;b[off:off+9]=span
    return bytes(b)

def movie():
    content=b"".join(raster(t)*FPS for t in range(SECONDS))
    p=subprocess.run(("ffmpeg","-v","error","-nostdin","-threads","1",
        "-f","rawvideo","-pix_fmt","gray","-video_size",f"{W}x{H}","-framerate",str(FPS),"-i","pipe:0",
        "-f","lavfi","-i","anullsrc=r=32000:cl=mono","-t",str(SECONDS),"-map","0:v:0","-map","1:a:0",
        "-c:v","libx264","-pix_fmt","yuv420p","-threads:v","1","-preset","fast","-crf","16","-g","24",
        "-c:a","aac","-b:a","24k","-movflags","frag_keyframe+empty_moov+default_base_moof","-f","mp4","pipe:1"),
        input=content,capture_output=True,check=True,timeout=35).stdout
    if not 16384<len(p)<=MAX_BYTES or p[4:8]!=b"ftyp":raise ValueError("P09_MGMT_ASSET")
    return p

def sealed_movie():
    leaf=Path(__file__).resolve().with_name("atlas-p09-comment-clock.mp4")
    fd=os.open(leaf,os.O_RDONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
    with os.fdopen(fd,"rb") as stream:
        st=os.fstat(stream.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size!=132458:
            raise ValueError("P09_MGMT_SEALED_SHAPE")
        data=stream.read(132459)
    if len(data)!=132458 or data[4:8]!=b"ftyp" or hashlib.sha256(data).hexdigest()!=(
            "463c49c51f6671b5a72ced544e25d450fe22a04bee96e5f52122f17625e4bf8e"):
        raise ValueError("P09_MGMT_SEALED_DIGEST")
    return data


def xml():
    root=ET.Element("i")
    for burst,start in enumerate(range(FIRST,SECONDS-PULSE_SECONDS*PULSES,SPACING)):
        for pulse in range(PULSES):
            at=start+pulse*PULSE_SECONDS
            for i,(c,t) in enumerate(zip(COLOURS,TEXT,strict=True)):
                occurrence=(burst*PULSES+pulse)*len(TEXT)+i
                e=ET.SubElement(root,"d",p=f"{at},{4 if i==3 else 5},34,{c},0,0,ATLAS628,{occurrence}")
                e.text=t
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)

def wire(obj):return json.dumps(obj,ensure_ascii=True,separators=(",",":")).encode("ascii")

class Journal:
    def __init__(self,clock):
        self.lock=Lock();self.clock=clock;self.round=0;self.gate=None;self.records={}
    def arm(self):
        with self.lock:
            if self.round>=2:raise ValueError("P09_MGMT_REOPEN_SCOPE")
            self.round+=1;self.gate=self.clock();self.records={}
            return self.round
    def ticket(self):
        with self.lock:
            return (self.round,self.clock()) if self.round else None
    def complete(self,kind,ticket):
        if ticket is None:return
        with self.lock:
            if ticket[0]==self.round and self.gate<=ticket[1]:
                self.records.setdefault(kind,(ticket[1],self.clock()))
    def passed(self,round):
        with self.lock:
            rows=self.records
            return (round==self.round and {"lookup","xml","media"}<=rows.keys() and
                    self.gate<=rows["lookup"][0]<=rows["xml"][0]<=self.clock())

@contextmanager
def catalogue(vod,mkv,mp4,clock=time.monotonic):
    if not 16384<len(mp4)<=MAX_BYTES or mp4[4:8]!=b"ftyp":raise ValueError("P09_MGMT_ASSET")
    moviepath=vod["MEDIA"][0]
    media=vod["Journal"](clock=clock);specific=Journal(clock)
    class HTTP(vod["Handler"]):
        def do_GET(self):
            t=specific.ticket()
            if self.path==lookup:
                if t is None:self.send_error(409);return
                kind,data,typ="lookup",replies[t[0]],"application/json"
            elif self.path in XML_PATHS.values():
                if t is None or self.path!=XML_PATHS[t[0]]:self.send_error(409);return
                kind,data,typ="xml",document,"text/xml"
            elif self.path==moviepath:kind,data,typ="media",mp4,"video/mp4"
            else:return super().do_GET()
            limits=self.headers.get_all("Range",[])
            low,high=0,len(data)-1
            if limits:
                mm=re.fullmatch(r"bytes=([0-9]{1,10})-([0-9]{0,10})",limits[0])
                if kind!="media" or len(limits)!=1 or mm is None:self.send_error(416);return
                low,high=int(mm[1]),min(high,int(mm[2]) if mm[2] else high)
                if low>high:self.send_error(416);return
            if t is None:self.send_error(409);return
            self.send_response(206 if limits else 200);self.send_header("Cache-Control","no-store")
            self.send_header("Content-Type",typ);self.send_header("Content-Length",str(high-low+1))
            if limits:self.send_header("Content-Range",f"bytes {low}-{high}/{len(data)}")
            self.end_headers()
            try:self.wfile.write(data[low:high+1]);self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):return
            if low==0 and high+1==len(data):specific.complete(kind,t)
        def do_HEAD(self):
            if self.path in (lookup,moviepath,*XML_PATHS.values()):self.send_error(405);return
            super().do_HEAD()
    with ThreadingHTTPServer(("127.0.0.1",0),HTTP) as srv:
        port=srv.server_port;origin=f"http://127.0.0.1:{port}"
        srv.fixture=vod["Fixture"](origin,mp4,mkv,vod["synthetic_poster"]())
        srv.fixture.media={moviepath:mp4}
        config=json.loads(srv.fixture.config)
        if set(config)!={"sites"} or len(config["sites"])!=1 or config["sites"][0].get("key")!="atlas593":
            raise ValueError("P09_MGMT_CATALOGUE_BINDING")
        config["danmaku"]=origin+"/atlas-p09/{name}/{episode}"
        srv.fixture.config=wire(config)
        lookup="/atlas-p09/"+quote(vod["SHOW"],safe="")+"/"+quote(vod["EPISODES"][0],safe="")
        replies={i:wire([{"name":"Atlas 628","url":origin+path}]) for i,path in XML_PATHS.items()}
        document=xml()
        srv.journal=media
        worker=Thread(target=srv.serve_forever,kwargs={"poll_interval":.05},daemon=True);worker.start()
        try:yield origin,port,media,specific
        finally:
            srv.shutdown();worker.join(2.)
            if worker.is_alive():raise ValueError("P09_MGMT_SERVER_LIFETIME")
