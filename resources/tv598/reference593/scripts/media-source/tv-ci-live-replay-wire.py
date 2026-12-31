"""Fixed, ordinary loopback TV replay fixture and request chronology.

The probe uses no active app or external sources. The downstream test still
needs exact stock LiveActivity ownership, programme focus and playback proof.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import http.server
import re
import threading
import xml.etree.ElementTree as ET

FEED="/live.m3u"
GUIDE="/atlas-replay.xml"
LIVE="/atlas-live.mp4"
STATION="Fixture0"
AFTER="Atlas Replay Future"
PAST="Atlas Replay Past"
LOOPBACK=re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})\Z")
ALLOWED_RANGE=re.compile(r"bytes=(0|[1-9][0-9]{0,7})-((?:0|[1-9][0-9]{0,7})?)\Z")


@dataclass(frozen=True)
class Fixture:
    files: dict
    replay: str
    period: tuple


def fixture(origin, now, zone_minutes, live, replay):
    match=LOOPBACK.fullmatch(origin)
    if not match or int(match[1])>65535:
        raise ValueError("CATCHUP_LOOPBACK_ONLY")
    if (type(now) is not int or not 1_577_836_800<=now<=2_524_608_000 or
        type(zone_minutes) is not int or not -720<=zone_minutes<=840):
        raise ValueError("CATCHUP_ANDROID_CLOCK_REQUIRED")
    if (any(type(x) is not bytes or not 1000<=len(x)<=6*1024*1024 or x[4:8]!=b"ftyp" for x in (live,replay))
        or live==replay):
        raise ValueError("CATCHUP_DISTINCT_SYNTHETIC_MEDIA_REQUIRED")
    current=now//60*60
    start,end,next_start,next_end=current-3600,current-1200,current+1200,current+3000
    if (start+zone_minutes*60)//86400!=(next_end+zone_minutes*60)//86400:
        raise ValueError("CATCHUP_NEAR_PROVIDER_MIDNIGHT_NOT_RUN")
    path=f"/atlas-archive/{start}-{end}.mp4"
    template="/atlas-archive/{utc}-{utcend}.mp4"
    feed=(f'#EXTM3U x-tvg-url="{origin}{GUIDE}"\n'
          f'#EXTINF:-1 tvg-id="atlas-593-replay" tvg-name="{STATION}" group-title="Atlas" '
          f'catchup="default" catchup-source="{origin}{template}",{STATION}\n'
          f'{origin}{LIVE}\n')
    xml=ET.Element("tv")
    ch=ET.SubElement(xml,"channel",id="atlas-593-replay")
    ET.SubElement(ch,"display-name").text=STATION
    stamp=lambda n:datetime.fromtimestamp(n,timezone.utc).strftime("%Y%m%d%H%M%S +0000")
    for label,left,right in ((PAST,start,end),(AFTER,next_start,next_end)):
        row=ET.SubElement(xml,"programme",channel=ch.attrib["id"],start=stamp(left),stop=stamp(right))
        ET.SubElement(row,"title").text=label
    # No current row. On ordinary replay end the controller has no eligible
    # subsequent archive and should request its original live route again.
    return Fixture({FEED:feed.encode("ascii"),GUIDE:ET.tostring(xml,encoding="utf-8",xml_declaration=True),
                    LIVE:live,path:replay},path,(start,end))


class Wire:
    def __init__(self, asset):
        self.fixture=asset
        self.lock=threading.RLock()
        self.starts,self.completed=[],[]
        self.selection,self.return_cut=None,None
        self.valid=True

    def begin(self,path,start,end):
        with self.lock:
            if not self.valid or path not in self.fixture.files or not 0<=start<=end<len(self.fixture.files[path]):
                return None
            if len(self.starts)>=128:
                self.valid=False
                return None
            ticket=(len(self.starts),path,start,end)
            self.starts.append(ticket)
            return ticket

    def delivered(self,ticket):
        with self.lock:
            if (self.valid and ticket is not None and
                ticket in self.starts and ticket not in self.completed):
                self.completed.append(ticket)

    def media_initial(self):
        with self.lock:
            return (self.valid and any(x[1]==LIVE and x[2]==0 and x[3]>=999 for x in self.completed)
                    and all(any(x[1]==f and x[2]==0 and x[3]==len(self.fixture.files[f])-1 for x in self.completed)
                            for f in (FEED,GUIDE)))

    def arm_selection(self,*,focused_expected,owned_playing):
        with self.lock:
            if (not self.valid or self.selection is not None or focused_expected is not True or
                owned_playing is not True or not self.media_initial() or
                any(x[1]==self.fixture.replay for x in self.starts)):
                return False
            self.selection=len(self.starts)
            return True

    def replay_complete(self):
        with self.lock:
            return self.valid and self.selection is not None and any(
                x[0]>=self.selection and x[1]==self.fixture.replay and x[2]==0 and x[3]>=999
                for x in self.completed)

    def arm_automatic_return(self,*,owned_replay_advancing):
        with self.lock:
            if not self.replay_complete() or owned_replay_advancing is not True or self.return_cut is not None:
                return False
            self.return_cut=len(self.starts)
            return True

    def fresh_return(self):
        with self.lock:
            return self.valid and self.return_cut is not None and any(
                x[0]>=self.return_cut and x[1]==LIVE and x[2]==0 and x[3]>=999 for x in self.completed)

    def live_resumed(self,*,owned_live_advancing,normal_release):
        return owned_live_advancing is True and normal_release is True and self.fresh_return()


class ReplayHttp(http.server.BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass  # Never print a request path, headers or address.

    def do_HEAD(self):
        self.send(False)

    def do_GET(self):
        self.send(True)

    def send(self,body):
        wire=self.server.wire
        data=wire.fixture.files.get(self.path)
        if data is None:
            self.send_error(404)
            return
        prefix,suffix=0,len(data)-1
        want=self.headers.get_all("Range")
        if want:
            match=ALLOWED_RANGE.fullmatch(want[0]) if len(want)==1 else None
            if match is None or self.path in (FEED,GUIDE):
                self.send_error(416);return
            prefix=int(match[1]);suffix=min(suffix,int(match[2])) if match[2] else suffix
            if not 0<=prefix<=suffix:
                self.send_error(416);return
        ticket=wire.begin(self.path,prefix,suffix) if body else None
        if body and ticket is None:
            self.send_error(503);return
        self.send_response(206 if want else 200)
        content={FEED:"application/vnd.apple.mpegurl",GUIDE:"application/xml"}.get(self.path,"video/mp4")
        self.send_header("Content-Type",content)
        self.send_header("Content-Length",str(suffix-prefix+1))
        if want:self.send_header("Content-Range",f"bytes {prefix}-{suffix}/{len(data)}")
        self.end_headers()
        if body:
            try:
                self.wfile.write(data[prefix:suffix+1])
                self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):
                return
            wire.delivered(ticket)
