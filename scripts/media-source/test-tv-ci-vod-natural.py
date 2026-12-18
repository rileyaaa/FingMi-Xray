
"""Offline authored VOD EOF, no Android, no third-party endpoint."""
from dataclasses import dataclass,replace
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from unittest.mock import patch
from http.client import HTTPConnection
import json
from pathlib import Path
import runpy
import subprocess
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest

P=Path(__file__).parent
N=runpy.run_path(str(P/"tv-ci-vod-natural.py"))
V=runpy.run_path(str(P/"tv-ci-vod.py"))
M=runpy.run_path(str(P/"tv-ci-media-proof.py"))
A,B=N["ORDER"]
MO=N["Moment"]
class Stop(Exception):pass

@dataclass(frozen=True)
class Sample:
    position:int
    updated:int
    owner:tuple=(41,10040,0)
    record_tag:str="ordinary-local"
    status:str="PLAYING"
    title:str="TITLE_MATCH"
    active:bool=True
    speed:float=1.

def mk(label,t,pos,up,**kw):
    return MO(label,"video-self",t,Sample(pos,up,**kw))

def clean():
    return [mk(A,2.,1500,50_000),mk(A,5.,4500,53_000),mk(A,8.,7500,56_000),
            mk(A,11.,10500,59_000),mk(B,12.5,0,60_500),mk(B,15.5,3000,63_500)]

class Run:
    def __init__(self,items,bodies=N["FILES"]):
        self.items=iter(items);self.t=0.
        self.bodies=set(bodies);self.emit=[]
        self.remaining=[]
    def now(self):return self.t
    def require(self,value,label):
        if not value:raise Stop(label)
    def observe(self):
        value=next(self.items,None)
        if value is None:self.t+=.35
        else:self.t=value.seen
        return value
    def wait(self,fn,label,seconds):
        until=self.t+seconds
        while self.t<until:
            if fn():return True
        raise Stop(label)
    def run(self):
        interface=SimpleNamespace(now=self.now,observe=self.observe,require=self.require,wait=self.wait,
                                  pid=41,window="video-self",fresh=lambda file:file in self.bodies)
        # No method to send keys, launch or seek can exist in this monitor.
        return N["watch"](interface,M,self.emit.append,start=0.,deadline=58.)

class Cases(unittest.TestCase):
    def test_good_natural_next_exact_time_new_title_and_body(self):
        source=clean()
        end=mk(A,12.12,12_000,60_110,status="STOPPED",active=False)
        it=Run(source[:4]+[end,source[4],replace(source[4],seen=13.1),replace(source[4],seen=14.9)]+source[5:])
        self.assertTrue(it.run())
        self.assertEqual(it.emit,["ORIGINAL_BODY_AND_OWNED_EPISODE_STARTED","ORIGINAL_NEAR_END_WITHOUT_FURTHER_INPUT",
            "DIFFERENT_SUCCESSOR_BODY_AND_NEW_ADVANCING_PUBLICATIONS"])
    def test_prefetched_full_body_is_not_success_without_new_episode(self):
        it=Run(clean()[:4])
        with self.assertRaisesRegex(Stop,"V10_END_SUCCESSOR_NOT_WITNESSED"):it.run()
        self.assertEqual(len(it.emit),2)
    def test_delayed_or_missing_successor_body_is_not_playback_gate(self):
        it=Run(clean(),[N["FILES"][0]])
        with self.assertRaisesRegex(Stop,"V10_END_SUCCESSOR_NOT_WITNESSED"):it.run()
        self.assertEqual(len(it.emit),2)
    def test_early_successor_owner_mismatch_dark_clock_and_stale_view_fail_closed(self):
        cases=[
            (clean()[:3]+clean()[4:],"V10_END_SUCCESSOR_BEFORE_TAIL"),
            (clean()[:3]+[mk(A,9.,8000,57_500,status="STOPPED")],"V10_END_ORIGINAL_STOPPED_PREMATURELY"),
            (clean()[:4]+[mk(B,11.2,0,59100)],"V10_END_SUCCESSOR_TIME_UNWITNESSED"),
            (clean()[:4]+[mk(B,12.5,0,60500,owner=(42,10040,0))],"V10_END_OWNER_OR_STATE_CHANGED"),
            (clean()[:4]+[replace(clean()[4],window="reopened")],"V10_END_OWNER_OR_STATE_CHANGED"),
            (clean()[:4]+[mk(B,12.5,0,60500,record_tag="new")],"V10_END_SESSION_REPLACED"),
            (clean()[:4]+[mk(B,12.5,0,60500,title="TITLE_OTHER")],"V10_END_OWNER_OR_STATE_CHANGED"),
            (clean()[:4]+[mk(B,12.5,0,60500,status="PAUSED")],"V10_END_OWNER_OR_STATE_CHANGED"),
            (clean()[:5]+[replace(clean()[4],seen=15.5)],"V10_END_SUCCESSOR_NOT_WITNESSED"),
            (clean()[:5]+[mk(B,15.5,300,60200)],"V10_END_SUCCESSOR_PROGRESS_REVERSED"),
            (clean()[:5]+[mk(A,15.5,1500,63500)],"V10_END_WRONG_EPISODE_RETURNED"),
        ]
        for inputs,bad in cases:
            with self.subTest(bad=bad):
                i=Run(inputs)
                with self.assertRaisesRegex(Stop,bad):i.run()
                self.assertNotIn("DIFFERENT_SUCCESSOR_BODY_AND_NEW_ADVANCING_PUBLICATIONS",i.emit)
    def test_terminal_natural_end_does_not_wrap_or_confuse_pause(self):
        previous=clean()[-1]
        stream=[mk(B,18.5,6000,66_500),mk(B,21.5,9000,69_500),mk(B,24.5,12000,72_500),
                mk(B,27.5,15000,75_500),mk(B,30.5,18000,78_500),
                mk(B,31.55,19000,79_500,status="STOPPED",active=False),
                mk(B,32.65,19000,79_500,status="STOPPED",active=False)]
        cases=((stream,None),(stream[:5]+[mk(A,31.55,300,79500)],"OWNER_OR_EPISODE_CHANGED"),
               (stream[:5]+[mk(B,31.55,19000,79500,status="PAUSED")],"TERMINAL_STOP_UNWITNESSED"),
               (stream[:5]+[mk(B,31.55,11000,79500,status="STOPPED")],"TERMINAL_STOP_UNWITNESSED"),
               (stream[:6]+[mk(B,32.65,300,80600)],"UNEXPECTED_TERMINAL_REPLAY"),
               (stream[:5]+[mk(B,31.55,19000,78520,status="STOPPED")],"TERMINAL_TIME_UNWITNESSED"))
        for data,refusal in cases:
            with self.subTest(refusal=refusal):
                it=Run(data);it.t=previous.seen
                iface=SimpleNamespace(now=it.now,observe=it.observe,require=it.require,wait=it.wait,pid=41,window="video-self")
                if refusal:
                    with self.assertRaisesRegex(Stop,refusal):N["terminal"](iface,M,previous,it.emit.append,deadline=58.)
                    self.assertEqual(it.emit,[])
                else:
                    self.assertTrue(N["terminal"](iface,M,previous,it.emit.append,deadline=58.))
                    self.assertEqual(it.emit,["LAST_EPISODE_REACHED_TAIL_AND_STAYED_STOPPED"])

    def test_clip_lock_and_true_local_response_verifies_preload_without_ui(self):
        second,third=N["clips"]()
        home_body=bytes.fromhex("000000186674797069736f6d0000020069736f6d61766331")
        # E01 is only a different benign local MP4-shaped body in this wire
        # test; actual Android uses its existing validated E01 asset.
        calls=[]
        with V["catalog_server"]({"adb":lambda *a,**kw:calls.append(a)},home_body,second,third_mp4=third) as (uri,j):
            port=int(uri.rsplit(":",1)[-1])
            def request(path,verb):
                conn=HTTPConnection("127.0.0.1",port,timeout=2)
                try:
                    conn.request(verb,path);r=conn.getresponse()
                    return r.status,r.read()
                finally:conn.close()
            E2,E3=N["FILES"]
            gates={p:j.untouched_media_gate(p) for p in (E2,E3)}
            self.assertEqual(request(E3,"HEAD"),(200,b""))
            self.assertFalse(j.full_file_after(E3,gates[E3]))
            self.assertEqual(request(E3,"GET"),(200,third))
            self.assertEqual(request(E2,"GET"),(200,second))
            ready=time.monotonic()+1.
            # HTTP body return and finish receipt are asynchronous.
            while time.monotonic()<ready and not all(j.full_file_after(k,gates[k]) for k in gates):
                time.sleep(.01)
            self.assertTrue(j.full_file_after(E3,gates[E3]))
            self.assertTrue(j.full_file_after(E2,gates[E2]))
            self.assertNotEqual(second,third)
        self.assertEqual([a[:2] for a in calls],[("reverse","--no-rebind"),("reverse","--remove")])
        with TemporaryDirectory() as d:
            hold=Path(d)/"ordinary-vod-episode-end.json"
            hold.write_bytes((P/"fixtures"/hold.name).read_bytes()+b"\n")
            with self.assertRaisesRegex(ValueError,"V10_END_FIXTURE_LOCK"):N["clips"](Path(d))
        for raw,duration in ((second,12.),(third,19.)):
            p=subprocess.run(("ffprobe","-v","error","-protocol_whitelist","pipe","-of","json","-show_entries",
                 "stream=codec_name,codec_type,width,height:format=duration","pipe:0"),input=raw,stdout=subprocess.PIPE,
                 stderr=subprocess.DEVNULL,check=True,timeout=10)
            data=json.loads(p.stdout)
            self.assertEqual(float(data["format"]["duration"]),duration)
            self.assertEqual(data["streams"],[dict(codec_name="h264",codec_type="video",width=160,height=90)])


class Wiring(unittest.TestCase):
    def test_branch_mode_and_exact_distinct_receipt(self):
        lane=runpy.run_path(str(P/"tv-ci-lane.py"))
        CI=runpy.run_path(str(P/"tv-ci-receipt.py"))
        with TemporaryDirectory() as d:
            p=Path(d)
            marker=p/".ac/fingmi593-tv-test"
            marker.parent.mkdir()
            expect=b"mode=full\nscope=tv-natural\nrun=20261218t100000z-01\n"
            marker.write_bytes(expect)
            self.assertEqual(lane["select_mode"](p),"full")
            self.assertTrue(lane["tv_natural"](p))
            for name in ("tv_paging","tv_coverage","tv_navigation","tv_followup","xray_probe"):
                self.assertFalse(lane[name](p))
            for raw in (expect+b"\n",expect+b"probe=xray-call\n",expect.replace(b"100000",b"266015")):
                marker.write_bytes(raw)
                self.assertFalse(lane["tv_natural"](p))
                with self.assertRaises(ValueError):lane["select_mode"](p)
            who={"run":"619","attempt":"1","source":"7"*40,"job":"android-test"}
            receipt=CI["Receipt"](p/"only",who)
            with self.assertRaises(ValueError):receipt.start(regression=True,natural=True,paging=True)
            receipt.start(regression=True,natural=True)
            r=receipt.load()
            self.assertEqual(r["v"],CI["NATURAL_VERSION"])
            self.assertEqual(r["suite"],CI["NATURAL_SUITE"])
            self.assertFalse(CI["complete"](r))
            for state in ("RUNNER_READY","AVD_READY","ANDROID_READY"):receipt.advance(state)
            with self.assertRaises((KeyError,ValueError)):receipt.install("armeabi-v7a","STARTED")
            receipt.install("arm64-v8a","STARTED")
            receipt.install("arm64-v8a","VERIFIED",apk_sha256="c"*64)
            for bad in ("P03_ENGINE","V10_QUEUE","X14_OFF","P05_AV1"):
                with self.assertRaises((KeyError,ValueError)):receipt.case("arm64-v8a",bad,"STARTED")
            for case in CI["NATURAL_CASES"]:
                receipt.case("arm64-v8a",case,"STARTED")
                self.assertFalse(CI["complete"](receipt.load()))
                receipt.case("arm64-v8a",case,"VERIFIED")
            self.assertTrue(CI["complete"](receipt.load()))
        main=(P.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()
        trigger=main.split("permissions:",1)[0]
        self.assertIn("paths: ['.ac/fingmi593-tv-test']",trigger)
        self.assertNotIn("workflow_dispatch",trigger)
        stage=main.split("Type-check all TV App sources",1)[1].split("else",1)[0]
        self.assertIn("grep -Fxq 'scope=tv-natural'",stage)
        self.assertIn("--stage-package",stage)
        self.assertNotIn("--runner",stage)

    def test_actual_batch_only_checks_install_and_natural_end(self):
        S=runpy.run_path(str(P/"tv-emulator-test.py"))
        C=runpy.run_path(str(P/"tv-ci-receipt.py"))
        batch=S["batch"]
        for actual in (True,False):
            with self.subTest(complete=actual),TemporaryDirectory() as d:
                root=Path(d);(root/"sample.mp4").write_bytes(b"authored input")
                ran=[];called=[]
                @contextmanager
                def helper(*_):
                    yield object()
                def shell(*args,**_):
                    if args==("pm","clear",S["PKG"]):return "Success"
                    if args==("dumpsys","activity","lastanr"):return ""
                    self.fail("new shell action during simulated dispatch")
                def adb(*args,**_):
                    called.append(args[:1])
                    if args==("uninstall",S["PKG"]):return "Success"
                    if args[:1]==("logcat",):return ""
                    self.fail("new adb action during simulated dispatch")
                def load(file):
                    if Path(file).name=="tv-ci-vod.py":return {}
                    name=Path(file).name
                    if name=="tv-ci-vod-pager.py":
                        def pager(*args,**kwargs):
                            ran.append("V02_CATEGORY")
                            return True
                        return {"run":pager}
                    self.assertIn(name,("tv-ci-vod-natural.py","tv-ci-vod-rtsp.py"))
                    def one(*args,version,**kw):
                        self.assertEqual(version,C["NATURAL_VERSION"])
                        if name=="tv-ci-vod-natural.py":
                            ran.append("V10_NATURAL")
                            return actual
                        ran.append({"rtsp":"P04_RTSP","rtspt":"P04_RTSPT"}[kw["scheme"]])
                        return True
                    return {"run":one}
                who={"run":"628","attempt":"1","source":"7"*40,"job":"android-test"}
                receipt=C["Receipt"](root/"only",who)
                receipt.start(regression=True,natural=True)
                for state in ("RUNNER_READY","AVD_READY","ANDROID_READY"):receipt.advance(state)
                env=dict(REPORT=receipt,adb=adb,shell=shell,runpy=SimpleNamespace(run_path=load),
                         start=lambda:None,package_info=lambda *a:ran.append("INSTALL"),
                         manifest=lambda *a:ran.append("A02"),MEDIA={"MEDIA":{},"helper":helper})
                with StringIO() as wire,patch.dict(batch.__globals__,env),redirect_stdout(wire):
                    result=batch("arm64-v8a",root/"arm64.apk",root,"b"*64,regression=({"MKV":{"/tracks.mkv":b"authored"}},time.monotonic()+620.))
                    cases=[s.split()[-1] for s in wire.getvalue().splitlines() if " TV_ACCEPTANCE_CASE_START " in s]
                self.assertEqual(ran,["INSTALL","A02","V02_CATEGORY","V10_NATURAL","P04_RTSP","P04_RTSPT"])
                self.assertEqual(cases,["A02","V02_CATEGORY","V10_NATURAL","P04_RTSP","P04_RTSPT"])
                self.assertEqual(result,[] if actual else ["V10_NATURAL"])
                self.assertEqual(called.count(("uninstall",)),1)
                report=receipt.load()
                self.assertEqual(C["complete"](report),actual)
                self.assertEqual(report["tests"]["arm64-v8a"]["cases"]["V10_NATURAL"],"VERIFIED" if actual else "NOT_RUN")

if __name__=="__main__":unittest.main(verbosity=2)
