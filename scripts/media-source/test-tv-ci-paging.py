"""Stock V02 path simulation + real synthetic HTTP; no ADB or Android."""
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from http.client import HTTPConnection
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).parent
V=runpy.run_path(str(HERE/"tv-ci-vod-pager.py"))
P=V["P"]
M=runpy.run_path(str(HERE/"tv-ci-media.py"))
S=runpy.run_path(str(HERE/"tv-ci-lane.py"))
R=runpy.run_path(str(HERE/"tv-ci-receipt.py"))

class Stop(Exception):pass

class Rig:
    start=.1
    def __init__(self,width,fault=""):
        self.width,self.fault=width,fault
        self.pos=0
        self.reads=0
        self.t=2.
        self.do=[]
        self.out=[]
        self.sent=[(1,1.3)]
        self.done=[(1,1.5)]

    def now(self):return self.t

    def read(self):
        self.reads+=1
        if self.fault=="window swap" and self.do:raise Stop("V02_WINDOW_REPLACED")
        if self.do and (self.fault=="post-key no view" or
                        self.fault=="post-key mixed" and int(self.t*4)%2==0):
            return None
        p=self.pos//36+1
        cards=(1 if p==1 else 2,1 if p==1 else 2,p,self.pos%36)
        hide=(self.pos>=self.width or self.fault=="hidden initial")
        if self.fault=="unanchored hide" and not self.do and self.reads>=2:hide=True
        top=80 if not hide or self.fault=="no relayout" else 4
        return M["PagerSnapshot"](not hide,top,cards)

    def cmd(self,key):
        self.do.append(key);self.t+=.25
        if self.fault in ("first input stays","post-key no view","post-key mixed"):return
        if self.fault=="wrong direction" and self.pos==0:self.pos=17;return
        self.pos=max(0,min(71,self.pos+{"DPAD_UP":-self.width,"DPAD_DOWN":self.width,"DPAD_RIGHT":1}[key]))
        if self.pos>=36 and not any(p==2 for p,_ in self.sent):
            self.sent.append((2,self.now()-.025))
            if self.fault!="missing body":self.done.append((2,self.now()-.01))
        if self.pos>=72-self.width and not any(p==3 for p,_ in self.sent):
            self.sent.append((3,self.now()-.02))
            self.done.append((3,self.now()-.01))
        if self.pos==71 and self.fault=="extra page":
            self.sent.append((4,self.now()-.01))

    def snapshot(self):return tuple(self.sent),tuple(self.done)

    def require(self,b,f):
        if not b:raise Stop(f)

    def wait(self, check, reason, seconds):
        end=self.t+seconds
        while self.t<end:
            val=check()
            if val:return val
            self.t+=.25
        raise Stop(reason)

    def delay(self,s):
        self.t+=s
        if self.fault=="late extra page":
            self.sent.append((4,self.now()-.01))

    def run(self):
        return V["navigate"](SimpleNamespace(wait=self.wait,require=self.require,Stop=Stop,read=self.read,key=self.cmd,
                        owner=(42,"window"),now=self.now,delay=self.delay),self,self.out.append,anchor=self.start,deadline=300.)


class Tests(unittest.TestCase):
    def test_only_remote_grid_movements_reach_real_terminal_no_page4(self):
        for width in (3,4,5,6,8,9):
            with self.subTest(cols=width):
                trial=Rig(width)
                self.assertTrue(trial.run())
                self.assertEqual(trial.pos,71)
                self.assertEqual(trial.do[-6:],["DPAD_UP","DPAD_DOWN"]*3)
                self.assertEqual(trial.out,["EXACT_FIRST_PAGE_VISIBLE_AND_REQUESTED",
                  "EXACT_NEW_PAGE_VISIBLE_AFTER_REMOTE_FOCUS","DECLARED_EMPTY_TERMINAL_NO_EXTRA_AFTER_THREE_RETURNS"])

    def test_proof_not_inferred_from_stationary_or_wrong_focus_or_extra_request(self):
        for flaw,reason in (
             ("first input stays","V02_POST_KEY_FOCUS_STATIONARY"),
             ("post-key no view","V02_POST_KEY_READBACK_UNAVAILABLE"),
             ("post-key mixed","V02_FOCUS_MOVE_UNWITNESSED"),
             ("wrong direction","V02_UNEXPECTED_FOCUS_DIRECTION_OR_PAGE"),
             ("window swap","V02_WINDOW_REPLACED"),("missing body","V02_SECOND_PAGE_NOT_WITNESSED"),
             ("extra page","V02_UNEXPECTED_FOCUS_DIRECTION_OR_PAGE"),("late extra page","V02_EXTRA_PAGE_AFTER_TERMINAL")):
            with self.subTest(flaw=flaw):
                trial=Rig(6,flaw)
                with self.assertRaisesRegex(Stop,reason):trial.run()
                self.assertNotIn("DECLARED_EMPTY_TERMINAL_NO_EXTRA_AFTER_THREE_RETURNS",trial.out)
                if flaw in ("first input stays","post-key no view","post-key mixed"):self.assertEqual(trial.do,["DPAD_DOWN"])

    def test_known_wire_only_never_resource_text_or_window(self):
        for value,ok in (("H;72;1,2,2,35",True),("N;0;1,2,2,35",True),("1,2,2,35",False),
                         ("17;H;72;1,2,2,35",False),("N;4097;1,2,2,35",False),
                         ("N;0;2,2,1,30",False),("N;0;1,2,2,36",False),
                         ("N;0;1,2,2,035",False),("N;0;1,3,2,02",False),
                         ("I;0;1,2,2,1",False),("N;0;1,2,2,1;other",False)):
            reply=SimpleNamespace(returncode=0,stdout="INSTRUMENTATION_STATUS: probe=VOD_PAGER_FIXED;"+value+
               "\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n")
            got=M["parse_control_output"]("VOD_PAGER",reply)
            self.assertEqual(bool(got),ok)
            if ok:
                h,top,_=value.split(";")
                self.assertEqual(got.snapshot,M["PagerSnapshot"](h=="H",int(top),(1,2,2,35)))
        self.assertIsNone(V["rank"]((1,2,3,11)))

    def test_actual_activity_token_or_pid_may_not_change_while_reading(self):
        for stale in (False,True):
            owner=["real-tv-activity",42]
            report=M["PagerSnapshot"](True,72,(1,1,1,0))
            def bound():
                if owner!=["real-tv-activity",42]:raise Stop("V02_WINDOW_REPLACED")
            def controls(mode,timeout):
                self.assertEqual((mode,timeout),("VOD_PAGER",4))
                if stale:owner[0]="other-activity-token"
                return M["PagerControlEvidence"](True,"VERIFIED",report)
            if stale:
                with self.assertRaisesRegex(Stop,"V02_WINDOW_REPLACED"):V["cursor"](controls,bound)
            else:
                self.assertEqual(V["cursor"](controls,bound),report)

    def test_hidden_header_requires_initial_category_down_same_window_and_relayout(self):
        for fault,reason,actions in (("hidden initial","V02_FIRST_PAGE_NOT_WITNESSED",[]),
            ("unanchored hide","V02_FOCUS_REPLACED",[]),
            ("no relayout","V02_POST_KEY_READBACK_UNAVAILABLE",["DPAD_DOWN"]),
            ("window swap","V02_WINDOW_REPLACED",["DPAD_DOWN"])):
            with self.subTest(fault=fault):
                trial=Rig(6,fault)
                with self.assertRaisesRegex(Stop,reason):trial.run()
                self.assertEqual(trial.do,actions)
                self.assertNotIn("EXACT_NEW_PAGE_VISIBLE_AFTER_REMOTE_FOCUS",trial.out)

    def test_real_loopback_paging_bodies_terminal_and_fresh_catalog(self):
        poster=runpy.run_path(str(HERE/"tv-ci-vod.py"))["synthetic_poster"]()
        calls=[]
        with P["loopback"]({"adb":lambda *args,**kw:calls.append(args)},poster) as (url,journal):
            def fetch(path,verb="GET"):
                pipe=HTTPConnection("127.0.0.1",int(url.rsplit(":",1)[-1]),timeout=2)
                try:
                    pipe.request(verb,path)
                    got=pipe.getresponse()
                    return got.status,got.read()
                finally:pipe.close()
            cfg=json.loads(fetch(P["CONFIG"])[1])
            self.assertEqual(cfg["sites"][0]["api"],url+"/category.json")
            self.assertEqual(fetch(P["POSTER"]),(200,poster))
            self.assertEqual(json.loads(fetch("/category.json")[1])["class"],[{"type_id":"1","type_name":P["ROOT"]}])
            for i in range(1,4):
                link="/category.json?ac=detail&t=1&pg="+str(i)
                self.assertEqual(fetch(link,"HEAD"),(200,b""))
                status,doc=fetch(link);doc=json.loads(doc)
                self.assertEqual((status,doc["page"],doc["pagecount"]),(200,i,3))
                self.assertEqual(tuple(row["vod_name"] for row in doc["list"]),P["NAMES"].get(i,()))
        self.assertEqual([op[:2] for op in calls],[("reverse","--no-rebind"),("reverse","--remove")])
        self.assertEqual(tuple(p for p,_ in journal.snapshot()[0]),(1,2,3))
        self.assertEqual(tuple(p for p,_ in journal.snapshot()[1]),(1,2,3))
        self.assertTrue(journal.has("config") and journal.has("home"))

    def test_paging_actual_batch_dispatch_only_av1_and_category(self):
        runner=runpy.run_path(str(HERE/"tv-emulator-test.py"))
        batch=runner["batch"]
        stages=[]
        calls=[]
        @contextmanager
        def helper(*_):
            yield object()
        def shell(*args,**_):
            calls.append(args)
            if args==("pm","clear",runner["PKG"]):return "Success"
            if args==("dumpsys","activity","lastanr"):return ""
            self.fail(f"unplanned shell verb {args[:2]}")
        def adb(*args,**_):
            calls.append(args)
            if args==("uninstall",runner["PKG"]):return "Success"
            if args[:1]==("logcat",):return ""
            self.fail(f"unplanned adb verb {args[:2]}")
        def codec(_tv,_cat,_media,case,*args,**_):
            stages.append(case)
            # Preserve the overall failure if a real codec sample did not
            # finish, yet allow the remaining codec to test.
            if case=="P05_AV1":return False
            return True
        def load(path):
            name=Path(path).name
            if name=="tv-ci-vod-pager.py":
                def queue(*_,**kw):
                    stages.append("V02_CATEGORY")
                    return True
                return {"run":queue}
            if name=="tv-ci-vod-codec.py":return {"run":codec}
            if name=="tv-ci-vod.py":return {}
            self.fail(f"out-of-scope fixture module {name}")
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"sample.mp4").write_bytes(b"synthetic")
            who={"run":"220","attempt":"1","source":"b"*40,"job":"android-test"}
            receipt=R["Receipt"](root/"receipt",who)
            receipt.start(regression=True,paging=True)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):receipt.advance(phase)
            env=dict(REPORT=receipt,adb=adb,shell=shell,
                package_info=lambda *a:stages.append("INSTALL"),manifest=lambda *a:stages.append("A02"),start=lambda:None,
                MEDIA={"MEDIA":{},"helper":helper},runpy=SimpleNamespace(run_path=load))
            with StringIO() as test_output, patch.dict(batch.__globals__,env), redirect_stdout(test_output):
                outcome=batch("arm64-v8a",root/"arm64.apk",root,"a"*64,regression=({"MKV":{"/tracks.mkv":b"synthetic"}},time.monotonic()+300.))
                simulated=test_output.getvalue().splitlines()
            scoped=[s for s in simulated if s.startswith("arm64-v8a TV_ACCEPTANCE_CASE_START ")]
            self.assertEqual(tuple(line.split()[-1] for line in scoped),R["PAGING_CASES"])
            print("HOST_STOCK_DISPATCH_CHECKED",len(scoped),"mock ADB; not Android")
            self.assertEqual(stages,["INSTALL","A02","V02_CATEGORY","P05_AV1"])
            self.assertEqual(outcome,["P05_AV1"])
            self.assertEqual(calls.count(("pm","clear",runner["PKG"])),2)
            self.assertEqual(calls.count(("uninstall",runner["PKG"])),1)
            observed=receipt.load()["tests"]["arm64-v8a"]["cases"]
            self.assertEqual(observed.get("P05_AV1"),"NOT_RUN")
            self.assertEqual(observed.get("V02_CATEGORY"),"VERIFIED")
            self.assertFalse(R["complete"](receipt.load()))

    def test_lane_scope_and_receipt_and_package_only(self):
        mark=b"mode=full\nscope=tv-paging\nrun=20261218t092000z-01\n"
        with TemporaryDirectory() as scratch:
            root=Path(scratch); path=root/".ac/fingmi593-tv-test";path.parent.mkdir();path.write_bytes(mark)
            self.assertEqual(S["select_mode"](root),"full")
            self.assertTrue(S["tv_paging"](root))
            for mode in ("tv_coverage","tv_navigation","tv_remote","xray_probe"):
                self.assertFalse(S[mode](root))
            for bad in (mark+b"probe=xray-call\n",mark+b"\n",mark.replace(b"092000",b"256100")):
                path.write_bytes(bad)
                with self.assertRaises(ValueError):S["select_mode"](root)
        wf=(HERE.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()
        self.assertIn("scope=tv-(return|remote|navigation|coverage|paging)",wf.split("Type-check all TV App sources",1)[1].split("else",1)[0])
        self.assertIn("--stage-package",wf.split("Type-check all TV App sources",1)[1].split("else",1)[0])
        self.assertEqual(R["case_order"](R["PAGING_VERSION"]),("A02","V02_CATEGORY","P05_AV1"))
        self.assertEqual(R["case_order"](R["COVERAGE_VERSION"]),("A02","V10_QUEUE","P05_VP9","P05_HEVC","P05_AV1"))

if __name__=="__main__":unittest.main(verbosity=2)
