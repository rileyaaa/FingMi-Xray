"""Only local, authored MPEG-2 video. A flagged first packet must never be exposed."""
import hashlib
import io
from pathlib import Path
import subprocess
import sys

wheel, root = map(Path, sys.argv[1:])
assert hashlib.sha256(wheel.read_bytes()).hexdigest() == "a905827335f0066af3fd416c5cf9b1f29dffaf4d0914b714555213d1809f38d4"
sys.path.insert(0, str(wheel))
import pycdlib


def author(bd, label, seconds):
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
           "testsrc2=duration=" + str(seconds) + ":size=352x288:rate=25", "-c:v", "mpeg2video",
           "-threads", "1", "-f", "mpegts" if bd else "dvd", "pipe:1"]
    raw = subprocess.check_output(cmd)
    (root / (label + (".bd" if bd else ".dvd"))).write_bytes(raw)
    if bd:
        assert len(raw) % 188 == 0
        return b"".join(b"\0\0\0\0" + raw[i:i+188] for i in range(0, len(raw), 188))
    assert len(raw) % 2048 == 0
    return raw


def build(bd, first, second, path, marker=False):
    disc = pycdlib.PyCdlib()
    disc.new(interchange_level=3, udf="2.60")
    if marker:
        disc.add_directory("/AACS", udf_path="/AACS")
    entries = []
    if bd:
        disc.add_directory("/BDMV", udf_path="/BDMV")
        disc.add_directory("/BDMV/STREAM", udf_path="/BDMV/STREAM")
        entries.extend((f"/BDMV/STREAM/{idx:05}.m2ts", data) for idx, data in enumerate((first, second), 1))
    else:
        disc.add_directory("/VIDEO_TS", udf_path="/VIDEO_TS")
        split = len(second) // 4096 * 2048
        entries = [("/VIDEO_TS/VTS_01_1.VOB", first), ("/VIDEO_TS/VTS_02_1.VOB", second[:split]),
                   ("/VIDEO_TS/VTS_02_2.VOB", second[split:])]
    for index, (name, data) in enumerate(entries):
        disc.add_fp(io.BytesIO(data), len(data), iso_path=f"/FILE{index}.BIN;1", udf_path=name)
    disc.write(str(path))
    disc.close()


for kind in ("bd", "dvd"):
    bluray = kind == "bd"
    small = author(bluray, "small", 1)
    full = author(bluray, "full", 3)
    assert len(full) > len(small)
    build(bluray, small, full, root / (kind + ".iso"))
    flagged = bytearray(small)
    if bluray:
        flagged[7] |= 0x40
        build(True, small, full, root / "marker.iso", True)
    else:
        start = flagged.index(b"\x00\x00\x01\xe0")
        flagged[start + 6] |= 0x20
    build(bluray, flagged, full, root / ("flag-" + kind + ".iso"))
