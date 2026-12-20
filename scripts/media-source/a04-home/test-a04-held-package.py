from pathlib import Path
import runpy
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

D=Path(__file__).resolve().parent
P=runpy.run_path(str(D/"held-project.py"))
SOURCE=D.parent/"media-proof-helper"
BUILDER=D.parent/"tv-ci-media-helper.py"
OK="INSTRUMENTATION_STATUS: probe=A04_HELD_EDITING_AND_RELEASE\nINSTRUMENTATION_STATUS_CODE: 1\nINSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n"

class Scope(unittest.TestCase):
    def test_exact_projection_reuses_manifest_and_keeps_generic_sources(self):
        with TemporaryDirectory() as tmp:
            stage=Path(tmp)/"staged"
            original=(SOURCE/"WholeProof.java").read_bytes()
            names=P["stage"](SOURCE,stage)
            self.assertEqual((SOURCE/"WholeProof.java").read_bytes(),original)
            self.assertEqual(set(names),set(P["LEAVES"])|set(P["ADDED"]))
            self.assertEqual((stage/"AndroidManifest.xml").read_bytes(),(SOURCE/"AndroidManifest.xml").read_bytes())
            child=(stage/"WholeProof.java").read_bytes()
            self.assertIn(b"A04OwnedHistoryHold.MODE",child)
            self.assertEqual(child.count(b'"ENGINE_SETTING"'),original.count(b'"ENGINE_SETTING"'))
    def test_missing_altered_linked_or_outside_leaf_never_materializes_workspace(self):
        for case in ("wrong_bytes","linked_leaf","unapproved_extra"):
            with self.subTest(case=case),TemporaryDirectory() as folder:
                p=Path(folder);c=p/"copy";c.mkdir()
                for n in P["LEAVES"]:shutil.copyfile(SOURCE/n,c/n)
                if case=="wrong_bytes":
                    f=c/"WholeProof.java";f.write_bytes(f.read_bytes()+b" // changed")
                if case=="linked_leaf":
                    f=c/"WholeProof.java";f.unlink();f.symlink_to(SOURCE/"WholeProof.java")
                if case=="unapproved_extra":(c/"A04HeldGesture.java").write_text("unrelated")
                with self.assertRaisesRegex(ValueError,"^A04_HELD_"):P["stage"](c,p/"refused")
                self.assertFalse((p/"refused").exists())
    def test_never_uses_nonempty_output_or_unpinned_builder(self):
        with TemporaryDirectory() as folder:
            p=Path(folder);t=p/"existing";t.mkdir();x=p/"changed.py"
            x.write_bytes(BUILDER.read_bytes()+b"\n# altered")
            with self.assertRaisesRegex(ValueError,"^A04_HELD_PROJECTION_SCOPE$"):P["stage"](SOURCE,t)
            with self.assertRaisesRegex(ValueError,"^A04_HELD_BUILDER_PIN$"):
                P["build"](None,None,p,builder=x,source=SOURCE,scope=P["SCOPE"])
            with self.assertRaisesRegex(ValueError,"^A04_HELD_BUILD_SCOPE$"):
                P["build"](None,None,p,builder=BUILDER,source=SOURCE,scope="tv-other")
            self.assertFalse((p/"a04-held-copy").exists())
    def test_finite_ack_does_not_accept_any_other_action_or_raw_data(self):
        self.assertTrue(P["packet"](SimpleNamespace(returncode=0,stdout=OK)))
        for s,c in ((OK+"raw",0),(OK.replace("EDITING_AND_RELEASE","HOLD_UNWITNESSED"),0),
                    (OK.replace("-1","0"),0),(OK,1),(OK.encode(),0),(OK.replace("WITNESSED","NO_MATCH"),0)):
            self.assertFalse(P["packet"](SimpleNamespace(returncode=c,stdout=s)))

if __name__=="__main__":unittest.main(verbosity=2)
