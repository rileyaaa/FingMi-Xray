#!/usr/bin/env python3
"""Read-only historical comparison and TV-only migration candidate generation.

This does NOT change an old branch, build a product or claim functional parity.
Only this script's declared output directory may be committed by the CI wrapper.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

PINS = {
    "563": ("c616c0aa3613e87529791587a9f71b78c278c991", "1b90f57f1c97e3cf498d3eae4f114cae4be6d868"),
    "590": ("d3a0b84b24cf6628d72a4dbc2be453875b005536", "bec0bf49f7564df65e52f69f41e9c3c511cf4c43"),
    "593": ("cdc311120b03c310f8b475ae89108b6e178a052d", "8d50133253ad856672bff0b656a3a4b7ffdea421"),
}
UPSTREAM = "230763ca99d8f99d25f7674d6845210d01cbd397"
SCOPE = ("app/src/main/", "app/src/leanback/", "catvod/src/main/", "tv-extension/", "native-bridge/")

def git(*args, check=True):
    return subprocess.run(["git", *args], check=check, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

def tree(ref):
    result = {}
    for row in git("ls-tree", "-r", "-z", ref).stdout.split(b"\0"):
        if not row: continue
        meta, path = row.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        if kind == "blob":
            result[path.decode()] = {"mode": mode, "blob": oid}
    return result

def blob(oid):
    return git("cat-file", "blob", oid).stdout

def oid(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data, usedforsecurity=False).hexdigest()

def write(root, path, data):
    rel = Path(path)
    if rel.is_absolute() or ".." in rel.parts: raise ValueError("unsafe output")
    dest = root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)

def delta(base, custom):
    return [{"path": p, "upstream": base.get(p), "custom": custom.get(p),
             "kind": "added" if p not in base else "removed" if p not in custom else "changed"}
            for p in sorted(base.keys() | custom.keys()) if base.get(p) != custom.get(p)]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists(): raise ValueError("fresh output required")
    output.mkdir(parents=True)
    historical, trees = {}, {}
    for generation, (upstream, custom) in PINS.items():
        before, after = tree(upstream), tree(custom)
        trees[generation] = before, after
        historical[generation] = {"official": upstream, "custom": custom,
                                 "deltas": delta(before, after)}
    newest = tree(UPSTREAM)
    before, source = trees["593"]
    with tempfile.TemporaryDirectory(prefix="tv598-inventory-") as tmpname:
        tmp = Path(tmpname)
        old = tmp / "historical-source"
        # Copy Java and the layout anchors read by the deterministic source materializer.
        for path, entry in source.items():
            if path.startswith(("app/src/main/java/", "app/src/leanback/res/layout/")) or path == "scripts/media-source/tv-source.py":
                write(old, path, blob(entry["blob"]))
        projected = tmp / "projected"
        subprocess.run(["python3", "-I", "-B", str(old / "scripts/media-source/tv-source.py"),
                        str(projected)], check=True, stdout=subprocess.DEVNULL)
        old_tv = {p: blob(e["blob"]) for p, e in source.items() if p.startswith(SCOPE)}
        projected_changes = []
        for file in sorted(projected.rglob("*")):
            if not file.is_file(): continue
            path = "app/src/main/java/" + file.relative_to(projected).as_posix()
            data = file.read_bytes()
            if old_tv.get(path) != data:
                projected_changes.append(path)
            old_tv[path] = data
        rows = []
        for path in sorted(set(old_tv) | {p for p in before if p.startswith(SCOPE)}):
            old = old_tv.get(path)
            base = blob(before[path]["blob"]) if path in before else None
            current = blob(newest[path]["blob"]) if path in newest else None
            if old == base: continue
            row = {"path": path, "base": oid(base) if base is not None else None,
                   "previous_tv": oid(old) if old is not None else None,
                   "upstream_598": oid(current) if current is not None else None,
                   "projected": path in projected_changes}
            merged = None
            if current == old:
                row["state"] = "UPSTREAM_ALREADY_IDENTICAL"
            elif old is None:
                row["state"] = "CUSTOM_DELETION_REVIEW"
            elif base is None and current is None:
                row["state"], merged = "CUSTOM_ADDITION", old
            elif base is None:
                row["state"] = "ADD_ADD_CONFLICT"
            elif current is None:
                row["state"] = "UPSTREAM_REMOVED_REVIEW"
            elif current == base:
                row["state"], merged = "UPSTREAM_UNCHANGED", old
            else:
                for name, data in (("new", current), ("base", base), ("old", old)):
                    (tmp / name).write_bytes(data)
                result = git("merge-file", "-p", "--diff3", "-L", "official-598",
                             "-L", "official-593", "-L", "custom-593-tv",
                             str(tmp / "new"), str(tmp / "base"), str(tmp / "old"), check=False)
                if result.returncode == 0:
                    row["state"], merged = "THREE_WAY_CLEAN_REQUIRES_REVIEW", result.stdout
                elif 0 < result.returncode < 128:
                    row["state"] = "TEXT_CONFLICT"
                    write(output, "conflicts/" + path + ".txt", result.stdout)
                else:
                    row["state"] = "BINARY_OR_MERGE_ERROR"
            if merged is not None:
                row["candidate"] = oid(merged)
                write(output, "candidates/" + path, merged)
            rows.append(row)
        report = {
            "schema": 1, "state": "INVENTORY_AND_UNREVIEWED_CANDIDATES_ONLY",
            "upstream_598": UPSTREAM, "upstream_tree": git("rev-parse", UPSTREAM + "^{tree}").stdout.decode().strip(),
            "historical": historical, "projection_script": source["scripts/media-source/tv-source.py"],
            "projection_changed_paths": projected_changes, "tv_candidate_rows": rows,
            "counts": dict(collections.Counter(row["state"] for row in rows)),
            "not_claimed": ["feature inventory complete", "compiled", "Android execution",
                            "functional parity", "native hardware", "release ready"],
            "mobile": "No mobile source or shared upstream input is modified by this inventory."
        }
        write(output, "inventory.json", (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode())
        print("TV598_INVENTORY_COUNTS", json.dumps(report["counts"], sort_keys=True))
        print("TV598_HISTORICAL_DELTA_COUNTS", json.dumps({k: len(v["deltas"]) for k,v in historical.items()}))
        print("TV598_PROJECTED_PATHS", len(projected_changes))
        for row in rows:
            print("TV598_ROW", row["state"], row["path"])
    print("TV598_NOT_A_BUILD_OR_PARITY_PASS")

if __name__ == "__main__":
    main()
