"""Synthetic loopback input for L07 empty schedule, seek, and ordinary line switch."""
from dataclasses import dataclass
from datetime import datetime,timedelta,timezone
import http.server
import math
import re
import threading
import time
import xml.etree.ElementTree as ET

FEED="/live.m3u"
XML="/atlas-edge.xml"
A="/atlas-line-one.mp4"
B="/atlas-line-two.mp4"
PAST="Atlas Replay Past"
FUTURE="Atlas Replay Future"
RANGE=re.compile(r"bytes=(0|[1-9][0-9]{0,7})-((?:0|[1-9][0-9]{0,7})?)")
HOST=re.compile(r"http://127\.0\.0\.1:([1-9][0-9]{3,4})")

@dataclass(frozen=True)
class Fixture:
    data:dict
    archive:str|None
    zone:int
    start:int
    end:int

def require(ok,code):
    if not ok:raise ValueError(code)

def create(origin, now, offset, primary, backup, replay, *, empty):
    match=HOST.fullmatch(origin); require(bool(match) and int(match[1])<=65535,"L07_LOOPBACK")
    require(type(now) is int and 1_577_836_800<=now<2_524_608_000 and type(offset) is int and -720<=offset<=840
            and type(empty) is bool,"L07_GUEST_CLOCK")
    clips=(primary,backup,replay)
    require(all(type(x) is bytes and 1000<=len(x)<=1048576 and x[4:8]==b"ftyp" for x in clips) and len(set(clips))==3,
            "L07_DISTINCT_SYNTHETIC_CLIPS")
    t=now//60*60
    zone=offset*60
    opening=((now+zone)//86400)*86400-zone
    closing=opening+86400
    end=t-180
    start=max(opening,end-1440)
    future=t+420
    last=min(closing-60,future+1260)
    # Keep the two guide rows in the device's local date; do not change
    # its clock or place the later programme close to becoming current.
    require(empty or (opening<=start<=end-120<now<future<=last-120<closing),
            "L07_NEAR_GUEST_MIDNIGHT_NOT_RUN")
    xml=ET.Element("tv"); ch=ET.SubElement(xml,"channel",id="atlas-593-edge")
    ET.SubElement(ch,"display-name").text="Fixture0"
    data={XML:None,A:primary,B:backup}
    archive=None
    if not empty:
        # Provider wire zones differ from Android's day zone. Catchup URL
        # expands absolute epoch seconds and explicit UTC-formatted tokens.
        zone_wires=(timezone(timedelta(minutes=765)),timezone(timedelta(minutes=-210)))
        for i,(label,lo,hi) in enumerate(((PAST,start,end),(FUTURE,future,last))):
            stamp=lambda val,j:datetime.fromtimestamp(val,zone_wires[j]).strftime("%Y%m%d%H%M%S %z")
            row=ET.SubElement(xml,"programme",channel=ch.attrib["id"],start=stamp(lo,i),stop=stamp(hi,1-i))
            ET.SubElement(row,"title").text=label
        token=datetime.fromtimestamp(start,timezone.utc).strftime("%Y%m%d%H%M%S")
        archive=f"{A}?s={start}&e={end}&fmt={token}"
        data[archive]=replay
    data[XML]=ET.tostring(xml,encoding="utf-8",xml_declaration=True)
    # Same two visible labels accepted by the existing L04 normal line control.
    feed=(f'#EXTM3U x-tvg-url="{origin}{XML}"\n'
          '#EXTINF:-1 tvg-id="atlas-593-edge" tvg-chno="1" group-title="Atlas" '
          'catchup="append" catchup-source="?s={utc}&e={utcend}&fmt=${(b)yyyyMMddHHmmss|UTC}",Fixture0\n'
          f'{origin}{A}$Atlas Primary\n{origin}{B}$Atlas Alternate\n')
    data[FEED]=feed.encode("ascii")
    return Fixture(data,archive,offset,start,end)

@dataclass(frozen=True)
class Slice:
    serial:int
    path:str
    at:float
    first:int
    after:int

class Ledger:
    """Per-scope request and body records. Starting a Range isn't delivery."""
    def __init__(self,fixture,*,clock=time.monotonic):
        self.f=fixture
        self.clock=clock
        self.lock=threading.RLock()
        self.requests:list[Slice]=[]
        self.complete:set[Slice]=set()
        self.invalid_path=False

    def reject(self):
        with self.lock:self.invalid_path=True

    def live(self):
        with self.lock:return not self.invalid_path

    def begin(self,path,first,after):
        with self.lock:
            if path not in self.f.data or not 0<=first<after<=len(self.f.data[path]) or len(self.requests)>=100:return None
            row=Slice(len(self.requests),path,self.clock(),first,after)
            self.requests.append(row)
            return row

    def consumed(self,row):
        with self.lock:
            if row in self.requests:self.complete.add(row)

    def no_request(self,*paths):
        with self.lock:return not any(t.path in paths for t in self.requests)

    def fresh(self,path,cut):
        with self.lock:
            if (path not in self.f.data or type(cut) not in (int,float) or not math.isfinite(cut)):
                return False
            rows=[t for t in self.requests if t.path==path]
            # Never combine a previous visited path’s body with a later key.
            if not rows or any(row.at<cut for row in rows):return False
            at=0
            for start,end in sorted((t.first,t.after) for t in self.complete if t.path==path and t.at>=cut):
                if start>at:return False
                at=max(at,end)
            return at==len(self.f.data[path])

    def __contains__(self,path):  # only used as completed playlist by existing selector
        return path==FEED and self.fresh(FEED,0)

class HTTP(http.server.BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_HEAD(self):self.reply(False)
    def do_GET(self):self.reply(True)
    def reply(self,body):
        ledger=self.server.ledger
        data=ledger.f.data.get(self.path)
        if data is None:
            ledger.reject()  # finite evidence; an unexpected attempted URL is never printed
            self.send_error(404)
            return
        lo,hi=0,len(data)
        header=self.headers.get_all("Range")
        if header:
            r=RANGE.fullmatch(header[0]) if len(header)==1 else None
            if not r or self.path in (FEED,XML):self.send_error(416);return
            lo=int(r[1]);hi=min(hi,int(r[2])+1) if r[2] else hi
            if lo>=hi:self.send_error(416);return
        adm=ledger.begin(self.path,lo,hi) if body else None
        if body and adm is None:self.send_error(503);return
        self.send_response(206 if header else 200)
        ct="application/xml" if self.path==XML else "application/vnd.apple.mpegurl" if self.path==FEED else "video/mp4"
        self.send_header("Content-Type",ct);self.send_header("Content-Length",str(hi-lo))
        if header:self.send_header("Content-Range",f"bytes {lo}-{hi-1}/{len(data)}")
        self.end_headers()
        if adm is not None:
            try:self.wfile.write(data[lo:hi]);self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):return
            ledger.consumed(adm)
