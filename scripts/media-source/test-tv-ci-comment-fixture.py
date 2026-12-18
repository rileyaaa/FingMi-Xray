from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from urllib.error import HTTPError
from urllib.request import ProxyHandler,build_opener
import http.server
import json
import runpy
import time
import unittest
import xml.etree.ElementTree as ET

M=runpy.run_path(str(Path(__file__).with_name("tv-ci-comment-fixture.py")))
H=build_opener(ProxyHandler({}))
Q={"second_episode_advancing":True,"owned_new_overlay":True,"stale_old_absent":True,"normal_stop":True}


class Tests(unittest.TestCase):
    @contextmanager
    def server(self):
        with http.server.ThreadingHTTPServer(("127.0.0.1",0),M["Handler"]) as s:
            host="http://127.0.0.1:"+str(s.server_port)
            s.catalog=M["Catalogue"](host)
            s.script=M["Script"]()
            entry=Thread(target=s.serve_forever,kwargs={"poll_interval":.02})
            entry.start()
            def get(path):
                with H.open(host+path,timeout=3) as response:
                    return response.read()
            try:
                yield s,get
            finally:
                s.script.release.set()
                s.shutdown();entry.join(timeout=2)
                self.assertFalse(entry.is_alive())

    def progress(self,s):
        c=s.catalog
        split=s.script
        old=[]
        def fetch():
            old.append(self.get(c.lookup[0]))
        thread=Thread(target=fetch)
        thread.start()
        try:
            self.assertTrue(split.held.wait(1))
            self.assertFalse(old)
            self.assertFalse(split.arm_next(first_playing=True,exact_episode_focused=False))
            self.assertTrue(split.arm_next(first_playing=True,exact_episode_focused=True))
            raw=json.loads(self.get(c.lookup[1]))
            self.assertEqual(raw,[{"name":"ATLAS NEW B","url":c.origin+M["XML"][1]}])
            cutoff=time.monotonic()+1
            while not split.complete_lookup and cutoff>time.monotonic():time.sleep(.001)
            self.assertTrue(split.complete_lookup)
            xml=ET.fromstring(self.get(M["XML"][1]))
            self.assertEqual(xml.find("d").text,"ATLAS NEW B")
            self.assertEqual(xml.find("d").attrib["p"].split(",")[3],str(0x00FF00))
            cutoff=time.monotonic()+1
            while not split.complete_new and cutoff>time.monotonic():time.sleep(.001)
            self.assertTrue(split.complete_new)
            self.assertFalse(split.prove(**Q), "Network alone is not a UI/key or stale result witness.")
            self.assertTrue(split.key_result(True))
        finally:
            split.release.set();thread.join(timeout=2)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(old),1)
        self.assertIn(b"ATLAS OLD A",old[0])

    def test_real_overlapping_local_requests_need_all_app_evidence(self):
        with self.server() as (s,get):
            self.get=get
            self.progress(s)
            self.assertTrue(s.script.prove(**Q))
            for x in Q:
                self.assertFalse(s.script.prove(**{**Q, x:False}))

    def test_old_comment_body_even_after_switch_prevents_scope_pass(self):
        with self.server() as (s,get):
            self.get=get
            self.progress(s)
            xml=ET.fromstring(get(M["XML"][0]))
            self.assertEqual(xml.find("d").text,"ATLAS OLD A")
            self.assertFalse(s.script.prove(**Q))

    def test_early_new_lookup_is_never_valid(self):
        with self.server() as (s,get):
            with self.assertRaises(HTTPError) as result:
                get(s.catalog.lookup[1])
            self.assertEqual(result.exception.code,409)
            self.assertFalse(s.script.arm_next(first_playing=True,exact_episode_focused=True))
            self.assertFalse(s.script.prove(**Q))

    def test_no_external_or_foreign_catalogue_and_no_special_path(self):
        for wrong in ("https://127.0.0.1:12345","http://outside.invalid:12345",
                      "http://127.0.0.1:70000","http://127.0.0.1:923/a"):
            with self.assertRaises(ValueError):
                M["Catalogue"](wrong)
        with self.server() as (s,get):
            observer={"sites":[{"key":"atlas593","type":1,"api":s.catalog.origin+"/atlas-api.json"}]}
            after=json.loads(s.catalog.config(M["wire"](observer)))
            self.assertEqual(after["danmaku"],s.catalog.origin+"/atlas-comments/{name}/{episode}")
            with self.assertRaises(ValueError):s.catalog.config(b'{"sites":[]}')
            for path in (M["XML"][1]+"?extra=1",s.catalog.lookup[0]+"/../",M["XML"][0].replace("atlas","other")):
                with self.assertRaises(HTTPError) as result:get(path)
                self.assertEqual(result.exception.code,404)

if __name__=="__main__":unittest.main(verbosity=2)
