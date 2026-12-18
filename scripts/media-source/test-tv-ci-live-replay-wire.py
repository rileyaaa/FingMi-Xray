from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import build_opener, ProxyHandler, Request
import http.server
import runpy
import subprocess
import threading
import time
import unittest
import xml.etree.ElementTree as ET

M=runpy.run_path(str(Path(__file__).with_name("tv-ci-live-replay-wire.py")))
NOW=1797598800
HTTP=build_opener(ProxyHandler({}))


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def clip(root, name, color, seconds):
            target=root/name
            subprocess.run(["/usr/bin/ffmpeg","-v","error","-nostdin","-y","-f","lavfi","-i",
                            f"color=c={color}:size=160x90:rate=8","-t",str(seconds),"-c:v","libx264",
                            "-preset","ultrafast","-pix_fmt","yuv420p","-movflags","+faststart",str(target)],
                           capture_output=True,check=True,timeout=8)
            return target.read_bytes()
        with TemporaryDirectory(prefix="tv593-replay-fixture.") as directory:
            cls.live=clip(Path(directory),"live.mp4","blue",35)
            cls.past=clip(Path(directory),"archive.mp4","lime",12)

    @contextmanager
    def server(self):
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),M["ReplayHttp"]) as server:
            origin="http://127.0.0.1:"+str(server.server_port)
            server.wire=M["Wire"](M["fixture"](origin,NOW,0,self.live,self.past))
            thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.02})
            thread.start()
            def req(path,*,head=False,range_=None):
                with server.wire.lock:
                    old=len(server.wire.completed)
                with HTTP.open(Request(origin+path,method="HEAD" if head else "GET",
                                       headers={"Range":range_} if range_ else {}),timeout=2) as response:
                    payload=response.read()
                if not head:
                    cutoff=time.monotonic()+.5
                    while time.monotonic()<cutoff:
                        with server.wire.lock:
                            if len(server.wire.completed)>old:
                                return payload
                        time.sleep(.002)
                    raise AssertionError("Missing bounded write completion")
                return payload
            try:
                yield origin,server.wire,req
            finally:
                server.shutdown()
                thread.join(timeout=2)
                self.assertFalse(thread.is_alive())

    def prime(self,req):
        for path in ("FEED","GUIDE","LIVE"):
            self.assertGreater(len(req(M[path])),0)

    def test_real_local_files_and_replay_chronology(self):
        with self.server() as (origin,wire,req):
            self.prime(req)
            feed=req(M["FEED"]).decode("ascii")
            self.assertIn(origin+"/atlas-archive/{utc}-{utcend}.mp4",feed)
            rows=ET.fromstring(req(M["GUIDE"])).findall("programme")
            self.assertEqual([x.findtext("title") for x in rows],[M["PAST"],M["AFTER"]])
            before,after=map(lambda s:int(datetime.strptime(s,"%Y%m%d%H%M%S %z").timestamp()),
                             [rows[0].attrib[k] for k in ("start","stop")])
            self.assertLess(before,after)
            self.assertLess(after,NOW)
            self.assertEqual(wire.fixture.replay,f"/atlas-archive/{before}-{after}.mp4")
            self.assertTrue(wire.arm_selection(focused_expected=True,owned_playing=True))
            self.assertFalse(wire.arm_selection(focused_expected=True,owned_playing=True))
            self.assertEqual(req(wire.fixture.replay),self.past)
            self.assertTrue(wire.replay_complete())
            self.assertTrue(wire.arm_automatic_return(owned_replay_advancing=True))
            self.assertFalse(wire.live_resumed(owned_live_advancing=True,normal_release=True))
            self.assertEqual(req(M["LIVE"]),self.live)
            self.assertFalse(wire.live_resumed(owned_live_advancing=False,normal_release=True))
            self.assertFalse(wire.live_resumed(owned_live_advancing=True,normal_release=False))
            self.assertTrue(wire.live_resumed(owned_live_advancing=True,normal_release=True))

    def test_early_archive_or_missing_tv_focus_blocks_selection(self):
        with self.server() as (_,wire,req):
            self.prime(req)
            self.assertFalse(wire.arm_selection(focused_expected=False,owned_playing=True))
            self.assertFalse(wire.arm_selection(focused_expected=True,owned_playing=False))
            self.assertEqual(req(wire.fixture.replay),self.past)
            self.assertFalse(wire.arm_selection(focused_expected=True,owned_playing=True))

    def test_head_and_small_range_never_prove_replay(self):
        with self.server() as (_,wire,req):
            self.prime(req)
            self.assertTrue(wire.arm_selection(focused_expected=True,owned_playing=True))
            self.assertEqual(req(wire.fixture.replay,head=True),b"")
            self.assertEqual(req(wire.fixture.replay,range_="bytes=0-16"),self.past[:17])
            self.assertFalse(wire.replay_complete())
            self.assertFalse(wire.arm_automatic_return(owned_replay_advancing=True))
            with self.assertRaises(HTTPError) as c:
                req(wire.fixture.replay.replace(".mp4","-bad.mp4"))
            self.assertEqual(c.exception.code,404)
            self.assertEqual(req(wire.fixture.replay,range_="bytes=0-999"),self.past[:1000])
            self.assertTrue(wire.replay_complete())

    def test_old_live_write_finishing_late_does_not_satisfy_return(self):
        with self.server() as (_,wire,req):
            self.prime(req)
            self.assertTrue(wire.arm_selection(focused_expected=True,owned_playing=True))
            self.assertEqual(req(wire.fixture.replay),self.past)
            pending=wire.begin(M["LIVE"],0,len(self.live)-1)
            self.assertTrue(wire.arm_automatic_return(owned_replay_advancing=True))
            wire.delivered(pending)
            self.assertFalse(wire.live_resumed(owned_live_advancing=True,normal_release=True))

    def test_fixture_scope_or_midnight_refuses_before_serving(self):
        for origin,now,offset,replay in (
            ("https://not-a-fixture.invalid:8443",NOW,0,self.past),("http://127.0.0.1:65536",NOW,0,self.past),
            ("http://127.0.0.1:20000",1797552000,0,self.past),("http://127.0.0.1:20000",NOW,0,self.live)):
            with self.subTest(origin=origin,now=now):
                with self.assertRaises(ValueError):
                    M["fixture"](origin,now,offset,self.live,replay)


if __name__=="__main__":
    unittest.main(verbosity=2)
