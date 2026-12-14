"""Offline: use the verified Media3 annotation.jar plus the pinned Maven inputs."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

gate = runpy.run_path(str(Path(__file__).with_name("tv-androidx.py")))
resolve, require = gate["resolve"], gate["require"]


def reject(text, fn):
    try:
        fn()
    except ValueError as e:
        require(text in str(e), str(e))
        return
    raise AssertionError("Expected rejection: " + text)


def main():
    annotation, root = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        classes = set()
        add = gate["GATE"]["add_classes"]
        libs = [add(p.read_bytes(), base / p.name, classes)
                for p in (annotation, root / "kotlin-stdlib-2.1.21.jar")]
        expected = classes.copy()

        def trial(name, files=root, existing=libs):
            work = base / name
            work.mkdir()
            return resolve(existing, files, work, classes)

        with patch.dict(os.environ, FINGMI_CENTRAL_LIMIT="1"):
            reject("backoff", lambda: trial("backoff", None))
        reject("Guava", lambda: trial("foreign", existing=libs + [root / "guava-33.4.0-jre.jar"]))
        reject("Review changed", lambda: trial("partial", existing=libs[:1]))
        missing = base / "missing"
        missing.mkdir()
        reject("Missing compiler input", lambda: trial("absent", missing))
        first = missing / gate["pins"]()[0][1]
        first.write_bytes(b"tampered")
        reject(first.name, lambda: trial("tamper", missing))
        require(classes == expected, "Failed input changed prior classpath")
        collision = "androidx.fragment.app.Fragment"
        classes.add(collision)
        reject("Conflicting compiled definition: " + collision, lambda: trial("duplicate"))
        require(classes == expected | {collision}, "Partial class registrations on conflict")
        classes.remove(collision)
        chosen = trial("ok")
        require(not set(libs).intersection(chosen) and len(chosen) == len(gate["pins"]()), "Shadowed JAR")
        require(all(gate["checked"](p.read_bytes(), gate["OLDER"][p.name], p.name) for p in libs),
                "Producer inputs modified")
        require(gate["ESSENTIAL"] <= classes, "Missing API")
        probe = base / "ApiFields.java"
        probe.write_text("interface ApiFields {\n" + "".join(
            f"  {name} item{i}();\n" for i, name in enumerate(sorted(gate["ESSENTIAL"]))) + "}\n")
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "21",
                        "-target", "21", "-proc:none", "-classpath", os.pathsep.join(map(str, chosen)),
                        "-d", base, probe], cwd=base, check=True)
        require((base / "ApiFields.class").is_file(), "API probe did not compile")
        print("PASS real AndroidX/Room/Glide APIs, duplicate, integrity, missing, backoff, version isolation")


if __name__ == "__main__":
    main()
