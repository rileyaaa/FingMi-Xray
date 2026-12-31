#!/usr/bin/env python3
"""Verify the recorded compatibility artifact and prepare real, non-stub inputs."""
import argparse
import hashlib
import io
import json
import re
import runpy
import shutil
import tarfile
from pathlib import Path, PurePosixPath
from urllib.request import urlopen
from zipfile import ZipFile

PIN = "b692f49079270ca290dc421d79435d481f876a339b46548c21eaa37bbc7cea3e"
SIZE = 137161679

def digest(data):
    return hashlib.sha256(data).hexdigest()

def safe_path(name):
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts or any(p in ("", ".", "..") for p in path.parts):
        raise ValueError("Invalid archive path")
    return path

def classes(data):
    with ZipFile(io.BytesIO(data)) as jar:
        return {n[:-6].replace("/", ".").replace("$", ".") for n in jar.namelist()
                if n.endswith(".class") and not n.startswith("META-INF/")}

def aar_classes(data):
    with ZipFile(io.BytesIO(data)) as aar:
        return classes(aar.read("classes.jar"))


def source_file(class_bytes):
    """Read the JVM SourceFile attribute so package-private companions are replaced too."""
    import struct
    stream = io.BytesIO(class_bytes)
    def read(n):
        data = stream.read(n)
        if len(data) != n:
            raise ValueError("Truncated class")
        return data
    def u1(): return read(1)[0]
    def u2(): return struct.unpack(">H", read(2))[0]
    def u4(): return struct.unpack(">I", read(4))[0]
    if read(4) != b"\xca\xfe\xba\xbe":
        raise ValueError("Bad class magic")
    read(4)
    count = u2()
    cp = {}
    index = 1
    while index < count:
        tag = u1()
        if tag == 1:
            cp[index] = read(u2()).decode("utf-8", errors="replace")
        elif tag in (3, 4): read(4)
        elif tag in (5, 6): read(8); index += 1
        elif tag in (7, 8, 16, 19, 20): read(2)
        elif tag in (9, 10, 11, 12, 17, 18): read(4)
        elif tag == 15: read(3)
        else: raise ValueError("Unknown constant pool tag")
        index += 1
    read(6)
    read(2 * u2())
    def skip_attributes():
        for _ in range(u2()):
            read(2)
            read(u4())
    for _kind in range(2):
        for _ in range(u2()):
            read(6)
            skip_attributes()
    answer = None
    for _ in range(u2()):
        name = cp.get(u2())
        size = u4()
        data = read(size)
        if name == "SourceFile":
            if size != 2: raise ValueError("Bad SourceFile attribute")
            answer = cp.get(struct.unpack(">H", data)[0])
    return answer

def zip_bytes(entries):
    out = io.BytesIO()
    with ZipFile(out, "w", compression=8) as archive:
        for name, data in sorted(entries.items()):
            from zipfile import ZipInfo
            info = ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = 8
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return out.getvalue()

def stage_owned_source_classes(target, reference_media):
    manifest_path = target / "tv/media-source-overrides.json"
    if not manifest_path.exists():
        return {}
    plan = json.loads(manifest_path.read_text())
    if plan["reference_commit"] != "8d50133253ad856672bff0b656a3a4b7ffdea421":
        raise ValueError("Different compatibility source baseline")
    sources = set()
    for row in plan["files"]:
        path = target.joinpath(*safe_path(row["target"]).parts)
        if not path.is_file() or not row["target"].startswith("app/src/main/java/"):
            raise ValueError("Missing owned Java override")
        sources.add(row["target"].removeprefix("app/src/main/java/"))
    removed = {}
    for path in sorted(reference_media.iterdir()):
        if path.suffix not in (".aar", ".jar"):
            continue
        with ZipFile(path) as archive:
            original = {name: archive.read(name) for name in archive.namelist() if not name.endswith("/")}
        outer = original.copy() if path.suffix == ".aar" else None
        with ZipFile(io.BytesIO(outer["classes.jar"]) if outer is not None else path) as jar:
            inner = {name: jar.read(name) for name in jar.namelist() if not name.endswith("/")}
        drop = []
        for name, data in inner.items():
            if not name.endswith(".class"):
                continue
            file = source_file(data)
            owner = name.rpartition("/")[0] + "/" + file if file else name.split("$", 1)[0].removesuffix(".class") + ".java"
            if owner in sources:
                drop.append(name)
        if not drop:
            continue
        if any(name.upper().endswith((".SF", ".RSA", ".DSA", ".EC")) for name in inner):
            raise ValueError("Do not rewrite signed component")
        for name in drop:
            del inner[name]
        if outer is not None:
            outer["classes.jar"] = zip_bytes(inner)
            if {k: v for k, v in outer.items() if k != "classes.jar"} != {k: v for k, v in original.items() if k != "classes.jar"}:
                raise ValueError("Non-Java payload changed")
            rewritten = zip_bytes(outer)
        else:
            rewritten = zip_bytes(inner)
        path.write_bytes(rewritten)
        removed[path.name] = {"source_recompiled_classes": sorted(drop), "patched_archive_sha256": digest(rewritten)}
        print("TV598_OWNED_JAVA_RECOMPILE", path.name, len(drop), "classes; native bytes unchanged")
    if not removed:
        raise ValueError("No reference classes matched the owned source override plan")
    return removed


def main():
    p = argparse.ArgumentParser()
    p.add_argument("artifact", type=Path)
    p.add_argument("reference", type=Path)
    p.add_argument("target", type=Path)
    p.add_argument("sdk_jar", type=Path)
    args = p.parse_args()
    body = args.artifact.read_bytes()
    assert len(body) == SIZE and digest(body) == PIN, "Compatibility artifact mismatch"
    inputs = args.artifact.parent / "verified-inputs"
    inputs.mkdir()
    with ZipFile(io.BytesIO(body)) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(set(archive.namelist()))
        for info in archive.infolist():
            rel = safe_path(info.filename)
            dest = inputs.joinpath(*rel.parts)
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                assert not ((info.external_attr >> 16) & 0o170000) == 0o120000, "Symlink input"
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.read(info))
    for line in (inputs / "SHA256SUMS").read_text().splitlines():
        pin, name = line.split()
        data = inputs.joinpath(*safe_path(name).parts).read_bytes()
        assert digest(data) == pin, "Inner artifact mismatch"
    suppliers = inputs / "suppliers"
    suppliers.mkdir()
    with tarfile.open(inputs / "sources/media-supplier-inputs.tar.gz") as archive:
        for member in archive:
            dest = suppliers.joinpath(*safe_path(member.name).parts)
            if member.isdir():
                dest.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(archive.extractfile(member).read())
            else:
                raise ValueError("Non-regular supplier input")
    out = args.target / "app/open"
    out.mkdir()
    for path in sorted((inputs / "media").iterdir()):
        assert path.suffix in (".aar", ".jar") and path.is_file()
        shutil.copyfile(path, out / path.name)
    base = suppliers / "audio/inputs/google"
    captions = runpy.run_path(str(args.reference / "scripts/media-source/tv-captions.py"))
    ui = captions["build"](base, None, inputs, args.sdk_jar, (base / "ui.aar").read_bytes())
    (out / "fingmi593-ui-open.aar").write_bytes(ui)
    recompiled_classes = stage_owned_source_classes(args.target, out)
    # Stock dependencies are diagnostic controls, not an assertion that private
    # upstream extensions are present. All selected AARs use pinned source locks.
    known = set()
    source_owners = {}
    for lock in ("ffmpeg.lock", "app-media.lock"):
        for line in (args.reference / "scripts/media-source" / lock).read_text().splitlines():
            pin, name, url = line.split()
            if not name.startswith("google/") or not name.endswith(".aar"):
                continue
            key = Path(name).stem
            if key == "ui":
                continue
            expected = "https://dl.google.com/dl/android/maven2/androidx/media3/media3-" + key + "/1.11.1/media3-" + key + "-1.11.1.aar"
            assert url == expected
            file = base / Path(name).name
            if file.exists():
                data = file.read_bytes()
            else:
                with urlopen(url, timeout=90) as response:
                    assert response.status == 200 and response.geturl() == url
                    data = response.read(16 * 1024 * 1024)
            assert digest(data) == pin
            for cls in aar_classes(data):
                known.add(cls)
                source_owners.setdefault(cls, []).append("stock:" + key)
    for path in sorted(out.iterdir()):
        added = aar_classes(path.read_bytes()) if path.suffix == ".aar" else classes(path.read_bytes())
        for cls in added:
            known.add(cls)
            source_owners.setdefault(cls, []).append(path.name)
    provided_sources = {}
    for source_root in ("app/src/main/java", "app/src/leanback/java"):
        for path in sorted((args.target / source_root / "androidx/media3").rglob("*.java")):
            package = re.search(r"^package\s+([\w.]+);", path.read_text(), re.M)
            if package:
                provided_sources[package.group(1) + "." + path.stem] = path.relative_to(args.target).as_posix()
    missing = {}
    for root in ("app/src/main/java", "app/src/leanback/java"):
        for path in sorted((args.target / root).rglob("*.java")):
            for name in re.findall(r"^import\s+(?:static\s+)?([\w.]+);", path.read_text(), re.M):
                if not name.startswith(("androidx.media3.", "is.xyz.mpv.")):
                    continue
                candidate = name
                while candidate and candidate not in known and candidate not in provided_sources:
                    candidate = candidate.rpartition(".")[0]
                if not candidate:
                    missing.setdefault(name, []).append(path.relative_to(args.target).as_posix())
    report = {"state": "COMPATIBILITY_IMPORT_SURVEY_NOT_TYPECHECK",
              "artifact_sha256": PIN, "known_class_count": len(known),
              "missing_imports": missing,
              "source_extensions_not_yet_typechecked": provided_sources,
              "owned_java_recompiled_from_source": recompiled_classes,
              "duplicate_types": {k: v for k, v in source_owners.items() if len(v) > 1},
              "limitations": ["Does not validate members, signatures, resources, transitive dependencies or runtime.",
                             "Missing imports are API gaps, not permission to remove upstream features."]}
    (args.target / "TV598_INPUT_API_SURVEY.json").write_text(json.dumps(report, indent=2) + "\n")
    print("TV598_REAL_COMPATIBILITY_INPUTS", len(known), "types;", len(missing), "uncovered imports")
    for name in sorted(missing):
        print("TV598_UNCOVERED_IMPORT", name)
    roots = ("app/src/main/java", "app/src/leanback/java")
    simple_names = {name.rsplit(".", 1)[-1] for name in missing
                    if name.rsplit(".", 1)[-1] not in ("Region", "Track", "Chunk", "Representation", "PrimaryResult")}
    for root in roots:
        for path in sorted((args.target / root).rglob("*.java")):
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if line.startswith("import "):
                    continue
                used = sorted(name for name in simple_names if re.search(r"\b" + re.escape(name) + r"\b", line))
                if used:
                    print("TV598_API_USAGE", json.dumps({"path": path.relative_to(args.target).as_posix(),
                          "line": number, "types": used, "code": line.strip()}, ensure_ascii=True))
if __name__ == "__main__":
    main()
