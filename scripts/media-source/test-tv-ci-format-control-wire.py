"""Offline check of the new specific stock format lane and finite visual wires."""
from contextlib import contextmanager,redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import runpy,time,unittest

HERE=Path(__file__).resolve().parent
TV=runpy.run_path(HERE/"tv-emulator-test.py")
R=TV["CI"]
L=TV["LANES"]
parse=TV["MEDIA"]["parse_control_output"]
PIN=runpy.run_path(HERE/"tv-ci-format-pin.py")


def result(label,*,ok,rc=0):
    signal=("WITNESSED","-1") if ok else ("NO_MATCH","0")
    return SimpleNamespace(returncode=rc,stdout=f"INSTRUMENTATION_STATUS: probe={label}\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal={signal[0]}\nINSTRUMENTATION_CODE: {signal[1]}\n")

class FrameWire(unittest.TestCase):
    def test_narrow_match_and_no_alternate_positive(self):
        for phase in ("GRID_PHASE_EARLY","GRID_PHASE_LATE"):
            self.assertTrue(parse(phase,result(phase,ok=True)))
            self.assertFalse(parse(phase,result("GRID_NOT_WITNESSED",ok=False)))
            self.assertFalse(parse(phase,result(phase,ok=True,rc=1)))
            for wrong in ("PALETTE_EARLY","PALETTE_LATE","GRID_PHASE_LATE" if phase=="GRID_PHASE_EARLY" else "GRID_PHASE_EARLY"):
                self.assertFalse(parse(phase,result(wrong,ok=True)))

    def test_capture_refusals_never_expose_raw_bytes(self):
        p="GRID_PHASE_EARLY"
        self.assertEqual(parse(p,result("GRID_OWNER_UNWITNESSED",ok=False)).reason,"GRID_OWNER_UNWITNESSED")
        self.assertEqual(parse(p,result("GRID_ALTERNATE_PHASE",ok=False)).reason,"GRID_ALTERNATE_PHASE")
        for bad in ("GRID_PRIVATE_FORBIDDEN","file=secret","GRID_PHASE_EARLY","GRID_NOT_WITNESSED\nTEXT_NOT_ALLOWED"):
            got=parse(p,result(bad,ok=False))
            self.assertFalse(got)
            self.assertEqual(got.reason,"PROTOCOL")

    def test_pack_is_current_and_guard_against_arbitrary_source(self):
        for name in ("AV1","H264"):
            self.assertEqual(len(PIN["load"](HERE/"fixtures",name)),PIN["CASES"][name][0])
        with self.assertRaisesRegex(ValueError,"FORMAT_PIN"):
            PIN["load"](HERE/"fixtures","FLV")

    def test_only_arm64_and_canonical_marker(self):
        raw=b"mode=full\nscope=tv-av1-control\nrun=20261218t111900z-02\n"
        self.assertTrue(L["tv_regression_marker"](raw))
        self.assertFalse(L["xray_probe_marker"](raw))
        self.assertFalse(L["tv_regression_marker"](raw+b"signed-source=not-allowed\n"))
        self.assertEqual(R["expected_abis"](28),("arm64-v8a",))
        self.assertEqual(R["case_order"](28),("A02","P04_RTSP","P04_RTSPT","P05_H264_GRID_EXO","P05_AV1_GRID_EXO","P05_H264_GRID_MPV","P05_AV1_GRID_MPV"))

    def test_runner_dispatch_real_path_and_keeps_independent_failures(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            (root/"sample.mp4").write_bytes(b"normal sample")
            rc=R["Receipt"](root/"tv-result",{"run":"5050","attempt":"1","source":"b"*40,"job":"android-test"})
            rc.start(regression=True,av1_control=True)
            for phase in R["PHASES"][1:]:rc.advance(phase)
            self.assertEqual(rc.load()["v"],28)
            seen=[]
            @contextmanager
            def helper(*ignored):yield lambda *_:None
            def adb(*a,**kwargs):
                if a==("uninstall",TV["PKG"]):return "Success"
                if a[:1]==("logcat",):return ""
                self.fail("unexpected local fake ADB")
            def shell(*a,**kwargs):
                if a==("pm","clear",TV["PKG"]):
                    seen.append("FRESH_PROFILE")
                    return "Success"
                if a==("dumpsys","activity","lastanr"):return ""
                self.fail("unexpected local fake shell")
            def load(path):
                name=Path(path).name
                if name in ("tv-ci-vod.py","tv-ci-vod-codec.py","tv-ci-av1-engine-ab.py"):return {"source":name}
                if name=="tv-ci-vod-rtsp.py":
                    def protocol(*args,scheme,**kw):
                        expected={"rtsp":"P04_RTSP","rtspt":"P04_RTSPT"}[scheme]
                        self.assertEqual(kw["version"],28)
                        self.assertEqual(rc.load()["tests"]["arm64-v8a"]["cases"][expected],"STARTED")
                        seen.append(expected)
                        return True
                    return {"run":protocol}
                self.assertEqual(name,"tv-ci-format-pair.py")
                def compare(env,vod,proof,codec,engine,case,media,controls,report,note,**contract):
                    self.assertEqual(contract["version"],28)
                    self.assertEqual(rc.load()["tests"]["arm64-v8a"]["cases"][case],"STARTED")
                    self.assertTrue(callable(controls))
                    self.assertEqual(vod["source"],"tv-ci-vod.py")
                    self.assertEqual(codec["source"],"tv-ci-vod-codec.py")
                    self.assertEqual(engine["source"],"tv-ci-av1-engine-ab.py")
                    seen.append(case)
                    return case!="P05_AV1_GRID_EXO"
                return {"run":compare}
            env=dict(REPORT=rc,adb=adb,shell=shell,runpy=SimpleNamespace(run_path=load),
                     start=lambda:None,package_info=lambda *_:seen.append("INSTALL"),
                     manifest=lambda *_:seen.append("A02"),MEDIA={"MEDIA":{},"helper":helper})
            with StringIO() as wire,patch.dict(TV["batch"].__globals__,env),redirect_stdout(wire):
                failures=TV["batch"]("arm64-v8a",root/"stock.apk",root,"c"*64,
                            regression=({"MKV":{"/tracks.mkv":b"authored"}},time.monotonic()+850.))
                starts=[x.split()[-1] for x in wire.getvalue().splitlines() if "TV_ACCEPTANCE_CASE_START" in x]
            self.assertEqual(starts,list(R["AV1_CONTROL_CASES"]))
            self.assertEqual(failures,["P05_AV1_GRID_EXO"])
            self.assertEqual(seen,["INSTALL","A02",*(v for case in R["AV1_CONTROL_CASES"][1:] for v in ("FRESH_PROFILE",case))])
            self.assertEqual(rc.load()["tests"]["arm64-v8a"]["cases"]["P05_AV1_GRID_MPV"],"VERIFIED")
            self.assertFalse(R["complete"](rc.load()))

if __name__=="__main__":unittest.main(verbosity=2)
