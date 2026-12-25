"""Compile both complete TV settings activities with public UI doubles; no providers, network or Android execution."""
import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ACTIVITIES = Path("app/src/leanback/java/com/fongmi/android/tv/ui/activity")
BASELINE = {
    "TranslationServicesActivity": "4e478aa28af642bf6dd44f7e5c0e0a8d6d64539f",
    "SubtitleServicesActivity": "1a85a5fe28b87d134fd08038efa07a0498734084",
}


def code(root, baseline):
    full = []
    for name, expected in BASELINE.items():
        raw = (root / ACTIVITIES / (name + ".java")).read_bytes()
        if baseline:
            assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw,
                                usedforsecurity=False).hexdigest() == expected
        source = raw.decode("utf-8")
        anchor = "public final class " + name
        full.append(source[source.index(anchor):].replace(anchor, "static final class " + name, 1))
    fixtures = HERE / "preference-lifetime"
    extra = (fixtures / "ServiceFocusRecreation.java.in").read_text()
    template = (fixtures / "TranslationFocus.java.in").read_text()
    template = template.replace("@@ACTIVITY@@", "\n".join(full) + "\n" + extra)
    marker = '    System.out.println("TV_TRANSLATION_FOCUS_OWNER "'
    assert template.count(marker) == 1
    template = template.replace(marker, "    verifyRecreation();\n" + marker.replace(
        "TV_TRANSLATION_FOCUS_OWNER", "TV_SERVICE_FOCUS_RECREATION"))
    assert "@@" not in template
    return template


if __name__ == "__main__":
    baseline = len(sys.argv) == 3 and sys.argv[1] == "baseline"
    assert baseline or len(sys.argv) == 1
    with TemporaryDirectory(prefix="tv593-service-focus-") as scratch:
        file = Path(scratch) / "TranslationFocus.java"
        file.write_text(code(Path(sys.argv[2]) if baseline else ROOT, baseline))
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17",
                        "-target", "17", "-Xlint:-options", "-d", scratch, str(file)], check=True, timeout=30)
        assert int.from_bytes((Path(scratch) / "TranslationFocus.class").read_bytes()[6:8], "big") == 61
        result = subprocess.run(["java", "-cp", scratch, "TranslationFocus"], check=False,
                                capture_output=True, text=True, timeout=10)
        print(result.stdout, end="")
        if result.stderr:
            print(result.stderr)
            raise SystemExit(5)
        raise SystemExit(result.returncode)
