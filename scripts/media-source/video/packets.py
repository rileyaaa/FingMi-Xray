"""Independent reference demux of our three synthetic local Matroska clips."""
import json
from pathlib import Path
import struct
import subprocess
from decimal import Decimal


def octets(text):
    return bytes.fromhex("".join(row[10:49] for row in text.splitlines() if row))


for stem in ("h264", "hevc", "vp9"):
    result = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_packets", "-show_streams",
        "-show_entries", "packet=pts_time,size,data:stream=extradata", "-show_data", "-of", "json", stem + ".mkv"
    ]))
    assert len(result["streams"]) == 1 and len(result["packets"]) == 16
    init = octets(result["streams"][0].get("extradata", ""))
    with Path(stem + ".packets").open("xb") as out:
        out.write(struct.pack(">I", len(init)) + init)
        for item in result["packets"]:
            raw = octets(item["data"])
            assert len(raw) == int(item["size"])
            pts = int(Decimal(item["pts_time"]) * 1_000_000)
            out.write(struct.pack(">qI", pts, len(raw)) + raw)

    # AndroidX extractors also deliver Annex-B H.264/HEVC with CSD separate from
    # every sample. Convert the independent reference packets without decoding.
    if stem == "vp9":
        continue
    start = b"\0\0\0\1"
    config = bytearray()
    if stem == "h264":
        size = (init[4] & 3) + 1
        index = 5
        groups = 2
    else:
        size = (init[21] & 3) + 1
        index = 23
        groups = init[22]
    for group in range(groups):
        if stem == "h264":
            units = init[index] & (31 if group == 0 else 255)
            index += 1
        else:
            units = int.from_bytes(init[index + 1:index + 3], "big")
            index += 3
        for _ in range(units):
            count = int.from_bytes(init[index:index + 2], "big")
            index += 2
            assert count and index + count <= len(init)
            config.extend(start + init[index:index + count])
            index += count
    with Path(stem + ".annexb").open("xb") as out:
        out.write(struct.pack(">I", len(config)) + config)
        for item in result["packets"]:
            raw = octets(item["data"])
            index = 0
            sample = bytearray()
            while index < len(raw):
                count = int.from_bytes(raw[index:index + size], "big")
                index += size
                assert count and index + count <= len(raw)
                sample.extend(start + raw[index:index + count])
                index += count
            pts = int(Decimal(item["pts_time"]) * 1_000_000)
            out.write(struct.pack(">qI", pts, len(sample)) + sample)
