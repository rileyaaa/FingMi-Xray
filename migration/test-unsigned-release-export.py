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


# The production export must reject changed source bytes even if the copy and
# the new self-computed manifest would agree. Keep the frozen workflow schema.
with tempfile.TemporaryDirectory(prefix="unsigned-audit-binding-") as tmp:
    runner = Path(tmp).resolve()
    parent = runner / "fingmi-build.fixture"
    work = parent / "producer"
    work.mkdir(parents=True)
    apks = []
    approved = {}
    for name in sorted(mod["NAMES"]):
        p = work / name
        p.write_bytes(("fixture-" + name).encode())
        apks.append(p)
        approved[name] = {"sha256": mod["sha"](p), "bytes": p.stat().st_size, "status": "PASS_UNSIGNED"}
    env = {"FINGMI_EXPORT_UNSIGNED_CANDIDATE": "1", "FINGMI_WORK": str(parent),
           "RUNNER_TEMP": str(runner), "GITHUB_SHA": trigger}
    def reject_export(rows, label):
        try:
            mod["export"](work, apks, env, rows)
        except RuntimeError:
            pass
        else:
            raise AssertionError("accepted invalid audited export " + label)
        assert not (parent / "unsigned-candidate-apks").exists()
        assert not (parent / "unsigned-candidate-apks.pending").exists()
    reject_export({}, "no audited inventory")
    p = apks[0]
    old = p.read_bytes()
    p.write_bytes(bytes([old[0] ^ 1]) + old[1:])
    reject_export(approved, "same-size content drift")
    p.write_bytes(old)
    wrong = {**approved, p.name: {**approved[p.name], "bytes": len(old) + 1}}
    reject_export(wrong, "approved size mismatch")
    mod["export"](work, apks, env, approved)
    mod["verify"](parent / "unsigned-candidate-apks", trigger)
    manifest = json.loads((parent / "unsigned-candidate-apks/manifest.json").read_text())
    assert manifest == {"trigger": trigger, "files": approved}
print("PASS_UNSIGNED_AUDIT_EXPORT_BINDING_CONTRACT 1_POSITIVE_3_NEGATIVE_SYNTHETIC", flush=True)
