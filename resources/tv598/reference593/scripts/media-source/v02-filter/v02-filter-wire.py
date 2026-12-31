"""Type-1 TV category acceptance fixture. Local books only; no remote asset or APK."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import re
import threading
import time
from urllib.parse import parse_qsl,urlsplit

NORTH,SOUTH="/north","/south"
GENRE="genre"
ROOT="/tv593-category.json"
CAT="V02 Shelf"
STEPS=("INITIAL_EMPTY","FILTER_BLUE","REFRESH_BLUE","CLEAR_FILTER","CHANGE_SITE")
CASES={
  "INITIAL_EMPTY":(NORTH,None,None),
  "FILTER_BLUE":(NORTH,"blue","Atlas Blue Original"),
  "REFRESH_BLUE":(NORTH,"blue","Atlas Blue Refreshed"),
  "CLEAR_FILTER":(NORTH,None,None),
  "CHANGE_SITE":(SOUTH,None,"Atlas South Unfiltered"),
}
OWNER=re.compile("[a-f0-9]{6,16}")
PID=re.compile("[1-9][0-9]{0,9}")

def encode(value):
    return json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("ascii")

def requested(raw):
    if not isinstance(raw,str) or not 0<len(raw)<=280 or not raw.isascii():
        return None
    try:
        url=urlsplit(raw)
        if url.scheme or url.netloc or url.fragment or url.path not in (NORTH,SOUTH):
            return None
        pairs=parse_qsl(url.query,keep_blank_values=True,strict_parsing=True,max_num_fields=4)
        q=dict(pairs)
        if len(pairs)!=len(q) or set(q) not in ({"ac","pg","t"},{"ac","pg","t","f"}):
            return None
        if (q["ac"],q["pg"],q["t"])!=("detail","1","1"):
            return None
        if "f" in q:
            filt=json.loads(q["f"],object_pairs_hook=lambda values:values)
            if filt!=[(GENRE,"blue")]:
                return None
            return url.path,"blue"
        return url.path,None
    except (ValueError,KeyError):
        return None

def info(origin,path):
    return {"key":"atlas-v02-"+path[1:],"name":"V02 "+path[1:].title(),
            "type":1,"api":origin+path,"searchable":0,"quickSearch":0,"filterable":1}

def data(path,title=None,step=None):
    obj={"code":1,"page":1,"pagecount":1,"limit":10,"total":int(title is not None),
         "class":[{"type_id":"1","type_name":CAT}],"list":[]}
    if step is None and path==NORTH:
        obj["filters"]={"1":[{"key":GENRE,"name":"Genre","value":[{"n":"V02 Blue","v":"blue"}]}]}
    if title is not None:
        obj["list"]=[{"vod_id":"atlas-v02","vod_name":title,"vod_remarks":"Synthetic 593 TV",
                      "type_id":"1","type_name":CAT}]
    return encode(obj)

@dataclass(frozen=True)
class View:
    pid:str
    window:str
    activity:str
    site:str
    tab:str
    card:str|None
    empty:bool
    timestamp:int

def valid(sample):
    return (type(sample) is View and type(sample.pid) is str and PID.fullmatch(sample.pid)
            and type(sample.window) is str and OWNER.fullmatch(sample.window)
            and sample.activity=="VodActivity" and sample.site in (NORTH,SOUTH)
            and sample.tab==CAT and type(sample.empty) is bool and type(sample.timestamp) is int)

class Journal:
    view = staticmethod(View)

    def __init__(self,now=time.monotonic_ns):
        self.now=now
        self.lock=threading.Lock()
        self.index=0
        self.token=None
        self.shot=None
        self.events=[]
        self.previous=None
        self.bootstrap=set()
        self.duplicate=False
    def bootstrap_done(self,value):
        if value not in ("config",NORTH,SOUTH):raise ValueError("V02_BOOTSTRAP_FIXED_SCOPE")
        with self.lock:self.bootstrap.add(value)
    def bootstrap_seen(self,value):
        with self.lock:return value in self.bootstrap
    def arm(self,step):
        with self.lock:
            if self.token is not None or self.index>=len(STEPS) or step!=STEPS[self.index]:
                raise ValueError("V02_STAGE_ORDER")
            self.token=(self.index+1,step,self.now())
            self.shot=None
            self.duplicate=False
            return self.token
    def begin(self,path,selected):
        with self.lock:
            if self.token is None:
                return None
            sequence,step,critical=self.token
            want,filter_value,title=CASES[step]
            if (path,selected)!=(want,filter_value):
                return None
            if self.shot is not None:
                self.duplicate=True
                return None
            start=self.now()
            if start<=critical:
                return None
            raw=data(path,title,step)
            shot=(sequence,step,critical,start,sha256(raw).hexdigest(),len(raw))
            self.shot=(shot,None)
            return shot,raw
    def finish(self,shot,raw):
        with self.lock:
            if (not self.shot or self.shot!=(shot,None) or self.token is None
                    or shot[:3]!=self.token or (sha256(raw).hexdigest(),len(raw))!=shot[-2:]
                    or self.now()<=shot[3]):
                return False
            self.shot=(shot,self.now())
            return True
    def ready(self,token):
        with self.lock:
            return token is not None and token==self.token and not self.duplicate and bool(self.shot and self.shot[1])
    def verify(self,token,a,b):
        with self.lock:
            if token!=self.token or token is None or self.shot is None or self.duplicate:
                return False
            shot,complete=self.shot
            if not (valid(a) and valid(b) and complete and
                    token[2]<shot[3]<complete<a.timestamp<b.timestamp<=self.now() and
                    a.pid==b.pid and a.window==b.window):
                return False
            step=token[1]
            site,_,title=CASES[step]
            if any((s.site,s.card,s.empty)!=(site,title,title is None) for s in (a,b)):
                return False
            if self.previous:
                prior=self.previous
                if prior.pid!=a.pid or (prior.window!=a.window)!=(step=="CHANGE_SITE"):
                    return False
            self.events.append(step)
            self.previous=b
            self.index+=1
            self.token=None
            return True

class Wire(BaseHTTPRequestHandler):
    def log_message(self,*_):
        # No request paths/parameters are sent to receipts or stdout.
        pass
    def setup(self):
        super().setup()
        self.connection.settimeout(1.5)
    def reply(self,status,body):
        self.send_response(status)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Connection","close")
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        self.close_connection=True
    def do_GET(self):
        origin="http://127.0.0.1:"+str(self.server.server_port)
        if self.path==ROOT:
            self.reply(200,encode({"sites":[info(origin,p) for p in (NORTH,SOUTH)]}))
            self.server.journal.bootstrap_done("config")
            return
        if self.path in (NORTH,SOUTH):
            self.reply(200,data(self.path));self.server.journal.bootstrap_done(self.path);return
        case=requested(self.path)
        if case is None:
            self.reply(404,b"{}");return
        allowed=self.server.journal.begin(*case)
        if allowed is None:
            self.reply(409,b"{}");return
        token,body=allowed
        try:
            self.reply(200,body)
        except (OSError,TimeoutError):
            return
        self.server.journal.finish(token,body)

@contextmanager
def loopback(journal=None):
    with ThreadingHTTPServer(("127.0.0.1",0),Wire) as server:
        server.journal=journal or Journal()
        worker=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        try:
            yield server.server_port,server.journal
        finally:
            server.shutdown()
            worker.join(timeout=2)
            if worker.is_alive():
                raise RuntimeError("V02_LOCAL_SERVER_CLEANUP")
