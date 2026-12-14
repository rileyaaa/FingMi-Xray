"""Offline replay using the exact verified generator inputs; no Gradle or live requests."""
from pathlib import Path
import os
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

generate = runpy.run_path(str(Path(__file__).with_name("tv-bindings.py")))["generate"]
inputs = generate.__globals__["inputs"]


def check(value):
    if not value:
        raise AssertionError("Binding regression")


def reject(fn):
    try:
        fn()
    except ValueError:
        return
    raise AssertionError("Unexpected compiler input accepted")


def compile_symbols(sources, work):
    symbols = [p for p in sources if p.name == "R.java"]
    check(len(symbols) == 5)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "21", "-target", "21",
                    "-proc:none", "-d", work / "compiled", *symbols], cwd=work, check=True)
    check((work / "compiled/com/fongmi/android/tv/R$layout.class").is_file())


def main():
    ui, root = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        work = base / "one"
        work.mkdir()
        classes = set()
        sources, libs = generate(ui, root, work, classes)
        check(len(libs) == 3 and "androidx.viewbinding.ViewBindings" in classes)
        check(not any(name.startswith("android.databinding.tool.") for name in classes))
        check(len(sources) == 137)
        compile_symbols(sources, work)
        bindings = {p.name: p.read_text() for p in sources if p.name.endswith("Binding.java")}
        check(len(bindings) == 132)
        check("androidx.media3.ui.R.id.exo_progress" in bindings["ExoPlayerSeekViewBinding.java"])
        check("ViewBindings.findChildViewById" in bindings["ActivityHomeBinding.java"])
        check("inflater.inflate(R.layout.activity_home" in bindings["ActivityHomeBinding.java"])
        other = base / "two"
        other.mkdir()
        again, _ = generate(ui, root, other, set())
        check([p.read_bytes() for p in sources] == [p.read_bytes() for p in again])
        with patch.dict(os.environ, FINGMI_CENTRAL_LIMIT="1"):
            reject(lambda: inputs(None, base))
        wrong = base / "wrong"
        wrong.mkdir()
        reject(lambda: inputs(wrong, base))
        (wrong / "common-32.5.3.jar").write_bytes(b"not the locked compiler")
        reject(lambda: inputs(wrong, base))
        print("PASS real generators, R compilation, binding owners, isolation, replay, missing/tampered/backoff")


if __name__ == "__main__":
    main()
