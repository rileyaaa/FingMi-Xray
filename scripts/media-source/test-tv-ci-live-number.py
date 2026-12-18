from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path
from types import SimpleNamespace
import runpy
import os
from tempfile import TemporaryDirectory
import subprocess
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

D=Path(__file__).resolve().parent
NUM=runpy.run_path(str(D/"tv-ci-live-number.py"))
RUNNER=runpy.run_path(str(D/"tv-emulator-test.py"))
K=NUM["PATHS"]
F="org.fingmi593.wholeproof/.WholeProof"
VALID=NUM["PREFIX"]+"250500,251050,251090\n"+"\n".join(NUM["END"])+"\n"


class Stop(Exception):
    pass


def req(ok,note):
    if not ok:raise Stop(note)


def local_wait(fn):
    cut=time.monotonic()+0.4
    while time.monotonic()<cut:
        if fn():return True
        time.sleep(0.005)
    return False


def fixture(color):
    return subprocess.check_output(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i",f"color=c={color}:s=96x64:r=8:d=12",
      "-c:v","libx264","-threads","1","-pix_fmt","yuv420p","-movflags","+empty_moov+frag_keyframe","-f","mp4","pipe:1"],timeout=12)


class Contract(unittest.TestCase):
    def test_real_loopback_clip_journal_accepts_only_full_clip(self):
        tv={"Clip":RUNNER["Clip"],"adb":lambda *k,**_:calls.append(k)}
        calls=[]
        f,t=fixture("red"),fixture("blue")
        self.assertNotEqual(f,t)
        with NUM["server"](tv,f,t) as (origin,host,trail):
            def fetch(name,method="GET",headers={}):
                p=urlsplit(origin)
                c=HTTPConnection("127.0.0.1",p.port,timeout=2)
                try:
                    c.request(method,name,headers=headers)
                    r=c.getresponse()
                    return r.status,r.read()
                finally:c.close()
            self.assertEqual(fetch(K[2])[0],200)
            self.assertIn(b'tvg-chno="12"',host.files[K[2]])
            self.assertEqual(fetch(K[0],headers={"Range":"bytes=0-8"}),(206,f[:9]))
            self.assertTrue(local_wait(trail.initial_media))
            self.assertEqual(fetch(K[1],"HEAD"),(200,b""))
            self.assertEqual(trail.target(),(None,False))
            self.assertEqual(fetch(K[1],headers={"Range":"bytes=10-20"}),(206,t[10:21]))
            self.assertTrue(local_wait(lambda:trail.target()[0] is not None))
            first_partial,_=trail.target()
            self.assertIsNotNone(first_partial)
            self.assertFalse(trail.target()[1])
            self.assertEqual(fetch(K[1],headers={"Range":"bytes=0-"}),(206,t))
            self.assertTrue(local_wait(lambda:trail.target()==(first_partial,True)))
        self.assertEqual(calls[0][:2],("reverse","--no-rebind"))
        self.assertEqual(calls[-1][:2],("reverse","--remove"))

    def test_clock_bounds_and_owner_independently_fail_closed(self):
        qual=NUM["qualifies"]
        first,after=(500.00,500.05,250.0),(502.0,502.04,252.0)
        trip=NUM["private_trip"](SimpleNamespace(returncode=0,stdout=VALID))
        self.assertEqual(trip,(250.5,251.05,251.09))
        self.assertEqual(qual(first,after,trip,501.160,True),"NUMERIC_BODY_AFTER_OK")
        self.assertEqual(qual(first,after,trip,501.005,True),"NUMERIC_REQUEST_MAY_PREDATE_OK")
        self.assertEqual(qual(first,after,trip,502.300,True),"NUMERIC_AUTO_WINDOW_NOT_EXCLUDED")
        self.assertEqual(qual(first,after,trip,501.160,False),"NUMERIC_TARGET_BODY_UNWITNESSED")
        self.assertEqual(qual(first,(502.0,502.04,253.0),trip,501.160,True),"NUMERIC_CLOCK_UNWITNESSED")
        self.assertIsNone(NUM["private_trip"](SimpleNamespace(returncode=0,stdout=VALID.replace("251090","252100"))))
        self.assertIsNone(NUM["private_trip"](SimpleNamespace(returncode=0,stdout=VALID+"extra\n")))

    def exercise(self,*,began=501.160,owner_final=True,attempt="1",other_lane=False,started=True,
                 supplied_environment=None,exit_fault=""):
        recorded=[]; ops=[]; got=0; inhome=False; reads=0; inspected=0; elapsed=[500.00,500.05,500.25,502.0,502.04]+[503.5+i*.55 for i in range(20)]
        synthetic=SimpleNamespace(target=lambda:(None,False) if got==0 else (began,True))
        @contextmanager
        def server(*_):
            yield "http://127.0.0.1:15057",object(),synthetic
        def shell(*a,**_):
            nonlocal got
            if a==("pidof",RUNNER["PKG"]):
                return "101" if owner_final or not inhome else "999"
            if a==("dumpsys","window"):
                part="HomeActivity" if inhome else "LiveActivity"
                token="ab" if inhome or (exit_fault=="changed window" and inspected) else "cd"
                own=f"mCurrentFocus=Window{{{token} u0 com.fongmi.android.tv/.ui.activity.{part}}}"
                return own+"\nmCurrentFocus=Window{ef u0 other/.Wrong}" if exit_fault=="duplicate" else own
            if a==("dumpsys","media_session"):
                head="MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\n"
                if exit_fault=="truncated":return head.split("User Records:")[0]
                if exit_fault in ("paused","buffering","active stop"):
                    active=exit_fault!="paused"
                    code={"paused":2,"buffering":6,"active stop":1}[exit_fault]
                    return head+f"    App com.fongmi.android.tv/App (userId=0)\n      ownerPid=101, ownerUid=10104, userId=0\n      package=com.fongmi.android.tv\n      active={str(active).lower()}\n      state=PlaybackState {{state={code}, position=15}}\n"
                return head
            if a==("cat","/proc/uptime"):
                return "250.00 600.00" if got==0 else "252.00 615.00"
            if a==("am","instrument","-w","-r","-e","mode","NUMERIC_12",F):
                got+=1;ops.append("REMOTE_12_OK")
                return SimpleNamespace(returncode=0,stdout=VALID)
            raise AssertionError(a)
        def key(k):
            nonlocal inhome
            assert k=="BACK" and not inhome
            inhome=exit_fault!="back did not exit";ops.append("BACK")
        def wait(fn,label,_):
            for n in range(6):
                found=fn()
                if found:return found
            raise Stop(label)
        def media():
            nonlocal reads
            reads+=1
            return "1",1 if exit_fault=="naturally ended" and inspected>=2 else 3,500+reads*300
        tv=dict(require=req,wait=wait,shell=shell,PKG=RUNNER["PKG"], focus=lambda view:inhome==(view=="HomeActivity"),
                select_playlist=lambda *_:ops.append("PLAYLIST"),d07_initial=lambda *_:ops.append("STATION_1"),
                D07Progress=RUNNER["D07Progress"],d07_session=media,key=key,MEDIA=RUNNER["MEDIA"])
        def read_helper(mode,timeout):
            assert (mode,timeout)==("LIVE_EXIT_READY",5)
            nonlocal inspected
            inspected+=1
            return exit_fault!="banner stays" and inspected>=2
        app=NUM["run"]
        module=app.__globals__
        ci=RUNNER["CI"]
        with TemporaryDirectory() as directory:
            who=dict(run="701",attempt=attempt,source="a"*40,job="android-test")
            receipt=ci["Receipt"](Path(directory)/"receipt",who)
            receipt.start(regression=True,return_witness=other_lane,stock_remote=not other_lane)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):receipt.advance(phase)
            receipt.install("arm64-v8a","STARTED")
            receipt.install("arm64-v8a","VERIFIED",apk_sha256="e"*64)
            receipt.case("arm64-v8a","A02","STARTED")
            receipt.case("arm64-v8a","A02","VERIFIED")
            if not other_lane:
                receipt.case("arm64-v8a","X14_OFF","STARTED")
                receipt.case("arm64-v8a","X14_OFF","ASSERTION_NOT_MET")
                if started:receipt.case("arm64-v8a","L05_NUMBER","STARTED")
            tv.update(REPORT=receipt,CI=ci)
            with patch.dict(module,server=server),patch.object(module["socket"],"if_nameindex",lambda:[(1,"lo")]),patch.dict(os.environ,supplied_environment or {},clear=True):
                try:
                    out=app(tv,b"",b"x",recorded.append,abi="arm64-v8a",helper=read_helper,deadline=595,clock=lambda:elapsed.pop(0))
                except Stop as error:
                    out=str(error)
        return out,recorded,ops

    def test_only_one_remote_sequence_and_real_observable_path_required(self):
        got,p,ops=self.exercise()
        self.assertTrue(got is True)
        self.assertEqual(ops,["PLAYLIST","STATION_1","REMOTE_12_OK","BACK"])
        self.assertEqual(p,["NUMERIC_ORIGINAL_STATION_PLAYING","NUMERIC_EXACT_UI_SHORT_OK","NUMERIC_BODY_AFTER_OK",
                            "NUMERIC_TARGET_PLAYING_ADVANCING","NUMERIC_NORMAL_EXIT"])
        got,p,ops=self.exercise(began=501.005)
        self.assertEqual(got,"NUMERIC_REQUEST_MAY_PREDATE_OK")
        self.assertEqual(ops.count("REMOTE_12_OK"),1)
        self.assertNotIn("NUMERIC_TARGET_PLAYING_ADVANCING",p)
        got,p,ops=self.exercise(owner_final=False)
        self.assertEqual(got,"NUMERIC_NORMAL_EXIT_UNWITNESSED")
        self.assertNotIn("NUMERIC_NORMAL_EXIT",p)

    def test_exit_single_back_only_on_owned_idle_and_not_on_pause(self):
        for fault,why,keys in (
            ("banner stays","NUMERIC_EXIT_SURFACE_UNWITNESSED",0),
            ("duplicate","NUMERIC_EXIT_WRONG_WINDOW",0),
            ("changed window","NUMERIC_EXIT_OWNER_CHANGED",0),
            ("back did not exit","NUMERIC_NORMAL_EXIT_UNWITNESSED",1),
            ("paused","NUMERIC_NORMAL_EXIT_UNWITNESSED",1),
            ("naturally ended","NUMERIC_EXIT_NOT_PLAYING",0),
            ("buffering","NUMERIC_NORMAL_EXIT_UNWITNESSED",1),
            ("active stop","NUMERIC_NORMAL_EXIT_UNWITNESSED",1),
            ("truncated","NUMERIC_NORMAL_EXIT_UNWITNESSED",1)):
            with self.subTest(fault=fault):
                got,p,ops=self.exercise(exit_fault=fault)
                self.assertEqual(got,why)
                self.assertEqual(ops.count("BACK"),keys)
                self.assertEqual(len(p),4)
    def test_isolated_child_accepts_authenticated_receipt_not_ambient_env(self):
        self.assertIs(self.exercise()[0],True)
        for reason in (dict(attempt="2",supplied_environment={"GITHUB_RUN_ATTEMPT":"1"}),dict(other_lane=True),dict(started=False)):
            got,checks,ops=self.exercise(**reason)
            self.assertEqual((got,checks,ops),("NUMERIC_SCOPE",[],[]))

if __name__=="__main__":
    unittest.main(verbosity=2)
