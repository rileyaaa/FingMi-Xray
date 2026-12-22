import dataclasses
import http.client
import http.server
from pathlib import Path
import runpy
import threading
import time

HERE=Path(__file__).resolve().parent
R=runpy.run_path(str(HERE/"owned_range.py"))
E=runpy.run_path(str(HERE/"same_channel_proof.py"))
old=R["old"](); W=old["WholeBody"]
clips={"/a":b"A"*187,"/b":b"B"*231}
proof=[]
lock=threading.Lock()
now=time.monotonic
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        lo,hi=map(int,self.headers["Range"].removeprefix("bytes=").split("-"))
        begin=now(); body=clips[self.path]; payload=body[lo:hi+1]
        self.send_response(206)
        self.send_header("Content-Length",str(len(payload)))
        self.send_header("Content-Range",f"bytes {lo}-{hi}/{len(body)}")
        self.end_headers(); written=self.wfile.write(payload);self.wfile.flush()
        assert written==len(payload)
        with lock:proof.append(W(self.path,begin,now(),lo,hi+1,len(body)))
def one(cap,path,lo,ex):
    with lock:known=len(proof)
    c=http.client.HTTPConnection("127.0.0.1",cap,timeout=2)
    try:
        c.request("GET",path,headers={"Range":f"bytes={lo}-{ex-1}"})
        r=c.getresponse(); b=r.read()
        assert r.status==206 and b==clips[path][lo:ex] and r.headers["Content-Range"]==f"bytes {lo}-{ex-1}/{len(clips[path])}"
        end=now()+1.0
        while True:
            with lock:
                if len(proof)>known:break
            assert now()<end;time.sleep(.01)
    finally:c.close()

with http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler) as s:
    work=threading.Thread(target=s.serve_forever,daemon=True);work.start()
    try:
        port=s.server_port
        start=now();one(port,"/a",80,187);one(port,"/a",0,80);init=now()
        sw=now();one(port,"/b",0,90);one(port,"/b",90,231);b=now()
        ret=now();one(port,"/a",0,82);one(port,"/a",82,187);a=now()
    finally:
        s.shutdown();work.join(2);assert not work.is_alive()
cfg=dict(engine=old,evidence=E,clips=(("/a",187),("/b",231)),seeds=(start,init,sw,b,ret,a))
fn=lambda parts,**kw:R["aggregate"](tuple(parts),**{**cfg,**kw})
ok=fn(proof)
assert len(ok)==3 and all(type(x) is E["Transfer"] for x in ok)
assert [(x.route,x.ordinal,x.expected) for x in ok]==[("A_MEDIA",1,187),("B_MEDIA",1,231),("A_MEDIA",2,187)]
assert fn([*proof[:5]])==()                                      # no late range
assert fn([*proof[:5],proof[0]])==()                              # stale half cannot complete A return
assert fn([*proof[:5],dataclasses.replace(proof[5],first=94)])==() # gap
assert fn([*proof[:5],dataclasses.replace(proof[5],total=188)])==()# wrong fixed length
assert fn([*proof[:5],dataclasses.replace(proof[5],path="/b")])==()# wrong asset
assert fn([*proof,proof[-1]])==()                                 # duplicated evidence
assert fn([*proof[:5],dataclasses.replace(proof[5],started=ret)])==() # boundary equal isn't post-action
assert fn(proof,seeds=(start,init,sw,b,sw,a))==()                  # stale episode epoch
assert fn(proof,clips=(("/a",187),("/a",187)))==()                 # same object name can't prove different station
print("L06_SAME_CHANNEL_EXACT_RANGE_UNION 10/10; six actual localhost 206 bodies and inherited exact per-epoch coverage")
