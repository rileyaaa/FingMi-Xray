"""Use the actual L06 localhost adapter and the already reviewed authored MP4."""
from dataclasses import replace
from pathlib import Path
import runpy
from time import monotonic,sleep
import unittest
from urllib.request import Request

HERE=Path(__file__).resolve().parent
W=runpy.run_path(str(HERE/"test-guide-cold-wire.py"))
E=W["evidence"];F=W["guide"]
URL=W["urlopen"]
AT=E["ATLAS"]
PAGE=E["PAGE"]
def sample(t,pid,pos):return E["Read"](t,pid,"abc",0,pos,True,AT[0])

class Checks(unittest.TestCase):
    def read(self,url,range=None):
        req=Request(url,headers={"Range":range} if range else {})
        with URL(req,timeout=3) as res:
            return res.read()

    def receipt(self,server,receipts,boot,warm,pid=22):
        now=monotonic()+.015
        sizes=len(server.files[PAGE[0]])
        return dict(warm=(sample(warm+.13,11,1000),sample(warm+.40,11,1270)),
                    cold=(sample(now,pid,1000),sample(now+.29,pid,1290)),
                    warm_start=warm-.1,quit_at=boot-.08,relaunch_at=boot,
                    normal_exit_at=now+.51,xml_gets=tuple(x for x in receipts() if x.path==F["GUIDE"]),
                    receipt=receipts(),deadline=now+5,spans=server.l06_completed_spans(),media_size=sizes)
    def warm(self,url):
        w=monotonic()
        self.read(url+F["GUIDE"]);sleep(.60)
        return w
    def sample_after(self,mode):
        inst=W["Wire"]()
        with inst.scenario() as (url,s,receipts):
            warm=self.warm(url);self.read(url+PAGE[0])
            boot=monotonic();sleep(.012)
            split=len(s.files[PAGE[0]])//2
            if mode=="duplicate":
                self.read(url+PAGE[0]);self.read(url+PAGE[0])
            else:
                self.read(url+PAGE[0],f"bytes=0-{split-1}")
                if mode=="other":self.read(url+PAGE[1],f"bytes={split}-")
                else:self.read(url+PAGE[0],f"bytes={split + (1 if mode=='hole' else 0)}-")
            if mode=="xml":
                self.read(url+F["GUIDE"],"bytes=0-15")
            sleep(.025)
            proof=self.receipt(s,receipts,boot,warm)
            core={k:v for k,v in proof.items() if k not in ("spans","media_size")}
            return E["cold_reason"](**proof),E["cold_cache"](**core),proof
    def test_replay_ranges_are_real_and_two_full_transfers_safe(self):
        for k in ("complete","duplicate"):
            with self.subTest(k=k):
                fixed,baseline,_=self.sample_after(k)
                self.assertEqual(fixed,"COLD_GUIDE_VISIBLE_WITH_NO_XML_GET")
                self.assertIsNone(baseline)
    def test_gapped_body_or_wrong_station_is_not_current_full_media(self):
        for k in ("other","hole"):
            with self.subTest(k=k):
                fixed,baseline,_=self.sample_after(k)
                self.assertEqual(fixed,"GUIDE_CACHE_COLD_MEDIA_COVERAGE_MISSING")
                self.assertIsNone(baseline)
    def test_any_cold_xml_attempt_is_separate_even_if_partially_delivered(self):
        fixed,baseline,_=self.sample_after("xml")
        self.assertEqual(fixed,"GUIDE_CACHE_COLD_XML_REQUEST_ATTEMPT")
        self.assertIsNone(baseline)
    def test_each_bounded_state_is_specific_and_does_not_leak(self):
        _,_,proof=self.sample_after("complete")
        p=proof
        for changed,why in (
            (dict(cold=(replace(p["cold"][0],pid=11),replace(p["cold"][1],pid=11))),"GUIDE_CACHE_NEW_PID_MISSING"),
            (dict(cold=(p["cold"][0],replace(p["cold"][1],pos=0))),"GUIDE_CACHE_COLD_POSITION_PAIR"),
            (dict(warm=(p["warm"][0],replace(p["warm"][1],at=p["warm"][0].at))),"GUIDE_CACHE_WARM_POSITION_PAIR"),
            (dict(deadline=p["normal_exit_at"]),"GUIDE_CACHE_OWNED_CLOCK_ORDER"),
            (dict(xml_gets=()),"GUIDE_CACHE_WARM_XML_LEDGER_AMBIGUOUS"),
            (dict(spans=p["spans"]*100),"GUIDE_CACHE_COLD_MEDIA_COVERAGE_MISSING"),
        ):
            with self.subTest(why=why):
                self.assertEqual(E["cold_reason"](**{**p,**changed}),why)
                self.assertIsNone(E["cold_cache"](**{**p,**changed}))

if __name__=="__main__":unittest.main(verbosity=2)
