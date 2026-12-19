from dataclasses import replace
from contextlib import contextmanager
import http.client, pathlib, runpy, threading, time, unittest
from http.server import ThreadingHTTPServer

HERE=pathlib.Path(__file__).resolve().parent
BASE=HERE.parent
T=runpy.run_path(str(HERE/"preload-witness.py"))
F=runpy.run_path(str(BASE/"v10-auto"/"type4-fixture.py"))
V=runpy.run_path(str(BASE/"tv-ci-vod.py"))
P=runpy.run_path(str(BASE/"tv-ci-media-proof.py"))
A,B=(T[q] for q in ("A","B"))
Wire,Read,Watch,Journal,Refused=(T[q] for q in ("Wire","Read","Watch","Journal","Refused"))
PKG="com.fongmi.android.tv"
def s(sec,episode,position,stamp=30000,pid=590,tag="AtlasOwned",window="6bcafa30"):
    raw=f"""    {tag} {PKG}/{tag} (userId=0)
    ownerPid={pid}, ownerUid=10028, userId=0
    package={PKG}
    active=true
    metadata: size=4, description={V["SHOW"]}, {episode}
    state=PlaybackState {{state=3, position={position}, buffered position=0, speed=1.0, updated={stamp}}}
"""
    actual=V["observed_episode"](raw,episode,P)
    if actual is None:raise AssertionError("fixture does not use actual parser")
    return Read(float(sec),episode,window,actual)
def watch():return Watch(100.0,590,"6bcafa30",lambda a,b,dt:P["publication_pair"](a,b,dt,anchored=True))
def wire():
    return (Wire("play-1",101.,101.15),Wire(T["FIRST"],101.2,102.2,True),
            Wire("play-2",115.,115.2),Wire(T["SECOND"],115.1,115.9,True))
def old():return s(114.5,A,24500),s(117.5,A,27500,33000)
def new():return s(119.,B,500,35000),s(122.,B,3500,38000)
def complete():
    w=watch()
    assert w.preselect(*old(),wire())==(T["RESOLVER_TWO"],T["MEDIA_TWO"])
    w.sent(118.,118.3,"QUEUE_KEY_SENT")
    return w

@contextmanager
def serve():
    class Timed:
        now=101.
        def __call__(self):return self.now
    clock=Timed()
    with ThreadingHTTPServer(("127.0.0.1",0),V["Handler"]) as listener:
        host,port=listener.server_address
        listener.fixture=F["Fixture"](V,f"http://{host}:{port}",F["clips"](BASE/"v10-auto"))
        listener.journal=Journal(F["Receipt"](),clock)
        worker=threading.Thread(target=listener.serve_forever,kwargs={"poll_interval":.05},daemon=True)
        worker.start()
        def request(method,path,headers=None):
            conn=http.client.HTTPConnection(host,port,timeout=1)
            try:
                conn.request(method,path,headers=headers or {})
                r=conn.getresponse()
                return r.status,r.read()
            finally:conn.close()
        try:yield clock, request, listener.journal
        finally:
            listener.shutdown();worker.join(1)
            if worker.is_alive():raise AssertionError("local fixture didn't close")

def flushed(j,label,count=1):
    until=time.monotonic()+.5
    while time.monotonic()<until:
        if sum(e.label==label for e in j.readback())>=count:return
        time.sleep(.002)
    raise AssertionError("full response was not committed to the HTTP journal")

def lookup(i): return V["API"]+"?play="+F["IDS"][i]+"&flag="+F["FLAG"]

class Test(unittest.TestCase):
    def test_tcp_preload_requires_real_bodies_then_normal_same_owner(self):
        with serve() as (clock,request,j):
            self.assertEqual(request("GET",lookup(0))[0],200);flushed(j,"play-1")
            clock.now=102.; r,b=request("GET",T["FIRST"]);self.assertEqual((r,len(b)),(200,18581));flushed(j,T["FIRST"])
            clock.now=115.; self.assertEqual(request("HEAD",lookup(1))[0],200)
            self.assertEqual(len(j.readback()),2)
            self.assertEqual(request("GET",lookup(1))[0],200);flushed(j,"play-2")
            self.assertEqual(request("GET",T["SECOND"],{"Range":"bytes=16-121"})[0],206)
            self.assertEqual(watch().preselect(*old(),j.readback()),(T["RESOLVER_TWO"],))
            clock.now=115.5;r,b=request("GET",T["SECOND"]);self.assertEqual((r,len(b)),(200,8254));flushed(j,T["SECOND"])
            witness=watch()
            self.assertEqual(witness.preselect(*old(),j.readback()),(T["RESOLVER_TWO"],T["MEDIA_TWO"]))
            witness.sent(118.,118.3,"QUEUE_KEY_SENT")
            self.assertEqual(witness.after(*new(),j.readback()),T["ADVANCED"])
            clock.now=123.;self.assertEqual(request("GET",lookup(1))[0],200);flushed(j,"play-2",2)
            with self.assertRaisesRegex(Refused,"RESOLVER_REISSUED"):witness.after(*new(),j.readback())
    def test_late_media_is_not_early_preload(self):
        self.assertEqual(watch().preselect(*old(),wire()[:-1]+(Wire(T["SECOND"],115.8,117.8,True),)),(T["RESOLVER_TWO"],))
    def test_resolver_early_or_not_inside_first_playing_pair(self):
        for token in (Wire("play-2",102.,102.3),Wire("play-2",118.,118.5),Wire("play-2",114.3,114.42)):
            with self.subTest(token=token),self.assertRaisesRegex(Refused,"RESOLUTION_NOT_IN_FIRST_WINDOW"):
                watch().preselect(*old(),(*wire()[:2],token,wire()[-1]))
    def test_repeated_or_third_resolver_never_fakes_preload(self):
        for label in ("play-2","play-3"):
            with self.subTest(label=label),self.assertRaisesRegex(Refused,"RESOLVER_IDENTITY"):
                watch().preselect(*old(),(*wire(),Wire(label,116.,116.3)))
    def test_stale_update_wrong_pid_record_or_title(self):
        a,b=old()
        for other in (s(117.5,A,27500,30000),s(117.5,B,27500,33000),s(117.5,A,27500,33000,591),
            s(117.5,A,27500,33000,tag="OtherLiveRecord"),s(117.5,A,27500,33000,window="6bcafa31")):
            with self.subTest(other=other),self.assertRaises(Refused):
                watch().preselect(a,other,wire())
    def test_unacknowledged_key_stale_window_and_near_auto_tail_refused(self):
        for (start,done,ack) in ((118.,118.3,"QUEUE_REFUSED"),(120.,121.,"QUEUE_KEY_SENT"),(118.,127.2,"QUEUE_KEY_SENT")):
            w=watch();w.preselect(*old(),wire())
            with self.assertRaisesRegex(Refused,"NEXT_KEY_UNWITNESSED"):w.sent(start,done,ack)
        with self.assertRaisesRegex(Refused,"FIRST_TOO_NEAR_AUTO_END"):
            watch().preselect(s(114.5,A,42000),s(117.5,A,45000,33000),wire())
    def test_second_play_before_ack_and_frozen_second_do_not_count(self):
        a,b=new()
        for pair in ((replace(a,seen=118.2),b),(a,s(122.,B,500,35000)),(s(119.,A,500,35000),b),(a,s(122.,B,3500,38000,591))):
            with self.subTest(pair=pair),self.assertRaises(Refused):complete().after(*pair,wire())
    def test_queue_near_natural_tail_cannot_fake_user_transition(self):
        w=watch();w.preselect(s(114.5,A,38500),s(117.5,A,41500,33000),wire())
        w.sent(119.,128.,"QUEUE_KEY_SENT")
        with self.assertRaisesRegex(Refused,"NATURAL_SWITCH_NOT_EXCLUDED"):
            w.after(s(130.,B,0,40000),s(131.,B,1000,41000),wire())
    def test_journal_checksum_paths_and_overflow_fail_closed(self):
        j=Journal(F["Receipt"](),lambda:120.)
        for i in range(Journal.LIMIT+1):j.complete("play-2",119.)
        with self.assertRaisesRegex(Refused,"JOURNAL_FULL"):j.readback()
        with self.assertRaisesRegex(Refused,"JOURNAL_SCOPE"):
            watch().preselect(*old(),(*wire(),Wire("/foreign",104.,105.,True)))

if __name__=="__main__":unittest.main(verbosity=2)
