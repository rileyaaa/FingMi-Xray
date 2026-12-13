# SPDX-License-Identifier: GPL-3.0-only
"""Compile the unmodified app source layers. This is not a resource link or APK."""
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
android = "{http://schemas.android.com/apk/res/android}"


def check_launcher(src):
    tv = src / "leanback"
    app = ET.parse(tv / "AndroidManifest.xml").find("application")
    if app is None or app.get(android + "banner") != "@mipmap/ic_banner":
        raise ValueError("Leanback banner missing")
    launchers = [activity.get(android + "name") for activity in app.findall("activity")
                 for rule in activity.findall("intent-filter")
                 if any(a.get(android + "name") == "android.intent.action.MAIN" for a in rule.findall("action"))
                 and any(c.get(android + "name") == "android.intent.category.LEANBACK_LAUNCHER"
                         for c in rule.findall("category"))]
    if launchers != [".ui.activity.HomeActivity"]:
        raise ValueError("Expected exactly one TV Home launcher")
    res = tv / "res"
    alias = ET.parse(res / "values/tv_banner.xml").find("item[@name='ic_banner'][@type='mipmap']")
    if alias is None or alias.text.strip() != "@drawable/ic_banner" or not (res / "drawable/ic_banner.png").is_file():
        raise ValueError("Missing Android 7 TV banner")
    icon = ET.parse(res / "mipmap-anydpi-v26/ic_banner.xml")
    if (icon.find("foreground").get(android + "drawable") != "@drawable/ic_banner_foreground"
            or icon.find("background").get(android + "drawable") != "@color/white"
            or not (res / "drawable/ic_banner_foreground.xml").is_file()
            or ET.parse(src / "main/res/values/colors.xml").find("color[@name='white']") is None):
        raise ValueError("Incomplete adaptive TV banner")


def check_titles(src):
    # Unknown XLIFF namespaces are only a warning to aapt2. Require both
    # real arguments in every shipped locale, not a formatting opt-out.
    for folder in ("values", "values-zh-rCN", "values-zh-rTW"):
        xml = ET.parse(src / "main/res" / folder / "strings.xml")
        title = xml.find("string[@name='detail_title']")
        if title is None or title.get("formatted") == "false":
            raise ValueError(f"{folder}: missing formatted detail_title")
        fields = title.findall("{urn:oasis:names:tc:xliff:document:1.2}g")
        if sorted(field.text or "" for field in fields) != ["%1$s", "%2$s"]:
            raise ValueError(f"{folder}: invalid detail_title arguments")


def flat_names(res):
    files = [p for p in res.glob("*/*") if p.is_file()]
    expected = set()
    for path in files:
        category = path.parent.name
        name = path.stem + ".arsc" if category.split("-")[0] == "values" else path.name
        expected.add(f"{category}_{name}.flat")
    if not expected or len(expected) != len(files):
        raise ValueError("Empty resource layer or duplicate flat names")
    return expected


def check_archive(path, expected):
    with ZipFile(path) as archive:
        entries = archive.infolist()
        actual = set(archive.namelist())
        if len(entries) != len(expected) or actual != expected:
            raise ValueError(f"{path.name}: {len(entries)} compiled entries, expected {len(expected)}; "
                             f"missing {sorted(expected - actual)[:5]}, extra {sorted(actual - expected)[:5]}")
        if any(not entry.file_size for entry in entries) or archive.testzip() is not None:
            raise ValueError("Empty or invalid compiled resource")


def main(tools):
    gate = runpy.run_path(str(root / "scripts/fingmi593-verify-mpv-pair.py"))
    aapt = tools / "aapt2"
    if gate["file_hash"](aapt) != gate["SDK_PINS"]["aapt2"]:
        raise ValueError("Expected pinned Build Tools 37.0.0 aapt2")
    src = root / "app/src"
    check_launcher(src)
    check_titles(src)
    with TemporaryDirectory() as temp:
        for layer in ("main", "leanback"):
            res = src / layer / "res"
            expected = flat_names(res)
            out = Path(temp) / (layer + ".zip")
            subprocess.run([aapt, "compile", "--dir", res, "-o", out], check=True)
            check_archive(out, expected)
            print("AAPT2_COMPILE", layer, len(expected), "flats; no resource link or APK")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
