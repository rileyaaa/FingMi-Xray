"""Execute the normal runner's exact two changed dispatch functions with
local doubles. No APK, Android, native lane, release or external access."""
import ast
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
import unittest

ROOT=Path(__file__).resolve().parent
RUNNER=ROOT/"tv-emulator-test.py"

def project(name,env):
    nodes=[n for n in ast.walk(ast.parse(RUNNER.read_text())) if isinstance(n,ast.FunctionDef) and n.name==name]
    assert len(nodes)==1,name
    module=ast.Module(body=nodes,type_ignores=[])
    exec(compile(module,str(RUNNER),"exec"),env)
    return env[name]

class Fixture:
    def __init__(self,normal=True,remaining=1900,original=True,overlap=True):
        self.normal=normal; self.remaining=remaining; self.original=original; self.overlap=overlap
        self.calls=[]; self.clock=100.0
        self.proof=object();self.controls=object()
        self.who=object()
        self.deadline=self.clock+remaining
    @contextmanager
    def helper(self,env,parent,who):
        assert who is self.who
        self.calls.append(("helper",parent))
        yield self.controls
    def load(self,path):
        name=Path(path).name
        if name=="tv-ci-background.py":return {"run":self.lifecycle}
        if name=="tv-ci-live-guide.py":return {"run":self.guide,"run_overlap":self.guide_overlap}
        if name=="tv-ci-vod.py":return {"vod":True}
        raise AssertionError(name)
    def lifecycle(self,*args,**kw):
        assert args[1] is self.proof and kw["controls"] is self.controls
        self.calls.append(("background",kw))
    def guide(self,*args,**kw):
        assert args[3] is self.controls
        self.calls.append(("guide",kw))
        return self.original
    def guide_overlap(self,*args,**kw):
        assert args[3] is self.controls
        self.calls.append(("overlap",kw))
        return self.overlap
    def world(self):
        root=SimpleNamespace()
        class SampleRoot:
            def __truediv__(self,part):
                assert part=="sample.mp4"
                return SimpleNamespace(read_bytes=lambda:b"sample")
        def require(value,reason):
            if not value:raise ValueError(reason)
        return dict(time=SimpleNamespace(monotonic=lambda:self.clock),deadline=self.deadline,
            abi="arm64-v8a",root=SampleRoot(),Path=Path,__file__=str(RUNNER),
            require=require,Stop=ValueError,
            MEDIA={"MEDIA":self.proof,"helper":self.helper},REPORT=SimpleNamespace(who=self.who),
            apk=SimpleNamespace(parent="private-test-pair"),assets={"MKV":{"/tracks.mkv":b"fixture"}},
            runpy=SimpleNamespace(run_path=self.load),normal_delivery=self.normal,convergence=True,
            source_return=False,return_witness=False,stock_remote=False,post_sweep=False,
            isolated_tv=True,print=lambda *a:self.calls.append(("print",a)))
    def events(self,name):
        return [pair[1] for pair in self.calls if pair[0]==name]

class Tests(unittest.TestCase):
    def test_extra_normal_foreground_journey_only_on_normal_delivery_off(self):
        f=Fixture();self.assertTrue(project("lifecycle_case",f.world())("X14_OFF"))
        kw=f.events("background")[0]
        self.assertFalse(kw["enabled"])
        self.assertTrue(kw["bundled_off_return"])
        self.assertTrue(callable(kw["x14_gap_note"]))
        self.assertTrue(callable(kw["manual_recovery_note"]))
        self.assertEqual(kw["manual_recovery_deadline"],f.deadline-1200)
        self.assertNotIn("x14_note",kw)
        g=Fixture();self.assertTrue(project("lifecycle_case",g.world())("X14_ON"))
        self.assertTrue(g.events("background")[0]["enabled"])
        self.assertNotIn("manual_recovery_note",g.events("background")[0])
        h=Fixture(normal=False);self.assertTrue(project("lifecycle_case",h.world())("X14_OFF"))
        self.assertNotIn("manual_recovery_note",h.events("background")[0])
    def test_keep_original_guide_and_add_overlap_only_same_normal_scope(self):
        f=Fixture();self.assertTrue(project("live_guide",f.world())())
        self.assertEqual([p[0] for p in f.calls],["helper","guide","overlap"])
        self.assertEqual(f.events("overlap")[0]["deadline"],min(f.deadline-990,f.clock+225))
        g=Fixture(normal=False);self.assertTrue(project("live_guide",g.world())())
        self.assertEqual([p[0] for p in g.calls],["helper","guide"])
    def test_false_original_extra_or_missing_budget_never_becomes_complete(self):
        for f in (Fixture(original=False),Fixture(overlap=False),Fixture(remaining=1100)):
            with self.subTest(original=f.original,overlap=f.overlap,remaining=f.remaining):
                self.assertFalse(project("live_guide",f.world())())
                if not f.original or f.remaining==1100:self.assertEqual(f.events("overlap"),[])
    def test_low_budget_no_preparing_or_control(self):
        for name,args in (("live_guide",()),("lifecycle_case",("X14_OFF",))):
            f=Fixture(remaining=100)
            self.assertFalse(project(name,f.world())(*args))
            self.assertEqual(f.events("helper"),[])

if __name__=="__main__":
    unittest.main(verbosity=2)
