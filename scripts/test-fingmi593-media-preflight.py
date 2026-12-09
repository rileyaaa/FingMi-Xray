"""Receipt failures tested on deliberately invalid fixtures, not fake approved AARs."""
import hashlib
import importlib.util
import io
import json
import subprocess
import sys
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
        return hashlib.sha256(self.receipt.read_bytes()).hexdigest()

    def reject(self, pattern):
        approved = self.write()
        with self.assertRaisesRegex(gate.Blocked, pattern):
            gate.inspect(self.receipt, approved)

    def test_missing_receipt(self):
        with self.assertRaisesRegex(gate.Blocked, "receipt missing"):
            gate.inspect(self.receipt, "0" * 64)

    def test_unpinned_and_legacy_cli_rejects(self):
        approved = self.write()
        with self.assertRaisesRegex(gate.Blocked, "SHA-256 missing or invalid"):
            gate.inspect(self.receipt, "")
        result = subprocess.run([sys.executable, str(SOURCE), str(self.receipt)], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("approved SHA-256 required", result.stderr)
        self.assertFalse(result.stdout)

    def test_receipt_is_exact_bytes_not_json_equivalence(self):
        approved = self.write()
        self.receipt.write_bytes(self.receipt.read_bytes() + b"\n")
        with self.assertRaisesRegex(gate.Blocked, "approved media receipt SHA-256 mismatch"):
            gate.inspect(self.receipt, approved)

    def test_duplicate_fields_cannot_select_different_media(self):
        self.write()
        raw = self.receipt.read_text(encoding="utf-8")
        self.receipt.write_text(raw.replace('{"schema": 1,', '{"schema": 1, "schema": 1,', 1), encoding="utf-8")
        with self.assertRaisesRegex(gate.Blocked, "duplicate input receipt field"):
            gate.inspect(self.receipt, hashlib.sha256(self.receipt.read_bytes()).hexdigest())

    def test_oversized_receipt_rejected_before_parse(self):
        self.receipt.write_bytes(b" " * (gate.MAX_RECEIPT + 1))
        with self.assertRaisesRegex(gate.Blocked, "oversized input receipt"):
            gate.inspect(self.receipt, "0" * 64)

    def test_declared_paths_not_printed_on_failure(self):
        approved = self.write()
        (self.root / self.entry["archives"][0]["file"]).unlink()
        result = subprocess.run([sys.executable, str(SOURCE), str(self.receipt),
                                 "--expected-receipt-sha256", approved, "--print-archive-names"],
                                capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("archive sets differ", result.stderr)
        self.assertFalse(result.stdout, "failed receipt must not hand Gradle any filenames")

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

    def test_duplicate_mpv_abi_type_in_a_jar_or_across_archives(self):
        target = "androidx/media3/mpvplayer/MpvPlayer.class"
        for batches in (((target, target),), ((target,), (target,))):
            members = set()
            with self.assertRaisesRegex(gate.Blocked, "duplicate required Media3 class"):
                for entries in batches:
                    gate.record_known_types(members, entries)

    def test_probe_same_function_does_not_satisfy_real_type(self):
        members = set()
        gate.record_known_types(members, (
            "com/fongmi/android/tv/probe/MpvMedia3FixturePlayer.class",
            "com/fongmi/android/tv/probe/MpvPcmReader.class",
            "com/fongmi/android/tv/player/audio/AudioSubtitlePcmInput.class",
        ))
        self.assertFalse(members)
        self.assertIn("androidx/media3/mpvplayer/MpvPlayer.class", gate.REQUIRED_TYPES)
        self.assertIn("androidx/media3/common/audio/AudioPcmSource$Stream.class", gate.REQUIRED_TYPES)

    def test_no_java_symbols(self):
        self.reject("missing known API sentinels")

    def test_symlink_not_read(self):
        path = self.root / self.entry["archives"][0]["file"]
        path.unlink()
        path.symlink_to(self.root / self.entry["archives"][1]["file"])
        self.reject("symlink or non-file archive")


if __name__ == "__main__":
    unittest.main(verbosity=2)
