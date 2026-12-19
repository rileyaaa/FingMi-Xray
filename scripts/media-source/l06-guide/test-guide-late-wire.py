from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
import json
from pathlib import Path
import runpy
import time
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

# These fixtures are loopback only, even if the runner has a proxy.
urlopen=build_opener(ProxyHandler({})).open

ROOT=Path(__file__).resolve().parent
wire=runpy.run_path(str(ROOT/"test-guide-cold-wire.py"))
late=runpy.run_path(str(ROOT/"guide-late-live.py"))
base=wire["guide"]; ev=wire["evidence"];fixture=wire["FIXTURE"].read_bytes()

def epoch(offset,now=(12,0)):
    return int(datetime(2026,12,19,*now,tzinfo=timezone(timedelta(minutes=offset))).timestamp())

class Wire(unittest.TestCase):
    def test_templated_epg_is_the_ordinary_m3u_api_and_really_crosses_midnight(self):
        for offset in (0,345,765,-480):
            for hh in ((10,0),(22,50)):
                data,routes=late["fixtures"](base,ev,"http://127.0.0.1:37113",epoch(offset,hh),offset,fixture)
                self.assertEqual(data["/live.m3u"].splitlines()[0],b'#EXTM3U tvg-url="http://127.0.0.1:37113/day/{id}/{date}"')
                self.assertNotIn(base["GUIDE"],data)
                self.assertEqual(routes["A_BASE"],"/day/atlas-593-one/2026-12-19")
                self.assertEqual(routes["A_OLD"],"/day/atlas-593-one/2026-12-18")
                self.assertEqual(routes["B_BASE"],"/day/atlas-593-two/2026-12-19")
                a=json.loads(data[routes["A_OLD"]])["epg_data"][0]
                self.assertTrue(a["end"]<a["start"])
                self.assertEqual(a["title"],"Atlas One Delayed Previous Day")
                self.assertEqual(tuple(p["title"] for p in json.loads(data[routes["B_BASE"]])["epg_data"]),ev["ATLAS"][1])

    def test_true_delayed_a_cannot_finish_before_b_and_is_released_by_the_gate(self):
        adb=[]
        tv={"Clip":wire["Clip"],"D07Requests":wire["MediaRequests"],"adb":lambda *a,**kw:adb.append(a)}
        with late["serve"](tv,base,ev,fixture,epoch=epoch(0),offset=0) as (url,server,seen,entered,unblock):
            old="/day/atlas-593-one/2026-12-18"
            fresh="/day/atlas-593-two/2026-12-19"
            def open_json(path,method="GET"):
                with urlopen(Request(url+path,method=method),timeout=4) as reply:
                    self.assertEqual(reply.headers["Content-Type"],"application/json")
                    data=reply.read()
                    return json.loads(data) if data else None
            self.assertIsNone(open_json(old,"HEAD"))
            self.assertFalse(entered.is_set())
            with ThreadPoolExecutor(1) as threads:
                pending=threads.submit(open_json,old)
                try:
                    self.assertTrue(entered.wait(1))
                    actual=open_json(fresh)
                    self.assertEqual([x["title"] for x in actual["epg_data"]],list(ev["ATLAS"][1]))
                    self.assertFalse(pending.done())
                    stamp=time.monotonic()
                finally:
                    unblock.set()
                self.assertEqual(pending.result(timeout=2)["epg_data"][0]["title"],"Atlas One Delayed Previous Day")
            until=time.monotonic()+1
            while len(seen())<3 and time.monotonic()<until:time.sleep(.01)
            records=seen();self.assertEqual(len(records),3)
            late_a=[r for r in records if r.path==ev["PROGRAMME"][0] and r.outcome=="COMPLETE"]
            late_b=[r for r in records if r.path==ev["PROGRAMME"][1] and r.outcome=="COMPLETE"]
            self.assertEqual(len(late_a),1);self.assertEqual(len(late_b),1)
            self.assertLess(late_a[0].start,late_b[0].start)
            self.assertGreaterEqual(late_a[0].end,stamp)
            self.assertLess(late_b[0].end,late_a[0].end)
        self.assertEqual(len(adb),2)
        self.assertEqual(adb[0][:2],("reverse","--no-rebind"))
        self.assertEqual(adb[1],("reverse","--remove",adb[0][2]))

    def test_unknown_source_not_served_and_exit_is_bounded(self):
        adb=[]
        tv={"Clip":wire["Clip"],"D07Requests":wire["MediaRequests"],"adb":lambda *a,**kw:adb.append(a)}
        with self.assertRaisesRegex(ValueError,"synthetic exit"):
            with late["serve"](tv,base,ev,fixture,epoch=epoch(0),offset=0) as (url,server,seen,entered,unblock):
                with self.assertRaises(HTTPError) as error:urlopen(url+"/not-fixture",timeout=2)
                self.assertEqual(error.exception.code,404)
                self.assertFalse(entered.is_set());self.assertEqual(seen(),())
                raise ValueError("synthetic exit")
        self.assertTrue(unblock.is_set())
        self.assertEqual(adb[1],("reverse","--remove",adb[0][2]))

if __name__=="__main__":unittest.main(verbosity=2)
