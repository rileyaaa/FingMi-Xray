"""Known-profile synthetic HTTP only, an injectable extension of the V06 fixture."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Event,Thread
import json,runpy
L=runpy.run_path(str(Path(__file__).with_name("late.py")))
HEAD="X-Atlas-Profile"
MARK="south-ready"
SLOW="/north/late-headers.json"
PULSE_SECONDS=2.0
PULSE_BYTES=b" "*24  # never parseable as a JSON document

def safe_json(obj):return json.dumps(obj,separators=(",",":"),ensure_ascii=True).encode("ascii")

def one_header(value):
    return [{"host":"127.0.0.1","header":{HEAD:value}}]

class Scoped(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def setup(self):
        super().setup()
        self.connection.settimeout(3)
    def run_scoped(self):
        fixture=self.server.fixture
        spans=self.headers.get_all("Range",[])
        if len(spans)>1 or len(self.path)>256 or not self.path.startswith("/") or self.path.startswith("//"):
            return self.send_error(404)
        armed=self.server.armed.is_set()
        if self.path==SLOW and armed and not spans:
            body=safe_json(one_header("north-retired"))
            dest=200,"application/json",body,None,"A_OPTION"
        else:
            result=fixture.resolve(self.command,self.path,spans[0] if spans else None)
            if result is None:return self.send_error(404)
            p,n,body,kind,status,range_=result
            fact={("north","config"):"A_CONFIG",("north","home"):"A_HOME",("north","category"):"A_CATEGORY",
                  ("south","config"):"B_CONFIG",("south","home"):"B_HOME",("south","category"):"B_CATEGORY"}.get((p,n))
            if n=="config" and p in ("north","south"):
                doc=json.loads(body)
                if p=="north" and armed:doc["headers"]=fixture.origin+SLOW
                if p=="south":doc["headers"]=one_header(MARK)
                body=safe_json(doc)
            dest=status,kind,body,range_,fact if armed else None
        status,kind,body,range_,fact=dest
        ledger=self.server.ledger
        heard=ledger.begin(fact,b_header=self.headers.get_all(HEAD,[])==[MARK]) if fact else None
        if fact=="A_OPTION":
            # A slow legitimate JSON response can deliver harmless whitespace
            # without having published a single option. Total hold is 48 s;
            # the real App read-timeout and behavior are left untouched.
            done=False
            try:
                self.send_response(status)
                self.send_header("Content-Type",kind)
                self.send_header("Content-Length",str(len(PULSE_BYTES)+len(body)))
                self.send_header("Cache-Control","no-store")
                self.send_header("Connection","close")
                self.end_headers()
                n=0
                while n<len(PULSE_BYTES) and not ledger.resume.wait(PULSE_SECONDS):
                    self.wfile.write(PULSE_BYTES[n:n+1])
                    self.wfile.flush()
                    n+=1
                if n<len(PULSE_BYTES) and ledger.resume.is_set():
                    self.wfile.write(PULSE_BYTES[n:]+body)
                    self.wfile.flush()
                    done=True
            except (OSError,TimeoutError):pass
            finally:
                self.close_connection=True
                ledger.complete(heard,closed=not done)
            return
        done=False
        try:
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(body)))
            self.send_header("Cache-Control","no-store")
            self.send_header("Connection","close")
            if range_:self.send_header("Content-Range",range_)
            self.end_headers();self.wfile.write(body);self.wfile.flush();done=True
        except (OSError,TimeoutError):pass
        finally:
            self.close_connection=True
            if heard is not None:ledger.complete(heard,closed=not done)
    def do_GET(self):
        try:self.run_scoped()
        except L["Refused"]:self.send_error(429)
    def do_HEAD(self):self.send_error(405)

@contextmanager
def scoped(fixture):
    with ThreadingHTTPServer(("127.0.0.1",0),Scoped) as server:
        origin=f"http://127.0.0.1:{server.server_port}"
        server.fixture=fixture(origin)
        L["need"](server.fixture.origin==origin,"NETWORK_ORIGIN")
        server.ledger=L["Ledger"]()
        server.armed=Event()
        t=Thread(target=server.serve_forever,kwargs={"poll_interval":0.03},daemon=True);t.start()
        try:yield origin,server.ledger,server.armed
        finally:
            server.ledger.resume.set()
            server.shutdown()
            t.join(2)
            L["need"](not t.is_alive(),"WIRE_CLEANUP")
