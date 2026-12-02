"""Pure filesystem regression of the unsigned batch gate; no APK or signing proof."""
import json
import runpy
import tempfile
from pathlib import Path

mod = runpy.run_path(str(Path(__file__).with_name("unsigned-release-export.py")))
trigger = "0" * 40
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    files = {}
    for name in mod["NAMES"]:
        p = root / name
        p.write_bytes(b"synthetic fixture")
        files[name] = {"sha256": mod["sha"](p), "bytes": p.stat().st_size, "status": "PASS_UNSIGNED"}
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps({"trigger": trigger, "files": files}))
    mod["verify"](root, trigger)
    def reject(label, change, restore):
        change()
        try:
            mod["verify"](root, trigger)
        except RuntimeError:
            pass
        else:
            raise AssertionError("accepted invalid fixture " + label)
        finally:
            restore()
    p = root / sorted(files)[0]
    data = p.read_bytes()
    reject("missing", p.unlink, lambda: p.write_bytes(data))
    extra = root / "extra.apk"
    reject("extra", lambda: extra.write_bytes(data), extra.unlink)
    reject("digest", lambda: p.write_bytes(b"tampered"), lambda: p.write_bytes(data))
    reject("symlink", lambda: (p.unlink(), p.symlink_to(manifest)), lambda: (p.unlink(), p.write_bytes(data)))
    old = manifest.read_text()
    reject("trigger", lambda: manifest.write_text(old.replace(trigger, "1" * 40)), lambda: manifest.write_text(old))
    mod["verify"](root, trigger)
print("PASS_UNSIGNED_EXPORT_CONTRACT 7 SYNTHETIC_FIXTURES_NOT_APKS", flush=True)
