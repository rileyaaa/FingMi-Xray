"""No ffmpeg or network fetch is needed; verify the known checked-in TV fixture."""
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

F=runpy.run_path(str(Path(__file__).with_name("fixture.py")))
class Clip(unittest.TestCase):
    def test_positive_exact_bytes_and_only_openssl_child(self):
        real=F["sp"].run
        seen=[]
        def execute(*a,**kw):
            seen.append(a[0][0])
            return real(*a,**kw)
        with tempfile.TemporaryDirectory() as root,patch.object(F["sp"],"run",execute):
            cert,key,data,digest=F["create"](Path(root))
            self.assertEqual(seen,[F["OPENSSL"]])
            self.assertEqual((len(data),digest),(11949,F["PIN"]))
            self.assertEqual(data[4:8],b"ftyp")
            self.assertEqual("31efd920ec8163b3f23b1c63235ba4bb031d5ff68fcfcb09716f2a3afa84bb13",
                             hashlib.sha256(data).hexdigest())
            self.assertEqual({p.name for p in Path(root).iterdir()},{cert.name,key.name})
    def test_wrong_size_same_size_mutation_and_aliases_fail(self):
        data=F["media"]()
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"synthetic.mp4"
            p.write_bytes(data[:-1])
            with self.assertRaisesRegex(ValueError,"CLIP_SIZE"):F["media"](p)
            p.write_bytes(data[:-1]+bytes([data[-1]^1]))
            with self.assertRaisesRegex(ValueError,"CLIP_DIGEST"):F["media"](p)
            p.unlink();p.symlink_to(F["ASSET"])
            with self.assertRaisesRegex(ValueError,"CLIP_SCOPE"):F["media"](p)
            p.unlink();p.mkdir()
            with self.assertRaisesRegex(ValueError,"CLIP_SIZE"):F["media"](p)
if __name__=="__main__":unittest.main(verbosity=2)
