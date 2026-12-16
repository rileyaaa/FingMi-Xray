"""The exact reviewed, locally generated and probed fixture; no downloader."""
from io import BytesIO
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZIP_STORED, ZipFile

HERE = Path(__file__).resolve().parent
A = runpy.run_path(str(HERE / "tv-ci-media-assets.py"))
CI = A["CI"]
require = CI["require"]
NAME = "synthetic-media-v1"
FIXTURES = HERE / "fixtures"
REJECTED = "MEDIA_STAGE_FIXTURE_PIN_UNVERIFIED"
LOCK_PIN = [2844, "de942e4b34fac2a20f00a71e22c88a23130244c0627c90b962e57fcade4cfaad"]
STREAMS = {
    "mkv": [["video","h264",None],["audio","aac","eng"],["audio","aac","fra"],["subtitle","subrip","eng"]],
    "hls": {"segments":8,"video":"h264","audio":"aac"},
    "dash": {"video":["h264",8],"audio":["aac",8]},
}


def checked_file(path, cap):
    require(path.resolve(strict=True) == path, REJECTED)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        s = os.fstat(f.fileno())
        require(stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and not s.st_mode & 0o022
                and s.st_nlink == 1 and 0 < s.st_size <= cap, REJECTED)
        raw = f.read(cap + 1)
        require(len(raw) == s.st_size, REJECTED)
    return raw


def pin(raw, cap, claimed):
    require(type(claimed) is list and len(claimed) == 2 and type(claimed[0]) is int
            and isinstance(claimed[1], str) and re.fullmatch("[a-f0-9]{64}", claimed[1])
            and 0 < len(raw) == claimed[0] <= cap and A["digest"](raw) == claimed[1], REJECTED)


def check_assets(folder=FIXTURES):
    """Return just the 29 path-validated private-in-memory media payloads."""
    try:
        require(folder.resolve(strict=True) == folder and folder.is_dir(), REJECTED)
        lock = checked_file(folder / (NAME + ".lock.json"), 8192)
        pin(lock, 8192, LOCK_PIN)  # identical to the locally probed and reviewed witness
        doc = json.loads(lock.decode("ascii"), object_pairs_hook=CI["unique"])
        require(type(doc) is dict and set(doc) == {"schema","fixture","archive","files","streams"}
                and type(doc["schema"]) is int and doc["schema"] == 1
                and doc["fixture"] == "synthetic-avtones-v1" and doc["streams"] == STREAMS
                and type(doc["files"]) is dict and set(doc["files"]) == A["FILES"]
                and CI["canonical"](doc) == lock, REJECTED)
        raw = checked_file(folder / (NAME + ".zip"), A["TOTAL"])
        pin(raw, A["TOTAL"], doc["archive"])
        with ZipFile(BytesIO(raw)) as z:
            rows = z.infolist()
            require(not z.comment and [i.filename for i in rows] == sorted(A["FILES"]), REJECTED)
            files = {}
            size = 0
            for info in rows:
                n = info.filename
                limit = 5 * 1024 * 1024 if n == "tracks.mkv" else 1024 * 1024
                require(info.create_system == 3 and stat.S_ISREG(info.external_attr >> 16)
                        and info.compress_type == ZIP_STORED and not info.extra and not info.comment
                        and not info.flag_bits & 1 and 0 < info.file_size == info.compress_size <= limit,
                        REJECTED)
                size += info.file_size
                require(size <= A["TOTAL"], REJECTED)
                body = z.read(info)  # never extract paths or alter another file
                pin(body, limit, doc["files"][n])
                files[n] = body
        A["references"](files)
        return files
    except (OSError, ValueError, RuntimeError, BadZipFile, ParseError, TypeError, KeyError):
        raise ValueError(REJECTED) from None


def attest_staged(groups, *, mkv_only=False):
    raw = check_assets()
    sources = {"MKV": A["MKV"]} if mkv_only else A["SOURCES"]
    require(set(groups) == set(sources) and all(
        groups[k] == {"/" + n: raw[n] for n in names}
        for k, names in sources.items()), REJECTED)


def stage_assets(folder, who, *, mkv_only=False):
    files = check_assets()  # no writes for an invalid checkout input
    if mkv_only:
        files = {name: files[name] for name in A["MKV"]}
    CI["exact_identity"](who)
    require(folder.resolve() == folder and folder.parent.resolve(strict=True) == folder.parent,
            "MEDIA_BUILD_PATH")
    folder.mkdir(mode=0o700)
    try:
        doc = {"identity": who, "files": {n: [len(b), A["digest"](b)] for n, b in files.items()}}
        for n, body in {**files, A["META"]: CI["canonical"](doc)}.items():
            fd = os.open(folder / n, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC, 0o600)
            with os.fdopen(fd, "wb") as out:
                out.write(body)
        A["load_assets"](folder, who, mkv_only=mkv_only)
    except BaseException:
        require(shutil.rmtree.avoids_symlink_attacks, "MEDIA_STAGE_UNSAFE_CLEANUP")
        shutil.rmtree(folder)
        raise
    print("TV_PINNED_CHECKOUT_FIXTURE",len(files),sum(map(len,files.values())),
          "LOCAL_FFPROBE_WITNESS_LOCKED; ANDROID_NOT_RUN")
