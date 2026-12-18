from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
import runpy
import threading,time,unittest
from urllib.request import Request,urlopen

root=Path(__file__).resolve().parent
p=runpy.run_path(root/"tv-ci-format-start.py")
vod=runpy.run_path(root/"tv-ci-vod.py")

class Check(unittest.TestCase):
    def test_real_completed_loopback_ranges_and_head_no_credit(self):
        raw=runpy.run_path(root/"tv-ci-format-pin.py")["load"](root/"fixtures","AV1")
        asset=vod["MEDIA"][1]
        with ThreadingHTTPServer(("127.0.0.1",0),vod["Handler"]) as server:
            origin=f"http://127.0.0.1:{server.server_port}"
            server.fixture=vod["Fixture"](origin,b"0000ftyp",raw,vod["synthetic_poster"]())
            server.journal=p["Observation"](vod["Journal"](),asset,len(raw))
            observed=server.journal.asset
            thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.02},daemon=True)
            thread.start()
            observed.arm()
            def get(method="GET",span=None):
                hdr={"Range":span} if span else {}
                with urlopen(Request(origin+asset,method=method,headers=hdr),timeout=3) as received:
                    return received.read()
            def expect(tag):
                until=time.monotonic()+1
                while observed.phase()!=tag and time.monotonic()<until:time.sleep(.004)
                self.assertEqual(observed.phase(),tag)
            try:
                self.assertEqual(get("HEAD"),b"")
                self.assertEqual(get(span="bytes=0-0"),raw[:1])
                expect("FORMAT_NO_MEDIA_GET")
                self.assertEqual(get(span="bytes=0-4096"),raw[:4097])
                expect("FORMAT_PARTIAL_AUTHORED_BYTES")
                self.assertEqual(get(span="bytes=8192-"),raw[8192:])
                expect("FORMAT_PARTIAL_AUTHORED_BYTES")
                self.assertEqual(get(span="bytes=4030-8191"),raw[4030:8192])
                expect("FORMAT_ALL_AUTHORED_BYTES")
                self.assertFalse(server.journal.full_file_after(asset,observed.fence))
            finally:
                server.shutdown();thread.join(2)

    def test_in_flight_before_key_never_counts_later_body(self):
        gate=p["ByteCoverage"]("/synthetic.mkv",100,clock=lambda:3.)
        gate.start("/synthetic.mkv",1.)
        with self.assertRaisesRegex(ValueError,"ALREADY_REQUESTED"):gate.arm()
        self.assertEqual(gate.phase(),"FORMAT_WRONG_REQUEST_SCOPE")

    def test_wrong_size_invalidates_even_with_completed_range(self):
        gate=p["ByteCoverage"]("/synthetic.mkv",100,clock=lambda:3.)
        gate.arm()
        gate.start("/synthetic.mkv",4.)
        gate.collect("/synthetic.mkv",4.,0,100,99)
        gate.collect("/synthetic.mkv",5.,0,100,100)
        self.assertEqual(gate.phase(),"FORMAT_WRONG_REQUEST_SCOPE")

    def test_body_and_legacy_title_only_cannot_claim_playing(self):
        fields=dict(owner=(21,"tv",0),active=True,title="TITLE_MATCH",status="PLAYING",record_tag="r",
                    position=800,speed=1.,updated=15000)
        v=p["PlaybackObservation"](21)
        self.assertIsNone(v.observed("FORMAT_ALL_AUTHORED_BYTES",SimpleNamespace(**fields),False))
        self.assertEqual(v.summary("FORMAT_ALL_AUTHORED_BYTES"),"FORMAT_BODY_TITLE_BUT_NO_EXACT_OWNED_EPISODE")
        self.assertEqual(v.observed("FORMAT_ALL_AUTHORED_BYTES",SimpleNamespace(**fields),True),"EXACT_INITIAL_STARTUP_WITNESSED")

    def test_partial_body_or_wrong_pid_cannot_be_used(self):
        fields=dict(owner=(20,"tv",0),active=True,title="TITLE_MATCH",status="PLAYING",record_tag="r",
                    position=800,speed=1.,updated=15000)
        v=p["PlaybackObservation"](21)
        self.assertIsNone(v.observed("FORMAT_ALL_AUTHORED_BYTES",SimpleNamespace(**fields),True))
        fields["owner"]=(21,"tv",0)
        self.assertIsNone(v.observed("FORMAT_PARTIAL_AUTHORED_BYTES",SimpleNamespace(**fields),True))
        self.assertEqual(v.summary("FORMAT_ALL_AUTHORED_BYTES"),"FORMAT_BODY_AND_EPISODE_NOT_SIMULTANEOUS")

if __name__=="__main__":unittest.main(verbosity=2)
