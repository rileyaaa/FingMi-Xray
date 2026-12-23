"""Local real P07 staged admission and receipt; all Android commands are fake."""
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import contextmanager
from runpy import run_path
import hashlib,ast,unittest
D=Path(__file__).resolve().parent;ROOT=D.parent
X=run_path(str(D/"test-stock-center.py")); M=X["M"]; S=M["S"]; P=M["P"]
C=run_path(str(ROOT/"tv-ci-receipt.py")); ABI="arm64-v8a"
WHO=dict(run="100385",attempt="1",source="a"*40,job="android-test")
CLASS=M["CASE"]; PIN="e"*64; LEAF="/data/app/atlas-stock-test/base.apk"
class Host(X["Guest"]):
    def __init__(self,mode):
        super().__init__(None,S["sealed"](),None,mode)
        self.reverse=None;self.adbs=[];self.pack_checks=0
    def sh(self,*a,timeout,check=True):
        if a[0]=="getprop":return dict(zip(S["SDK"],S["PLATFORM"]))[a[1]]
        if a==("pm","path",S["PKG"]):return "package:"+LEAF
        if a==("sha256sum",LEAF):
            self.pack_checks+=1
            return (("d" if self.mode=="wrong installed bytes" else "e")*64)+"  "+LEAF
        return super().sh(*a,timeout=timeout,check=check)
    def adb(self,*a,timeout):
        self.adbs.append(a)
        if a==("reverse","--list"):return "" if self.reverse is None else "emulator "+self.reverse+" "+self.reverse+"\n"
        if a[:2]==("reverse","--no-rebind"):
            assert self.reverse is None and a[2]==a[3]
            self.reverse=a[2];self.origin="http://127.0.0.1:"+self.reverse.split(":")[1];return ""
        if a[:2]==("reverse","--remove"):
            assert a[2]==self.reverse
            self.reverse=None;return ""
        raise AssertionError(a)
@contextmanager
def report(path,*,attempt="1",owned=True):
    r=C["Receipt"](path,{**WHO,"attempt":attempt})
    r.start(regression=True,p07_dedicated=True,p07_owned_foreground=owned)
    for x in ("RUNNER_READY","AVD_READY","ANDROID_READY"):r.advance(x)
    r.install(ABI,"STARTED");r.install(ABI,"VERIFIED",apk_sha256=PIN)
    r.case(ABI,CLASS if owned else C["P07_DEDICATED_CASES"][0],"STARTED")
    yield r

class Gates(unittest.TestCase):
    def scenario(self,mode,expected=None,*,abi=ABI,attempt="1",owned=True,seconds=650.,interfaces=lambda:[(1,"lo")]):
        with TemporaryDirectory(prefix="tv593-p07-synthetic-admission-") as d:
            with report(Path(d)/"receipt",attempt=attempt,owned=owned) as r:
                g=Host(mode);fact=[]
                launch=M["run"].__globals__; actual=launch["S"]; clip0=actual["scoped_clip"]
                def clip(adapter,media):
                    out=clip0(adapter,media);g.clip=out;return out
                launch["S"]={**actual,"scoped_clip":clip}
                try:
                    yes=lambda:M["run"](C,{"PKG":S["PKG"],"shell":g.sh,"adb":g.adb},r,abi=abi,version=114,
                                        apk_sha=PIN,deadline=g.clock()+seconds,emit=fact.append,
                                        clock=g.clock,sleep=g.delay,interfaces=interfaces)
                    if expected:
                        with self.assertRaisesRegex(ValueError,expected):yes()
                        self.assertEqual(fact,[])
                        self.assertFalse(g.actions)
                        r.case(ABI,CLASS if owned else C["P07_DEDICATED_CASES"][0],"ASSERTION_NOT_MET")
                        r.finish()
                        self.assertEqual(r.load()["final"],"INCOMPLETE")
                    else:
                        self.assertTrue(yes());r.case(ABI,CLASS,"VERIFIED");r.finish()
                        doc=r.load();self.assertEqual(doc["v"],114)
                        self.assertEqual(doc["final"],"VERIFIED_TV_ARM64_P07_OWNED_FOREGROUND")
                        self.assertEqual(doc["tests"][ABI]["proof"],{CLASS:list(P["PHASES"])})
                        self.assertEqual(fact,list(P["PHASES"]))
                        self.assertEqual(g.actions,["KEYCODE_DPAD_CENTER",P["FORWARD"],P["REWIND"],"KEYCODE_DPAD_CENTER","KEYCODE_BACK"])
                        self.assertEqual(g.pack_checks,2)
                finally:launch["S"]=actual
                self.assertIsNone(g.reverse);self.assertFalse(g.files)
                raw=C["encode"](r.load())
                self.assertLessEqual(len(raw),8192)
                self.assertEqual(C["decode"](raw,r.who),r.load())
                return len(raw)
    def test_actual_stock_route_receipt_only_after_closure(self):
        print("P07_STOCK_FOREGROUND_SYNTHETIC_RECEIPT_BYTES",self.scenario("normal"))
    def test_admission_controls_no_keys(self):
        self.scenario("normal","PROFILE",abi="armeabi-v7a")
        self.scenario("normal","PROFILE",attempt="2")
        self.scenario("normal","PROFILE",owned=False)
        self.scenario("normal","PROFILE",interfaces=lambda:[(1,"lo"),(2,"eth0")])
        self.scenario("normal","RUN_BUDGET",seconds=400.)
        self.scenario("wrong installed bytes","PACKAGE_HASH")
    def test_failure_retains_nonpassing_receipt_and_removes_fixture_route(self):
        self.scenario("wrong rotation","OWNED_CENTER_SURFACE_UNWITNESSED")
    def test_receipt_v114_does_not_change_v97(self):
        with TemporaryDirectory(prefix="tv593-p07-synthetic-legacy-") as d:
            with report(Path(d)/"old",owned=False) as r:
                self.assertEqual(r.load()["v"],97)
                with self.assertRaisesRegex(ValueError,"LOCAL_REPLAY_PROOF_SCOPE"):
                    r.local_phase(ABI,CLASS,P["PHASES"][0])
            with self.assertRaisesRegex(ValueError,"RECEIPT_LANE_MISMATCH"):
                C["Receipt"](Path(d)/"bad",WHO).start(regression=True,p07_owned_foreground=True)
    def test_only_existing_p07_marker_selects_v114(self):
        runner=ast.parse((ROOT/"tv-emulator-test.py").read_text())
        dispatch=next(n for n in runner.body if isinstance(n,ast.FunctionDef) and n.name=="regression_version")
        versions=[s.value for s in ast.walk(dispatch) if isinstance(s,ast.Constant) and s.value=="P07_OWNED_FOREGROUND_VERSION"]
        self.assertEqual(len(versions),1)
        self.assertIn('if LANES["tv_focused_timebar"](project):\n        return CI["P07_OWNED_FOREGROUND_VERSION"]',(ROOT/"tv-emulator-test.py").read_text())
if __name__=="__main__":unittest.main(verbosity=2)
