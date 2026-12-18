"""Ordinary stock V10/P05, only synthetic fixtures and fake Android observations."""
from dataclasses import dataclass,replace
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from unittest.mock import patch
import time
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

HERE=Path(__file__).resolve().parent
LANE=runpy.run_path(str(HERE/"tv-ci-lane.py"))
CI=runpy.run_path(str(HERE/"tv-ci-receipt.py"))
C=runpy.run_path(str(HERE/"tv-ci-vod-codec.py"))
W=runpy.run_path(str(HERE/"tv-ci-media.py"))
FIXED=b"mode=full\nscope=tv-coverage\nrun=20261218t084000z-01\n"


class Wiring(unittest.TestCase):
    def test_exact_scope_staging_and_historical_lanes(self):
        with tempfile.TemporaryDirectory() as scratch:
            root=Path(scratch)
            f=root/".ac/fingmi593-tv-test";f.parent.mkdir()
            f.write_bytes(FIXED)
            self.assertTrue(LANE["tv_coverage"](root))
            for mode in ("tv_navigation","tv_remote","tv_return","tv_engine","xray_probe"):
                self.assertFalse(LANE[mode](root))
            self.assertEqual(LANE["select_mode"](root),"full")
            for bad in (FIXED+b"probe=xray-call\n",FIXED+b"\n",FIXED.replace(b"084000",b"269000")):
                f.write_bytes(bad)
                self.assertFalse(LANE["tv_coverage"](root))
                self.assertFalse(LANE["xray_probe"](root))
                with self.assertRaises(ValueError):LANE["select_mode"](root)
        wf=(HERE.parents[1]/".github/workflows/fingmi593-tv-test.yml").read_text()
        stage=wf.split("Type-check all TV App sources",1)[1].split("Assemble both TV test ABIs",1)[0]
        self.assertRegex(stage.split("else",1)[0],r"scope=tv-[(]return[|]remote[|]navigation[|]coverage(?:[|]paging)?[)]")
        self.assertIn("--stage-package",stage.split("else",1)[0])
        self.assertNotIn("--runner",stage.split("else",1)[0])
        self.assertIn('test "$GITHUB_RUN_ATTEMPT" = 1',wf.split("Verify only publisher-locked",1)[0])
        self.assertEqual(CI["case_order"](CI["NAVIGATION_VERSION"]),("A02","L05_NUMBER","P07_SEEK"))
        self.assertEqual(CI["case_order"](CI["COVERAGE_VERSION"]),("A02","V10_QUEUE","P05_VP9","P05_HEVC","P05_AV1"))

    def test_receipt_never_credits_partial_or_wrong_package(self):
        who={"run":"201","attempt":"1","source":"b"*40,"job":"android-test"}
        with tempfile.TemporaryDirectory() as scratch:
            report=CI["Receipt"](Path(scratch)/"only",who)
            with self.assertRaises(ValueError):report.start(regression=True,coverage=True,navigation=True)
            report.start(regression=True,coverage=True)
            for label in ("RUNNER_READY","AVD_READY","ANDROID_READY"):report.advance(label)
            r=report.load()
            self.assertEqual(r["suite"],CI["COVERAGE_SUITE"])
            self.assertFalse(CI["complete"](r))
            with self.assertRaises((ValueError, KeyError)):report.install("armeabi-v7a","STARTED")
            report.install("arm64-v8a","STARTED")
            report.install("arm64-v8a","VERIFIED",apk_sha256="a"*64)
            with self.assertRaises(ValueError):report.case("arm64-v8a","P07_SEEK","STARTED")
            for name in CI["COVERAGE_CASES"]:
                report.case("arm64-v8a",name,"STARTED")
                self.assertFalse(CI["complete"](report.load()))
                report.case("arm64-v8a",name,"VERIFIED")
            self.assertTrue(CI["complete"](report.load()))

    def test_actual_batch_dispatch_never_enters_older_or_native_cases(self):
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
            if case=="P05_HEVC":return False
            return True
        def load(path):
            name=Path(path).name
            if name=="tv-ci-vod-queue.py":
                def queue(*_,**kw):
                    stages.append("V10_QUEUE")
                    return True
                return {"tv_queue_case":queue}
            if name=="tv-ci-vod-codec.py":return {"run":codec}
            if name=="tv-ci-vod.py":return {}
            self.fail(f"out-of-scope fixture module {name}")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"sample.mp4").write_bytes(b"synthetic")
            who={"run":"220","attempt":"1","source":"b"*40,"job":"android-test"}
            receipt=CI["Receipt"](root/"receipt",who)
            receipt.start(regression=True,coverage=True)
            for phase in ("RUNNER_READY","AVD_READY","ANDROID_READY"):receipt.advance(phase)
            env=dict(REPORT=receipt,adb=adb,shell=shell,
                package_info=lambda *a:stages.append("INSTALL"),manifest=lambda *a:stages.append("A02"),start=lambda:None,
                MEDIA={"MEDIA":{},"helper":helper},runpy=SimpleNamespace(run_path=load))
            with StringIO() as test_output, patch.dict(batch.__globals__,env), redirect_stdout(test_output):
                outcome=batch("arm64-v8a",root/"arm64.apk",root,"a"*64,regression=({"MKV":{"/tracks.mkv":b"synthetic"}},time.monotonic()+300.))
                simulated=test_output.getvalue().splitlines()
            scoped=[s for s in simulated if s.startswith("arm64-v8a TV_ACCEPTANCE_CASE_START ")]
            self.assertEqual(tuple(line.split()[-1] for line in scoped),CI["COVERAGE_CASES"])
            print("HOST_STOCK_DISPATCH_CHECKED",len(scoped),"mock ADB; not Android")
            self.assertEqual(stages,["INSTALL","A02","V10_QUEUE","P05_VP9","P05_HEVC","P05_AV1"])
            self.assertEqual(outcome,["P05_HEVC"])
            self.assertEqual(calls.count(("pm","clear",runner["PKG"])),4)
            self.assertEqual(calls.count(("uninstall",runner["PKG"])),1)
            observed=receipt.load()["tests"]["arm64-v8a"]["cases"]
            self.assertEqual(observed.get("P05_HEVC"),"NOT_RUN")
            self.assertEqual(observed.get("P05_AV1"),"VERIFIED")
            self.assertFalse(CI["complete"](receipt.load()))

    def test_wire_only_fixed_phase_markers(self):
        def packet(mark,ok):
            status="WITNESSED" if ok else "NO_MATCH"
            code="-1" if ok else "0"
            return SimpleNamespace(returncode=0,stdout=f"INSTRUMENTATION_STATUS: probe={mark}\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal={status}\nINSTRUMENTATION_CODE: {code}\n")
        for mode,other in (("PALETTE_EARLY","PALETTE_LATE"),("PALETTE_LATE","PALETTE_EARLY")):
            self.assertTrue(W["parse_control_output"](mode,packet(mode,True)))
            for answer in (packet(mode,False),packet(other,True),packet("PALETTE_PRIVATE_PIXELS",False)):
                self.assertFalse(W["parse_control_output"](mode,answer))
            self.assertEqual(W["parse_control_output"](mode,packet("PALETTE_NOT_WITNESSED",False)).reason,"PALETTE_NOT_WITNESSED")


@dataclass(frozen=True)
class Sample:
    owner:tuple=(42,10030,0)
    record_tag:str="scope"
    active:bool=True
    status:str="PLAYING"
    title:str="TITLE_MATCH"
    speed:float=1.
    position:int=2500
    updated:int=50_000


class Optical(unittest.TestCase):
    def test_owned_normal_phase_and_stale_wrong_negatives(self):
        a,b=Sample(),Sample(position=2600,updated=50100)
        verify=C["frame_valid"]
        self.assertTrue(verify("PALETTE_EARLY",True,a,b,owner=42))
        for mate in (replace(b,owner=(41,10030,0)),replace(b,record_tag="foreign"),
            replace(b,title="TITLE_OTHER"),replace(b,status="PAUSED"),replace(b,position=12000),
            replace(b,updated=50000),replace(b,active=False),replace(b,position=2000)):
            self.assertFalse(verify("PALETTE_EARLY",True,a,mate,owner=42))
        self.assertFalse(verify("PALETTE_EARLY",False,a,b,owner=42))
        self.assertFalse(verify("PALETTE_LATE",True,a,b,owner=42))
        self.assertTrue(C["distinct_clock"](a,replace(b,position=11500,updated=59000),9.))
        self.assertFalse(C["distinct_clock"](a,replace(b,position=15200,updated=59000),9.))
        self.assertFalse(C["distinct_clock"](a,replace(b,position=11500,updated=59000),2.))

    def test_exact_authored_codecs_on_host_two_pixel_phases(self):
        for case,codec in C["CODECS"].items():
            data=C["fixture"](case)
            p=subprocess.run(("ffprobe","-v","error","-protocol_whitelist","pipe","-of","json","-show_entries",
                 "stream=codec_name,width,height,codec_type:format=duration","pipe:0"),input=data,
                 stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=10)
            got=json.loads(p.stdout)
            self.assertEqual(got["streams"],[dict(codec_name=codec,width=160,height=90,codec_type="video")])
            self.assertEqual(float(got["format"]["duration"]),18.)
            # These are the finite local bytes on stdout of FFmpeg, never logs
            # or files from Android. Validate real decoded palette pixels.
            pixels=subprocess.run(("ffmpeg","-v","error","-nostdin","-protocol_whitelist","pipe","-threads","1",
                 "-i","pipe:0","-r","8","-f","rawvideo","-pix_fmt","rgb24","pipe:1"),input=data,
                 stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=10).stdout
            self.assertEqual(len(pixels),144*43200)
            def rgb(i,x=40,y=22):
                start=i*43200+y*480+x*3
                return pixels[start:start+3]
            for expected, rgb_value in ((1,rgb(24)),(6,rgb(100))):
                for i,b in enumerate(rgb_value):
                    self.assertTrue(b>=175 if expected&(1<<i) else b<=85)
        with tempfile.TemporaryDirectory() as scratch:
            f=Path(scratch)/"ordinary-video-format-palette.json"
            f.write_bytes(b"{}")
            with self.assertRaises(ValueError):C["fixture"]("P05_VP9",folder=f.parent)
        with self.assertRaises(ValueError):C["fixture"]("P05_UNKNOWN")


if __name__=="__main__":unittest.main(verbosity=2)
