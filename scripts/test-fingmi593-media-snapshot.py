"""Atomic cache primitive with genuine stock Media3 inputs; never a compatible AAR-set fixture."""
import concurrent.futures
import hashlib
import importlib.util
import io
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from zipfile import ZipFile

SOURCE = Path(__file__).with_name("fingmi593-media-preflight.py")
SPEC = importlib.util.spec_from_file_location("fingmi593_media_snapshot", SOURCE)
gate = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gate)

STOCK_SHA = "50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b"
MARK = b"verified test receipt for actual stock Media3 1.11.1; not a 593 input approval\n"
MARK_SHA = hashlib.sha256(MARK).hexdigest()


def digest(path):
    with path.open("rb") as bits:
        return hashlib.file_digest(bits, "sha256").hexdigest()


class RealSnapshotPrimitives(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.base = Path(scratch.name).resolve()
        self.cache = self.base / "build"
        self.source = self.base / "stock-media3-common-1.11.1.aar"
        shutil.copyfile(STOCK_AAR, self.source)
        self.final = self.cache / MARK_SHA

    def stage(self, path):
        gate.copy_archive(self.source, path / self.source.name, STOCK_SHA)
        (path / "test-receipt").write_bytes(MARK)

    def verify(self, path):
        if (path / "test-receipt").read_bytes() != MARK or digest(path / self.source.name) != STOCK_SHA:
            raise gate.Blocked("wrong test stock cache bytes")
        with ZipFile(path / self.source.name) as official:
            with ZipFile(io.BytesIO(official.read("classes.jar"))) as classes:
                # Genuine host-common types, intentionally not custom 593 supply.
                self.assertIn("androidx/media3/common/Player.class", classes.namelist())
                self.assertNotIn("androidx/media3/mpvplayer/MpvPlayer.class", classes.namelist())
        return (self.source.name,)

    def test_destination_does_not_follow_external_mutation_or_removal(self):
        view = gate.snapshot_directory(self.cache, MARK_SHA, self.stage, self.verify)
        self.assertEqual(view, self.verify(self.final))
        self.assertNotEqual(self.source.stat().st_ino, (self.final / self.source.name).stat().st_ino)
        self.source.write_bytes(b"different external bytes")
        self.assertEqual(view, gate.snapshot_directory(self.cache, MARK_SHA,
            lambda _path: self.fail("reopen mutable origin"), self.verify))
        self.source.unlink()
        self.assertEqual(view, self.verify(self.final))

    def test_corrupt_copy_never_installs_a_cache_entry(self):
        self.source.write_bytes(b"damaged earlier official input")
        with self.assertRaisesRegex(gate.Blocked, "changed before snapshot completion"):
            gate.snapshot_directory(self.cache, MARK_SHA, self.stage, self.verify)
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_symlink_origin_never_becomes_a_copy(self):
        self.source.unlink()
        try:
            self.source.symlink_to(STOCK_AAR)
        except OSError:
            self.skipTest("host cannot create symlinks")
        with self.assertRaisesRegex(gate.Blocked, "symlink or non-file"):
            gate.snapshot_directory(self.cache, MARK_SHA, self.stage, self.verify)
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_failed_post_copy_verification_is_clean(self):
        def reject(_):
            raise gate.Blocked("test archive lacks the required producer")
        with self.assertRaisesRegex(gate.Blocked, "lacks the required producer"):
            gate.snapshot_directory(self.cache, MARK_SHA, self.stage, reject)
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_concurrent_producers_never_publish_incomplete_directory(self):
        barrier = threading.Barrier(2)
        both_private = threading.Barrier(2)
        def staged(path):
            barrier.wait(5)
            self.stage(path)
            self.assertFalse(self.final.exists())
            both_private.wait(5)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as queue:
            one = queue.submit(gate.snapshot_directory, self.cache, MARK_SHA, staged, self.verify)
            two = queue.submit(gate.snapshot_directory, self.cache, MARK_SHA, staged, self.verify)
            self.assertEqual(one.result(10), two.result(10))
        self.assertEqual(list(self.cache.iterdir()), [self.final])
        self.verify(self.final)

    def test_wrong_cached_archive_is_rejected_not_rebuilt(self):
        gate.snapshot_directory(self.cache, MARK_SHA, self.stage, self.verify)
        broken = self.final / self.source.name
        broken.chmod(0o600)
        broken.write_bytes(b"unexpected cached bytes")
        with self.assertRaisesRegex(gate.Blocked, "wrong test stock"):
            gate.snapshot_directory(self.cache, MARK_SHA, lambda _: self.fail("cache tampering not reported"), self.verify)

    def test_symlink_final_directory_does_not_access_its_target(self):
        self.cache.mkdir()
        try:
            self.final.symlink_to(self.base, target_is_directory=True)
        except OSError:
            self.skipTest("host cannot create symlinks")
        with self.assertRaisesRegex(gate.Blocked, "invalid media snapshot directory"):
            gate.snapshot_directory(self.cache, MARK_SHA, lambda _: self.fail("followed final symlink"), self.verify)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: test-fingmi593-media-snapshot.py VERIFIED_STOCK_MEDIA3_COMMON_AAR")
    STOCK_AAR = Path(sys.argv.pop()).resolve(strict=True)
    if digest(STOCK_AAR) != STOCK_SHA:
        raise SystemExit("stock Media3 1.11.1 artifact SHA-256 mismatch")
    unittest.main(verbosity=2)
