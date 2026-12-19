"""Ordinary switch and late-guide sidecar with real localhost + fake Android."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
import runpy
import time
from unittest import TestCase,main
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
cold=runpy.run_path(str(ROOT/"test-guide-cold-journey.py"))
wire=runpy.run_path(str(ROOT/"test-guide-late-wire.py"))
late=wire["late"];base=wire["base"];fixture=wire["fixture"]
Fake=cold["Fake"]; Stop=cold["Stop"]


class LateFake(Fake):
    def __init__(self,variant="normal"):
        super().__init__(variant)
        self.station=0;self.hold=None;self.future=None;self.refetched=False
        self.pool=ThreadPoolExecutor(1)
    def read(self):
        v=super().read()
        return (str(self.station),v[1],v[2]) if v else None
    def select(self,origin,server):
        self.origin=origin;self.state="LIVE"
        self.request("/live.m3u");self.request(base["CLIPS"][0])
        self.request("/day/atlas-593-one/2026-12-19")
        self.future=self.pool.submit(self.request,"/day/atlas-593-one/2026-12-18")
    def controls(self,mode,timeout):
        if mode=="LG_ROWS":return self.station==0 and self.state=="GUIDE"
        if mode=="LG_SECOND_LIST":return self.station==1 and self.state=="LIST"
        if mode=="LG_SECOND_ROWS":
            if self.variant=="refetched" and self.hold.is_set() and not self.refetched:
                self.request("/day/atlas-593-two/2026-12-19")
                self.refetched=True
                time.sleep(.02)
            return self.station==1 and self.state=="GUIDE"
        return super().controls(mode,timeout)
    def key(self,tv,key,code):
        if key!="DPAD_DOWN":return super().key(tv,key,code)
        self.require(self.state=="LIVE" and self.station==0,"MOCK_SWITCH_SURFACE")
        self.keys.append((self.epoch,self.state,key))
        if self.variant=="too_early":
            self.hold.set()
            self.future.result(timeout=3)
            # Let the completed old body reach the ledger before B opens.
            time.sleep(.04)
        if self.variant!="wrong_station":self.station=1
        self.pos=0
        self.request(base["CLIPS"][1]);self.request("/day/atlas-593-two/2026-12-19")
    def run_late(self):
        serve=late["run"].__globals__["serve"]
        @contextmanager
        def test_serve(*args,**kwargs):
            with serve(*args,**kwargs) as con:
                self.hold=con[-1]
                yield con
        tv={"require":self.require,"wait":self.wait,"shell":self.shell,"adb":self.adb,
            "Clip":wire["wire"]["Clip"],"D07Requests":wire["wire"]["D07Requests"],"D07Progress":wire["wire"]["D07Progress"],"select_playlist":self.select,
            "d07_initial":self.d07,"d07_session":self.read,
            "media_state":lambda:(0,-1) if self.state=="HOME" else (3,self.pos)}
        vod={"current_window":lambda _tv,n:self.state=="HOME" and n=="HomeActivity","dpad_key":self.key}
        try:
            with patch.object(late["socket"],"if_nameindex",lambda:[(1,"lo")]),                  patch.dict(late["run"].__globals__,{"serve":test_serve}):
                return late["run"](tv,vod,base,fixture,self.controls,
                            lambda live_pid:self.pid==live_pid and self.state=="HOME" and self.variant!="session_remains",
                            self.phases.append,stock=("arm64-v8a",30,True,True),deadline=time.monotonic()+420)
        finally:
            self.pool.shutdown(wait=True)


class LateJourney(TestCase):
    def test_actual_loopback_switch_then_only_old_reply_release(self):
        f=LateFake()
        self.assertTrue(f.run_late())
        self.assertEqual(f.phases,["OLD_BODY_FINISHED_B_RETAINED"])
        self.assertEqual([k for _,_,k in f.keys],["DPAD_CENTER","DPAD_RIGHT","BACK","DPAD_DOWN",
                                                  "DPAD_CENTER","DPAD_RIGHT","BACK","BACK"])
        self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))

    def test_wrong_title_early_reply_and_b_refetch_are_not_false_passes(self):
        for variant,why in (("wrong_station","B_MEDIA_UNWITNESSED"),("too_early","OLD_RESPONSE_OR_CANCEL_UNWITNESSED"),
                            ("refetched","RESULT_WITNESS_REFUSED"),("session_remains","NORMAL_EXIT_UNWITNESSED")):
            with self.subTest(variant=variant):
                f=LateFake(variant)
                with self.assertRaisesRegex(Stop,"^GUIDE_LATE_"+why+"$"):f.run_late()
                self.assertEqual(f.phases,[])
                self.assertEqual(f.adb_log[-1][:2],("reverse","--remove"))
                self.assertEqual([k for _,_,k in f.keys].count("DPAD_DOWN"),1)

if __name__=="__main__":main(verbosity=2)
