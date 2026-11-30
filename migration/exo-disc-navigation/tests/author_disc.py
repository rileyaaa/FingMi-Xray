"""Author a tiny, unencrypted HDMV disc; no third-party media content."""
from pathlib import Path
import struct

def author_disc(root: Path) -> None:
    bdmv = root / 'BDMV'
    bdmv.mkdir(parents=True, exist_ok=True)
    for folder in ('PLAYLIST', 'CLIPINF', 'STREAM', 'BACKUP'):
        (bdmv / folder).mkdir(exist_ok=True)
    # INDX 0200, app info at byte 40, index table at byte 78.
    h = b'INDX0200' + struct.pack('>II', 78, 0) + bytes(24)
    app = struct.pack('>I', 34) + bytes([0, 0x62]) + bytes(32)
    # object_type=HDMV(1), playback_type=interactive(1), object ID 0.
    obj = bytes([0x40, 0, 0, 0, 0x40, 0]) + struct.pack('>H', 0) + bytes(4)
    index = obj + obj + struct.pack('>H', 1) + obj
    (bdmv / 'index.bdmv').write_bytes(h + app + struct.pack('>I', len(index)) + index)
    # One object, one legal NOP instruction. VM completion has no video payload.
    body = bytes(4) + struct.pack('>H', 1) + bytes(2) + struct.pack('>H', 1) + bytes(12)
    (bdmv / 'MovieObject.bdmv').write_bytes(b'MOBJ0200' + bytes(32) + struct.pack('>I', len(body)) + body)

if __name__ == '__main__':
    import sys
    author_disc(Path(sys.argv[1]))
