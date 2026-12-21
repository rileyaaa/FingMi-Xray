"""Fail before Android packaging if the A04 helper is no longer the reviewed exact tree."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

BASE=Path(__file__).resolve().parents[1]
M=runpy.run_path(str(BASE/"a04-home/held-project.py"))
SRC=BASE/"media-proof-helper"

class HeldGate(unittest.TestCase):
    def test_current_exact_bytes_and_original_cap(self):
        with TemporaryDirectory(prefix="a04-held-read-only-source-") as d:
            stage=Path(d)/"projected"
            seen=M["stage"](SRC,stage)
            self.assertEqual(len(seen),31)
            self.assertEqual(set(seen),set(M["LEAVES"])|set(M["ADDED"]))
            whole=(stage/"WholeProof.java").read_bytes()
            self.assertEqual(whole,M["edit"]((SRC/"WholeProof.java").read_bytes()))
            self.assertIn(b"A04OwnedHistoryHold.MODE",whole)
            self.assertEqual(M["git"]((BASE/"tv-ci-media-helper.py").read_bytes()),M["BUILDER"])
            self.assertEqual(runpy.run_path(str(BASE/"tv-ci-media-helper.py"))["MAX_HELPER"],128*1024)
    def test_used_source_changed_or_symlink_must_never_stage(self):
        for link in (False,True):
            with self.subTest(link=link),TemporaryDirectory(prefix="a04-held-invalid-source-") as d:
                root=Path(d);source=root/"helper";source.mkdir()
                for name in M["LEAVES"]:
                    p=source/name
                    if name=="WholeProof.java" and link:
                        p.symlink_to(SRC/name)
                    else:
                        b=(SRC/name).read_bytes()
                        p.write_bytes(b+(b"\n" if name=="WholeProof.java" else b""))
                next_path=root/"refused"
                expected="A04_HELD_SOURCE_LEAF" if link else "A04_HELD_SOURCE_TREE"
                with self.assertRaisesRegex(ValueError,expected):M["stage"](source,next_path)
                self.assertFalse(next_path.exists())

if __name__=="__main__":unittest.main(verbosity=2)
