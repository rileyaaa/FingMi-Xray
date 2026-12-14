"""Resolve real JVM-facing Leanback compile inputs only, not a Gradle runtime graph.

One selected artifact per coordinate. lock fields: binary SHA256, adjacent POM
SHA256, POM license(s), requesting catalog alias, binary URL. A leading "+"
marks a transitive dependency and its requesting family. For KMP use Android
API publications, or JVM if that is what the metadata exposes (e.g. room-common).
The POM receipts fix provenance offline; no generators or processors run here.
"""
import os
from io import BytesIO
from pathlib import Path
import re
import runpy
import tomllib
from urllib.request import build_opener
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
GATE = runpy.run_path(str(HERE / "tv-compile.py"))
require, checked = GATE["require"], GATE["checked"]
LOCK = "4b7f82b7f139542191550c03adbd83af39d3effb89f0e3a6864c3510c1742e9f"
GOOGLE = "https://dl.google.com/dl/android/maven2/"
CENTRAL = "https://repo.maven.apache.org/maven2/"
# These are exact producers' compile inputs, not the App-wide versions.
# Never replace anything else, or change producer classpaths/outputs on disk.
OLDER = {
    "annotation.jar": "1e343917ebf27ba96fe4dc52b1cad7fd32b738fbc6355bb6cd5b3b305d7212d0",
    "kotlin-stdlib-2.1.21.jar": "263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8",
}
ESSENTIAL = {
    "androidx.activity.ComponentActivity", "androidx.annotation.NonNull",
    "androidx.fragment.app.Fragment", "androidx.core.view.ViewCompat",
    "androidx.leanback.widget.Presenter", "androidx.recyclerview.widget.RecyclerView",
    "androidx.lifecycle.LiveData", "androidx.lifecycle.ViewModel", "androidx.lifecycle.Lifecycle",
    "androidx.room.Dao", "androidx.room.RoomDatabase", "androidx.sqlite.db.SupportSQLiteDatabase",
    "androidx.savedstate.SavedStateRegistryOwner", "androidx.collection.ArrayMap",
    "com.google.common.collect.ImmutableList", "com.bumptech.glide.Glide",
    "com.bumptech.glide.integration.okhttp3.OkHttpUrlLoader", "kotlin.Unit",
    "org.greenrobot.eventbus.EventBus", "fi.iki.elonen.NanoHTTPD", "org.simpleframework.xml.Root",
}


def pins():
    lock = checked((HERE / "app-androidx.lock").read_bytes(), LOCK, "AndroidX compile lock")
    catalog = tomllib.loads((REPO / "gradle/libs.versions.toml").read_text())
    result, seen = [], set()
    for line in lock.decode("ascii").splitlines():
        pin, pom, license_id, owner, url = line.split()
        entry = catalog["libraries"][owner.removeprefix("+")]
        group, artifact, version, name = url.removeprefix(GOOGLE).removeprefix(CENTRAL).rsplit("/", 3)
        base = GOOGLE if group.startswith(("androidx/", "com/google/android/flexbox")) else CENTRAL
        require(url == base + "/".join((group, artifact, version, name))
                and re.fullmatch(r"[0-9a-f]{64}", pin) and re.fullmatch(r"[0-9a-f]{64}", pom)
                and license_id and name in {f"{artifact}-{version}.{ext}" for ext in ("aar", "jar")}
                and (group, artifact) not in seen,
                "Unexpected compile input: " + name)
        if not owner.startswith("+"):
            expected = catalog["versions"][entry["version"]["ref"]]
            require(version == expected and group == entry["group"].replace(".", "/")
                    and artifact in (entry["name"], entry["name"] + "-android", entry["name"] + "-jvm"),
                    "Review changed catalog entry: " + owner)
        seen.add((group, artifact))
        result.append((pin, name, url))
    return result


def resolve(libs, source, work, classes):
    """Return one App classpath; leave all existing gates and on-disk inputs intact."""
    work = work.resolve(strict=True)
    require(not work.is_relative_to(REPO), "Use an external work directory")
    if source is None:
        require(os.environ.get("FINGMI_CENTRAL_LIMIT") != "1", "Maven Central backoff active")
        fetch = build_opener(GATE["NoRedirect"]()).open
    selected, selected_classes, older = [], set(classes), set()
    for path in libs:
        require(not path.name.startswith("guava"), "Use only the locked Android Guava for the App")
        if path.name not in OLDER:
            selected.append(path)
            continue
        verified = checked(path.read_bytes(), OLDER[path.name], path.name)
        with ZipFile(BytesIO(verified)) as jar:
            keys = {n[:-6].replace("/", ".").replace("$", ".") for n in jar.namelist()
                    if n.endswith(".class") and not n.startswith("META-INF/")}
        require(keys and keys <= selected_classes, "Untracked compiler input: " + path.name)
        selected_classes.difference_update(keys)
        older.add(path.name)
    require(older == OLDER.keys(), "Review changed base classpath")
    before = selected_classes.copy()
    output = work / "app-androidx"
    output.mkdir(mode=0o700)
    records = pins()
    for pin, name, url in records:
        if source is None:
            # No redirects, retries or alternative repositories on throttling.
            with fetch(url, timeout=90) as response:
                require(response.status == 200 and response.geturl() == url and
                        response.headers.get("Retry-After") is None, "Unexpected Maven response: " + name)
                data = response.read(16 * 1024 * 1024)
        else:
            path = source / name
            require(path.is_file() and not path.is_symlink(), "Missing compiler input: " + name)
            data = path.read_bytes()
        reader = GATE["add_aar"] if name.endswith(".aar") else GATE["add_classes"]
        selected.append(reader(checked(data, pin, name), output / (name + ".classes.jar"), selected_classes))
    added = selected_classes - before
    require(ESSENTIAL <= added, "Missing AndroidX/application API classes")
    classes.clear()
    classes.update(selected_classes)
    print("OPEN_TV_ANDROIDX_PATH", len(records), "locked inputs;", len(added), "classes;", LOCK, flush=True)
    return selected
