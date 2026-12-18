from dataclasses import replace
from pathlib import Path
import runpy
import unittest

Q=runpy.run_path(str(Path(__file__).with_name("tv-ci-resource-budget.py")))
P=Q["PKG"]
M=Q["M"]
PID="640"
OWN=Q["Owner"](PID,"5fb")
EX=Q["extract"]


def raw(pss,*,pid=PID,name=P,rss=None,swap=1547,kind="PSS"):
    if rss is None:rss=2*pss
    return f"""Applications Memory Usage (in Kilobytes):
Uptime: 126160 Realtime: 127650

** MEMINFO in pid {pid} [{name}] **

 App Summary
                       Pss(KB)                    Rss(KB)
                      --------                   --------
            Java Heap:   18000                      21000
          Native Heap:   24000                      29000
                 Code:   35000                      52000
                Stack:     320                       1200
             Graphics:    1000                       1960
        Private Other:    7200
               System:    9000

           TOTAL PSS: {pss}   TOTAL RSS: {rss}   TOTAL SWAP {kind}: {swap}

 Objects
               Views: 111         ViewRootImpl: 1
"""


def trace(means,*,tweak=None):
    t=20000
    ledger=Q["Order"](OWN,t)
    for cycle,mid in enumerate(means):
        if cycle:
            t+=42000
            event=Q["Release"](cycle,OWN,True,True,True,True,21000,t)
            if tweak in ("old-generation","no-body","wrong-window","short","no-back") and cycle==3:
                options={"old-generation":{"generation":2},"no-body":{"new_body_verified":False},
                    "wrong-window":{"owner":replace(OWN,home_window="changed")},
                    "short":{"minimum_dwell_ms":11000},"no-back":{"ordinary_back":False}}
                event=replace(event,**options[tweak])
            if not ledger.cycle(event):return ledger.classify()
        for k,delta in enumerate((-240,100,370)):
            pid=PID
            values={"pss":mid+delta}
            if tweak=="noise" and cycle==2 and k==2:values["pss"]+=12*M
            if tweak=="swap" and cycle==3 and k==1:values["swap"]=17*M
            if tweak=="swap-kind" and cycle==1 and k==0:values["kind"]="(KB)"
            sample=EX(raw(**values),pid)
            pt=Q["Point"](OWN,t+1800+2000*k,sample,True,True)
            if tweak=="still-playing" and cycle==4:pt=replace(pt,no_player=False)
            if tweak=="too-soon" and cycle==2:pt=replace(pt,uptime_ms=t+10)
            if not ledger.point(pt):return ledger.classify()
    return ledger.classify()


class Proof(unittest.TestCase):
    def test_android11_aggregate_not_other_process_or_objects(self):
        sample=EX(raw(95000),PID)
        self.assertEqual((sample.pss,sample.rss,sample.native_pss,sample.swap),(95000,190000,24000,1547))
        self.assertEqual(EX(raw(95000,kind="(KB)"),PID).swap_kind,"(KB)")
        for candidate in (raw(95000,pid="644"),raw(95000,name=P+":service"),
                          raw(95000)+raw(95000,pid="644"),raw(95000).replace("App Summary","summary"),
                          raw(0),raw(95000).replace("TOTAL PSS","UNEXPECTED PSS"),raw(95000)+"\0",
                          raw(95000).replace("TOTAL RSS:", "TOTAL RSS: -220"),
                          raw(95000).replace(" Objects"," TOTAL PSS: 12 TOTAL RSS: 30 TOTAL SWAP PSS: 0\n Objects")):
            with self.subTest(candidate=len(candidate)):
                self.assertIsNone(EX(candidate,PID))

    def test_no_churn_credit_for_missing_or_old_playback(self):
        for tweak in ("old-generation","no-body","wrong-window","short","no-back","still-playing","too-soon"):
            self.assertEqual(trace([94000]*5,tweak=tweak),Q["EMPTY"],tweak)
        self.assertEqual(trace([94000]*2),Q["EMPTY"])

    def test_bounded_and_growth_are_qualitative_only_within_this_scenario(self):
        self.assertEqual(trace([94000,95000,95300,94900,94700]),Q["BAND"])
        self.assertEqual(trace([94000,104000,117000,130000,138000]),Q["GROW"])
        self.assertEqual(trace([94000,124000,101000,130000,138000]),Q["NOISE"])
        for tweak in ("noise","swap","swap-kind"):
            self.assertEqual(trace([94000]*5,tweak=tweak),Q["NOISE"],tweak)


if __name__=="__main__":unittest.main(verbosity=2)
