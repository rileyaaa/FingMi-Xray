"""Read-only, fail-closed checkout for the three existing source-built TV dependencies."""
from hashlib import sha1, sha256
from pathlib import Path, PurePosixPath
from stat import S_ISDIR, S_ISREG
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE_ROOT = Path("third-party/derived-sources")
SPECS = {
    "rtmp": ("rtmp-client-3.2.0.m2-f0f713a", "app-rtmp.lock",
             "4c87640f6e9ea92080f0457ced1edbf1ac482b54991fc0fb85b129750547c497", 29, False),
    "sardine": ("sardine-android-0.9-d0af7ae", "sardine-source.lock",
                "9eed87b859f74419c547ea2a9e392cee9e0fcbad2deb3c75ab78de78a6a6086d", 93, True),
    "nanojson": ("nanojson-e9d656d", "nanojson-source.lock",
                 "bf6368a8e679757313d96852c6eadf0a8187d4519272926abf442c79ed9c2dce", 14, True),
}
LICENSE_SHA = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"


def require(ok, label):
    if not ok:
        raise ValueError("DERIVED_SOURCE_" + label)


def safe_regular(path):
    require(path.is_absolute() and path.resolve(strict=True) == path
            and S_ISREG(path.lstat().st_mode), "FILE")


def verified_seed(seed, lock, pin, count, sizes):
    safe_regular(lock)
    rows = lock.read_bytes()
    require(sha256(rows).hexdigest() == pin, "LOCK")
    wanted = {}
    dirs = set()
    for line in rows.decode("ascii").splitlines():
        values = line.split()
        require(len(values) == (4 if sizes else 3), "LOCK_ROW")
        digest, oid = values[:2]
        name = values[-1]
        rel = PurePosixPath(name)
        require(re.fullmatch(r"[a-f0-9]{64}", digest) is not None
                and re.fullmatch(r"[a-f0-9]{40}", oid) is not None
                and re.fullmatch(r"[A-Za-z0-9_./-]+", name) is not None
                and not rel.is_absolute() and ".." not in rel.parts
                and rel.as_posix() == name and name not in wanted and name != ".", "PATH")
        size = int(values[2]) if sizes else None
        require(size is None or 0 < size <= (2 << 20), "SIZE")
        wanted[name] = digest, oid, size
        dirs.update(p.as_posix() for p in rel.parents if p != PurePosixPath("."))
    require(len(wanted) == count, "COUNT")
    require(seed.resolve(strict=True) == seed and seed.is_dir(), "SEED")
    actual = set()
    actual_dirs = set()
    for p in seed.rglob("*"):
        require(p.resolve(strict=True) == p, "LINK")
        mode = p.lstat().st_mode
        name = p.relative_to(seed).as_posix()
        if S_ISDIR(mode):
            actual_dirs.add(name)
            continue
        require(S_ISREG(mode) and name in wanted, "EXTRA")
        actual.add(name)
        digest, oid, size = wanted[name]
        with p.open("rb") as stream:
            data = stream.read((2 << 20) + 1)
        require(len(data) <= (2 << 20) and (size is None or len(data) == size)
                and sha256(data).hexdigest() == digest
                and sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == oid, "BYTES")
    require(actual == set(wanted) and actual_dirs == dirs, "INVENTORY")
    return seed


def checkout(repo=ROOT):
    repo = Path(repo).absolute()
    base = repo / SOURCE_ROOT
    result = {}
    for name, (folder, lock, pin, count, sizes) in SPECS.items():
        result[name] = verified_seed(base / folder / "source", repo / "scripts/media-source" / lock, pin, count, sizes)
        print("DERIVED_SOURCE_CHECKOUT", name.upper(), count, pin, flush=True)
    license_file = base / SPECS["nanojson"][0] / "LICENSE"
    safe_regular(license_file)
    require(sha256(license_file.read_bytes()).hexdigest() == LICENSE_SHA, "LICENSE")
    result["nanojson_license"] = license_file
    return result
