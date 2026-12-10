# SPDX-License-Identifier: GPL-3.0-only
"""Independent host decoder witness for the exact expected clear synthetic program."""
from array import array
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

def digest(b):
    return hashlib.sha256(b).hexdigest()

def main(sandbox, ffmpeg, ffprobe, work):
    no_ip = [sys.executable, "-I", sandbox]
    work = Path(work)

    def probe(name, args):
        result = subprocess.run(no_ip + [ffprobe, "-loglevel", "error", "-f", "mpegts", *args,
                                        "-of", "json", str(work / name)], capture_output=True, check=True)
        assert not result.stderr, result.stderr
        return json.loads(result.stdout)

    full, tail, fresh = ((work / x).read_bytes() for x in ("full.m2ts", "seek-active.m2ts", "seek-fresh.m2ts"))
    assert len(full) == 5474304 and digest(full) == "13b9f012e1ea54be8fbc8598f622c57f29571e848e70ad44986211562024d829"
    assert len(tail) == 2776320 and digest(tail) == "a27b0acb1d84a69f069703813b2007a937b09b226f3d193b0faf4a6a15786617"
    assert tail == fresh and tail == full[2698560 - 576:]
    prefix = [((tail[i + 5] & 31) << 8) + tail[i + 6] for i in (0, 192, 384)]
    assert prefix == [17, 0, 256]
    for name, frames in (("full.m2ts", 144), ("seek-active.m2ts", 72)):
        programs = probe(name, ["-show_programs"])["programs"]
        assert len(programs) == 1
        streams = {int(s["id"], 0): s["codec_name"] for s in programs[0]["streams"]}
        assert streams == {0x1011: "h264", 0x1100: "ac3", 0x1101: "ac3"}
        [video] = probe(name, ["-count_frames", "-select_streams", "i:0x1011",
                               "-show_entries", "stream=codec_name,width,height,nb_read_frames"])["streams"]
        assert tuple(video[k] for k in ("codec_name", "width", "height", "nb_read_frames")) == ("h264", 1920, 1080, str(frames))
        print(f"BLURAY_PROGRAM_PASS {name} official_pids=0x1011,0x1100,0x1101 H264_frames={frames}")
    for name, pid, bound, tones in (("full.m2ts", 0x1100, 284160, [(1, 440, 659)]),
                                     ("full.m2ts", 0x1101, 284160, [(1, 659, 440), (4, 997, 659)]),
                                     ("seek-active.m2ts", 0x1101, 145920, [(1, 997, 659)])):
        cmd = [ffmpeg, "-nostdin", "-v", "error", "-xerror", "-err_detect", "crccheck+explode", "-f", "mpegts",
               "-i", str(work / name), "-map", f"0:i:{pid:#x}", "-ac", "1", "-ar", "48000", "-f", "s16le", "pipe:1"]
        result = subprocess.run(no_ip + cmd, capture_output=True, check=True)
        assert not result.stderr, result.stderr
        pcm = array("h")
        pcm.frombytes(result.stdout)
        if sys.byteorder != "little":
            pcm.byteswap()
        assert len(pcm) == bound, len(pcm)
        for seconds, hz, other in tones:
            window = pcm[seconds * 48000:seconds * 48000 + 12000]
            assert power(window, hz) / (1 + power(window, other)) > 25
        print(f"BLURAY_AUDIO_PASS {name} explicit_pid={pid:#x} PCM_samples={len(pcm)} tone_hz={[t[1] for t in tones]}")

def power(window, hz):
    angle = 2 * math.pi * hz / 48000
    c = sum(x * math.cos(angle * i) for i, x in enumerate(window))
    s = sum(x * math.sin(angle * i) for i, x in enumerate(window))
    return c*c + s*s

if __name__ == "__main__":
    main(*sys.argv[1:])
