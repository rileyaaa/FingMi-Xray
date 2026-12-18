from pathlib import Path
from types import SimpleNamespace
import runpy
import unittest

P=Path(__file__).resolve().parent
S=runpy.run_path(str(P/"tv-ci-resource-sample.py"))
F=runpy.run_path(str(P/"test-tv-ci-resource-budget.py"),run_name="fixture_context")
R=F["Q"]
owner=F["OWN"]
pid=F["PID"]


class Probe:
    def __init__(self,why=""):
        self.why=why
        self.commands=[]
        self.sampled=False
        self.who={"run":"333","attempt":"1"}
        self.record={"identity":self.who.copy(),"phase":"ANDROID_READY","tests":{"arm64-v8a":{
                     "install":"VERIFIED","apk_sha256":"a"*64,"cases":{"N04_PLAYBACK_CHURN":"STARTED"}}}}
        if why=="foreign-signed-state":self.record["identity"]={**self.who,"run":"old"}
        if why=="wrong-case":self.record["tests"]["arm64-v8a"]["cases"]={"N01_PLAYER":"STARTED"}

    def sh(self,*p,timeout):
        self.commands.append(p)
        if p==("getprop","ro.build.version.sdk"):return "28" if self.why=="old-sdk" else "30"
        if p==("pidof",R["PKG"]):return "641" if self.why=="replaced-pid" and self.sampled else pid
        assert p==("dumpsys","meminfo","-s",pid)
        self.sampled=True
        return F["raw"](97000,pid=("777" if self.why=="foreign-output" else pid))

    def window(self):
        return "f91" if self.why=="changed-window" and self.sampled else owner.home_window

    def clock(self):
        return 40000+(9500 if self.why=="too-slow" else 1500) if self.sampled else 40000

    def result(self):
        tv={"shell":self.sh,"REPORT":SimpleNamespace(who=self.who,load=lambda:self.record)}
        return S["read"](tv,R,owner,self.window,lambda:self.why!="active-player",self.clock,
                         isolation=lambda:((1,"lo"),(2,"eth0")) if self.why=="uplink" else ((1,"lo"),))


class Proof(unittest.TestCase):
    def test_one_exact_public_summary_bracketed_in_same_home_window(self):
        p=Probe()
        result=p.result()
        self.assertEqual(result.owner,owner)
        self.assertEqual(result.uptime_ms,40750)
        self.assertEqual(result.mem.pss,97000)
        self.assertEqual([cmd for cmd in p.commands if cmd[0]=="dumpsys"],[("dumpsys","meminfo","-s",pid)])
    def test_no_summary_on_wrong_scope_or_playing_baseline(self):
        for reason in ("foreign-signed-state","wrong-case","old-sdk","uplink","active-player"):
            p=Probe(reason)
            self.assertIsNone(p.result(),reason)
            self.assertFalse(p.sampled,reason)
    def test_checker_refuses_after_detected_replacement_or_too_slow(self):
        for reason in ("replaced-pid","changed-window","too-slow","foreign-output"):
            p=Probe(reason)
            self.assertIsNone(p.result(),reason)
            self.assertTrue(p.sampled,reason)


if __name__=="__main__":unittest.main(verbosity=2)
