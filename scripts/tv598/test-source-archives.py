#!/usr/bin/env python3
"""Exercise archive class ownership against real javac output, not Android."""
import io, json, runpy, subprocess, tempfile
from pathlib import Path
from zipfile import ZipFile
api = runpy.run_path(str(Path(__file__).with_name("prepare-inputs.py")))
checks = 0
def check(value):
    global checks
    assert value
    checks += 1
with tempfile.TemporaryDirectory(prefix="tv598-source-archive-") as folder:
    root = Path(folder)
    java = root / "app/src/main/java/p"
    java.mkdir(parents=True)
    (java / "Owner.java").write_text("package p; public class Owner { class Inner {} } class Companion {}")
    (java / "Other.java").write_text("package p; public class Other {}")
    out = root / "classes"
    out.mkdir()
    subprocess.run(["javac", "-d", str(out), str(java / "Owner.java"), str(java / "Other.java")], check=True)
    blobs = {p.relative_to(out).as_posix():p.read_bytes() for p in out.rglob("*.class")}
    for name in ("p/Owner.class", "p/Owner$Inner.class", "p/Companion.class"):
        check(api["source_file"](blobs[name]) == "Owner.java")
    check(api["source_file"](blobs["p/Other.class"]) == "Other.java")
    for broken in (b"", b"bad magic", blobs["p/Owner.class"][:40]):
        try: api["source_file"](broken)
        except ValueError: checks += 1
        else: raise AssertionError("Malformed class accepted")
    plan = root / "tv/media-source-overrides.json"
    plan.parent.mkdir()
    plan.write_text(json.dumps({"reference_commit":"8d50133253ad856672bff0b656a3a4b7ffdea421",
                              "files":[{"target":"app/src/main/java/p/Owner.java"}]}))
    media = root / "media"
    media.mkdir()
    native = b"opaque-native-payload-must-not-change"
    notice = b"license must not change"
    jar = api["zip_bytes"](blobs)
    original = {"classes.jar":jar, "jni/arm64-v8a/libowned.so":native, "META-INF/NOTICE":notice}
    (media / "input.aar").write_bytes(api["zip_bytes"](original))
    (media / "input.jar").write_bytes(jar)
    result = api["stage_owned_source_classes"](root, media)
    check(set(result) == {"input.aar", "input.jar"})
    for value in result.values():
        check(value["source_recompiled_classes"] == ["p/Companion.class","p/Owner$Inner.class","p/Owner.class"])
    with ZipFile(media / "input.aar") as archive:
        check(archive.read("jni/arm64-v8a/libowned.so") == native)
        check(archive.read("META-INF/NOTICE") == notice)
        inner = archive.read("classes.jar")
    with ZipFile(io.BytesIO(inner)) as archive:
        check(archive.namelist() == ["p/Other.class"])
        check(archive.read("p/Other.class") == blobs["p/Other.class"])
    with ZipFile(media / "input.jar") as archive:
        check(archive.namelist() == ["p/Other.class"])
    signed = dict(blobs)
    signed["META-INF/SIGNATURE.SF"] = b"signature"
    (media / "signed.jar").write_bytes(api["zip_bytes"](signed))
    try: api["stage_owned_source_classes"](root, media)
    except ValueError: checks += 1
    else: raise AssertionError("Signed archive rewritten")
print("TV598_SOURCE_ARCHIVE_HOST", checks, "checks passed; not Android")
