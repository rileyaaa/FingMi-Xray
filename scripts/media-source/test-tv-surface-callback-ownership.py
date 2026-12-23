"""Owned TV video output across a synchronous Media3-style lifecycle callback."""
from pathlib import Path
import hashlib
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SOURCE=ROOT/"open-media/src/main/java/androidx/media3/ui/TvSurfaceBinding.java"
BASELINE="fb9d6a8c092f3fa7b271ba8933d8beb547ce2fc5"

def run(baseline=False):
    assert SOURCE.is_file() and not SOURCE.is_symlink()
    raw=SOURCE.read_bytes()
    assert 0<len(raw)<12000
    if baseline:
        assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==BASELINE
    with tempfile.TemporaryDirectory(prefix="tv-surface-owner-callback-") as t:
        r=Path(t)
        bind=r/"TvSurfaceBinding.java"
        bind.write_bytes(raw)
        shape=r/"VideoTransform.java"
        shape.write_text("package androidx.media3.common; public final class VideoTransform {"
                         " public static final VideoTransform DEFAULT = new VideoTransform(); }")
        fixture=r/"SurfaceReentry.java"
        fixture.write_bytes((HERE/"surface-binding-ownership/SurfaceReentry.java.in").read_bytes())
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",t,
                        str(shape),str(bind),str(fixture)],check=True,timeout=35)
        subprocess.run(["java","-cp",t,"androidx.media3.ui.SurfaceReentry",
                        "baseline" if baseline else "candidate"],check=True,timeout=15)

if __name__=="__main__":
    if sys.argv[1:] not in ([],["--expect-baseline-defect"]):raise SystemExit("unknown scope")
    run(bool(sys.argv[1:]))
