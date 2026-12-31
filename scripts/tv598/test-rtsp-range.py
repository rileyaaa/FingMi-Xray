#!/usr/bin/env python3
"""Actual bounded RTSP range code with real UTC calendar and decimal arithmetic."""
from pathlib import Path
import subprocess,tempfile
root=Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix="tv598-rtsp-") as temp:
    work=Path(temp)
    harness=work/"TvRtspRangeContract.java"
    harness.write_text((root/"scripts/tv598/TvRtspRangeContract.java.in").read_text())
    source=root/"tv/overrides/app/src/main/java/androidx/media3/exoplayer/rtsp/TvRtspRange.java"
    subprocess.run(["javac","--release","17","-encoding","UTF-8","-d",str(work),str(source),str(harness)],check=True)
    subprocess.run(["java","-cp",str(work),"androidx.media3.exoplayer.rtsp.TvRtspRangeContract"],check=True)
