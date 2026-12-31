#!/usr/bin/env python3
"""Compile and execute the actual bounded local action engine, no player doubles."""
from pathlib import Path
import subprocess, tempfile
root=Path(__file__).resolve().parents[2]
source=root/"tv/overrides/app/src/main/java/androidx/media3/mpvplayer"
with tempfile.TemporaryDirectory(prefix="tv598-buttons-") as temp:
    work=Path(temp)
    harness=work/"TvButtonsContract.java"
    harness.write_text((root/"scripts/tv598/TvButtonsContract.java.in").read_text())
    subprocess.run(["javac","--release","17","-encoding","UTF-8","-d",str(work),
        str(source/"TvButtonPlan.java"),str(source/"TvButtons.java"),str(harness)],check=True)
    subprocess.run(["java","-cp",str(work),"androidx.media3.mpvplayer.TvButtonsContract"],check=True)
