"""Return one explicitly selected lane from the existing, bounded marker."""
from datetime import datetime
from pathlib import Path
import argparse
import os
import re
import stat
import sys

ANDROID_MODES = ("full", "synthetic-media")
DEPENDENCY_MODE = "dependency-only"


def select_mode(folder, *, record=False):
    try:
        root = folder.resolve(strict=True)
        marker = root / ".ac/fingmi593-tv-test"
        if marker.parent.resolve(strict=True) != marker.parent:
            raise ValueError("TV_TEST_MODE_REQUIRED")
        fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("TV_TEST_MODE_REQUIRED")
            raw = stream.read(65)
    except (OSError, RuntimeError):
        raise ValueError("TV_TEST_MODE_REQUIRED") from None
    for mode in ANDROID_MODES:
        if raw == ("mode=" + mode + "\n").encode("ascii"):
            return mode
    match = re.fullmatch(
        rb"mode=(synthetic-media|dependency-only)\nrun=([0-9]{8}t[0-9]{6}z)-(0[1-9]|[1-9][0-9])\n", raw)
    if not match:
        raise ValueError("TV_TEST_MODE_REQUIRED")
    mode, stamp, ordinal = (part.decode("ascii") for part in match.groups())
    try:
        datetime.strptime(stamp, "%Y%m%dt%H%M%Sz")
    except ValueError:
        raise ValueError("TV_TEST_MODE_REQUIRED") from None
    if record:
        label = "TV_TEST_MEDIA_BATCH" if mode == "synthetic-media" else "TV_TEST_DEPENDENCY_BATCH"
        print(label, stamp + "-" + ordinal, file=sys.stderr)
    # The date is only for the safe stderr receipt, never a shell input.
    return mode


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    try:
        print(select_mode(args.folder, record=True))
    except ValueError:
        print("TV_TEST_MODE_REQUIRED", file=sys.stderr)
        raise SystemExit(2) from None
