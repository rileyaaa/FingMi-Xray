"""Compile the exact existing TV MPV API witness using only separately approved inputs."""
import argparse
import importlib.util
from pathlib import Path
import os
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("fingmi_media_preflight", HERE / "fingmi593-media-preflight.py")
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


def exclude_implicit_classpath(archive: Path, support: bool):
    with ZipFile(archive) as jar:
        if support and any(re.match(r"(?:META-INF/versions/[0-9]+/)?(?:androidx/media3|com/fongmi)/", name)
                           for name in jar.namelist()):
            raise preflight.Blocked("support JAR cannot supply Media3 or FingMi classes")
        for entry in jar.infolist():
            if entry.filename.upper() == "META-INF/MANIFEST.MF":
                if entry.file_size > 128 * 1024 or re.search(rb"(?im)^class-path[ \t]*:", jar.read(entry)):
                    raise preflight.Blocked("implicit JAR manifest classpath is not approved")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--expected-receipt-sha256", required=True)
    parser.add_argument("--java-home", type=Path, required=True)
    parser.add_argument("--android-jar", type=Path, required=True)
    parser.add_argument("--support-jar", type=Path, action="append", default=[],
                        help="known local compile dependency, e.g. approved Guava or annotations")
    args = parser.parse_args()
    javac = args.java_home / "bin" / ("javac.exe" if os.name == "nt" else "javac")
    if not javac.is_file() or not args.android_jar.is_file() or not all(p.is_file() for p in args.support_jar):
        raise SystemExit("BLOCKED_MPV_HOST_API: missing JDK, SDK, or approved support JAR")
    try:
        with TemporaryDirectory(prefix="fingmi593-mpv-api-") as work:
            root = Path(work)
            classpath = [args.android_jar]

            def add_approved_classes(content):
                jar = root / f"approved-{len(classpath)}.jar"
                jar.write_bytes(content)
                exclude_implicit_classpath(jar, support=False)
                classpath.append(jar)

            preflight.inspect(args.receipt, args.expected_receipt_sha256, add_approved_classes)
            exclude_implicit_classpath(args.android_jar, support=True)
            for jar in args.support_jar:
                exclude_implicit_classpath(jar, support=True)
                classpath.append(jar)
            empty_sources = root / "no-transitive-source"
            empty_sources.mkdir()
            command = [str(javac), "--release", "21", "-proc:none", "-implicit:none",
                       "-sourcepath", str(empty_sources), "-classpath", os.pathsep.join(map(str, classpath)), "-d", str(root),
                       str(HERE / "media-link-check" / "MpvHostSurface.java")]
            injected_options = {"JDK_JAVAC_OPTIONS", "JDK_JAVA_OPTIONS", "JAVA_TOOL_OPTIONS", "CLASSPATH", "_JAVA_OPTIONS"}
            environment = {key: value for key, value in os.environ.items() if key not in injected_options}
            process = subprocess.run(command, check=False, env=environment)
            if process.returncode:
                raise SystemExit("BLOCKED_MPV_HOST_API: the approved inputs do not type-check the existing TV MPV surface")
    except preflight.Blocked as exc:
        raise SystemExit("BLOCKED_MPV_HOST_API: " + str(exc)) from None
    except (BadZipFile, OSError, TypeError, ValueError):
        raise SystemExit("BLOCKED_MPV_HOST_API: unreadable inputs") from None
    print("PASS_MPV_HOST_API_TYPECHECK_ONLY: full host/runtime build and device checks still required")


if __name__ == "__main__":
    main()
