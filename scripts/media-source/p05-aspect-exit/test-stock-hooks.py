from pathlib import Path
import hashlib,runpy,sys,time,unittest
B=Path(sys.argv[1]).resolve();sys.argv=[sys.argv[0]]
S=runpy.run_path(str(Path(__file__).with_name("stock_tail.py")))
F=runpy.run_path(str(B/"tv-ci-format-pair.py"))
# Use the pinned stock helper as the positive legacy next-phase control.
orig=B/"tv-ci-format-pair.py"
data=orig.read_bytes()
assert hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==S["PINS"][orig.name]
assert F["run"].__name__=="run" and S["PINS"][orig.name]=="e514a909841cfcfc7b83abc927316fcb6bad22c7"

class Tests(unittest.TestCase):
    def simulate(self,kind):
        mock={}
        source="""def catalog(*args):return None
def frames(*args,**kw):raise AssertionError("must be replaced")
def run(tv,vod,proof,codec,engine,case,mp4,controls,report,note,**kw):
    assert CASES[case]==("H264","EXO"),case
    try:
      for stage in steps:report(stage)
      frames(None, attempted if kind=="codec-mismatch" else codec,report,note,diagnose=(kind=="diag"))
    finally:
      trace.append("scoped source/reverse unwound")
    trace.append("legacy aspect or exit should not execute")
    return True
"""
        trace=[];sent=[];calls=[]
        mock.update(CASES={},kind=kind,steps=S["SEED"] if kind!="bad-order" else S["SEED"][1:],trace=trace,attempted=object())
        exec(source,mock)
        def callback(io):
            calls.append("tail")
            return "WRONG" if kind=="bad-tail" else "NORMAL_BACK_AND_RELEASE"
        def receipt(label):
            self.assertEqual(trace,["scoped source/reverse unwound"]);sent.append(label)
        run=lambda:S["dispatch"](mock,{},None,None,object(),None,b"",None,receipt,
                                  frame_callback=callback,version=79,deadline=time.monotonic()+360,
                                  source_fixtures=B/"fixtures")
        if kind=="good":
            self.assertTrue(run())
            self.assertEqual(sent,["NORMAL_BACK_AND_RELEASE"])
            self.assertEqual(calls,["tail"])
        else:
            with self.assertRaises(S["Stop"]):run()
            self.assertEqual(sent,[])
        self.assertEqual(trace,["scoped source/reverse unwound"])
    def test_full_without_old_aspect_phase(self):self.simulate("good")
    def test_fails_closed(self):
        for k in ("bad-tail","bad-order","codec-mismatch","diag"):
            with self.subTest(kind=k):self.simulate(k)

unittest.main(verbosity=2)
