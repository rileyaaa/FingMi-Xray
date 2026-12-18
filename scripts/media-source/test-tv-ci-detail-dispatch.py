"""Stock RTSP dispatch regression: run the real early admission with fake callers."""
from ast import FunctionDef, Module, parse, walk
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import copy
import os
import runpy
import socket
import sys
import time
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
MAIN=HERE/"tv-emulator-test.py"
CI=runpy.run_path(str(HERE/"tv-ci-receipt.py"))
LANE=runpy.run_path(str(HERE/"tv-ci-lane.py"))
RTSP=runpy.run_path(str(HERE/"tv-ci-vod-rtsp.py"))["run"]

class Stop(Exception):pass
class ReachedNormalFixture(Exception):pass

def require(ok,label):
    if not ok:raise Stop(label)

@contextmanager
def helper(*args):
    yield lambda *_:None

class EmptyAsset:
    def __truediv__(self,other):
        require(other=="sample.mp4","WRONG_SAMPLE")
        return self
    def read_bytes(self):return b"test"

def attempt(content,actual,key,*,presented=None,attempt="1"):
    case="P04_RTSP" if key=="rtsp" else "P04_RTSPT"
    who={"attempt":attempt}
    row={"v":actual if presented is None else presented,"identity":who,"phase":"ANDROID_READY",
        "tests":{"arm64-v8a":{"install":"VERIFIED","cases":{case:"STARTED"}}}}
    report=SimpleNamespace(who=who,load=lambda:row)
    env=dict(abi="arm64-v8a",time=time,deadline=time.monotonic()+240,Path=Path,__file__=str(MAIN),
             apk=SimpleNamespace(parent=HERE),CI=CI,REPORT=report,MEDIA={"helper":helper,"MEDIA":{}},
             root=EmptyAsset(),assets={"MKV":{"/tracks.mkv":b"test"}},require=require,Stop=Stop,profile=actual,
             runpy=SimpleNamespace(run_path=lambda path:{"run":RTSP} if path.endswith("tv-ci-vod-rtsp.py") else {}))
    funcs=[n for n in walk(parse(content)) if isinstance(n,FunctionDef) and n.name=="direct_rtsp"]
    require(len(funcs)==1,"NO_DISPATCH")
    code=compile(Module(funcs,[]),"TV_SYNTHETIC_ORDINARY_DISPATCH","exec")
    exec(code,env)
    def reached():raise ReachedNormalFixture()
    with patch.object(socket,"if_nameindex",return_value=[(1,"lo")]),patch.dict(RTSP.__globals__,clip=reached):
        try:
            env["direct_rtsp"](key)
        except ReachedNormalFixture:
            return "ENTERED_STOCK_FIXTURE"
        except Stop as error:
            return str(error)
    return "RETURNED_WITHOUT_PROOF"

class Round(unittest.TestCase):
    def test_normal_dispatch_passes_actual_version_for_both_schemes(self):
        content=MAIN.read_text()
        for v in (25,26,27):
            for item in ("rtsp","rtspt"):
                self.assertEqual(attempt(content,v,item),"ENTERED_STOCK_FIXTURE",(v,item))

    def test_wrong_or_replayed_receipt_still_rejected_before_fixture(self):
        content=MAIN.read_text()
        for item in ("rtsp","rtspt"):
            self.assertEqual(attempt(content,27,item,presented=26),"RTSP_CASE_SCOPE")
            self.assertEqual(attempt(content,27,item,attempt="2"),"RTSP_CASE_SCOPE")

    def test_exact_legacy_constant_negative_is_a_scope_failure_not_playback(self):
        prior=MAIN.read_text().replace('version=profile)\n                    except ValueError:\n                        raise Stop("TV_DIRECT_RTSP_EVIDENCE_CONTRACT_REJECTED")',
            'version=CI["NATURAL_VERSION"])\n                    except ValueError:\n                        raise Stop("TV_DIRECT_RTSP_EVIDENCE_CONTRACT_REJECTED")')
        self.assertNotEqual(prior,MAIN.read_text())
        for item in ("rtsp","rtspt"):
            self.assertEqual(attempt(prior,25,item),"ENTERED_STOCK_FIXTURE")
            self.assertEqual(attempt(prior,26,item),"RTSP_CASE_SCOPE")

    def test_new_group_only_contains_ordinary_cases(self):
        self.assertEqual(CI["case_order"](27),("A02","P04_RTSP","P04_RTSPT","V06_SITE","P07_SPEED"))
        self.assertEqual(CI["expected_abis"](27),("arm64-v8a",))
        lane=b"mode=full\nscope=tv-stock-detail\nrun=20261218t110000z-01\n"
        self.assertTrue(LANE["tv_regression_marker"](lane))
        self.assertFalse(LANE["xray_probe_marker"](lane))
        for raw in (lane.replace(b"01\n",b"00\n"),lane+b"phase=x\n",lane.replace(b"20261218",b"20261318"),
                    lane.replace(b"mode=full",b"mode=synthetic-media")):
            self.assertFalse(LANE["tv_regression_marker"](raw))

    def test_own_arm64_receipt_cannot_claim_new_group_before_all_cases(self):
        who={"run":"101","attempt":"1","source":"2"*40,"job":"android-test"}
        with TemporaryDirectory() as tmp:
            report=CI["Receipt"]((Path(tmp)/"receipt").resolve(),who)
            report.start(regression=True,stock_detail=True)
            with self.assertRaisesRegex(ValueError,"INSTALL_ORDER"):
                report.install("arm64-v8a","STARTED")
            for phase in CI["PHASES"][1:]:report.advance(phase)
            report.install("arm64-v8a","STARTED")
            report.install("arm64-v8a","VERIFIED",apk_sha256="3"*64)
            plan=CI["STOCK_DETAIL_CASES"]
            for case in plan:
                report.case("arm64-v8a",case,"STARTED")
                report.case("arm64-v8a",case,"NOT_RUN" if case=="P07_SPEED" else "VERIFIED")
            cp=report.load()
            self.assertFalse(CI["complete"](cp))
            wrong=copy.deepcopy(cp)
            wrong["final"]="VERIFIED_TV_ARM64_DIRECT_KEEP_SPEED"
            with self.assertRaisesRegex(ValueError,"FALSE_COMPLETE"):CI["encode"](wrong)
            report.finish()
            box=CI["encode"](report.load())
            self.assertLessEqual(len(box),8192)
            self.assertEqual(CI["decode"](box,who)["final"],"INCOMPLETE")
            self.assertTrue(CI["decode"](box,who)["tests"]["arm64-v8a"]["cases"]["V06_SITE"]=="VERIFIED")

    @unittest.skipUnless(os.environ.get("TV_LOCAL_ORIGINAL_CONTROL"),"public runner lacks the previous checkout")
    def test_exact_previous_dispatch_against_same_admission(self):
        p=Path(os.environ["TV_LOCAL_ORIGINAL_CONTROL"])
        for item in ("rtsp","rtspt"):
            self.assertEqual(attempt(p.read_text(),25,item),"ENTERED_STOCK_FIXTURE")
            self.assertEqual(attempt(p.read_text(),26,item),"RTSP_CASE_SCOPE")

if __name__=="__main__":unittest.main(verbosity=2)
