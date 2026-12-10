#!/usr/bin/env python3
"""Check or stage the exact official 593 canary byte set, not a Gradle cache or build."""
import argparse
from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys

LOCK_NAME = "fingmi593-official-agp-receipt.tsv"
LOCK_SHA256 = "c60959dd222cfde3bfd7b0e69874c81641b6261679d27f686b179a22815da5f3"
READY = "." + LOCK_NAME
GAVS = {
    "com.android.tools:sdk-common:32.5.3",
    "com.android.tools:sdklib:32.5.3",
    "com.android.tools:repository:32.5.3",
    "com.android.tools.build:gradle-common-api:9.5.3",
    "com.android:signflinger:9.5.3",
    "com.android:zipflinger:9.5.3",
    "com.android.tools.analytics-library:protos:32.5.3",
}
MODULE_GAV = "com.android.tools.build:gradle-common-api:9.5.3"
LIMIT = 16 * 1024 * 1024


class BadInput(ValueError):
    pass


@dataclass(frozen=True)
class Pin:
    gav: str
    ext: str
    size: int
    digest: str
    evidence: str

    @property
    def relative(self):
        group, artifact, version = self.gav.split(":")
        return PurePosixPath(group.replace(".", "/"), artifact, version, f"{artifact}-{version}.{self.ext}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_lock(lock):
    if sha(lock) != LOCK_SHA256:
        raise BadInput("official receipt changed")
    entries = {}
    for line in lock.decode("ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 5:
            raise BadInput("invalid receipt row")
        gav, ext, size, digest, reason = fields
        key = (gav, ext)
        if gav not in GAVS or ext not in {"pom", "module", "jar"} or key in entries or not size.isdecimal():
            raise BadInput("unexpected coordinate, extension or duplicate")
        size = int(size)
        if ext == "module" and gav != MODULE_GAV:
            if size != 0 or digest != "-" or reason != "not-published-404-pom-no-marker":
                raise BadInput("wrong absent module receipt")
        else:
            method = "verified-module:SHA256" if key == (MODULE_GAV, "jar") else "official-SHA256"
            if not 0 < size <= LIMIT or not re.fullmatch(r"[a-f0-9]{64}", digest) or reason != method:
                raise BadInput("invalid publisher byte receipt")
        entries[key] = Pin(gav, ext, size, digest, reason)
    if len(entries) != 3 * len(GAVS):
        raise BadInput("incomplete official receipt")
    return entries


def safe_read(rootfd, rel, size):
    """Read a bounded snapshot of a regular file beneath this open root; never follow symlinks."""
    with ExitStack() as stack:
        parent = rootfd
        for part in rel.parts[:-1]:
            parent = os.open(part, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY, dir_fd=parent)
            stack.callback(os.close, parent)
        fd = os.open(rel.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        stack.callback(os.close, fd)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise BadInput("non-regular artifact")
        if size == 0:
            raise BadInput("unexpected file where Google published no module")
        if info.st_size != size:
            raise BadInput("wrong byte count")
        with os.fdopen(os.dup(fd), "rb") as stream:
            data = stream.read(size + 1)
        if len(data) != size:
            raise BadInput("bytes changed while reading")
        return data


def inspect(root, entries):
    # Fail on a symlink instead of silently checking a different directory.
    if root != root.resolve(strict=True):
        raise BadInput("source path contains a symlink")
    rootfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    files, missing = {}, []
    try:
        for key, pin in sorted(entries.items()):
            try:
                body = safe_read(rootfd, pin.relative, pin.size)
            except FileNotFoundError:
                if pin.size:
                    missing.append(key)
                continue
            except (BadInput, OSError) as exc:
                raise BadInput(f"{pin.gav} {pin.ext}: {getattr(exc, 'strerror', None) or exc}") from None
            if sha(body) != pin.digest:
                raise BadInput(f"{pin.gav} {pin.ext}: SHA-256 mismatch")
            if pin.ext == "pom" and pin.gav != MODULE_GAV and b"published-with-gradle-metadata" in body:
                raise BadInput(f"{pin.gav}: POM unexpectedly declares a module")
            files[key] = body
    finally:
        os.close(rootfd)
    mod = files.get((MODULE_GAV, "module"))
    if mod is not None:
        data = json.loads(mod)
        advertised = tuple(data["component"][key] for key in ("group", "module", "version"))
        if ":".join(advertised) != MODULE_GAV:
            raise BadInput("Gradle module coordinate mismatch")
        jar = entries[(MODULE_GAV, "jar")]
        claims = [row for v in data["variants"] for row in v.get("files", [])
                  if row["name"] == jar.relative.name]
        if not claims or any((row["url"], row["size"], row["sha256"]) !=
                             (jar.relative.name, jar.size, jar.digest) for row in claims):
            raise BadInput("Gradle module JAR linkage mismatch")
    return files, missing


def publish(target, lock, entries, files):
    """Never replace a directory or file; write the readiness receipt last."""
    wanted = {key for key, pin in entries.items() if pin.size}
    if files.keys() != wanted:
        raise BadInput("cannot stage an incomplete canary set")
    # Compare supplied in-memory validated snapshots once more, never re-read the transport source.
    if any(len(files[key]) != entries[key].size or sha(files[key]) != entries[key].digest for key in wanted):
        raise BadInput("validated snapshot changed")
    if target.parent != target.parent.resolve(strict=True):
        raise BadInput("destination parent contains a symlink")
    target.mkdir(mode=0o700)
    # Only a complete verified set gets a receipt. An interrupted new directory (no receipt)
    # is not valid: leave it unused and choose a different, nonexistent output path.
    for key in sorted(wanted):
        p = target / entries[key].relative
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with p.open("xb") as stream:
            stream.write(files[key])
    with (target / READY).open("xb") as receipt:
        receipt.write(lock)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="local Maven directory containing exactly the allowed inputs, or a superset")
    parser.add_argument("--stage", type=Path, help="optional new output directory; only a complete canary can be staged")
    args = parser.parse_args(argv)
    try:
        lock = Path(__file__).with_name(LOCK_NAME).read_bytes()
        entries = read_lock(lock)
        files, missing = inspect(args.source.absolute(), entries)
        for gav, ext in missing:
            print(f"missing {gav} {ext}")
        print(f"verified {len(files)}/15 official canary files; not the full Gradle dependency graph")
        if missing:
            return 2
        if args.stage is not None:
            publish(args.stage.absolute(), lock, entries, files)
            print("canary set staged with offline receipt")
        return 0
    except (BadInput, OSError, ValueError, KeyError, TypeError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
