import ast
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import http.server
from pathlib import Path
import re
import runpy
import threading
from time import monotonic
import time
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

# These fixtures are loopback only, even if the runner has a proxy.
urlopen=build_opener(ProxyHandler({})).open

HOME=Path(__file__).resolve().parent
REFERENCE=HOME.parent
FIXTURE=REFERENCE/"p10-external/res/raw/p10_control.mp4"
candidate=runpy.run_path(str(HOME/"guide-cold-cache.py"))
evidence=runpy.run_path(str(HOME/"guide-journey-evidence.py"))
guide=runpy.run_path(str(REFERENCE/"tv-ci-live-guide.py"))
cross=runpy.run_path(str(REFERENCE/"tv-ci-guide-cross-day.py"))

# Run just the exact existing normal-media QA handler and progress
# routines, without loading the Android runner or any other entry point.
NAMES={"D07_CLIPS","D07_PLAYLIST","D07Requests","Clip","D07Progress"}
runner=REFERENCE/"tv-emulator-test.py"
source=ast.parse(runner.read_text(), filename=str(runner))
selected=[node for node in source.body if
          (isinstance(node,ast.ClassDef) and node.name in NAMES) or
          (isinstance(node,ast.Assign) and len(node.targets)==1 and
           isinstance(node.targets[0],ast.Name) and node.targets[0].id in NAMES)]
assert len(selected)==len(NAMES)
def require(ok,code):
    if not ok:raise ValueError(code)
exec(compile(ast.Module(body=selected,type_ignores=[]),str(runner),"exec"))


class MediaRequests:
    def __init__(self):self.hits=[]
    def accept(self,path,at):self.hits.append((path,at))


class Wire(unittest.TestCase):
    def scenario(self):
        self.adb=[]
        tv={"Clip":Clip,"D07Requests":MediaRequests,"adb":lambda *a,**_k:self.adb.append(a)}
        return candidate["served"](tv,guide,cross,evidence,FIXTURE.read_bytes(),
                        epoch=int(datetime(2026,12,19,12,0,tzinfo=timezone.utc).timestamp()),offset=0)

    def done(self,receipts,count):
        stop=monotonic()+1
        while monotonic()<stop:
            got=receipts()
            if len(got)==count and all(x.end>x.start for x in got):return got
            time.sleep(.01)
        self.fail("request ledger not finalized")

    def test_all_attempts_and_complete_get_are_different(self):
        with self.scenario() as (url,server,receipts):
            route=guide["GUIDE"]
            with urlopen(url+route,timeout=2) as res:
                self.assertEqual(res.read(),server.files[route])
                self.assertEqual(res.headers["Content-Type"],"application/xml")
            with urlopen(Request(url+route,method="HEAD"),timeout=2) as res:
                self.assertEqual(res.read(),b"")
            with urlopen(Request(url+route,headers={"Range":"bytes=0-18"}),timeout=2) as res:
                self.assertEqual(len(res.read()),19)
            self.assertEqual([x.outcome for x in self.done(receipts,3)],["COMPLETE","FAILED","FAILED"])
        self.assertEqual(len(self.adb),2)
        self.assertEqual(self.adb[0][:2],("reverse","--no-rebind"))
        self.assertEqual(self.adb[0][2],self.adb[0][3])
        self.assertEqual(self.adb[1],("reverse","--remove",self.adb[0][2]))

    def test_parallel_paths_stay_owned_and_different_epoch_restarts_prior_journal(self):
        with self.scenario() as (url,server,receipts):
            path=[guide["GUIDE"],*guide["CLIPS"]]*3
            def get(route):
                with urlopen(url+route,timeout=2) as res:return route,res.read()
            with ThreadPoolExecutor(4) as threads:
                for p,b in threads.map(get,path):self.assertEqual(b,server.files[p])
            got=self.done(receipts,len(path))
            self.assertCountEqual([x.path for x in got],path)
            self.assertTrue(all(x.outcome=="COMPLETE" and x.start<x.end for x in got))
            old=server.d07_requests
            server.d07_requests=MediaRequests()
            get(guide["CLIPS"][0])
            self.assertEqual(len(self.done(receipts,len(path)+1)),10)
            self.assertEqual(len(old.hits),9)
            self.assertEqual(len(server.d07_requests.hits),1)

    def test_owned_reverse_removed_on_failure_without_touching_other_mapping(self):
        with self.assertRaisesRegex(ValueError,"synthetic stop"):
            with self.scenario():
                raise ValueError("synthetic stop")
        self.assertEqual(len(self.adb),2)
        self.assertEqual(self.adb[-1],("reverse","--remove",self.adb[0][2]))

if __name__=="__main__":unittest.main(verbosity=2)
