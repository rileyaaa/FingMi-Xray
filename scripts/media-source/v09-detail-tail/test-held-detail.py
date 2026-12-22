"""Exercise the same normal V09 journey with actual local HTTP; Android is a double."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from runpy import run_path
from urllib.error import HTTPError
from urllib.request import Request,build_opener,ProxyHandler
import time,unittest
P=Path(__file__).resolve().parent
T=run_path(str(P/"detail-tail.py"))
OLD=run_path(str(P/"test-tail.py"))
PNG=OLD["PNG"];Q=OLD["Q"];D=OLD["D"]
BASE=OLD["B"]["Driver"]
OPEN=build_opener(ProxyHandler({}))

def read(url,method="GET",headers=None):
    with OPEN.open(Request(url,method=method,headers=headers or {}),timeout=4) as stream:
        return stream.read()

def wait(pred,seconds=.65):
    cut=time.monotonic()+seconds
    while time.monotonic()<cut:
        if pred():return True
        time.sleep(.005)
    return False

class Driver(BASE):
    def __init__(self,origin,mp4,j,workers,case=None):
        super().__init__(origin,"wrong-actor" if case=="wrong-actor" else None)
        self.p=origin+T["CLIPS"][0];self.mp4=mp4;self.j=j;self.pool=workers
        self.handle=None; self.case=case
    def query(self,old,new):
        self.focus="ALL";super().query(old,new);self.window="ee";return self.window
    def key(self,act,win,k):
        super().key(act,win,k)
        if (act,k)!=("CollectActivity","DPAD_CENTER"):return
        if self.case in ("head","bad-range","wrong-episode"):
            path=self.origin+T["CLIPS"][1] if self.case=="wrong-episode" else self.p
            self.handle=self.pool.submit(read,path,"HEAD" if self.case=="head" else "GET",
                                         {"Range":"bytes=9-1"} if self.case=="bad-range" else None)
        else:self.handle=self.pool.submit(read,self.p)
    def pair(self,reader,*,win,stage,data):
        proof=super().pair(reader,win=win,stage=stage,data=data)
        if stage=="DETAIL":
            if self.case in (None,"foreign-owner"):
                assert self.handle is not None and not self.handle.done()
            assert not self.j.media and self.j.release_at is None
            if self.case=="foreign-owner":self.window="d5"
        return proof
    def synopsis(self,kind,win):
        assert self.j.release_at is not None and self.handle.result(2)==self.mp4
        super().synopsis(kind,win)

class Cases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mp4=run_path(str(P/"stock-tail.py"))["checked_clip"]()

    def test_real_stock_timeline_orders_owned_two_samples_before_real_first_bytes(self):
        facts=[];diagnostics=[];starts=[]
        with ThreadPoolExecutor(1) as p,T["fixture"](PNG,self.mp4,hold_detail=True,observe=starts.append) as (origin,j):
            d=Driver(origin,self.mp4,j,p)
            def observe(v):
                self.assertTrue(j.release_at is not None and j.first_media<j.release_at)
                diagnostics.append(v)
            visit=T["trial"](d,j,len(self.mp4),lambda *a:d.handle.result(2)==self.mp4,
                             lambda h:d.token()==("HomeActivity",h),facts.append,observe)
            self.assertEqual(visit,"a5")
            self.assertEqual(starts,["V09_FIRST_CLIP_WAITING_FOR_OWNED_DETAILS"])
            self.assertEqual(diagnostics,["V09_SOUTH_DETAILS_OWNED_WHILE_FIRST_BODY_HELD"])
            self.assertEqual(facts,list(T["OUTPUT"][:2]))
            self.assertEqual(len(j.media),1)
            self.assertFalse(j.fault)
            self.assertEqual(j.done.keys(),set(T["WIRE"]))

    def test_head_wrong_range_and_wrong_episode_cannot_trigger_release(self):
        for mode,status in (("head",None),("bad-range",416),("wrong-episode",404)):
            with self.subTest(mode=mode),ThreadPoolExecutor(1) as p,T["fixture"](PNG,self.mp4,hold_detail=True) as (origin,j):
                d=Driver(origin,self.mp4,j,p,mode)
                facts=[];events=[]
                with self.assertRaisesRegex(ValueError,"V09_TAIL_DETAIL_HELD_FIRST_REQUEST_UNWITNESSED"):
                    T["trial"](d,j,len(self.mp4),lambda *a:True,lambda *a:True,facts.append,events.append)
                if status:
                    with self.assertRaises(HTTPError) as x:d.handle.result(2)
                    self.assertEqual(x.exception.code,status);x.exception.close()
                else:self.assertEqual(d.handle.result(2),b"")
                self.assertEqual((facts,events,j.media),([],[],[]))
                self.assertIsNone(j.release_at)

    def prepare(self,o,j):
        for i in (0,1):read(o+"/v09/"+str(i)+Q)
        j.arm(); read(o+"/v09/1"+D)

    def test_real_get_no_response_or_evidence_until_context_early_release_rejected(self):
        with ThreadPoolExecutor(1) as p,T["fixture"](PNG,self.mp4,hold_detail=True) as (o,j):
            self.prepare(o,j); first=time.monotonic()
            future=p.submit(read,o+T["CLIPS"][0])
            self.assertTrue(wait(j.waiting_first))
            self.assertFalse(future.done());self.assertFalse(j.media)
            with self.assertRaisesRegex(ValueError,"V09_TAIL_DETAIL_HELD_RELEASE_SCOPE"):
                j.allow_first(j.done["detail"]-.20,first)
            self.assertFalse(future.done());self.assertIsNone(j.release_at)
            time.sleep(.17)
            j.allow_first(first,time.monotonic())
            self.assertEqual(future.result(2),self.mp4)
            self.assertEqual(len(j.media),1)
            self.assertTrue(j.fully_playable(len(self.mp4),time.monotonic()))
            with self.assertRaisesRegex(ValueError,"V09_TAIL_DETAIL_HELD_RELEASE_SCOPE"):
                j.allow_first(first,time.monotonic())

    def test_cleanup_retires_blocked_transfer_without_media_or_release(self):
        with ThreadPoolExecutor(1) as p:
            with T["fixture"](PNG,self.mp4,hold_detail=True) as (o,j):
                self.prepare(o,j)
                future=p.submit(read,o+T["CLIPS"][0]);self.assertTrue(wait(j.waiting_first))
                self.assertFalse(future.done());self.assertFalse(j.media)
            with self.assertRaises(HTTPError) as x:future.result(2)
            self.assertEqual(x.exception.code,503);x.exception.close()
            self.assertFalse(j.media);self.assertIsNone(j.release_at)
            self.assertFalse(j.waiting_first())

    def test_nonmatching_detail_never_releases_inflight_clip(self):
        with ThreadPoolExecutor(1) as p:
            with T["fixture"](PNG,self.mp4,hold_detail=True) as (origin,j):
                d=Driver(origin,self.mp4,j,p,"wrong-actor"); fact=[];obs=[]
                with self.assertRaisesRegex(ValueError,"V09_FIRST_FRAME"):
                    T["trial"](d,j,len(self.mp4),lambda *a:True,lambda *a:True,fact.append,obs.append)
                self.assertEqual((fact,obs,j.media),([],[],[]))
                self.assertIsNone(j.release_at)
            with self.assertRaises(HTTPError) as x:d.handle.result(2)
            self.assertEqual(x.exception.code,503);x.exception.close()

    def test_new_window_after_owned_detail_samples_does_not_release(self):
        with ThreadPoolExecutor(1) as p:
            with T["fixture"](PNG,self.mp4,hold_detail=True) as (origin,j):
                d=Driver(origin,self.mp4,j,p,"foreign-owner")
                seen=[]
                with self.assertRaisesRegex(ValueError,"V09_TAIL_DETAIL_HELD_OWNER_CHANGED"):
                    T["trial"](d,j,len(self.mp4),lambda *a:True,lambda *a:True,seen.append,seen.append)
                self.assertEqual(seen,[]);self.assertIsNone(j.release_at)
                self.assertFalse(d.handle.done());self.assertEqual(j.media,[])
            with self.assertRaises(HTTPError) as x:d.handle.result(2)
            self.assertEqual(x.exception.code,503);x.exception.close()

    def test_guest_held_reader_deadline_does_not_accept_late_good_order(self):
        # Shortened only in this host control; exact live scope pins 8s.
        g=T["Ledger"].enter_media_read.__globals__
        self.assertEqual(g["DETAIL_HOLD_SECONDS"],8.)
        try:
            g["DETAIL_HOLD_SECONDS"]=.30
            with ThreadPoolExecutor(1) as p,T["fixture"](PNG,self.mp4,hold_detail=True) as (o,j):
                self.prepare(o,j);t=time.monotonic(); f=p.submit(read,o+T["CLIPS"][0])
                self.assertTrue(wait(j.waiting_first))
                with self.assertRaises(HTTPError) as ex:f.result(2)
                self.assertEqual(ex.exception.code,503);ex.exception.close()
                self.assertEqual(j.fault,"V09_TAIL_DETAIL_HELD_READ_EXPIRED")
                with self.assertRaisesRegex(ValueError,"V09_TAIL_DETAIL_HELD_READ_EXPIRED"):
                    j.allow_first(t,time.monotonic())
                self.assertEqual(j.media,[])
        finally:g["DETAIL_HOLD_SECONDS"]=8.

if __name__=="__main__":unittest.main(verbosity=2)
