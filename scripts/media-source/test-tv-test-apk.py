"""Offline checks of the real TV test overlay. No build, Android session, or signing."""
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
T = runpy.run_path(str(HERE / "tv-test-apk.py"))
A, O, require = T["A"], T["O"], T["require"]


def check_alignment():
    selected = """org.jetbrains.kotlin:kotlin-stdlib:2.4.20
androidx.appcompat:appcompat:1.8.0
androidx.core:core:1.16.0
androidx.activity:activity-ktx:1.8.1
androidx.fragment:fragment-ktx:1.9.1
androidx.recyclerview:recyclerview:1.4.0""".splitlines()
    with TemporaryDirectory() as tmp:
        project = Path(tmp)
        app = project / "app"
        app.mkdir()
        for role in ("Compile", "Runtime"):
            (app / f"selected-{role}.txt").write_text("\n".join(selected) + "\n")
        alignment = T["catvod_alignment"](project)
        require(alignment.count("resolutionStrategy.force(") == 2 and
                alignment.count("exclude group: 'com.android.support'") == 2 and
                all(alignment.count("'" + gav + "'") == 2 for gav in selected), "Incomplete CatVod alignment")
        for invalid in (selected[1:], selected + ["androidx.core:core:1.13.0"],
                        selected + ["com.android.support:support-annotations:27.1.0"],
                        selected + ["invalid module"]):
            (app / "selected-Runtime.txt").write_text("\n".join(invalid) + "\n")
            try:
                T["catvod_alignment"](project)
            except ValueError:
                continue
            raise AssertionError("Invalid classpath was accepted")


def check():
    check_alignment()
    rows = T["inventory"]()
    modules = T["REBUILT"]
    require(len(rows) == 835 and len(modules) == len(set(modules.values())) == 3, "Lock drift")
    with TemporaryDirectory() as work:
        runpy.run_path(str(HERE / "test-tv-assemble.py"))["sources"](Path(work).resolve())
    source = {k: data for k, data in O["product"]() if k.endswith(".java")}
    for desc in T["PHONE"]:
        name = desc[1:-1].decode()
        file, = (content for path, content in source.items() if path.endswith("/java/" + name + ".java"))
        require(b"package " + name.rsplit("/", 1)[0].replace("/", ".").encode() + b";" in file, "Moved phone class")
    plugin, settings = T["plugins"](), T["settings"]()
    require("https:" not in settings and settings.count('uri("derived")') == 1 and
            settings.count('includeGroup("com.fingmi593.source")') == 1, "Unbounded repository")
    direct = set(T["M"]["roots"]([])["groups"]["leanbackRuntime"])
    require(set(modules) - direct == {T["N"]["REQUEST"]}, "Unexpected direct dependencies")
    for recipe in (T["R"], T["S"]):
        pom = ElementTree.fromstring(recipe["POM"])
        gav = ":".join(pom.findtext("{*}" + k) for k in ("groupId", "artifactId", "version"))
        require(gav in modules.values() and recipe["PREFIX"] == T["path_for"](gav), "Wrong POM")
    for old, new in modules.items():
        line = f"substitute(module('{old}')).using(module('{new}'))"
        require(plugin.count(line) == 1 and old != new and new.startswith("com.fingmi593.source:"),
                "Wrong module mapping")
    names = sorted([*O["OUTPUTS"], "bridge.aar"])
    dsl = A["dsl"](names, [])
    require("signingConfig = null" in dsl and "signingConfigs" not in dsl and
            "local.properties" not in dsl and "leanbackDebug" in dsl, "Unexpected signing source")
    stock = A["TV"]["STANDARD"] | A["TV"]["EXTRA"]
    runtime = {T["path_for"](n) for n in modules.values()}
    runtime |= {"androidx/media3/media3-" + n + "/1.11.1" for n in stock if n != "ui"}
    T["selection"](runtime, stock)
    rejected = 0
    for altered in ([runtime - {item} for item in runtime] +
                    [runtime | {T["path_for"](x)} for x in modules] +
                    [runtime | {"androidx/media3/media3-ui/1.11.1"}, runtime | {"com/fingmi593/source/other/1"}]):
        try:
            T["selection"](altered, stock)
        except ValueError:
            rejected += 1
        else:
            raise AssertionError("Incorrect runtime closure accepted")
    print("TV_TEST_PLAN", "maven", len(rows), "phone", len(T["PHONE"]), "replacements", len(modules),
          "runtime_rejections", rejected, "no APK or emulator")


if __name__ == "__main__":
    check()
