"""Owned two-episode ordinary VOD comment fixture. No external provider."""
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler
from threading import Event,Lock
from urllib.parse import quote
import json
import re
import xml.etree.ElementTree as ET

CANDIDATES=("Atlas Episode One","Atlas Episode Two")
TITLE="Atlas Series 593"
COLORS=0xFF0000,0x00FF00
LABELS="ATLAS OLD A","ATLAS NEW B"
XML=("/atlas-comments-1.xml","/atlas-comments-2.xml")
TIMED_ROWS=((12000,16),(17000,36),(22000,56))
TIMED_LABELS="ATLAS OLD 593 CUE","ATLAS NEW 593 CUE"
ORIGIN=re.compile(r"http://127[.]0[.]0[.]1:([1-9][0-9]{3,4})\Z")


def wire(value):
    return json.dumps(value,separators=(",",":"),ensure_ascii=True).encode("ascii")


def comments(index,*,timed=False):
    if type(index) is not int or index not in (0,1):
        raise ValueError("COMMENT_AUTHOR_SCOPE")
    root=ET.Element("i")
    # Fixed top screen comment, distinct color; no text or media exported from
    # the emulator. Render proof must later independently bracket visible time.
    rows=TIMED_ROWS if timed is True else ((3500,25),)
    for sequence,(at,size) in enumerate(rows,1):
        row=ET.SubElement(root,"d",p=f"{at/1000:g},5,{size},{COLORS[index]},0,0,A593,{sequence}")
        row.text=(TIMED_LABELS if timed is True else LABELS)[index]
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


@dataclass(frozen=True)
class Reply:
    episode:int
    kind:str
    content_type:str
    body:bytes


class Catalogue:
    def __init__(self,origin,*,timed=False):
        match=ORIGIN.fullmatch(origin)
        if match is None or not 1024<=int(match[1])<=65535:
            raise ValueError("COMMENT_LOOPBACK_ONLY")
        self.origin=origin
        self.timed=timed is True
        self.lookup=tuple("/atlas-comments/"+quote(TITLE,safe="")+"/"+quote(ep,safe="") for ep in CANDIDATES)

    def config(self,raw):
        # Only the matching, owned fixture's provider. Do not decorate an
        # arbitrary existing site or introduce user-configured service URLs.
        payload=json.loads(raw)
        entries=payload.get("sites",[])
        if (list(payload)!=["sites"] or len(entries)!=1 or entries[0].get("key")!="atlas593" or
            entries[0].get("type")!=1 or entries[0].get("api")!=self.origin+"/atlas-api.json"):
            raise ValueError("COMMENT_WRONG_CATALOGUE")
        payload["danmaku"]=self.origin+"/atlas-comments/{name}/{episode}"
        return wire(payload)

    def route(self,path):
        for i in range(2):
            if path==self.lookup[i]:
                return Reply(i,"lookup","application/json",wire([{"name":LABELS[i],"url":self.origin+XML[i]}]))
            if path==XML[i]:
                return Reply(i,"xml","text/xml",comments(i,timed=self.timed))
        return None


class Script:
    def __init__(self):
        self.lock=Lock()
        self.release=Event()
        self.held=Event()
        self.first=False
        self.next=False
        self.ack=False
        self.complete_new=False
        self.complete_lookup=False
        self.stale=False
        self.old_body=False
        self.early=False

    def begin(self,r):
        with self.lock:
            if r.episode==0 and r.kind=="lookup":
                if self.first or self.next:
                    return False
                self.first=True
                self.held.set()
                return True
            if r.episode==0:
                # Still serve the synthetic body so a real wrong-owner read
                # is observable, but never classify its presence as a pass.
                self.stale=True
            if r.episode==1 and not self.next:
                self.early=True
                return False
            return True

    def arm_next(self,*,first_playing,exact_episode_focused):
        with self.lock:
            if (not self.first or self.next or self.release.is_set() or self.early or
                    first_playing is not True or exact_episode_focused is not True):
                return False
            self.next=True
            return True

    def key_result(self, dispatched):
        with self.lock:
            if self.next and dispatched is True and not self.ack:
                self.ack=True
                return True
            if self.next:
                self.early=True
            return False

    def body_sent(self,r):
        with self.lock:
            if r.episode==0 and r.kind=="xml" and self.stale:
                self.old_body=True
            if self.next and r.episode==1 and r.kind=="lookup":
                self.complete_lookup=True
            if self.next and r.episode==1 and r.kind=="xml" and self.complete_lookup:
                self.complete_new=True

    def new_wire_ready(self):
        with self.lock:
            return self.complete_lookup and self.complete_new and not self.stale

    def wire_snapshot(self):
        with self.lock:
            if self.old_body:return "P09_WIRE_OLD_XML_COMPLETED"
            if self.stale:return "P09_WIRE_OLD_XML_REQUESTED"
            return "P09_WIRE_NO_OLD_XML_AT_SAMPLE"

    def prove(self,*,second_episode_advancing,owned_new_overlay,stale_old_absent,normal_stop):
        with self.lock:
            return (self.next and self.ack and self.complete_lookup and self.complete_new and
                    self.release.is_set() and not self.stale and not self.early and
                    all(v is True for v in (second_episode_advancing,owned_new_overlay,stale_old_absent,normal_stop)))


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass

    def do_GET(self):
        catalog,script=self.server.catalog,self.server.script
        r=catalog.route(self.path)
        if r is None:
            self.send_error(404);return
        if not script.begin(r):
            self.send_error(409);return
        if r.episode==0 and r.kind=="lookup" and not script.release.wait(18):
            self.send_error(408);return
        self.send_response(200)
        self.send_header("Content-Type",r.content_type)
        self.send_header("Content-Length",str(len(r.body)))
        self.end_headers()
        try:
            self.wfile.write(r.body);self.wfile.flush()
        except (ConnectionResetError,BrokenPipeError):
            return
        script.body_sent(r)
