import hashlib
from pathlib import Path
import runpy
import tempfile
import sys
import unittest
from urllib.parse import urlsplit

F=runpy.run_path(str(Path(__file__).with_name("fixture.py")))
N="b81ccf1f30ae6204"

class Shelf(unittest.TestCase):
    def test_paths_and_relative_config(self):
        directory, listing, movie, relative, playlist = F["fixture_paths"](N)
        self.assertEqual(listing,directory+"/atlas-local.m3u")
        self.assertEqual(relative,"file://"+listing.removeprefix("/storage/emulated/0/"))
        stream=urlsplit(playlist.decode("ascii").splitlines()[-1])
        self.assertEqual((stream.scheme,stream.netloc,stream.path,stream.query,stream.fragment),
                         ("file","",movie,"",""))
        self.assertIn(b",AtlasLocal593\n",playlist)
        self.assertNotIn(b"http",playlist)

    def test_refuses_other_path_or_name(self):
        for nonce in (None, "a"*15, "a"*17, "A"*16, "abcd/../../root", "b"*16 + "\n"):
            with self.subTest(nonce=nonce),self.assertRaisesRegex(ValueError,"A07_LOCAL_NONCE"):
                F["fixture_paths"](nonce)

    def test_exact_path_and_bytes_hash(self):
        _,listing,movie,_,playlist=F["fixture_paths"](N)
        digest=hashlib.sha256(playlist).hexdigest()
        self.assertTrue(F["match_hash"](digest+"  "+listing,listing,digest))
        for row in (digest+"  "+movie,"f"*64+"  "+listing,digest+"  "+listing+"\n"):
            self.assertFalse(F["match_hash"](row,listing,digest))

    def test_pinned_fixture_and_one_byte_tampering(self):
        data=F["pinned_bytes"]()
        self.assertEqual((len(data),hashlib.sha256(data).hexdigest()),(F["SIZE"],F["PIN"]))
        with tempfile.TemporaryDirectory() as tmp:
            bad=Path(tmp)/"bad.mp4";bad.write_bytes(data[:-1]+bytes((data[-1]^1,)))
            with self.assertRaisesRegex(ValueError,"PINNED_FIXTURE_DIGEST"):
                F["pinned_bytes"](bad)
            link=Path(tmp)/"link.mp4";link.symlink_to(F["ASSET"])
            with self.assertRaises(OSError):F["pinned_bytes"](link)

    @unittest.skipIf("--pinned-only" in sys.argv, "hosted runner verifies exact checked-in synthetic bytes")
    def test_real_video_phase_and_not_swapped(self):
        with tempfile.TemporaryDirectory() as temp:
            f=Path(temp)/"atlas-local.mp4"
            h=F["build_movie"](f)
            self.assertEqual(h,hashlib.sha256(f.read_bytes()).hexdigest())
            self.assertEqual(h,F["validate_movie"](f))
            self.assertNotEqual(F["A"],F["B"])
            with self.assertRaisesRegex(ValueError,"NOT_FRESH"):
                F["build_movie"](f)
            print("A07_LOCAL_GENERATED_H264",f.stat().st_size,h,flush=True)

if __name__=="__main__":
    unittest.main(argv=[arg for arg in sys.argv if arg!="--pinned-only"],verbosity=2)
