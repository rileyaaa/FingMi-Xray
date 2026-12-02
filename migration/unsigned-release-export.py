"""Audit-only staging of four unsigned host Release APKs. No signing or publication."""
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

NAMES = {f"{flavor}-{abi}.apk" for flavor in ("leanback", "mobile")
         for abi in ("arm64_v8a", "armeabi_v7a")}

def require(ok, message):
    if not ok:
        raise RuntimeError("unsigned release export: " + message)

def sha(path):
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()

def verify_r8(root):
    for flavor in ("leanbackRelease", "mobileRelease"):
        output = root / "app/build/outputs/mapping" / flavor
        cfg = output / "configuration.txt"
        mapping = output / "mapping.txt"
        require(cfg.is_file() and cfg.stat().st_size and mapping.is_file() and mapping.stat().st_size,
                "actual merged R8 output missing " + flavor)
        rules = cfg.read_text(encoding="utf-8")
        for name in ("libXray.**", "go.**", "com.fingmi.tvrecovery.TvNetworkLifecycle",
                     "com.fingmi.tvrecovery.NetworkRecoveryCoordinator"):
            require(re.search(r"-keep\s+class\s+" + re.escape(name) + r"\s*\{\s*\*\s*;\s*\}", rules),
                    "merged R8 rule missing " + flavor + " " + name)
        require(not re.search(r"-keep\s+class\s+androidx\.media3\.\*\*\s*\{", rules),
                "unreviewed broad media3 keep " + flavor)
        # Check identity retention from the actual release mapping, not only input rules.
        m = mapping.read_text(encoding="utf-8")
        for name in ("com.fingmi.tvrecovery.TvNetworkLifecycle", "com.fingmi.tvrecovery.NetworkRecoveryCoordinator"):
            require(re.search(r"(?m)^" + re.escape(name) + r" -> " + re.escape(name) + r":$", m),
                    "R8 recovery identity absent " + flavor + " " + name)
        for prefix in ("libXray.", "go."):
            rows = re.findall(r"(?m)^(" + re.escape(prefix) + r"\S+) -> (\S+):$", m)
            require(rows and all(a == b for a, b in rows), "R8 JNI identity absent/drift " + flavor + " " + prefix)
        print("PASS_ACTUAL_RELEASE_R8_KEEP", flavor, sha(cfg), sha(mapping), flush=True)

def export(work, apks, env, audited):
    if env.get("FINGMI_EXPORT_UNSIGNED_CANDIDATE") != "1":
        return
    parent = Path(env["FINGMI_WORK"])
    runner = Path(env["RUNNER_TEMP"]).resolve()
    require(parent.resolve() == parent and parent.parent == runner and parent.name.startswith("fingmi-build.")
            and work.resolve().parent == parent, "not the owned runner scratch")
    require(len(apks) == 4 and {p.name for p in apks} == NAMES, "four APK inventory")
    require(isinstance(audited, dict) and set(audited) == NAMES, "audited inventory absent")
    for name, row in audited.items():
        require(isinstance(row, dict) and set(row) == {"sha256", "bytes", "status"}
                and isinstance(row["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
                and type(row["bytes"]) is int and row["bytes"] > 0 and row["status"] == "PASS_UNSIGNED",
                "invalid approved identity " + name)
    target = parent / "unsigned-candidate-apks"
    staging = parent / "unsigned-candidate-apks.pending"
    require(not os.path.lexists(target) and not os.path.lexists(staging), "export collision")
    staging.mkdir(mode=0o700)
    try:
        files = {}
        for source in sorted(apks):
            require(source.is_file() and not source.is_symlink() and source.resolve().is_relative_to(work),
                    "APK source ownership " + source.name)
            copy = staging / source.name
            shutil.copyfile(source, copy)
            approved = audited[source.name]
            require(approved == {"sha256": sha(source), "bytes": source.stat().st_size, "status": "PASS_UNSIGNED"},
                    "source differs from audited identity " + source.name)
            require(approved == {"sha256": sha(copy), "bytes": copy.stat().st_size, "status": "PASS_UNSIGNED"},
                    "copy differs from audited identity " + source.name)
            files[source.name] = dict(approved)
        (staging / "manifest.json").write_text(json.dumps({"trigger": env["GITHUB_SHA"], "files": files}, indent=2) + "\n")
        verify(staging, env["GITHUB_SHA"])
        staging.rename(target)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    print("PASS_AUDITED_APK_IDENTITIES_BOUND_TO_EXPORT", flush=True)
    print("PASS_FOUR_UNSIGNED_RELEASE_APKS_EXPORTED", json.dumps(files, sort_keys=True), flush=True)

def verify(folder, trigger):
    require(folder.is_dir() and folder.resolve() == folder, "export path")
    require({p.name for p in folder.iterdir()} == NAMES | {"manifest.json"}, "export inventory")
    for p in folder.iterdir():
        require(p.is_file() and not p.is_symlink() and p.stat().st_nlink == 1, "unsafe export member")
    manifest = json.loads((folder / "manifest.json").read_text())
    require(manifest["trigger"] == trigger and set(manifest["files"]) == NAMES, "export trigger/inventory")
    for name, row in manifest["files"].items():
        p = folder / name
        require(row == {"sha256": sha(p), "bytes": p.stat().st_size, "status": "PASS_UNSIGNED"}
                and p.stat().st_size > 0, "export member drift " + name)

if __name__ == "__main__":
    import sys
    verify(Path(sys.argv[1]), sys.argv[2])
    print("PASS_UNSIGNED_UPLOAD_INVENTORY", flush=True)
