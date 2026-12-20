"""Repeat exact Android API30 display preflight for old/new/unrelated scoped lanes."""
from pathlib import Path
import hashlib,sys,unittest
base=Path(sys.argv[1]).resolve()
root=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else base.parent
h=base/"test-display-preflight.py"
source=h.read_bytes()
assert hashlib.sha1(f"blob {len(source)}\0".encode()+source).hexdigest()=="ed2997026e338770e712c2b945988fc6a4b4a05a"
a=source.decode()
edits={
'RUNNER = HERE.parent / "tv-emulator-test.py"':'RUNNER = TARGET / "tv-emulator-test.py"',
'"CI":{"P08_DUAL_TRACKS_VERSION":55}':'"CI":{"P08_DUAL_TRACKS_VERSION":55,"P05_ASPECT_VERSION":68}',
'lambda mode:55 if mode=="p08-fixture" else 99':'lambda mode:55 if mode=="p08-fixture" else 68 if mode=="p05-fixture" else 99',
'for mode in ("different-case","p08-fixture"):':'for mode in ("different-case","p08-fixture","p05-fixture"):',
'expect=mode=="p08-fixture"':'expect=mode!="different-case"',
'            self.assertEqual(subprocess_calls, ["AVD_CREATE","LIST_AVD","LIST_AVD"]*2)':
'            self.assertEqual([x for x in last if x[0]=="P05_ASPECT_DISPLAY_PLAN"],[("P05_ASPECT_DISPLAY_PLAN",640,1280,320)])\n'
'            self.assertEqual(subprocess_calls, ["AVD_CREATE","LIST_AVD","LIST_AVD"]*3)',
'if isinstance(n,ast.If) and isinstance(n.test,ast.Name)\n'
'                    and n.test.id=="p08_dual"':
'if isinstance(n,ast.If) and isinstance(n.test,ast.BoolOp)\n'
'                    and {x.id for x in n.test.values if isinstance(x,ast.Name)}=={"p08_dual","p05_aspect"}',
'env={"p08_dual":False,"runpy":runpy':'env={"p08_dual":False,"p05_aspect":False,"Path":Path,"__file__":str(RUNNER),"runpy":runpy',
'env["p08_dual"]=True;exec(code,env)':
'env["p08_dual"]=True;exec(code,env)',
'            with self.assertRaisesRegex(ValueError,"^DUAL_DISPLAY_PHYSICAL_MISMATCH$"):\n                env["shell"]=lambda *a,**kw:"Override size: 1280x640";exec(code,env)':
'            seen.clear();marks.clear();env["p08_dual"]=False;env["p05_aspect"]=True;exec(code,env)\n'
'            self.assertEqual(seen,[ (("wm","size"),{"timeout":6}), (("wm","density"),{"timeout":6}) ])\n'
'            self.assertEqual(marks,[("P05_ASPECT_DISPLAY_PHYSICAL",1280,640,320)])\n'
'            with self.assertRaisesRegex(ValueError,"^DUAL_DISPLAY_PHYSICAL_MISMATCH$"):\n'
'                env["shell"]=lambda *a,**kw:"Override size: 1280x640";exec(code,env)'
}
for k,v in edits.items():
    assert a.count(k)==1,k
    a=a.replace(k,v)
ns={"__name__":"p05_display_projection","__file__":str(h),"TARGET":root}
sys.argv=[sys.argv[0]]
exec(compile(a,str(h),"exec"),ns)

suite=unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(ns[x]) for x in ("Display","Hooks"))
result=unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful() or result.testsRun!=8:sys.exit(1)
