"""Independent synthetic V09 tail: cold query is seed only, not a retry re-test."""
from contextlib import contextmanager
from dataclasses import dataclass,field
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl,urlsplit
import re,runpy,threading,time
BASE=Path(__file__).resolve().parent.parent
OLD=runpy.run_path(str(BASE/"v09-retry/journey.py"))
N,F=OLD["N"],OLD["F"]
TAG="V09_DETAIL_TAIL"
WIRE=("north","south","detail")
OUTPUT=("V09_TAIL_SOUTH_DETAIL_AND_SYNOPSIS","V09_TAIL_OWNED_AUTOPLAY","V09_TAIL_BACK_AND_RELEASE")
PLAYBACK_ONLY=("V09_FIRST_CLIP_ADMITTED_AND_ADVANCED","V09_FIRST_CLIP_BACK_AND_RELEASE")
CLIPS=("/v09-auto-1.mp4","/v09-auto-2.mp4","/v09-auto-3.mp4")
Q={"wd":OLD["Q"],"quick":"false","extend":""}
DETAIL={"ac":"detail","ids":F["SAME_ID"]}
MAX_MEDIA=1024*1024
DETAIL_HOLD_SECONDS=8.0
RANGE=re.compile(r"bytes=([0-9]{1,10})-([0-9]{0,10})")
need=F["need"]

@dataclass
class Ledger:
 lock:object=field(default_factory=threading.RLock)
 clock:object=time.monotonic
 start:dict=field(default_factory=dict)
 done:dict=field(default_factory=dict)
 media:list=field(default_factory=list)
 media_attempts:list=field(default_factory=list)
 seen_config:dict=field(default_factory=dict)
 fault:str|None=None
 selection:float|None=None
 hold_detail:bool=False
 observe:object=lambda message:None
 awake:object=field(default_factory=threading.Event)
 first_media:float|None=None
 release_at:float|None=None
 waiters:int=0
 closed:bool=False
 def enter_media_read(self,start):
  if not self.hold_detail:return True
  with self.lock:
   if self.closed or self.fault:return False
   if self.release_at is not None:
    return self.first_media is not None and self.first_media<=start and self.release_at<=self.clock()
   if self.first_media is None:
    self.first_media=start
    self.observe("V09_FIRST_CLIP_WAITING_FOR_OWNED_DETAILS")
   if self.waiters>=4:
    self.mark_fault("V09_TAIL_DETAIL_HELD_READS_BOUND");self.awake.set();return False
   self.waiters+=1
   wall=self.first_media+DETAIL_HOLD_SECONDS
  try:
   self.awake.wait(max(0.,wall-self.clock()))
   with self.lock:
    ok=(not self.closed and self.fault is None and self.release_at is not None
        and self.first_media<=start<=wall and self.release_at<=wall and self.clock()<=wall)
    if not ok and not self.closed:self.mark_fault("V09_TAIL_DETAIL_HELD_READ_EXPIRED")
    return ok
  finally:
   with self.lock:self.waiters-=1
 def waiting_first(self):
  with self.lock:
   if self.fault:raise ValueError(self.fault)
   return (self.hold_detail and not self.closed and self.first_media is not None and
           self.waiters>0 and self.release_at is None and not self.media and
           self.clock()<self.first_media+DETAIL_HOLD_SECONDS)
 def allow_first(self,first,last):
  with self.lock:
   now=self.clock()
   need(self.waiting_first() and self.ordered("detail",first,last) and
        last<=now<self.first_media+DETAIL_HOLD_SECONDS,"V09_TAIL_DETAIL_HELD_RELEASE_SCOPE")
   self.release_at=now
   self.awake.set()
 def retire(self):
  with self.lock:
   self.closed=True
   self.awake.set()
 def mark_fault(self,code):
  with self.lock:
   if self.fault is None:self.fault=code
 def arm(self):
  with self.lock:
   need(self.fault is None and self.selection is None and all(k in self.done for k in WIRE[:2]),
        "V09_TAIL_DETAIL_GATE")
   self.selection=self.clock()
 def acquire(self,kind,start):
  with self.lock:
   if kind in self.start:
    self.mark_fault("V09_TAIL_REPEATED_SOURCE_TRANSACTION");return False
   if kind=="detail" and (self.selection is None or start<self.selection):
    self.mark_fault("V09_TAIL_DETAIL_BEFORE_CONFIRM");return False
   self.start[kind]=start;return True
 def sent(self,kind):
  with self.lock:return kind in self.seen_config or kind in self.done
 def ordered(self,kind,first,last):
  with self.lock:
   if self.fault:raise ValueError(self.fault)
   keys=kind if isinstance(kind,tuple) else (kind,)
   minimum=self.selection if kind=="detail" else 0
   return (minimum is not None and 0.15<=last-first<=8.0 and
        all(minimum<=self.start.get(k,-1)<=self.done.get(k,-1)<=first for k in keys))
 def fully_playable(self,total,after):
  with self.lock:
   if self.fault:raise ValueError(self.fault)
   if "detail" not in self.done or after<self.done["detail"]:return False
   current=0
   for lo,hi,start,end in sorted(self.media):
    if self.done["detail"]<=start<=end<=after and lo<=current:current=max(current,hi+1)
   return current==total

class Server(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def output(self,code,body,mime="application/json",*,headers=None,head=False):
  try:
   self.send_response(code);self.send_header("Content-Type",mime)
   self.send_header("Content-Length",str(len(body)));self.send_header("Cache-Control","no-store")
   for k,v in (headers or {}).items():self.send_header(k,v)
   self.end_headers()
   if not head:self.wfile.write(body);self.wfile.flush()
   return True
  except OSError:return False
 def do_GET(self):self.route()
 def do_HEAD(self):self.route(head=True)
 def route(self,head=False):
  j=self.server.j;start=j.clock();u=urlsplit(self.path)
  if len(self.path)>265 or self.path.startswith("//") or u.scheme or u.netloc or u.fragment:return self.output(404,b"")
  try:fields=parse_qsl(u.query,strict_parsing=True,keep_blank_values=True,max_num_fields=4)
  except ValueError:return self.output(404,b"")
  q=dict(fields)
  if len(q)!=len(fields):return self.output(404,b"")
  base="http://127.0.0.1:"+str(self.server.server_port)
  if u.path in CLIPS and not q:
   slot=CLIPS.index(u.path)
   # Only the first declared episode is intentionally played by this lane.
   # Known other episode paths are finite, uncounted; never return the first clip for them.
   with j.lock:
    if len(j.media_attempts)>=32:
     j.mark_fault("V09_TAIL_MEDIA_REQUEST_BOUND");return self.output(409,b"")
    j.media_attempts.append(start)
    if slot!=0:return self.output(404,b"")
    if "detail" not in j.done or start<j.done["detail"]:
     j.mark_fault("V09_TAIL_MEDIA_BEFORE_DETAIL_COMPLETE");return self.output(409,b"")
   self.clip(j,start,head)
   return
  if head:return self.output(405,b"")
  if u.path=="/v09-poster.png" and not q:return self.output(200,self.server.poster,"image/png")
  if u.path==F["CONFIG"] and not q:
   out={"sites":[{"key":F["SITE_KEYS"][i],"name":s,"api":base+"/v09/"+str(i),"type":1,
      "searchable":1,"quickSearch":0,"changeable":0} for i,s in enumerate(F["SITES"])]}
   with j.lock:
    if self.output(200,F["bytes_of"](out)):j.seen_config["config"]=j.clock()
   return
  if u.path not in ("/v09/0","/v09/1"):return self.output(404,b"")
  i=int(u.path[-1]); kind=WIRE[i]
  if not q:
   out={"class":[{"type_id":"1","type_name":"V09 Tail synthetic"}],**F["rows"]()}
   with j.lock:
    if self.output(200,F["bytes_of"](out)):j.seen_config["home"]=j.clock()
   return
  if q==Q:
   out=F["rows"](F["card"](base,F["SAME_TITLE"],i))
  elif q==DETAIL and i==1:
   kind="detail"
   card=F["card"](base,F["SAME_TITLE"],i,kind="south")
   episodes=F["DETAILS"]["south"][2]
   need(len(episodes)==len(CLIPS),"V09_TAIL_FIXTURE_EPISODE_SCOPE")
   card.update(vod_actor=OLD["ACTOR"],vod_director=OLD["DIRECTOR"],
       vod_play_url="#".join(s+"$"+base+p for s,p in zip(episodes,CLIPS)))
   out=F["rows"](card)
  else:
   j.mark_fault("V09_TAIL_UNEXPECTED_PROVIDER_QUERY");return self.output(404,b"")
  with j.lock:
   if not j.acquire(kind,start):return self.output(409,b"")
   # The authored JSON is tiny. End marker and visibility to the subsequent
   # browser/media connection share the mutex, avoiding a host-thread race.
   if self.output(200,F["bytes_of"](out)):j.done[kind]=j.clock()
   else:j.mark_fault("V09_TAIL_PROVIDER_BODY_INCOMPLETE")
 def clip(self,j,start,head):
  m=self.server.mp4; lo,hi=0,len(m)-1; code=200
  headers={"Accept-Ranges":"bytes"}
  fields=self.headers.get_all("Range") or []
  if fields:
   f=RANGE.fullmatch(fields[0]) if len(fields)==1 else None
   if f is None:return self.output(416,b"")
   lo=int(f[1]);hi=int(f[2]) if f[2] else hi
   if not 0<=lo<=hi<len(m):return self.output(416,b"")
   code=206;headers["Content-Range"]=f"bytes {lo}-{hi}/{len(m)}"
  # The optional stock details route uses only this authored local first
  # episode. Neither HEAD nor malformed Range may release an actual body.
  if not head and not j.enter_media_read(start):return self.output(503,b"")
  if self.output(code,m[lo:hi+1],"video/mp4",headers=headers,head=head) and not head:
   with j.lock:
    if len(j.media)>=24:j.mark_fault("V09_TAIL_MEDIA_REQUEST_BOUND")
    else:j.media.append((lo,hi,start,j.clock()))

@contextmanager
def fixture(poster,mp4,*,hold_detail=False,observe=lambda message:None):
 need(type(hold_detail) is bool and callable(observe) and type(poster) is type(mp4) is bytes and poster.startswith(b"\x89PNG\r\n\x1a\n") and len(poster)<=4096
      and 1024<=len(mp4)<=MAX_MEDIA and mp4[4:8]==b"ftyp","V09_TAIL_FIXED_FIXTURE")
 with ThreadingHTTPServer(("127.0.0.1",0),Server) as s:
  s.j=Ledger(hold_detail=hold_detail,observe=observe);s.poster=poster;s.mp4=mp4
  t=threading.Thread(target=s.serve_forever,kwargs={"poll_interval":.05},daemon=True);t.start()
  try:yield "http://127.0.0.1:"+str(s.server_port),s.j
  finally:s.j.retire();s.shutdown();t.join(1);need(not t.is_alive(),"V09_TAIL_SERVER_CLEANUP")

def select_owned_video(d,j):
 """Prepare only the known same-name South card using the real search and remote path."""
 d.home_search(j)
 search=d.until(lambda:(x[1] if (x:=d.token()) and x[0]=="SearchActivity" else None),"V09_TAIL_EDITOR")
 collect=d.query("",OLD["Q"])
 need(collect!=search,"V09_TAIL_COLLECT_WINDOW")
 d.until(lambda:all(j.sent(k) for k in WIRE[:2]),"V09_TAIL_SEED_DID_NOT_RETURN",8)
 a,b=d.pair(lambda:d.collect(OLD["Q"],F["SAME_TITLE"]),win=collect,stage="SEED",
      data=tuple((s,F["SAME_TITLE"]) for s in F["SITES"]))
 need(j.ordered(WIRE[:2],a.at,b.at),"V09_TAIL_SEED_ORDER")
 real=d.key
 def owned_key(act,win,key):
  if key=="DPAD_CENTER":
   need((act,win)==("CollectActivity",collect),"V09_TAIL_SELECTION_OWNER")
   j.arm()
  return real(act,win,key)
 d.key=owned_key
 try:video=d.select_card(F["SITES"][1])
 finally:d.key=real
 need(video not in (search,collect) and j.selection is not None,"V09_TAIL_DETAIL_WINDOW")
 d.until(lambda:j.sent("detail"),"V09_TAIL_NO_FRESH_DETAIL",8)
 return search,collect,video

def finish_owned_video(d,j,search,collect,video,stopped):
 need(OLD["unfocus"](d,"VideoActivity",video,"CollectActivity","V09_TAIL_VIDEO_BACK")==collect,
      "V09_TAIL_COLLECT_WRONG_WINDOW")
 need(OLD["unfocus"](d,"CollectActivity",collect,"SearchActivity","V09_TAIL_COLLECT_BACK")==search,
      "V09_TAIL_EDITOR_WRONG_WINDOW")
 home=OLD["unfocus"](d,"SearchActivity",search,"HomeActivity","V09_TAIL_SEARCH_BACK")
 need(stopped(home) is True and j.fault is None,"V09_TAIL_EXIT_UNWITNESSED")
 return home

def trial(d,j,media_size,playback,stopped,emit,observe=lambda fact:None):
 """Adapter must independently pin installed package, clock publications and owned cleanup."""
 search,collect,video=select_owned_video(d,j)
 title,_,episodes=F["DETAILS"]["south"]
 a,b=d.pair(lambda:OLD["detail"](d),win=video,stage="DETAIL",
      data=(title,F["SITES"][1],OLD["ACTOR"],OLD["DIRECTOR"],episodes))
 need(j.ordered("detail",a.at,b.at),"V09_TAIL_DETAIL_ORDER")
 if j.hold_detail:
  need(d.until(j.waiting_first,"V09_TAIL_DETAIL_HELD_FIRST_REQUEST_UNWITNESSED",1.6) is True
       and d.token()==("VideoActivity",video),"V09_TAIL_DETAIL_HELD_OWNER_CHANGED")
  j.allow_first(a.at,b.at)
  observe("V09_SOUTH_DETAILS_OWNED_WHILE_FIRST_BODY_HELD")
 d.synopsis("south",video)
 emit(OUTPUT[0])
 # Must be real PLAYING independent of the transport ledger in the stock adapter.
 # Do not equate this return value with rendered frames or audible audio.
 d.until(lambda:j.fully_playable(media_size,time.monotonic()),"V09_TAIL_MEDIA_COVERAGE",15)
 need(playback(video,title,episodes[0]) is True,"V09_TAIL_NO_OWNED_FORWARDS_POSITION")
 emit(OUTPUT[1])
 # Preserve final phase for caller until device package, reverse & server are also clean.
 return finish_owned_video(d,j,search,collect,video,stopped)

def playback_only(d,j,media_size,playback,stopped,emit,*,now=time.monotonic):
 """Do not read VideoActivity's idle XML or claim its detail/synopsis in this journey."""
 need(type(media_size) is int and 8<=media_size<=MAX_MEDIA and j.hold_detail is False
      and callable(playback) and callable(stopped) and callable(emit),"V09_TAIL_ONLY_SCOPE")
 search,collect,video=select_owned_video(d,j)
 wanted=("VideoActivity",video)
 title,_,episodes=F["DETAILS"]["south"]
 def received():
  need(d.token()==wanted,"V09_TAIL_ONLY_WINDOW_CHANGED")
  return j.fully_playable(media_size,now())
 d.until(received,"V09_TAIL_MEDIA_COVERAGE",15)
 need(playback(video,title,episodes[0]) is True and received(),"V09_TAIL_NO_OWNED_FORWARDS_POSITION")
 emit(PLAYBACK_ONLY[0])
 return finish_owned_video(d,j,search,collect,video,stopped)
