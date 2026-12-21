"""Test-only seam for the future API30 stock A05 selective-history acceptance."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit,parse_qsl
import json
from pathlib import Path
import runpy, socket, threading, time

G=runpy.run_path(str(Path(__file__).with_name("normal-history.py")))
NAMES={i:"Atlas QA History "+i for i in ("A","B","C")}
PATHS={k:"/a05/known-"+k.lower()+".json" for k in NAMES}
SITES={k:"/a05/site-"+k.lower() for k in NAMES}
LABELS=G["LABELS"]
PHASES=("A05_HISTORY_THREE_SOURCES_SEEDED","A05_HISTORY_ONE_OWNED_DELETION","A05_HISTORY_SURVIVOR_AFTER_COLD_LAUNCH")

def check(ok,reason):
 if not ok:raise ValueError(reason)
class Journal:
 def __init__(self):
  self.lock=threading.Lock();self.entries=[]
 def record(self,key,start,end):
  with self.lock:self.entries.append((key,start,end))
 def quiet(self,after,before):
  with self.lock:return not any(after<=start<=end<=before for k,start,end in self.entries)
 def own(self,since,stop,key,*,config_required=True):
  with self.lock:
   fresh=[(k,start,end) for k,start,end in self.entries if since<=start<=end<=stop]
   kinds={k for k,_,_ in fresh}
   return {"SITE_"+key}<=kinds<={"CONFIG_"+key,"SITE_"+key} and (
          not config_required or "CONFIG_"+key in kinds) and len(fresh)<=4
 def seen(self,mark,key):
  with self.lock:return any(k==key and s>=mark for k,s,e in self.entries)

class Fixture(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_GET(self):
  start=time.monotonic()
  u=urlsplit(self.path)
  if u.scheme or u.netloc or u.fragment or len(u.path)>90:return self.miss()
  try:h=parse_qsl(u.query,strict_parsing=True,keep_blank_values=True,max_num_fields=3)
  except ValueError:return self.miss()
  q=dict(h)
  if len(h)!=len(q):return self.miss()
  cfg=next((k for k,p in PATHS.items() if p==u.path),None)
  site=next((k for k,p in SITES.items() if p==u.path),None)
  if cfg is not None and not q:
   key="CONFIG_"+cfg
   payload={"sites":[{"key":"atlas-history-"+cfg,"name":NAMES[cfg],"type":1,
     "api":"http://127.0.0.1:"+str(self.server.server_port)+SITES[cfg],"searchable":0,"quickSearch":0}]}
  elif site is not None and not q:
   key="SITE_"+site
   payload={"class":[{"type_id":"1","type_name":NAMES[site]}],"list":[],"page":1,"pagecount":1,"limit":10,"total":0}
  else:return self.miss()
  data=json.dumps(payload,separators=(",",":")).encode("ascii")
  self.send_response(200);self.send_header("Content-Type","application/json")
  self.send_header("Cache-Control","no-store");self.send_header("Content-Length",str(len(data)));self.end_headers()
  try:self.wfile.write(data);self.wfile.flush()
  except OSError:return
  self.server.journal.record(key,start,time.monotonic())
 def miss(self):
  self.send_response(404);self.send_header("Content-Length","0");self.end_headers()

@contextmanager
def fixture():
 with ThreadingHTTPServer(("127.0.0.1",0),Fixture) as s:
  s.journal=Journal();t=threading.Thread(target=s.serve_forever,kwargs={"poll_interval":.04},daemon=True);t.start()
  try:yield "http://127.0.0.1:"+str(s.server_port),s.journal
  finally:s.shutdown();t.join(1);check(not t.is_alive(),"A05_HISTORY_FIXTURE_CLEANUP")

def flow(d,origin,j,report,*,deadline,clock=time.monotonic):
 """Only eventual stock adapter may operate on real Android. No fallback tap or DB injection."""
 check(type(deadline) is float and 610<=deadline-clock()<=1120 and d.verified_owned() is True,
       "A05_HISTORY_RUNNER_SCOPE")
 cut=deadline-50.
 def bounded(seconds):
  check(0<seconds and clock()+seconds<=cut,"A05_HISTORY_ACTIVE_CUT")
 def ph(i):bounded(.01);report(PHASES[i])
 def stable(mode):
  a,b=d.history_pair(mode)
  check(G["stable"](a,b) and b.at<=clock()+.05,"A05_HISTORY_OWNER_OR_SHAPE")
  return a,b
 for key in ("C","B","A"):
  bounded(45.)
  start=clock(); evidence=d.save_source(NAMES[key],origin+PATHS[key])
  check(type(evidence) is tuple and len(evidence)==2 and evidence[0]==NAMES[key]
        and start<=evidence[1]<=clock() and j.own(start,evidence[1],key),"A05_HISTORY_SOURCE_NOT_SEEDED")
 bounded(160.)
 ph(0);a0,b0=stable("before")
 check(j.quiet(b0.at,clock()),"A05_HISTORY_UNEXPECTED_CONFIG_REQUEST")
 key=G["first"](a0,b0)
 if key=="DPAD_UP":
  d.key(b0,"DPAD_UP");a0,b0=stable("before")
  check(G["first"](a0,b0)=="DPAD_RIGHT","A05_HISTORY_TARGET_FOCUS")
 else:check(key=="DPAD_RIGHT","A05_HISTORY_TARGET_FOCUS")
 d.key(b0,"DPAD_RIGHT");a,b=stable("before")
 check(G["confirmed_delete"](b0,a,b)=="DPAD_CENTER","A05_HISTORY_DELETE_NOT_OWNED")
 mutation=clock();d.key(b,"DPAD_CENTER")
 a1,b1=stable("after")
 check(G["after"](b,a1,b1) and j.quiet(mutation,b1.at),"A05_HISTORY_SURVIVOR_NOT_WITNESSED")
 ph(1)
 bounded(115.)
 check(d.leave_history(b1,NAMES["A"]) is True,"A05_HISTORY_DID_NOT_RETURN_NORMALLY")
 restart=clock()
 out=d.cold_home(NAMES["A"])
 check(type(out) is tuple and len(out)==3 and G["PID"].fullmatch(out[0]) and
       out[0]!=b1.pid and out[1]==NAMES["A"] and restart<=out[2]<=clock() and j.own(restart,out[2],"A",config_required=False),
       "A05_HISTORY_COLD_SOURCE_SCOPE")
 a2,b2=stable("after")
 check(b2.pid==out[0] and restart<=a2.at and a2.window!=b1.window,"A05_HISTORY_COLD_SURVIVOR")
 check(d.leave_history(b2,NAMES["A"]) is True and j.quiet(out[2],clock()),"A05_HISTORY_COLD_EXIT_UNWITNESSED")
 ph(2)
 return True
