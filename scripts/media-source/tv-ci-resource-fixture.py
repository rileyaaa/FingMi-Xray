"""Bounded loopback-only source for five distinct ordinary play openings."""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler
import re
from threading import Lock

PIN = "d49b776ad9ed2cfc77a7e2bc6145580063d1af09dba683bf8f0d35901187be4f"
PORTS = tuple("/atlas-stability-"+str(j)+".mp4" for j in range(5))
HEADER=re.compile(r"bytes=(\d{1,6})-(\d{0,6})")


class Clip:
    def __init__(self,data,delivery):
        if type(data) is not bytes or len(data)!=75489 or sha256(data).hexdigest()!=PIN:
            raise ValueError("N04_FIXTURE_BYTES_UNATTESTED")
        self.files={path:data for path in PORTS}
        self.delivery=delivery(self.files)
        self.lock=Lock()
        self.current=None
        self.next=0
        self.late_or_early=False

    def arm(self,j):
        with self.lock:
            if self.current is not None or type(j) is not int or j!=self.next or j>=len(PORTS) or self.late_or_early:
                return None
            self.current=PORTS[j]
            self.next+=1
            return self.current

    def get(self,path,body):
        with self.lock:
            if path not in self.files:return None
            if not body:return self.files[path] if path==self.current else None
            if path!=self.current:
                self.late_or_early=True
                return None
            return self.files[path]

    def sent(self,path,lo,hi):
        with self.lock:
            if self.current!=path:
                self.late_or_early=True
                return
            self.delivery.record(path,lo,hi)

    def witnessed(self,path):
        with self.lock:
            return not self.late_or_early and self.current==path and path in self.delivery.eligible("N04_FULL_BODY")
            # MediaDelivery's strict whole-file (not progressive MKV) signal.

    def quiet(self):
        with self.lock:
            return self.current is None and not self.late_or_early

    def close(self,path,ordinary_stopped):
        with self.lock:
            if (self.late_or_early or self.current!=path or ordinary_stopped is not True or
                    path not in self.delivery.eligible("N04_FULL_BODY")):
                return False
            self.current=None
            return True


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_HEAD(self):self.send(False)
    def do_GET(self):self.send(True)
    def send(self,body):
        clip=self.server.fixture
        if type(self.path) is not str or self.path not in clip.files:
            self.send_error(404)
            return
        headers=self.headers.get_all("Range",[])
        data=clip.get(self.path,body)
        if data is None:
            self.send_error(409)
            return
        low,high=0,len(data)-1
        if headers:
            m=HEADER.fullmatch(headers[0]) if len(headers)==1 else None
            if m is None or int(m[1])>min(high,int(m[2]) if m[2] else high):
                self.send_error(416)
                return
            low,high=int(m[1]),min(high,int(m[2]) if m[2] else high)
        self.send_response(206 if headers else 200)
        self.send_header("Content-Type","video/mp4")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Length",str(high-low+1))
        if headers:self.send_header("Content-Range",f"bytes {low}-{high}/{len(data)}")
        self.end_headers()
        if body:
            try:self.wfile.write(data[low:high+1]);self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError,TimeoutError):return
            clip.sent(self.path,low,high)
