"""Synthetic single-address TV Live/VOD Depot fixture; no guest or app-state writes."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qsl
import json, math, re, secrets, subprocess, threading, time

L="Atlas Direct Live Retained"
V="Atlas Depot Child"
TITLE="Atlas Depot Child Film"
TYPE="Atlas Type"
STEPS=("LIVE_PARENT_PLAYED_AND_RELEASED","VOD_CHILD_METADATA_AND_HOME",
       "BOTH_COLD_CONFIGURATIONS","COLD_LIVE_PLAYED_AND_RELEASED")

COLD_STEPS=("DEPOT_CHILD_CARD_OWNED","COLD_BOTH_TYPED_SOURCES_READ","COLD_TYPED_LIVE_PLAYED_AND_RELEASED")

def require(v,k):
    if not v:raise ValueError("DEPOT_TV_"+k)
def js(v):return json.dumps(v,separators=(",",":")).encode("ascii")
def sha(v):return sha256(v).hexdigest()
def movie():
    return subprocess.check_output(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i",
        "testsrc2=s=96x64:r=8:d=32","-pix_fmt","yuv420p","-c:v","libx264","-threads","1",
        "-map_metadata","-1","-fflags","+bitexact","-movflags","frag_keyframe+empty_moov","-f","mp4","pipe:1"],timeout=15)
@dataclass(frozen=True)
class Body:
    kind:str
    epoch:int
    t0:float
    t1:float
    digest:str
    lo:int
    hi:int
    size:int

class Ledger:
    def __init__(self,origin,mp4,png,clock):
        require(type(mp4) is bytes and 5000<len(mp4)<1_000_000 and b"ftyp" in mp4[:100],"CLIP")
        require(type(png) is bytes and png.startswith(b"\x89PNG\r\n\x1a\n") and 70<len(png)<2048,"POSTER")
        self.nonce=secrets.token_hex(8)
        self.pref="/atlas-import-"+self.nonce
        self.origin=origin
        self.paths={x:self.pref+"/"+n for x,n in (("shared","atlas.m3u"),("child","child.json"),
                 ("catalogue","catalogue"),("poster","poster.png"),("movie","live.mp4"))}
        u=lambda k:origin+self.paths[k]
        self.url=u("shared");self.clock=clock;self.lock=threading.Lock()
        self.current=-1;self.fence=None;self.inflight=set();self.rows=[];self.fault=False
        self.first_by_kind={}
        self.live=("#EXTM3U\n#EXTINF:-1,"+L+"\n"+u("movie")+"\n").encode("ascii")
        self.depot=js({"urls":[{"name":V,"url":u("child")}]})
        self.child=js({"sites":[{"key":"atlas-child","name":V,"type":1,"api":u("catalogue"),"searchable":0,
                       "quickSearch":0}]})
        self.catalogue=js({"class":[{"type_id":"a","type_name":TYPE}],"list":[{"vod_id":"a1",
                            "vod_name":TITLE,"vod_pic":u("poster"),"type_id":"a"}],"page":1,"pagecount":1,
                            "limit":1,"total":1})
        self.mp4,self.png=mp4,png
    def arm(self,i):
        with self.lock:
            require(i==self.current+1 and i in (0,1,2) and not self.fault and not self.inflight,"STAGE")
            t=self.clock()
            require(self.fence is None or self.fence<t,"STAGE_CLOCK")
            self.current,self.fence=i,t
            return t
    def category_key_fence(self):
        with self.lock:
            require(self.current in (1,2) and not self.fault and
                    (self.current,"category") not in self.first_by_kind,"CATEGORY_PREEXISTING")
            return self.clock()
    def start(self,path):
        if not isinstance(path,str) or len(path)>440 or not path.startswith("/") or path.startswith("//"):
            return None
        try:
            uri=urlsplit(path)
            query=parse_qsl(uri.query,strict_parsing=True,keep_blank_values=True,max_num_fields=3)
        except ValueError:
            return None
        if uri.scheme or uri.netloc or uri.fragment:
            return None
        category=(uri.path==self.paths["catalogue"] and len(query)==3
                  and dict(query)=={"ac":"detail","t":"a","pg":"1"})
        if not category and uri.query:
            return None
        if category:path=uri.path
        with self.lock:
            i=self.current
            mapping={"shared":("depot",self.depot,"application/json") if i==1 else ("live",self.live,"audio/x-mpegurl")}
            if i in (1,2):mapping.update(child=("child",self.child,"application/json"),
                                           catalogue=("catalogue",self.catalogue,"application/json"),
                                           poster=("poster",self.png,"image/png"))
            if i in (0,2):mapping["movie"]=("movie",self.mp4,"video/mp4")
            names=[q for q,v in self.paths.items() if path==v]
            if len(names)!=1:return None
            if i<0 or names[0] not in mapping or len(self.inflight)>=6 or len(self.rows)>=48:
                self.fault=True;return None
            kind,body,mime=mapping[names[0]]
            if category:
                require(kind=="catalogue","CATEGORY_ROUTE")
                kind="category"
            now=self.clock()
            self.first_by_kind.setdefault((i,kind),now)
            token=object();self.inflight.add(token)
            return token,i,now,kind,body,mime
    def finish(self,token,row):
        with self.lock:
            require(token in self.inflight,"FOREIGN_REQUEST")
            self.inflight.remove(token)
            if row is not None:
                require(row.epoch==self.current and self.fence<=row.t0<=row.t1,"LATE_RESPONSE")
                self.rows.append(row)
    def full(self,kind,i,since,until):
        with self.lock:
            require(not self.fault and i==self.current and self.fence<=since<=until,"REQUEST_SCOPE")
            xs=[x for x in self.rows if x.epoch==i and x.kind==kind and since<=x.t0<=x.t1<=until]
            if not xs:return None
            if len({(x.size,x.digest) for x in xs})!=1:return None
            end=0
            for x in sorted(xs,key=lambda q:q.lo):
                if x.lo>end:return None
                end=max(end,x.hi)
            if end!=xs[0].size:return None
            return xs[0].digest,min(q.t0 for q in xs),max(q.t1 for q in xs)

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_GET(self):
        l=self.server.ledger
        q=l.start(self.path) if self.client_address[0]=="127.0.0.1" else None
        if q is None:
            self.send_response(404);self.send_header("Content-Length","0");self.end_headers();return
        tok,ep,now,k,body,mime=q
        r=None
        try:
            wire=self.headers.get("Range")
            if wire is None:a,b,code=0,len(body),200
            else:
                m=re.fullmatch(r"bytes=([0-9]{1,7})-([0-9]{1,7})?",wire) if k=="movie" else None
                if m is None or int(m[1])>=len(body) or m[2] is not None and int(m[2])<int(m[1]):
                    self.send_response(416);self.send_header("Content-Length","0");self.end_headers();return
                a,b,code=int(m[1]),min(len(body),int(m[2])+1) if m[2] is not None else len(body),206
            self.send_response(code);self.send_header("Content-Type",mime)
            self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(b-a))
            if code==206:self.send_header("Content-Range",f"bytes {a}-{b-1}/{len(body)}")
            self.end_headers();self.wfile.write(body[a:b]);self.wfile.flush()
            r=Body(k,ep,now,l.clock(),sha(body),a,b,len(body))
        except OSError:return
        finally:l.finish(tok,r)

@contextmanager
def serve(mp4,png,clock=time.monotonic):
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as http:
        l=http.ledger=Ledger(f"http://127.0.0.1:{http.server_port}",mp4,png,clock)
        t=threading.Thread(target=http.serve_forever,kwargs={"poll_interval":.04},daemon=True);t.start()
        try:yield l
        finally:
            http.shutdown();t.join(1.);require(not t.is_alive() and not l.inflight,"FIXTURE_CLEANUP")

@dataclass(frozen=True)
class Home:
    pid:int
    window:str
    site:str
@dataclass(frozen=True)
class Play:
    pid:int
    win:str
    sid:str
    at:float
    label:str
    published:int
    ms:int
def home(h,site):
    return type(h) is Home and type(h.pid) is int and h.pid>0 and h.site==site and re.fullmatch(r"[0-9a-f]{6,24}",h.window)
def progressed(samples,pid,received,now):
    if type(samples) is not tuple or len(samples)!=2 or any(type(x) is not Play for x in samples):return False
    a,b=samples
    return (a.pid==b.pid==pid and a.win==b.win and a.sid==b.sid
            and re.fullmatch(r"[0-9a-f]{6,24}",a.win) and re.fullmatch(r"[a-z0-9]{4,40}",a.sid)
            and a.label==b.label==L and received<=a.at<b.at<now and .25<=b.at-a.at<=8
            and a.published<b.published and 100<=b.ms-a.ms<=1000*(b.at-a.at)+900)
def journey(l,d,emit,*,cut,clock=time.monotonic):
    """Receipt contract only. A future device adapter must implement normal TV keys
    and verify the stock APK/PID; no Android is submitted by this module."""
    require(type(cut) is float and math.isfinite(cut) and 570.<=cut-clock()<=1050.,"BUDGET")
    def wanted(k,i,start):return l.full(k,i,start,clock())
    def media(i,pid):
        t,p=d.live(L)
        require(type(p) is tuple and len(p)==2 and all(type(x) is Play for x in p)
                and t<=p[0].at<clock(),"OWNED_LIVE_MEDIA")
        m=l.full("movie",i,t,p[0].at)
        require(m is not None and progressed(p,pid,m[2],clock()),"OWNED_LIVE_MEDIA")
    initial=d.home();require(home(initial,"FongMi-Xray"),"INITIAL_HOME")
    l.arm(0);t=d.source("live",l.url)
    require(wanted("live",0,t) is not None,"LIVE_PARENT")
    media(0,initial.pid)
    require(d.release(initial.pid) is True and d.home()==initial,"INITIAL_RELEASE")
    emit(STEPS[0])
    require(clock()+400<cut,"VOD_CAP")
    l.arm(1);t=d.source("vod",l.url)
    a,b,c=(wanted(k,1,t) for k in ("depot","child","catalogue"))
    h=d.home()
    require(a and b and c and a[2]<=b[1]<c[1] and home(h,V) and h.pid==initial.pid
            and d.card(TITLE) is True,"VOD_CURRENT_CHILD")
    emit(STEPS[1])
    require(clock()+225<cut,"COLD_CAP")
    t=l.arm(2)
    boot,n=d.cold_home()
    require(t<=boot<clock() and home(n,V) and n.pid!=initial.pid and n.window!=initial.window
            and d.home()==n and d.card(TITLE) is True,"FRESH_HOME")
    require(all(wanted(k,2,boot) is not None for k in ("live","child","catalogue"))
            and wanted("movie",2,boot) is None,"COLD_PRE_LIVE_DEFAULTS")
    emit(STEPS[2])
    require(clock()+90<cut,"LIVE_CAP")
    media(2,n.pid)
    require(d.release(n.pid) is True and d.home()==n and clock()<cut,"FINAL_RELEASE")
    return STEPS[-1]


def cold_journey(l,d,emit,*,cut,clock=time.monotonic):
    """Only new cold ownership evidence; seed both settings normally without replaying warm Live."""
    require(type(cut) is float and math.isfinite(cut) and 570.<=cut-clock()<=1050.,"COLD_BATCH_BUDGET")
    def wanted(k,i,start):return l.full(k,i,start,clock())
    initial=d.home()
    require(home(initial,"FongMi-Xray"),"COLD_SEED_HOME")
    l.arm(0)
    tv=d.source("live",l.url)
    require(wanted("live",0,tv) is not None and wanted("movie",0,tv) is None and d.home()==initial,
            "COLD_SEED_LIVE_SETTING")
    require(clock()+395<cut,"COLD_SEED_VOD_CAP")
    l.arm(1)
    t=d.source("vod",l.url); a,b,c=(wanted(k,1,t) for k in ("depot","child","catalogue"))
    h=d.home()
    require(a and b and c and a[2]<=b[1]<c[1] and home(h,V) and h.pid==initial.pid and
            d.card(TITLE) is True and d.home()==h,"COLD_SEED_VOD_CHILD")
    emit(COLD_STEPS[0])
    require(clock()+270<cut,"COLD_DEFAULT_CAP")
    t=l.arm(2); boot,n=d.cold_home()
    require(t<=boot<clock() and home(n,V) and n.pid!=initial.pid and n.window!=initial.window
            and d.home()==n and d.card(TITLE) is True and d.home()==n,"COLD_TYPED_HOME")
    require(all(wanted(k,2,boot) is not None for k in ("live","child","catalogue"))
            and wanted("movie",2,boot) is None,"COLD_TYPED_DEFAULTS")
    emit(COLD_STEPS[1])
    require(clock()+90<cut,"COLD_TYPED_LIVE_CAP")
    t,s=d.live(L)
    require(type(s) is tuple and len(s)==2 and all(type(q) is Play for q in s)
            and boot<=t<=s[0].at<clock(),"COLD_TYPED_MEDIA")
    m=l.full("movie",2,t,s[0].at)
    require(m is not None and progressed(s,n.pid,m[2],clock()),"COLD_TYPED_MEDIA")
    require(d.release(n.pid) is True and d.home()==n and clock()<cut,"COLD_TYPED_RELEASE")
    return COLD_STEPS[-1]
