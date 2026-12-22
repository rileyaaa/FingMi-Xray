"""Build a private, mode-bound WholeProof copy only for synthetic P03 playback QA."""
import hashlib
from pathlib import Path
import runpy

SCOPE = "tv-p03-render-switch"
STOCK = "75c349b61671e24aba6992d76bf086bda12d12dc"
PROJECTED = "c1a35f85c6cbeead24a0bd75268547d263cc3d57"
BUILDER = "7a03f8211a63cfff26ed95b9afef4d86c3e35ddc"
PINS = "f597b674ea0f60ce9d46bee6dc2d943a75b45a2b"
# Canonical host-only test fixture present in the checkout, never passed to javac.
HOST_ONLY = {"GuideRowsTest.java": "9eb822be3e40a4234ae3ac35ce21643b4e64e6f8"}
MODES = (b"P03_TIMED_GRID_EARLY", b"P03_TIMED_GRID_LATE")

REPLACEMENTS = (
    ('TE","GRID_PHASE_EARLY","GRID_PHASE_LATE","GRID_DIAG_EARLY","GRID_DIAG_LATE","COMMENT_',
     'TE","GRID_PHASE_EARLY","GRID_PHASE_LATE","P03_TIMED_GRID_EARLY","P03_TIMED_GRID_LATE","GRID_DIAG_EARLY","GRID_DIAG_LATE","COMMENT_'),
    ('WNER_UNWITNESSED");return false;}\n        Bitmap raw=ui.takeScreenshot();\n',
     'WNER_UNWITNESSED");return false;}\n        boolean timed="P03_TIMED_GRID_EARLY".equals(mode)||"P03_TIMED_GRID_LATE".equals(mode);\n        String expected="P03_TIMED_GRID_EARLY".equals(mode)?FrameGrid.FIRST:\n                        "P03_TIMED_GRID_LATE".equals(mode)?FrameGrid.SECOND:mode;\n        long start=timed?SystemClock.elapsedRealtime():0;\n        Bitmap raw=ui.takeScreenshot();\n        long end=timed?SystemClock.elapsedRealtime():0;\n'),
    ('                if(!mode.equals(phase)){\n                    mark(FrameGrid.NONE.equals(phase)?FrameGrid.NONE:"GRID_ALTERNATE_PHASE");return false;\n                }\n                mark(phase);return true;\n',
     '                if(!expected.equals(phase)){\n                    mark(FrameGrid.NONE.equals(phase)?FrameGrid.NONE:"GRID_ALTERNATE_PHASE");return false;\n                }\n                if(timed&&(start<=0||end<start||end-start>1800)){\n                    mark("GRID_CAPTURE_UNAVAILABLE");return false;\n                }\n                mark(timed?mode+";"+start+";"+end:phase);return true;\n'),
    ('quals(mode)||FrameGrid.SECOND.equals(mode);\n',
     'quals(mode)||FrameGrid.SECOND.equals(mode)||\n                "P03_TIMED_GRID_EARLY".equals(mode)||"P03_TIMED_GRID_LATE".equals(mode);\n'),
)


def expect(ok, code):
    if not ok:
        raise ValueError("P03_RENDER_HELPER_" + code)


def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def fixed(path, digest, *, size=None):
    expect(path.is_file() and not path.is_symlink(), "INPUT")
    count = path.stat().st_size
    expect(0 < count <= 99600 and (size is None or count == size), "INPUT_SIZE")
    raw = path.read_bytes()
    expect(len(raw) == count and blob(raw) == digest, "INPUT_PIN")
    return raw


def projected(raw):
    expect(len(raw) == 99600 and blob(raw) == STOCK, "WHOLE_PIN")
    source = raw.decode("utf-8")
    for old, new in REPLACEMENTS:
        expect(source.count(old) == 1, "ANCHOR")
        source = source.replace(old, new, 1)
    result = source.encode("utf-8")
    expect(len(result) == 100287 and blob(result) == PROJECTED, "PROJECTION")
    return result


def inputs(base):
    base = Path(base)
    source = base / "media-proof-helper"
    manifest_pins = base / "p05-tv-aspect/project-scale.py"
    expect(base.is_dir() and not base.is_symlink() and source.is_dir() and not source.is_symlink()
           and manifest_pins.parent.is_dir() and not manifest_pins.parent.is_symlink(), "DIRECTORY")
    fixed(manifest_pins, PINS)
    pins = runpy.run_path(str(manifest_pins))["BASE"]
    expect(len(pins) == 29 and pins.get("WholeProof.java") == STOCK and not set(pins)&set(HOST_ONLY) and
           set(pins)|set(HOST_ONLY) == {"AndroidManifest.xml", *(p.name for p in source.glob("*.java"))},
           "SOURCE_TREE")
    for name, digest in HOST_ONLY.items():
        fixed(source / name, digest)
    originals = {name: fixed(source / name, digest, size=99600 if name == "WholeProof.java" else None)
                 for name, digest in pins.items()}
    return originals


def verify_dex(code, original, generated):
    original(code, generated)
    expect(all(code.count(mode) == 1 for mode in MODES), "DEX_SCOPE")


def build(gate, sdk, work, *, base, scope):
    work = Path(work)
    base = Path(base)
    expect(scope == SCOPE and work.is_dir() and not work.is_symlink(), "BUILD_SCOPE")
    src = work / "p03-render-helper-source"
    expect(not src.exists() and not src.is_symlink(), "PRIVATE_DESTINATION")
    builder = base / "tv-ci-media-helper.py"
    recipe = fixed(builder, BUILDER)
    leaves = inputs(base)
    leaves["WholeProof.java"] = projected(leaves["WholeProof.java"])
    src.mkdir(mode=0o700)
    for name, data in leaves.items():
        with (src / name).open("xb") as f:
            f.write(data)
    isolated = {"__name__": "p03_render_owned_builder", "__file__": str(builder)}
    exec(compile(recipe, str(builder), "exec"), isolated)
    expect(isolated["MAX_HELPER"] == 128*1024, "SIZE_CAP")
    isolated["SOURCE"] = src
    previous = isolated["verify_code"]
    isolated["verify_code"] = lambda code, generated: verify_dex(code, previous, generated)
    return isolated["build"](gate, sdk, work)
