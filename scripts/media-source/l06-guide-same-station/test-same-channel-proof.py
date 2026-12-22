"""Real complete/closed loopback body; Android observations and keys modeled."""
import dataclasses
import http.client
import http.server
import pathlib
import runpy
import threading
import time

M=runpy.run_path(str(pathlib.Path(__file__).with_name("same_channel_proof.py")))
P=M["proof"]; T=M["Transfer"]; S=M["Player"]; R=M["Rows"]; E=M["Exit"]
NORMAL=M["PROGRAMMES"]
now=time.monotonic

def case(disconnect):
    mark=[]
    counts={}
    lock=threading.Lock()
    old_wait=threading.Event(); old_release=threading.Event(); old_done=threading.Event()
    failures=[]
    class Server(http.server.ThreadingHTTPServer):
        daemon_threads=True
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            route=self.path.lstrip("/")
            if route not in M["ROUTES"]:
                self.send_error(404);return
            start=now()
            with lock:
                n=counts.get(route,0)+1
                counts[route]=n
            held=route=="A_GUIDE" and n==1
            data=((b"RETIRED" if held else f"{route}-{n}".encode()) if "GUIDE" in route else b"Fixture media")
            if held:
                if disconnect:
                    data=data*32768 # ensure the ordinary closed socket is externally observable
                old_wait.set()
                if not old_release.wait(5):
                    failures.append("guide body was not released before cutoff");return
            sent=0
            try:
                self.send_response(200);self.send_header("Content-Length",str(len(data)))
                self.end_headers()
                for i in range(0,len(data),1024):
                    sent+=self.wfile.write(data[i:i+1024]);self.wfile.flush()
                outcome="COMPLETE"
            except (ConnectionResetError,BrokenPipeError):
                outcome="DISCONNECTED"
            with lock:mark.append(T(route,n,start,now(),outcome,sent,len(data)))
            if held:old_done.set()
    with Server(("127.0.0.1",0),Handler) as web:
        worker=threading.Thread(target=web.serve_forever,daemon=True);worker.start()
        def conn():return http.client.HTTPConnection("127.0.0.1",web.server_port,timeout=5)
        def read(route):
            c=conn()
            try:
                c.request("GET","/"+route)
                res=c.getresponse()
                assert res.status==200
                assert len(res.read())==int(res.headers["Content-Length"])
                # Host can only consult an *already* completed server write.
                until=now()+1.0
                while not any(t.route==route and t.ordinal==counts[route] for t in mark):
                    assert now()<until;time.sleep(.005)
            finally:c.close()
        def view(station,pos):
            return S(93,"owned-live-window","single-record",station,now(),int(now()*1000),pos,True)
        def pair(station,start):
            a=view(station,start);time.sleep(.37)
            return a,view(station,start+375)
        old=conn()
        try:
            read("A_MEDIA")
            initial=view("A",1900)
            old.request("GET","/A_GUIDE")
            assert old_wait.wait(2)
            switched=now();read("B_MEDIA");read("B_GUIDE")
            b=pair("B",1850)
            b_rows=R(93,"owned-live-window","B",now(),NORMAL["B"])
            returned=now()
            if disconnect:old.close()
            read("A_MEDIA");read("A_GUIDE")
            a=pair("A",1700)
            a_rows=R(93,"owned-live-window","A",now(),NORMAL["A"])
            release=now();old_release.set()
            if not disconnect:
                res=old.getresponse();assert res.status==200 and res.read()==b"RETIRED"
            assert old_done.wait(2) and not failures
            # Android needs a genuinely new MediaSession publication. Model
            # a separate frame tick rather than trusting a same-ms read.
            time.sleep(.024)
            a_after=pair("A",2450)
            a_rows_after=R(93,"owned-live-window","A",now(),NORMAL["A"])
            back=now()
            first=E(93,now(),True,True,True);time.sleep(.32)
            second=E(93,now(),True,True,True)
            return dict(transfers=tuple(mark),initial=initial,switched_at=switched,b=b,b_rows=b_rows,
                returned_at=returned,a=a,a_rows=a_rows,old_released_at=release,a_after=a_after,
                a_rows_after=a_rows_after,back_at=back,exited=(first,second))
        finally:
            old_release.set();old.close();web.shutdown();worker.join(timeout=3)
            assert not worker.is_alive()

got=case(False);dropped=case(True)
assert P(**got)=="L06_SAME_CHANNEL_OLD_SENT",P(**got)
assert P(**dropped)=="L06_SAME_CHANNEL_OLD_DISCONNECTED",P(**dropped)
failures=(
 ({'a_rows':dataclasses.replace(got['a_rows'],titles=('RETIRED','NEXT'))},"PROGRAMME"),
 ({'a_rows_after':dataclasses.replace(got['a_rows_after'],window='mismatching-window')},"PROGRAMME"),
 ({'a_after':tuple(dataclasses.replace(x,record='new-record') for x in got['a_after'])},"PLAYER"),
 ({'a_after':(got['a_after'][0],dataclasses.replace(got['a_after'][1],published_ms=got['a_after'][0].published_ms))},"PLAYER"),
 ({'a_after':(got['a_after'][0],dataclasses.replace(got['a_after'][1],position_ms=got['a_after'][0].position_ms))},"PLAYER"),
 ({'transfers':tuple(x for x in got['transfers'] if (x.route,x.ordinal)!=("A_GUIDE",2))},"SHAPE"),
 ({'transfers':(*got['transfers'],got['transfers'][-1])},"TRANSPORT"),
 ({'transfers':tuple(dataclasses.replace(x,started=got['switched_at']) if (x.route,x.ordinal)==("A_MEDIA",2) else x for x in got['transfers'])},"TRANSPORT"),
 ({'transfers':tuple(dataclasses.replace(x,ended=got['a_rows'].at) if (x.route,x.ordinal)==("A_GUIDE",1) else x for x in got['transfers'])},"OLD_ORDER"),
 ({'exited':(got['exited'][0],dataclasses.replace(got['exited'][1],service_absent=False))},"EXIT"),
 ({'exited':(got['exited'][0],dataclasses.replace(got['exited'][1],pid=94))},"EXIT"),
 ({'old_released_at':got['a_rows'].at},"TIME"),
)
for m,reason in failures:
    label=P(**{**got,**m})
    assert label==f"L06_SAME_CHANNEL_{reason}_UNWITNESSED", (m.keys(),label)
print("L06_SAME_CHANNEL_LOOPBACK 14/14; actual separate complete/disconnect; synthetic TV window/clocks; no Android or new score")
