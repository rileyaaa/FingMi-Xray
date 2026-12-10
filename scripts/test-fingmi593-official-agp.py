"""Offline verifier regressions; optional real data remains outside Git."""
import argparse
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

runner = Path(__file__).with_name("fingmi593-official-agp.py")
spec = importlib.util.spec_from_file_location("agp_gate", runner)
p = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = p
spec.loader.exec_module(p)

LOCK = runner.with_name(p.LOCK_NAME).read_bytes()


def put(root, pin, body):
    file = root / pin.relative
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(body)
    return file


class Gate(unittest.TestCase):
    real = None

    def test_official_receipt_exact_and_absences(self):
        rows = p.read_lock(LOCK)
        self.assertEqual((len(rows), sum(pin.size > 0 for pin in rows.values())), (21, 15))
        absent = [row for row in rows.values() if not row.size]
        self.assertEqual(len(absent), 6)
        self.assertTrue(all(row.ext == "module" and row.gav != p.MODULE_GAV for row in absent))
        with self.assertRaisesRegex(p.BadInput, "receipt changed"):
            p.read_lock(LOCK + b"# changed\n")

    def test_wrong_gav_even_if_new_digest_pin(self):
        update = LOCK.replace(b"com.android.tools:sdk-common:32.5.3", b"com.android.tools:sdk-common:32.5.2", 1)
        with patch.object(p, "LOCK_SHA256", p.sha(update)):
            with self.assertRaisesRegex(p.BadInput, "unexpected coordinate"):
                p.read_lock(update)

    def test_no_destination_for_missing(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).absolute()
            target = root / "should-not-exist"
            result = subprocess.run([sys.executable, "-B", str(runner), str(root), "--stage", str(target)],
                                    check=False, text=True, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn("verified 0/15", result.stdout)
            self.assertFalse(target.exists())

    def test_incorrect_bytes_at_exact_path(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).absolute()
            rows = p.read_lock(LOCK)
            pin = rows[(p.MODULE_GAV, "pom")]
            put(root, pin, b"!" * pin.size)
            with self.assertRaisesRegex(p.BadInput, "SHA-256 mismatch"):
                p.inspect(root, rows)

    def test_absence_conflicts_and_bad_path_types(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).absolute()
            rows = p.read_lock(LOCK)
            gav = "com.android.tools:sdk-common:32.5.3"
            unexpected = put(root, rows[(gav, "module")], b"")
            with self.assertRaisesRegex(p.BadInput, "published no module"):
                p.inspect(root, rows)
            unexpected.unlink()
            symlink = unexpected.with_suffix(".pom")
            symlink.symlink_to(root / "does-not-exist")
            with self.assertRaisesRegex(p.BadInput, "symbolic links"):
                p.inspect(root, rows)

    def test_module_semantics_and_full_stage_using_synthetic_inputs(self):
        rows = p.read_lock(LOCK)
        with TemporaryDirectory() as folder:
            root = Path(folder).absolute()
            transport = root / "transport"
            transport.mkdir()
            def set_file(key, data):
                old = rows[key]
                rows[key] = p.Pin(old.gav, old.ext, len(data), p.sha(data), old.evidence)
                return put(transport, rows[key], data)
            for key, pin in list(rows.items()):
                if pin.size and pin.ext != "module":
                    set_file(key, ("synthetic:"+pin.gav+":"+pin.ext).encode())
            jar = rows[(p.MODULE_GAV, "jar")]
            g, a, v = p.MODULE_GAV.split(":")
            mod = {"component":{"group":g, "module":a, "version":v},
                   "variants":[{"files":[{"name":jar.relative.name, "url":"wrong.jar",
                                           "size":jar.size, "sha256":jar.digest}]}]}
            k = (p.MODULE_GAV, "module")
            set_file(k, json.dumps(mod).encode())
            with self.assertRaisesRegex(p.BadInput, "JAR linkage mismatch"):
                p.inspect(transport, rows)
            mod["variants"][0]["files"][0]["url"] = jar.relative.name
            set_file(k, json.dumps(mod).encode())
            checked, missing = p.inspect(transport, rows)
            self.assertEqual(missing, [])
            self.assertEqual(len(checked), 15)
            (transport/"unrelated.txt").write_text("never carried into stage")
            target = root / "new-output"
            p.publish(target, b"synthetic fixture lock", rows, checked)
            self.assertEqual(len([f for f in target.rglob("*") if f.is_file()]), 16)
            self.assertFalse((target / "unrelated.txt").exists())
            with self.assertRaises(FileExistsError):
                p.publish(target, b"overwriting is forbidden", rows, checked)
            self.assertEqual((target / p.READY).read_bytes(), b"synthetic fixture lock")

    @unittest.skipUnless("--real-nine" in sys.argv, "set --real-nine to check the external nine-file receipt")
    def test_existing_real_nine_files(self):
        rows = p.read_lock(LOCK)
        verified, absent = p.inspect(self.real.absolute(), rows)
        self.assertEqual(len(verified), 9)
        self.assertEqual({g for g, _ in absent},
                         {"com.android.tools:"+a+":32.5.3" for a in ["sdk-common", "sdklib", "repository"]})
        self.assertEqual({ext for _, ext in absent}, {"pom","jar"})
        with TemporaryDirectory() as folder:
            copied = Path(folder) / "transport"
            shutil.copytree(self.real, copied)
            pin = rows[(p.MODULE_GAV,"jar")]
            jar = copied / pin.relative
            data = bytearray(jar.read_bytes())
            data[0] ^= 1
            jar.write_bytes(data)
            with self.assertRaisesRegex(p.BadInput, "SHA-256 mismatch"):
                p.inspect(copied, rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--real-nine", type=Path)
    opts, rest = cli.parse_known_args()
    Gate.real = opts.real_nine
    unittest.main(argv=[sys.argv[0], *rest], verbosity=2)
