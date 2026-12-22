"""Only a generated owned zero-secret playlist, programme JSON and two fixed media objects."""
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import math
import re
import threading
import time

HOLD_MIN=15.
HOLD_MAX=125.
MAX_SPANS=128
RANGE=re.compile(r"bytes=([0-9]{1,7})-([0-9]{0,7})")
NAMES=("Atlas One Current","Atlas One Next","Atlas Two Current","Atlas Two Next","Atlas One Retired")
STATION_IDS=("atlas-593-one","atlas-593-two")
LABELS=("Fixture0","Fixture1")

def programme_day(guest_epoch, offset_minutes):
    if (type(guest_epoch) is not int or not 1_577_836_800<=guest_epoch<2_524_608_000
        or type(offset_minutes) is not int or not -720<=offset_minutes<=840):
        raise ValueError("L06_SAME_CHANNEL_PROVIDER_DAY_SCOPE")
    zone=timezone(timedelta(minutes=offset_minutes))
    exact=datetime.fromtimestamp(guest_epoch,zone)
    midnight=exact.replace(hour=0,minute=0,second=0,microsecond=0)
    tomorrow=midnight+timedelta(days=1)
    if (tomorrow-exact).total_seconds()<1200:
        raise ValueError("L06_SAME_CHANNEL_PROVIDER_TRANSITION_NOT_RUN")
    floor=exact.replace(second=0,microsecond=0)
    left=max(midnight,floor-timedelta(minutes=25))
    mid=min(floor+timedelta(minutes=55),tomorrow-timedelta(minutes=8))
    right=min(mid+timedelta(minutes=25),tomorrow-timedelta(minutes=1))
    if not left<=exact<mid<right:raise ValueError("L06_SAME_CHANNEL_PROVIDER_DAY_SCOPE")
    return (exact.date().isoformat(),*(d.strftime("%H:%M") for d in (left,mid,right)))

class Ledger:
    def __init__(self,nonce,station_assets,day_parts,*,evidence,engine,
                 deadline,clock=time.monotonic):
        if (type(nonce) is not str or not re.fullmatch(r"[a-f0-9]{16}",nonce)
            or type(station_assets) is not tuple or len(station_assets)!=2 or station_assets[0]==station_assets[1]
            or any(type(b) is not bytes or b[4:8]!=b"ftyp" or not 48<=len(b)<=6*1024*1024 for b in station_assets)
            or type(day_parts) is not tuple or len(day_parts)!=4
            or type(day_parts[0]) is not str or not re.fullmatch(r"20[2-9][0-9]-[0-1][0-9]-[0-3][0-9]",day_parts[0])
            or any(type(x) is not str or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",x) for x in day_parts[1:])
            or not day_parts[1]<day_parts[2]<day_parts[3] or type(deadline) is not float or not math.isfinite(deadline)
            or not HOLD_MIN<deadline-clock()<=240.):
            raise ValueError("L06_SAME_CHANNEL_LOOPBACK_FIXTURE_SCOPE")
        self.nonce,self.assets,self.clock,self.deadline=nonce,station_assets,clock,deadline
        self.E,self.M=evidence,engine
        self.lock=threading.Lock();self.release=threading.Event()
        self.hold=None;self.opened={};self.closed=[];self.spans=[];self.catalogue=[]
        self.failed=False
        self.prefix="/atlas-import-"+nonce
        self.m3u=self.prefix+"/atlas.m3u"
        self.media=(self.prefix+"/a.mp4",self.prefix+"/b.mp4")
        self.epg_paths=tuple(self.prefix+"/day/"+sid+"/"+day_parts[0] for sid in STATION_IDS)
        self.guide_data={
            ("A_GUIDE",1):self.json_guide((NAMES[4],NAMES[1]),day_parts),
            ("A_GUIDE",2):self.json_guide(NAMES[:2],day_parts),
            ("B_GUIDE",1):self.json_guide(NAMES[2:4],day_parts)}
    @staticmethod
    def json_guide(names,day_parts):
        day,left,mid,right=day_parts
        terms=tuple({"title":n,"start":a,"end":b} for n,a,b in zip(names,(left,mid),(mid,right),strict=True))
        return json.dumps({"date":day,"epg_data":terms},separators=(",",":")).encode()
    def routes(self,origin):
        m3u=f'#EXTM3U tvg-url="{origin}{self.prefix}/day/{{id}}/{{date}}"\n'
        for i,sid in enumerate(STATION_IDS):
            m3u+=f'#EXTINF:-1 tvg-id="{sid}" tvg-name="{LABELS[i]}" group-title="Atlas",{LABELS[i]}\n{origin}{self.media[i]}\n'
        return {self.m3u:(m3u.encode(),"audio/x-mpegurl"),
                **{p:(b,"video/mp4") for p,b in zip(self.media,self.assets,strict=True)}}
    def bind_guide(self,path,start):
        with self.lock:
            kind="A_GUIDE" if path==self.epg_paths[0] else "B_GUIDE"
            ord=self.opened.get(kind,0)+1
            self.opened[kind]=ord
            if (kind,ord) not in self.guide_data:
                self.failed=True;return None
            if (kind,ord)==("A_GUIDE",1):self.hold=start
            return kind,ord
    def finish_guide(self,k,start,end,data,count):
        with self.lock:
            self.closed.append(self.E["Transfer"](*k,start,end,"COMPLETE" if count==len(data) else "DISCONNECTED",
                                                  count,len(data)))
    def add_span(self,path,start,end,lo,hi,total):
        with self.lock:
            if len(self.spans)>=MAX_SPANS:self.failed=True;return
            self.spans.append(self.M["WholeBody"](path,start,end,lo,hi,total))
    def add_catalogue(self,start,end):
        with self.lock:
            if len(self.catalogue)>=3:self.failed=True;return
            self.catalogue.append((start,end))
    def m3u_ready(self,after):
        with self.lock:
            return not self.failed and sum(after<a<b<=self.clock() for a,b in self.catalogue)==1
    def old_pending(self):
        with self.lock:
            return not self.failed and self.hold is not None and not self.release.is_set() and self.clock()<self.deadline
    def no_b_or_returned_a(self):
        with self.lock:
            return not self.failed and self.opened=={"A_GUIDE":1} and not any(x.path==self.media[1] for x in self.spans)
    def release_old(self):
        with self.lock:
            if (self.failed or self.hold is None or self.release.is_set() or
                {(x.route,x.ordinal) for x in self.closed if x.outcome=="COMPLETE"}!={("A_GUIDE",2),("B_GUIDE",1)}
                or self.clock()>=self.deadline):return False
            self.release.set();return True
    def old_outcome(self):
        with self.lock:
            return next((x for x in self.closed if (x.route,x.ordinal)==("A_GUIDE",1)),None) if not self.failed else None
    def guides(self):
        with self.lock:return tuple(self.closed) if not self.failed else ()
    def ranges(self):
        with self.lock:return tuple(self.spans) if not self.failed else ()
    def full(self,phase,cut):
        if phase in ("A_MEDIA_1","A_MEDIA_2","B_MEDIA_1"):
            i=1 if phase=="B_MEDIA_1" else 0
            return self.M["complete_cold_body"](self.ranges(),self.media[i],cut,self.clock(),len(self.assets[i]))
        if phase not in ("B_GUIDE_1","A_GUIDE_2"):return False
        return sum(x.route==phase[:7] and x.ordinal==int(phase[-1]) and x.outcome=="COMPLETE"
                   and cut<x.started<x.ended<self.clock() for x in self.guides())==1

@contextmanager
def only_loopback(ledger):
    class Http(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(4.)
            super().setup()
        def log_message(self,*args):pass
        def do_HEAD(self):self.reply(False)
        def do_GET(self):self.reply(True)
        def reply(self,get):
            start=ledger.clock()
            if start>=ledger.deadline:self.send_error(410);return
            known=ordinary.get(self.path)
            if known is None and self.path not in ledger.epg_paths:self.send_error(404);return
            spans=self.headers.get_all("Range",[])
            if spans and (len(spans)!=1 or self.path not in ledger.media or not RANGE.fullmatch(spans[0])):
                self.send_error(416);return
            guide=None
            if known is None:
                if not get:self.send_error(405);return
                guide=ledger.bind_guide(self.path,start)
                if guide is None:self.send_error(409);return
                if guide==("A_GUIDE",1) and (not ledger.release.wait(min(HOLD_MAX,max(0.,ledger.deadline-ledger.clock()))) or ledger.clock()>=ledger.deadline):
                    self.send_error(504);return
                data,mime=ledger.guide_data[guide],"application/json"
            else:data,mime=known
            lo,hi=0,len(data)
            if spans:
                m=RANGE.fullmatch(spans[0]);lo=int(m[1]);hi=min(hi,int(m[2])+1) if m[2] else hi
                if lo>=hi:self.send_error(416);return
            n=0
            try:
                self.send_response(206 if spans else 200);self.send_header("Content-Type",mime)
                self.send_header("Content-Length",str(hi-lo));self.send_header("Cache-Control","no-store")
                if spans:self.send_header("Content-Range",f"bytes {lo}-{hi-1}/{len(data)}")
                self.end_headers()
                if get:
                    n=self.wfile.write(data[lo:hi]);self.wfile.flush()
            except (OSError,TimeoutError):pass
            finish=ledger.clock()
            if not get or finish>=ledger.deadline:return
            if guide is not None:ledger.finish_guide(guide,start,finish,data,n)
            elif n==hi-lo:
                if self.path in ledger.media:ledger.add_span(self.path,start,finish,lo,hi,len(data))
                else:ledger.add_catalogue(start,finish)
    with ThreadingHTTPServer(("127.0.0.1",0),Http) as svc:
        origin=f"http://127.0.0.1:{svc.server_port}"
        ordinary=ledger.routes(origin)
        thread=threading.Thread(target=svc.serve_forever,daemon=True);thread.start()
        try:yield origin,svc.server_port
        finally:
            ledger.release.set()
            svc.shutdown();thread.join(2.)
            if thread.is_alive():raise ValueError("L06_SAME_CHANNEL_LEDGER_SHUTDOWN")
