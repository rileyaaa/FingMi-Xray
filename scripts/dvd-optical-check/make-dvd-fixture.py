# SPDX-License-Identifier: GPL-3.0-only
"""Wrap known locally authored unencrypted test sectors, never user media."""
from io import BytesIO
from pathlib import Path
import hashlib
import random
import sys
import time

FILES = {
    "VIDEO_TS.BUP": "bab0a9ea4d2eb5997103d7287d55abe822982658d253329cdfbd0a8b73682539",
    "VIDEO_TS.IFO": "bab0a9ea4d2eb5997103d7287d55abe822982658d253329cdfbd0a8b73682539",
    "VTS_01_0.BUP": "57b70339c150648ae5d06b22e2ab51a06e30808cb24f69ab05b6153898022ce2",
    "VTS_01_0.IFO": "57b70339c150648ae5d06b22e2ab51a06e30808cb24f69ab05b6153898022ce2",
    "VTS_01_1.VOB": "e24795ae900f4f1d88c9045887d610972de74af0d8672b53e21caf9ee67dafd7",
}
WHEEL_SHA = "a905827335f0066af3fd416c5cf9b1f29dffaf4d0914b714555213d1809f38d4"

def read_exact(path, expected):
    value = path.read_bytes()
    if hashlib.sha256(value).hexdigest() != expected:
        raise ValueError("Fixture SHA-256 mismatch")
    return value

def main():
    wheel, fixture, output, flagged = map(Path, sys.argv[1:])
    if output.exists() or flagged.exists():
        raise ValueError("Output must be new")
    read_exact(wheel, WHEEL_SHA)
    sys.path.insert(0, str(wheel))
    time.time = lambda: 1_700_000_000.0
    random.seed(593)
    import pycdlib
    image = pycdlib.PyCdlib()
    image.new(interchange_level=3, vol_ident="FINGMI_DVD_FIXTURE", udf="2.60")
    image.add_directory("/VIDEO_TS", udf_path="/VIDEO_TS")
    for name, digest in FILES.items():
        payload = read_exact(fixture / name, digest)
        image.add_fp(BytesIO(payload), len(payload), iso_path=f"/VIDEO_TS/{name};1", udf_path=f"/VIDEO_TS/{name}")
    image.write(str(output))
    image.close()
    # Only flip the standardized PES scrambling marker on one synthetic pack.
    # This is not encrypted content or a real disc/protection sample.
    raw = bytearray(output.read_bytes())
    vob = read_exact(fixture / "VTS_01_1.VOB", FILES["VTS_01_1.VOB"])
    offset = raw.index(vob)
    assert offset % 2048 == 0 and raw.count(vob) == 1
    for p in range(offset, offset + len(vob), 2048):
        assert raw[p:p+4] == b'\0\0\1\xba'
        i = p + 14 + (raw[p+13] & 7)
        while i + 9 < p + 2048:
            assert raw[i:i+3] == b'\0\0\1'
            sid = raw[i+3]
            n = int.from_bytes(raw[i+4:i+6], "big")
            assert n and i+6+n <= p+2048
            if sid == 0xbd or 0xc0 <= sid <= 0xef:
                assert raw[i+6] & 0xf0 == 0x80
                raw[i+6] |= 0x20
                flagged.write_bytes(raw)
                return
            i += 6+n
    raise ValueError("Missing authored MPEG media pack")

if __name__ == "__main__":
    main()
