# SPDX-License-Identifier: GPL-3.0-only
"""Recreate the pinned locally authored clear HDMV image and two synthetic denial cases."""
from io import BytesIO
import hashlib
from pathlib import Path
import sys
from unittest.mock import patch

FILES = {
    "/BDMV/MovieObject.bdmv": "9aa2062ef1abfccc2304c4a7a6d1c1c8d668b2c1fc117f90e1bf8d1410891ae2",
    "/BDMV/index.bdmv": "92486af8d30d7e2df7491829c84eb635a68df883d1b765e159b84cf22bf75e35",
    "/BDMV/BACKUP/MovieObject.bdmv": "9aa2062ef1abfccc2304c4a7a6d1c1c8d668b2c1fc117f90e1bf8d1410891ae2",
    "/BDMV/BACKUP/index.bdmv": "92486af8d30d7e2df7491829c84eb635a68df883d1b765e159b84cf22bf75e35",
    "/BDMV/CLIPINF/00001.clpi": "6bfa28204edfbb294cc6370bc2ac6f3a32b75f713e06f6fe913039fd20c9de8c",
    "/BDMV/PLAYLIST/00001.mpls": "779f7308cc0434b0308045db3c34ca3f6fb1e8699d32c8a5a28187d400658667",
    "/BDMV/STREAM/00001.m2ts": "6ff7ea7d7178bb1070324da32d3a14c949ce614e85bcdacd69df6686143944ea",
    "/BDMV/BACKUP/CLIPINF/00001.clpi": "6bfa28204edfbb294cc6370bc2ac6f3a32b75f713e06f6fe913039fd20c9de8c",
    "/BDMV/BACKUP/PLAYLIST/00001.mpls": "779f7308cc0434b0308045db3c34ca3f6fb1e8699d32c8a5a28187d400658667",
}
DIRS = {
    "/BDMV", "/BDMV/AUXDATA", "/BDMV/BACKUP", "/BDMV/BACKUP/BDJO", "/BDMV/BACKUP/CLIPINF",
    "/BDMV/BACKUP/PLAYLIST", "/BDMV/BDJO", "/BDMV/CLIPINF", "/BDMV/JAR", "/BDMV/META",
    "/BDMV/PLAYLIST", "/BDMV/STREAM", "/CERTIFICATE", "/CERTIFICATE/BACKUP",
}
WHEEL_SHA = "a905827335f0066af3fd416c5cf9b1f29dffaf4d0914b714555213d1809f38d4"

def main(wheel, tree, dest):
    wheel, tree, dest = map(Path, (wheel, tree, dest))
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != WHEEL_SHA:
        raise ValueError("Fixture tool mismatch")
    sys.path.insert(0, str(wheel))
    import pycdlib
    source = {}
    for path, expected in FILES.items():
        b = (tree / path[1:]).read_bytes()
        if hashlib.sha256(b).hexdigest() != expected:
            raise ValueError("Only the known authored fixture is supported")
        source[path] = b
    for mode in ("clear", "protected-marker", "flagged-packet"):
        dest_path = dest / (mode + ".iso")
        assert not dest_path.exists()
        dirs, files = set(DIRS), source.copy()
        if mode == "protected-marker":
            # This is only a protection-marker name, never an encrypted or real disc.
            dirs.add("/AACS")
            files["/AACS/Unit_Key_RO.inf"] = b"synthetic non-key marker"
        if mode == "flagged-packet":
            path = "/BDMV/STREAM/00001.m2ts"
            b = bytearray(files[path])
            assert b[4] == 0x47 and (b[7] & 0xc0) == 0
            b[7] |= 0x80  # Test-only TS scrambling flag; unchanged actual elementary bytes.
            files[path] = bytes(b)
        with patch("time.time", return_value=1796774400), patch("pycdlib.udf.random.getrandbits", return_value=0x5931):
            image = pycdlib.PyCdlib()
            try:
                image.new(udf="2.60", vol_ident="CLEAR_BD_TEST")
                for path in sorted(dirs | set(files), key=lambda p: (p.count("/"), p)):
                    if path in dirs:
                        image.add_directory(udf_path=path)
                    else:
                        image.add_fp(BytesIO(files[path]), len(files[path]), udf_path=path)
                image.write(str(dest_path))
            finally:
                image.close()

if __name__ == "__main__":
    main(*sys.argv[1:])
