"""Private normal HTTPS synthetic fixture for certificate acceptance checks.

No test can count an empty connection, plain HTTP, reset, timeout, or partial
response as successful certificate rejection. Nothing except finite counts
leaves this library. Secrets, real hosts, and product trust settings are absent.
"""
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import re
import socket
import ssl
from threading import Lock, Thread

ASSET="/atlas-593-tls.mp4"
CERT_REFUSALS=frozenset({"TLSV1_ALERT_UNKNOWN_CA","SSLV3_ALERT_BAD_CERTIFICATE",
    "SSLV3_ALERT_CERTIFICATE_UNKNOWN","SSLV3_ALERT_CERTIFICATE_EXPIRED",
    "TLSV1_ALERT_CERTIFICATE_REQUIRED"})
HELLO_OTHER=frozenset({"HTTP_REQUEST","WRONG_VERSION_NUMBER","UNKNOWN_PROTOCOL",
                       "UNEXPECTED_EOF_WHILE_READING","PEER_DID_NOT_RETURN_A_CERTIFICATE"})
# 'certificate required' concerns the opposite endpoint in some stacks; never
# accept it as ordinary server-trust rejection by this client.
PEER_REJECTS_SERVER=CERT_REFUSALS-{"TLSV1_ALERT_CERTIFICATE_REQUIRED"}

@dataclass(frozen=True)
class Counts:
    offered:int
    cert_refused:int
    tls_ready:int
    application:int
    completed:int
    other:int
    contamination:bool

class Audit:
    def __init__(self):
        self.lock=Lock();self.reset()
    def reset(self):
        self.offered=self.cert_refused=self.tls_ready=self.application=self.completed=self.other=0
        self.contamination=False;self.armed=False
    def arm(self):
        with self.lock:
            if self.armed or self.contamination or self.offered:raise ValueError("N02_DIRTY_OR_REPEAT")
            self.armed=True
    def event(self,k):
        with self.lock:
            if not self.armed:self.contamination=True
            if k not in ("offered","cert_refused","tls_ready","application","completed","other"):
                raise ValueError("N02_EVENT_SCOPE")
            setattr(self,k,getattr(self,k)+1)
    def read(self):
        with self.lock:
            return Counts(self.offered,self.cert_refused,self.tls_ready,self.application,
                          self.completed,self.other,self.contamination)
    def observed_cert_rejection(self):
        s=self.read()
        return 0<s.cert_refused<=s.offered<=32 and s.tls_ready==s.application==s.completed==s.other==0 and not s.contamination
    def observed_https_body(self):
        s=self.read()
        return (0<s.completed<=s.application<=s.tls_ready<=s.offered<=32 and
                s.cert_refused==s.other==0 and not s.contamination)

class Handler(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.0"
    def log_message(self,*_):pass
    def do_HEAD(self):self.serve(False)
    def do_GET(self):self.serve(True)
    def do_POST(self):self.serve(False,unexpected=True)
    def serve(self,body,unexpected=False):
        a=self.server.audit
        a.event("application")
        if unexpected or self.path!=ASSET or self.headers.get("Range") is not None:
            self.send_error(404)
            return
        data=self.server.media
        self.send_response(200)
        self.send_header("Content-Type","video/mp4")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        if body:
            try:self.wfile.write(data);self.wfile.flush()
            except (TimeoutError,BrokenPipeError,ConnectionResetError):return
            a.event("completed")

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,context,media):
        self.context,self.media,self.audit=context,media,Audit()
        super().__init__(("127.0.0.1",0),Handler)
    def get_request(self):
        raw,addr=self.socket.accept()
        self.audit.event("offered")
        raw.settimeout(2)
        try:
            tls=self.context.wrap_socket(raw,server_side=True)
        except (ssl.SSLError,TimeoutError,ConnectionError,OSError) as e:
            self.audit.event("cert_refused" if isinstance(e,ssl.SSLError) and
                             e.reason in PEER_REJECTS_SERVER else "other")
            raw.close()
            raise OSError("N02_TLS_DID_NOT_COMPLETE") from None
        self.audit.event("tls_ready")
        tls.settimeout(3)
        return tls,addr
    def handle_error(self,*_):pass

@contextmanager
def serve(cert,key,data,*,size,digest):
    if (type(data) is not bytes or len(data)!=size or not 300<=size<=1_048_576 or
        data[4:8]!=b"ftyp" or not re.fullmatch("[0-9a-f]{64}",digest) or hashlib.sha256(data).hexdigest()!=digest):
        raise ValueError("N02_FIXED_MEDIA_IDENTITY")
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert,key)
    with Server(ctx,data) as server:
        worker=Thread(target=server.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        try:
            yield f"https://127.0.0.1:{server.server_port}"+ASSET,server.audit
        finally:
            server.shutdown();worker.join(3)
            if worker.is_alive():raise ValueError("N02_PRIVATE_LISTENER_REMAINS")
