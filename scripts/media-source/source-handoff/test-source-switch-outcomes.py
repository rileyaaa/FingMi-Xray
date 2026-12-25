"""True loopback HTTP/Gson-free wire, actual existing Normal adapter over stock-shaped UI doubles.
No Android, no real sources, no changed receipt schema or trigger."""
from pathlib import Path
import http.client,runpy,socket,time,threading,unittest
from types import SimpleNamespace
HERE=Path(__file__).resolve().parent
S=runpy.run_path(str(HERE/"source-switch-outcomes.py"))
W=runpy.run_path(str(HERE/"test-wire.py"))
D=runpy.run_path(str(HERE/"test-stock-adapter.py"))
class Fixture(W["Fixture"]):pass
P=W["P"];L=W["L"];G=D["Guest"];V=D["V"]
def wait(f,why,n):
    end=time.monotonic()+min(n,6.)
    while time.monotonic()<end:
        r=f()
        if r is not None and r is not False:return r
        time.sleep(.01)
    raise L["Refused"](why)
class Test(unittest.TestCase):
    def test_actual_adapter(self):
        for mode in ("late-complete","transport-closed","wrong-b-header","retired-a-route","foreign-progress","duplicate-b"):
            with self.subTest(mode=mode),P["scoped"](Fixture) as (origin,ledger,armed):
                # Fixture has the already verified 2-profile seed; no credit for seed requests.
                W["get"](origin,"/south/config.json")
                armed.set();old_thread=[];old_socket=[];old_bodies=[];old_err=[];marks=[]
                host="127.0.0.1";port=int(origin.rsplit(":",1)[1])
                def start_a():
                    path=W["get"](origin,"/north/config.json")["headers"].split(origin,1)[1]
                    if mode=="transport-closed":
                        conn=socket.create_connection((host,port),timeout=3)
                        old_socket.append(conn)
                        conn.sendall(("GET "+path+" HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n").encode())
                        b=b""
                        while b"\r\n\r\n" not in b:
                            data=conn.recv(1024);assert data and len(b)+len(data)<=4096
                            b+=data
                        assert b.startswith(b"HTTP/1.0 200")
                    else:
                        def run_a():
                            # The synthetic old body intentionally remains held
                            # while the duplicate/wrong B acceptance gate waits
                            # for its full two seconds. Only the held test client
                            # must outlive that gate and its bounded cleanup.
                            try:old_bodies.append(W["get"](origin,path,timeout=8))
                            except OSError as e:old_err.append(type(e).__name__)
                        t=threading.Thread(target=run_a,daemon=True);old_thread.append(t);t.start()
                class Actual(G):
                    def click(self,which,*,cls,anchor):
                        before=self.active
                        super().click(which,cls=cls,anchor=anchor)
                        if before=="HISTORY":
                            if self.profile=="north":start_a()
                            else:
                                W["get"](origin,"/south/config.json")
                                if mode=="duplicate-b":W["get"](origin,"/south/config.json")
                    def key(self,win,key):
                        super().key(win,key)
                        if mode=="transport-closed":
                            conn=old_socket.pop()
                            conn.shutdown(socket.SHUT_RDWR);conn.close()
                            actual=wait(lambda:ledger.observed("A_OPTION",0.,time.monotonic()),"expected old client transport close",6)
                            assert actual.closed
                    def end_settings(self,win,target):
                        super().end_settings(win,target)
                        W["get"](origin,"/south/api.json","wrong" if mode=="wrong-b-header" else P["MARK"])
                    def menu(self,source,role):
                        super().menu(source,role)
                        if role=="vod":
                            if mode=="retired-a-route":W["get"](origin,"/north/api.json")
                            W["get"](origin,"/south/api.json?ac=detail&t=1&pg=1",P["MARK"])
                guest=Actual("foreign_progress" if mode=="foreign-progress" else "normal");guest.d=guest
                adapter=L["Normal"](guest,V)
                try:
                    if mode in ("late-complete","transport-closed"):
                        q=S["flow"](adapter,ledger,wait,marks.append,time.monotonic()+180.)
                        self.assertEqual(tuple(marks),S["FACTS"])
                        self.assertEqual(q.strict_late_complete,mode=="late-complete")
                        if mode=="late-complete":self.assertEqual(q.outcome,"A_BODY_FLUSHED_AFTER_B_ACCEPTED")
                        else:self.assertEqual(q.outcome,"A_TRANSPORT_CLOSED_BEFORE_B_ACCEPTED")
                        self.assertEqual(guest.action,["HISTORY","Atlas North TV","PROGRESS_BACK","HISTORY","Atlas South TV","BACK"])
                    else:
                        with self.assertRaises((L["Refused"],S["L"]["Refused"],D["P"]["Refused"])):S["flow"](adapter,ledger,wait,marks.append,time.monotonic()+180.)
                        self.assertNotIn(S["FACTS"][-1],marks)
                        self.assertLessEqual(guest.action.count("PROGRESS_BACK"),1)
                        if mode=="foreign-progress":self.assertNotIn("PROGRESS_BACK",guest.action)
                        if mode=="wrong-b-header" or mode=="duplicate-b":self.assertNotIn(S["FACTS"][1],marks)
                finally:
                    ledger.resume.set()
                    for t in old_thread:t.join(3);self.assertFalse(t.is_alive())
                    for conn in old_socket:conn.close()
                    self.assertEqual(old_err,[])
                if mode=="late-complete":self.assertEqual(old_bodies,[P["one_header"]("north-retired")])
                print("SOURCE_SWITCH_REAL_LOOPBACK",mode,"VERIFIED" if mode in ("late-complete","transport-closed") else "REFUSED")
    def test_explicit_settlement_and_cutoff(self):
        for mode in ("closed-after","complete-before","old-fast","premature-b","duplicate-old","active-expired"):
            with self.subTest(mode=mode):
                t=[100.];j=S["L"]["Ledger"](lambda:t[0]);marks=[];ops=[];prior=[]
                def issue(kind,*,owned=False,done=True,closed=False):
                    t[0]+=.3;at=j.begin(kind,b_header=owned)
                    if done:t[0]+=.2;j.complete(at,closed=closed)
                    return at
                def choose(name,old,*,from_settings=False):
                    ops.append(name)
                    if name=="north":
                        issue("A_CONFIG")
                        prior.append(issue("A_OPTION",done=mode=="old-fast"))
                    else:
                        issue("B_CONFIG")
                        if mode=="duplicate-old":issue("A_OPTION",done=True)
                        if mode=="active-expired":t[0]+=105
                    return "owned-settings"
                def dismiss(owner):
                    ops.append("BACK")
                    if mode=="complete-before":
                        t[0]+=.4;j.complete(prior[0],closed=False)
                    if mode=="premature-b":issue("B_HOME",owned=True)
                def warm(_):issue("B_HOME",owned=True)
                def advance():issue("B_CATEGORY",owned=True)
                def awaited(fn,why,seconds):
                    if why=="SWITCH_A_SETTLEMENT" and mode in ("closed-after","duplicate-old"):
                        self.assertTrue(j.resume.is_set());t[0]+=.4;j.complete(prior[0],closed=True)
                    v=fn()
                    if v is None:raise S["L"]["Refused"](why)
                    return v
                normal=SimpleNamespace(select=choose,dismiss_progress_once=dismiss,confirm_warm_b=warm,
                                       proceed_category_b=advance,exit_same_owner=lambda:True)
                if mode in ("closed-after","complete-before"):
                    r=S["flow"](normal,j,awaited,marks.append,300.)
                    self.assertEqual(tuple(marks),S["FACTS"])
                    self.assertFalse(r.strict_late_complete)
                    self.assertEqual(r.outcome,"A_TRANSPORT_CLOSED_AFTER_B_ACCEPTED" if mode=="closed-after" else "A_BODY_FLUSHED_BEFORE_B_ACCEPTED")
                else:
                    with self.assertRaises(S["L"]["Refused"]):S["flow"](normal,j,awaited,marks.append,300.)
                    self.assertNotIn(S["FACTS"][-1],marks)
                    if mode in ("old-fast","premature-b"):self.assertNotIn("south",ops)
                self.assertTrue(j.resume.is_set())
                print("SOURCE_SWITCH_CLASSIFICATION",mode,"DISTINCT" if mode in ("closed-after","complete-before") else "REFUSED")
if __name__=="__main__":unittest.main(verbosity=2)
