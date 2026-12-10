# SPDX-License-Identifier: GPL-3.0-only
"""Local software decoder witness for verified synthetic DVD title/AC-3 outputs."""
from array import array
from pathlib import Path
import hashlib
import json
import math
import subprocess
import sys

def main(sandbox, ffmpeg, ffprobe, output):
    work = Path(output)
    no_ip = [sys.executable, "-I", sandbox]
    summaries = {}
    for stem, label, chapter, frames, video_frames, nav, audio, orphan, preroll in (
            ("full-title", "full", 1, 187, 180, 48003, 50403, 0, 1),
            ("chapter-two", "chapter2", 2, 93, 90, 318273, 321123, 1198, 10)):
        numbers = (work / f"{label}.txt").read_text().splitlines()
        records = [tuple(map(int, row.split())) for row in numbers[:-1]]
        assert numbers[-1] == f"summary {chapter} {nav} {audio} {frames} {orphan} {preroll}"
        assert records == [(audio + i * 2880, 1792) for i in range(frames)]
        ac3 = (work / f"{label}.ac3").read_bytes()
        assert len(ac3) == frames * 1792
        assert all(ac3[i:i+2] == b"\x0b\x77" for i in range(0, len(ac3), 1792))
        summaries[label] = (ac3, dict((timestamp, i) for i, (timestamp, _) in enumerate(records)))
        cmd = [ffmpeg, "-nostdin", "-loglevel", "warning", "-xerror", "-err_detect", "crccheck+explode",
               "-f", "ac3", "-i", str(work / f"{label}.ac3"), "-c:a", "pcm_s16le", "-f", "s16le", "pipe:1"]
        decoded = subprocess.run(no_ip + cmd, capture_output=True, check=True)
        # The raw AC-3 demuxer estimates duration from bitrate. That is not a decode/CRC warning.
        unexplained = [line for line in decoded.stderr.decode().splitlines()
                       if "Estimating duration from bitrate" not in line]
        assert not unexplained, unexplained
        samples = array("h")
        samples.frombytes(decoded.stdout)
        if sys.byteorder != "little":
            samples.byteswap()
        assert len(samples) == frames * 1536
        early, late = samples[16000:40000], samples[-40000:-16000]
        for window, expected in ((early, 523 if chapter == 1 else 997), (late, 997)):
            assert power(window, expected) > 50 * power(window, 1520 - expected) + 1
        video_cmd = [ffprobe, "-hide_banner", "-loglevel", "error", "-f", "mpeg", "-count_frames",
                     "-select_streams", "v:0", "-show_entries", "stream=codec_name,start_pts,nb_read_frames",
                     "-of", "json", str(work / f"{stem}.ps")]
        video = subprocess.run(no_ip + video_cmd, capture_output=True, check=True)
        assert not video.stderr, video.stderr
        [stream] = json.loads(video.stdout)["streams"]
        assert tuple(stream[k] for k in ("codec_name", "start_pts", "nb_read_frames")) == (
            "mpeg2video", nav, str(video_frames)), stream
        print(f"CHAPTER_DECODE_PASS ch={chapter}, MPEG2={video_frames}, AC3_PCM={len(samples)}, audio-after-video={audio-nav}/90000 sec, AC3 compressed SHA256={hashlib.sha256(ac3).hexdigest()}")
    full, table = summaries["full"]
    second, _ = summaries["chapter2"]
    assert full[table[321123] * 1792:] == second, "same original source access units as continuous title"
    # A changed CRC-protected payload must fail a genuinely strict decoder.
    old = bytearray(second)
    old[120] ^= 1
    broken = work / "damaged.ac3"
    with broken.open("xb") as out:
        out.write(old)
    refused = subprocess.run(no_ip + [ffmpeg, "-nostdin", "-loglevel", "error", "-xerror", "-err_detect",
                                     "crccheck+explode", "-f", "ac3", "-i", str(broken),
                                     "-f", "null", "-"], capture_output=True, check=False)
    assert refused.returncode != 0 and b"crc" in refused.stderr.lower(), refused.stderr
    print("CHAPTER_CRC_CONTROL_PASS damaged first access unit refused by the same decoder")

def power(x, frequency):
    w = 2 * math.pi * frequency / 48000
    return sum(v * math.cos(w*i) for i, v in enumerate(x)) ** 2 + sum(v * math.sin(w*i) for i, v in enumerate(x)) ** 2

if __name__ == "__main__":
    main(*sys.argv[1:])
