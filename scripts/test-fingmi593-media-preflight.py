"""Receipt failures tested on deliberately invalid fixtures, not fake approved AARs."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

SOURCE = Path(__file__).with_name("fingmi593-media-preflight.py")
spec = importlib.util.spec_from_file_location("media_input_preflight", SOURCE)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class InputGateContract(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.receipt = self.root / gate.RECEIPT_NAME
        self.entry = {
            "schema": 1,
            "tv_source": gate.TV_SOURCE,
            "source_receipt": "synthetic negative fixture only, not authorization",
            "archives": [self.fixture(name) for name in sorted(gate.NATIVE_ARCHIVES)],
        }

    def fixture(self, name):
        path = self.root / name
        managed = io.BytesIO()
        with ZipFile(managed, "w") as jar:
            jar.writestr("README", "intentionally no types, no code")
        with ZipFile(path, "w") as archive:
            archive.writestr("classes.jar", managed.getvalue())
        return {"file": name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}

    def write(self):
        self.receipt.write_text(json.dumps(self.entry), encoding="utf-8")

    def reject(self, pattern):
        self.write()
        with self.assertRaisesRegex(gate.Blocked, pattern):
            gate.inspect(self.receipt)

    def test_missing_receipt(self):
        with self.assertRaisesRegex(gate.Blocked, "receipt missing"):
            gate.inspect(self.receipt)

    def test_wrong_tv_commit(self):
        self.entry["tv_source"] = "0" * 40
        self.reject("wrong TV source")

    def test_no_approval_reference(self):
        self.entry["source_receipt"] = "pending"
        self.reject("origin and permission")

    def test_path_escape(self):
        self.entry["archives"][0]["file"] = "../escape.aar"
        self.reject("invalid or duplicate archive filename")

    def test_duplicate(self):
        self.entry["archives"].append(self.entry["archives"][0])
        self.reject("invalid or duplicate archive filename")

    def test_inherited_archive_in_external_set(self):
        self.entry["archives"].append(self.fixture("hook-release.aar"))
        self.reject("invalid or duplicate archive filename")

    def test_no_matched_ffmpeg(self):
        self.entry["archives"][0]["file"] = "other.aar"
        self.reject("exact MPV / FFmpeg")

    def test_extra_unreviewed_input(self):
        self.fixture("unreported.aar")
        self.reject("archive sets differ")

    def test_receipted_file_deleted(self):
        (self.root / self.entry["archives"][0]["file"]).unlink()
        self.reject("archive sets differ")

    def test_forged_digest(self):
        self.entry["archives"][0]["sha256"] = "0" * 64
        self.reject("digest mismatch")

    def test_no_java_symbols(self):
        self.reject("missing known API sentinels")

    def test_symlink_not_read(self):
        path = self.root / self.entry["archives"][0]["file"]
        path.unlink()
        path.symlink_to(self.root / self.entry["archives"][1]["file"])
        self.reject("symlink or non-file archive")


if __name__ == "__main__":
    unittest.main(verbosity=2)
