"""Private, bounded Type-4 code / media fixture for V10 normal TV controls."""
from contextlib import contextmanager
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import parse_qsl,urlsplit
import re,time

CLIP=("/atlas-ep01.mp4","/atlas-ep02.mp4","/atlas-ep03.mp4")
IDS=("atlas-v10-one","atlas-v10-two","atlas-v10-three")
FLAG="AtlasFixture"
PINS={"markers.mp4":(18581,"ea145430b67946eb9f36515960899fb1f993438f71957e6c9ed8659026f7f20f"),
      "next.mp4":(8254,"d9c4919b83192cf4fc436a8f5b5208b6cda2ab6ddbcb9da96dc5a5415521485e")}

def clips(folder):
    try:
        root=Path(folder).resolve(strict=True)
    except OSError:
        raise ValueError("V10_CLIP_SCOPE") from None
    if not root.is_dir():raise ValueError("V10_CLIP_SCOPE")
    out=[]
    for name,(size,sha) in PINS.items():
        p=root/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size!=size:raise ValueError("V10_CLIP_SCOPE")
        with p.open("rb") as stream:body=stream.read(size+1)
        if len(body)!=size or body[4:8]!=b"ftyp" or sha256(body).hexdigest()!=sha:raise ValueError("V10_CLIP_BYTES")
        out.append(body)
    return tuple(out)

class Fixture:
    def __init__(self, vod, origin, videos):
        if not re.fullmatch(r"http://127[.]0[.]0[.]1:[1-9][0-9]{3,4}",origin) or int(origin.rsplit(":",1)[-1])>65535:
            raise ValueError("V10_LOCAL_ORIGIN")
        self.v=vod;self.origin=origin;self.wire=vod["wire"]
        self.files=dict(zip(CLIP,(*videos,videos[-1])))
        self.posters={vod["POSTER"]:("poster",vod["synthetic_poster"]()),
                      vod["CATEGORY_POSTER"]:("category_poster",vod["synthetic_poster"]())}
        self.config=self.wire({"sites":[{"key":"atlas593","name":vod["SOURCE"],"type":4,
                                        "api":origin+vod["API"],"searchable":0,"quickSearch":0}]})
        entry={"vod_id":"atlas-series","vod_name":vod["SHOW"],"vod_pic":origin+vod["POSTER"],
               "vod_remarks":"Synthetic 593 TV","type_id":"1","type_name":vod["CATEGORY"]}
        self.rows={"class":[{"type_id":"1","type_name":vod["CATEGORY"]}],
                   "page":1,"pagecount":1,"limit":12,"total":1,"list":[entry]}
        self.category={**self.rows,"list":[{**entry,"vod_pic":origin+vod["CATEGORY_POSTER"]}]}
        detail={**entry,"vod_content":"Synthetic episode timing fixture","vod_play_from":FLAG,
                "vod_play_url":"#".join(label+"$"+ident for label,ident in zip(vod["EPISODES"],IDS))}
        self.detail={**self.rows,"list":[detail]}
        self.skips=({"type":"opening","start":0,"end":12000},{"type":"ending","start":56000})

    def route(self, value):
        if type(value) is not str or not 1<=len(value)<=512 or not value.startswith("/") or value.startswith("//"):
            return None
        try:
            u=urlsplit(value)
            params=parse_qsl(u.query,keep_blank_values=True,strict_parsing=True,max_num_fields=4)
        except ValueError:return None
        q=dict(params)
        if u.scheme or u.netloc or u.fragment or len(q)!=len(params):return None
        if u.path==self.v["API"]:
            if q=={"filter":"true"}:label,data="home",self.rows
            elif q=={"ac":"detail","ids":"atlas-series"}:label,data="detail",self.detail
            elif q in ({"ac":"detail","t":"1","pg":"1","ext":"e30"}, {"ac":"detail","t":"1","pg":"1","ext":"e30="}):
                label,data="category",self.category
            elif set(q)=={"play","flag"} and q["flag"]==FLAG and q["play"] in IDS:
                i=IDS.index(q["play"])
                label,data="play-"+str(i+1),{"url":self.origin+CLIP[i],"flag":FLAG,"parse":0,"jx":0,
                                             "skips":list(self.skips) if i==0 else []}
            else:return None
            return label,"application/json",self.wire(data),False
        if q:return None
        if u.path==self.v["CONFIG"]:return "config","application/json",self.config,False
        if u.path in self.posters:
            label,body=self.posters[u.path]
            return label,"image/png",body,False
        if u.path in self.files:return u.path,"video/mp4",self.files[u.path],True
        return None

class Receipt:
    def __init__(self):
        self.clock=time.monotonic
        self.lock=Lock();self.began={};self.finished={};self.full={};self.gates={};self.catalog={}
    def has(self,kind):
        with self.lock:return kind in self.finished
    def gate(self,kind):
        with self.lock:
            if kind not in ("category","detail") or kind in self.finished or kind in self.catalog or kind in self.gates:
                raise ValueError("V10_CATALOG_ALREADY_REQUESTED")
            now=self.clock()
            self.gates[kind]=now
            return now
    def follows(self,kind,cut):
        with self.lock:
            return self.finished.get(kind,-1)>=cut and self.catalog.get(kind,cut)>=cut
    def start_catalog(self,kind,begin):
        if kind in ("category","detail"):
            with self.lock:self.catalog[kind]=min(begin,self.catalog.get(kind,begin))
    def start_media(self,kind,begin):
        if kind in CLIP:
            with self.lock:self.began[kind]=max(self.began.get(kind,-1),begin)
    def complete(self,kind,begin):
        with self.lock:self.finished[kind]=max(self.finished.get(kind,-1),begin)
    def complete_media_file(self,kind,begin):
        if kind in CLIP:
            with self.lock:self.full[kind]=max(self.full.get(kind,-1),begin)
    def after(self,table,kind,cut):
        if table not in ("finished","full"):raise ValueError("V10_RECEIPT_KIND")
        with self.lock:return getattr(self,table).get(kind,-1)>=cut

@contextmanager
def server(vod, folder):
    videos=clips(folder)
    with ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as http:
        host,port=http.server_address
        if host!="127.0.0.1":raise ValueError("V10_LOCAL_LISTENER")
        origin=f"http://127.0.0.1:{port}"
        http.fixture=Fixture(vod,origin,videos);http.journal=Receipt()
        t=Thread(target=http.serve_forever,args=(.1,),daemon=True)
        t.start()
        try:yield origin,http.journal
        finally:
            http.shutdown()
            t.join(2)
            if t.is_alive():raise ValueError("V10_FIXTURE_CLEANUP")
