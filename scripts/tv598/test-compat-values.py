#!/usr/bin/env python3
"""Run the exact TV value helpers against the locked real Media3 common API."""
import hashlib
import io
import os
from pathlib import Path
import subprocess
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
URL = "https://dl.google.com/dl/android/maven2/androidx/media3/media3-common/1.11.1/media3-common-1.11.1.aar"
PIN = "50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b"

def main():
    with urlopen(URL, timeout=90) as response:
        assert response.status == 200 and response.geturl() == URL
        data = response.read(16 * 1024 * 1024)
    assert hashlib.sha256(data).hexdigest() == PIN
    with tempfile.TemporaryDirectory(prefix="tv598-values-") as temp:
        root = Path(temp)
        with ZipFile(io.BytesIO(data)) as archive:
            common = root / "common.jar"
            common.write_bytes(archive.read("classes.jar"))
        harness = root / "CompatibilityValuesTest.java"
        harness.write_bytes((ROOT / "scripts/tv598/CompatibilityValuesTest.java.in").read_bytes())
        source = ROOT / "tv/overrides/app/src/main/java/androidx/media3/common"
        classes = root / "classes"
        sdk = Path(os.environ.get("ANDROID_HOME", os.environ.get("ANDROID_SDK_ROOT", "")))
        android = sorted((sdk / "platforms").glob("android-*/android.jar"))[-1]
        compile_cp = str(common) + ":" + str(android)
        subprocess.run(["javac", "--release", "21", "-proc:none", "-cp", compile_cp,
                        "-d", str(classes), str(source / "SeekPosition.java"),
                        str(source / "audio/Pcm16AudioBuffers.java"),
                        str(source / "audio/Pcm16MonoConverter.java"),
                        str(source / "text/SubtitleContent.java"),
                        str(source.parent / "mpvplayer/MpvSubtitleContentLoader.java"), str(harness)], check=True)
        subprocess.run(["java", "-cp", str(classes) + ":" + str(common), "CompatibilityValuesTest"], check=True)

if __name__ == "__main__":
    main()
