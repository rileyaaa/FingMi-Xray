"""Real v123 validators + API30 stdout doubles. No Android calls."""
from pathlib import Path
from types import SimpleNamespace as N
import json
import runpy
import tempfile
from unittest import TestCase, TextTestRunner, defaultTestLoader

D=Path(__file__).resolve().parent
M=runpy.run_path(str(D/"tail.py"))
F=runpy.run_path(str(D.parent/"adaptive-release/test-adaptive-release.py"))
R=M["A"]; C=runpy.run_path(str(D.parent/"tv-ci-receipt.py"))
P=R["PKG"]; ABI="arm64-v8a"

def tree(*,title="AtlasMKVProof"):
    def n(i,b,attrs="",body=""):
        return f'<node resource-id="{P}:id/{i}" package="{P}" enabled="true" bounds="{b}" {attrs}>{body}</node>'
    name=n("name","[490,25][876,71]",f'text="{title}"')
    video=n("video","[24,24][464,272]",'class="android.widget.FrameLayout" focusable="true" focused="true"')
    return '<hierarchy rotation="0">'+n("progressLayout","[0,0][1280,720]",body=video+name)+'</hierarchy>'

class Guest(F["Guest"]):
    def __init__(self,fault="",seconds=100):
        super().__init__(fault);self.seconds=seconds
        self.temp=set();self.reads=0
        self.full_reads=[]
        self.r=R["Probe"](self.env(),self.now()+seconds,now=self.now,nap=self.nap,links=self.namespace)
        self.tester=M["Tail"](self.r,self.shell)

    def shell(self,*args,timeout,check=True):
        if args==("input","dpad","keyevent","KEYCODE_BACK"):
            self.backs+=1
            self.commands.append(args)
            self.t+=.04
            if self.fault=="wrong_ack":return N(returncode=0,stdout="untrusted keyboard ACK")
            if self.backs==2 or self.fault=="early_home":self.phase="Home"
            return N(returncode=0,stdout="")
        if args[:2]==("uiautomator","dump"):
            self.t+=.24 if self.fault!="late_xml" else timeout
            self.temp.add(args[2]);self.commands.append(args)
            return N(returncode=0,stdout="UI hierchary dumped to: "+args[2])
        if args[0]=="cat":
            assert args[1] in self.temp
            self.commands.append(args);self.t+=.15
            raw=tree(title="different clip" if self.fault=="wrong_title_xml" else "AtlasMKVProof")
            if self.fault=="changed_record":self.fault="unstable_window"
            if self.fault=="still_full":
                raw=raw.replace("[24,24][464,272]","[0,0][1280,720]")
            return N(returncode=0,stdout=raw)
        if args[:2]==("rm","-f"):
            assert args[2] in self.temp
            self.commands.append(args);self.t+=.08
            if self.fault=="failed_cleanup":return N(returncode=1,stdout="")
            self.temp.remove(args[2]);return N(returncode=0,stdout="")
        return super().shell(*args,timeout=timeout,check=check)

    def control(self,mode,*,timeout):
        self.full_reads.append(mode)
        return mode=="OWNED_FULLSCREEN" and self.fault!="unowned_full"

    def read(self,*,timeout):
        self.reads+=1
        r=super().read(timeout=timeout)
        if self.fault=="switched_session" and self.backs:r.record_tag="new"
        if self.fault=="clip_end":r.position=45_000
        return r

    def run_mkv(self):
        if self.r.arm_home(F["PIN"])!="VERIFIED":return "GATE"
        self.phase="Video"
        return self.tester.back(self.read,self.complete,self.bump,self.control)

class Test(TestCase):
    def test_exact_structure_unique_focused_compact(self):
        raw=tree();self.assertIsNotNone(M["compact"](raw))
        bad=[raw.replace('rotation="0"','rotation="3"'),raw.replace("AtlasMKVProof","Other"),
             raw.replace("focused=\"true\"","focused=\"false\""),
             raw.replace("android.widget.FrameLayout","android.view.View"),
             raw.replace("[24,24][464,272]","[0,0][1280,720]"),raw.replace("[490,25][876,71]","[450,25][876,71]"),
             raw.replace(P+":id/name",P+":id/control"),raw.replace(P+":id/name",P+":id/video"),
             raw.replace('enabled="true"','enabled="false"'),
             raw.replace("</hierarchy>","<node package='foreign'/></hierarchy>"),
             "<!DOCTYPE foo>"+raw,raw[:43]]
        for x in bad:self.assertIsNone(M["compact"](x))
    def test_one_full_back_then_one_owned_compact_back(self):
        g=Guest()
        self.assertEqual(g.run_mkv(),"VERIFIED")
        self.assertEqual((g.backs,g.temp,g.full_reads,g._traffic),(2,set(),["OWNED_FULLSCREEN"],2))
        self.assertLess(g.commands.index(next(x for x in g.commands if x[0]=="rm")), len(g.commands)-10)
        self.assertEqual(g.tester.back(g.read,g.complete,g.bump,g.control),"BUDGET_NOT_RUN")
        assert all(not (x[0]=="input" and x[-1]!="KEYCODE_BACK") for x in g.commands)
    def test_zero_keys_when_not_identified(self):
        for fault,expect in (("scope","GATE"),("unowned_full","FULL_NOT_WITNESSED"),
            ("partial_body","OWNER_NOT_WITNESSED"),("wrong_title","PLAYING_NOT_WITNESSED"),
            ("other_pid","OWNER_NOT_WITNESSED"),("clip_end","PLAYING_NOT_WITNESSED")):
            g=Guest(fault);self.assertEqual((g.run_mkv(),g.backs,g.temp),(expect,0,set()),fault)
    def test_no_blind_second_back(self):
        for fault,expect in (("wrong_ack","KEY_NOT_ACKNOWLEDGED"),("early_home","COMPACT_NOT_WITNESSED"),
            ("wrong_title_xml","COMPACT_NOT_WITNESSED"),("still_full","COMPACT_NOT_WITNESSED"),
            ("failed_cleanup","XML_CLEANUP_FAILED"),("switched_session","PLAYING_NOT_WITNESSED")):
            g=Guest(fault);self.assertEqual((g.run_mkv(),g.backs),(expect,1),fault)
            self.assertEqual(bool(g.temp),fault=="failed_cleanup")
    def test_must_release_without_new_get(self):
        for fault,expected in (("late_http","LATE_HTTP"),("tail_service","RELEASE_NOT_WITNESSED"),
                               ("truncated","RELEASE_NOT_WITNESSED"),("changed_home","HOME_NOT_WITNESSED")):
            g=Guest(fault);self.assertEqual((g.run_mkv(),g.backs,g.temp),(expected,2,set()),fault)
    def test_case_receipt_requires_ordered_play_pause_resume_return(self):
        with tempfile.TemporaryDirectory() as folder:
            who=dict(run="501",attempt="1",source="a"*40,job="android-test")
            a=C["Receipt"](Path(folder)/"bundle",who)
            a.start(media=True,mkv_only=True,mkv_owned=True)
            for stage in ("RUNNER_READY","AVD_READY","ANDROID_READY"):a.advance(stage)
            for state in ("STARTED","VERIFIED"):a.install(ABI,state)
            for state in ("STARTED","VERIFIED"):a.case(ABI,"MEDIA_HOME",state)
            a.case(ABI,"MEDIA_MKV","STARTED")
            def put(k,v="VERIFIED"):a.observe(ABI,"MEDIA_MKV_"+k,v)
            with self.assertRaises(ValueError):put("BACK_RELEASE")
            with self.assertRaises(ValueError):put("AUDIO")
            put("FOREGROUND");put("REQUESTS");put("POSITION","POSITION_ADVANCED");put("PLAYBACK")
            with self.assertRaises(ValueError):put("RESUME")
            put("PAUSE");put("RESUME");put("BACK_RELEASE")
            a.case(ABI,"MEDIA_MKV","VERIFIED");a.finish()
            report=a.load()
            self.assertEqual((report["v"],report["final"]),(123,"VERIFIED_MKV_OWNED_CONTROL"))
            self.assertLess((a.folder/"receipt.json").stat().st_size,8192)
            self.assertEqual(C["version_for_mode"]("synthetic-media"),122)
            self.assertEqual(C["version_for_mode"]("synthetic-hls"),121)

def check():
    suite=defaultTestLoader.loadTestsFromTestCase(Test)
    result=TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise ValueError("MKV_NORMAL_HOST_PREFLIGHT_REFUSED")
    print("MKV_NORMAL_CONTROL_RECEIPT",result.testsRun,"offline fake-ADB groups, no Android")

if __name__=="__main__":check()
