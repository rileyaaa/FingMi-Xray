from contextlib import contextmanager
from http.server import ThreadingHTTPServer
from pathlib import Path
import runpy
from threading import Thread
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request,build_opener
import unittest

H=Path(__file__).resolve().parent
F=runpy.run_path(str(H/"tv-ci-resource-fixture.py"))
P=runpy.run_path(str(H/"tv-ci-media.py"))
DATA=(H/"fixtures/atlas-stability.mp4").read_bytes()
HTTP=build_opener(ProxyHandler({}))


def req(url,kind="GET",interval=None):
    with HTTP.open(Request(url,method=kind,headers={} if interval is None else {"Range":interval}),timeout=2) as r:
        return r.status,r.read()


@contextmanager
def run():
    with ThreadingHTTPServer(("127.0.0.1",0),F["Handler"]) as server:
        clip=server.fixture=F["Clip"](DATA,P["MediaDelivery"])
        w=Thread(target=server.serve_forever,kwargs={"poll_interval":.02},daemon=True)
        w.start()
        try:yield "http://127.0.0.1:"+str(server.server_port),clip
        finally:
            server.shutdown();w.join(1)
            assert not w.is_alive()


def settled(fn):
    until=time.monotonic()+.6
    while time.monotonic()<until:
        if fn():return True
        time.sleep(.025)
    return False


class Proof(unittest.TestCase):
    def test_five_distinct_paths_deliver_pinned_bytes_and_complete_all_ranges(self):
        with run() as (origin,clip):
            observed=[]
            for i in range(5):
                path=clip.arm(i);observed.append(path)
                self.assertEqual(req(origin+path,kind="HEAD"),(200,b""))
                self.assertFalse(clip.witnessed(path))
                self.assertEqual(req(origin+path,interval="bytes=0-499"),(206,DATA[:500]))
                self.assertEqual(req(origin+path,interval="bytes=501-"),(206,DATA[501:]))
                self.assertFalse(clip.witnessed(path))
                self.assertEqual(req(origin+path,interval="bytes=499-501"),(206,DATA[499:502]))
                self.assertTrue(settled(lambda:clip.witnessed(path)))
                self.assertFalse(clip.close(path,False))
                self.assertTrue(clip.close(path,True))
                self.assertTrue(clip.quiet())
            self.assertEqual(tuple(observed),F["PORTS"])

    def test_invalid_request_and_old_bytes_cannot_be_credited(self):
        with run() as (origin,clip):
            p=clip.arm(0)
            with self.assertRaises(HTTPError) as typo:req(origin+p+"?x=unused")
            self.assertEqual(typo.exception.code,404)
            with self.assertRaises(HTTPError) as bad:req(origin+p,interval="bytes=90000-")
            self.assertEqual(bad.exception.code,416)
            self.assertFalse(clip.witnessed(p))
            with self.assertRaises(HTTPError) as early:req(origin+F["PORTS"][1])
            self.assertEqual(early.exception.code,409)
            req(origin+p)
            self.assertFalse(clip.witnessed(p))
        with run() as (origin,clip):
            p=clip.arm(0);req(origin+p);self.assertTrue(settled(lambda:clip.close(p,True)))
            other=clip.arm(1)
            with self.assertRaises(HTTPError):req(origin+p)
            req(origin+other)
            self.assertFalse(clip.witnessed(other));self.assertFalse(clip.quiet())

    def test_same_shape_mutation_is_not_a_trusted_input(self):
        for x in (DATA[:-1],DATA[:-1]+bytes((DATA[-1]^1,))):
            with self.assertRaisesRegex(ValueError,"FIXTURE_BYTES_UNATTESTED"):
                F["Clip"](x,P["MediaDelivery"])


if __name__=="__main__":unittest.main(verbosity=2)
