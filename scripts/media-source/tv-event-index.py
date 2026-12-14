"""Explicit EventBus index generation for diagnostic javac, never on the app classpath."""
import os
from pathlib import Path
import runpy
import tomllib
from urllib.request import build_opener

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
GATE = runpy.run_path(str(HERE / "tv-compile.py"))
require, checked = GATE["require"], GATE["checked"]
INDEX = "com.fongmi.android.tv.event.EventIndex"
PROCESSOR = "org.greenrobot.eventbus.annotationprocessor.EventBusAnnotationProcessor"
EVENT_API = "85f642378a25d5e41a69f8ba6cfb2fbe674e406b5437403e9f955f793d6cd991"
# Apache-2.0, Maven Central. Adjacent POM SHA-256 for the processor and its
# non-App dependency. eventbus-java 3.3.1 is already pinned in app-androidx.lock.
INPUTS = (
    ("org/greenrobot/eventbus-annotation-processor/3.3.1/eventbus-annotation-processor-3.3.1.jar",
     "ae7a9d1c12afc46fa3923824793dfa46ac388f90d66b9a24e8936102e7c8c907",
     "cb8c2baa5efc1f3091e17116d185c050fc0c292e756ba1361ce2af43230655ea"),
    ("de/greenrobot/java-common/2.3.1/java-common-2.3.1.jar",
     "145d1bc69dd6e4d89268514a45226a0f2edde366eb9f20797f035de8974e9f43",
     "2e724490bb23fc7a996054cd07298dd197e9fdc8235e8e1afb3f28a47b0bb96d"),
)


def processor_args(source, work, libs):
    work = work.resolve(strict=True)
    require(not work.is_relative_to(REPO), "Use an external work directory")
    version = tomllib.loads((REPO / "gradle/libs.versions.toml").read_text())["versions"]["greenrobot"]
    build = (REPO / "app/build.gradle").read_text()
    require(version == "3.3.1" and f'"eventBusIndex": "{INDEX}"' in build
            and "annotationProcessor libs.eventbus.annotation.processor" in build,
            "Review changed EventBus configuration")
    if source is None:
        require(os.environ.get("FINGMI_CENTRAL_LIMIT") != "1", "Maven Central backoff active")
        fetch = build_opener(GATE["NoRedirect"]()).open
    api, = [p for p in libs if p.name == "eventbus-java-3.3.1.jar.classes.jar"]
    checked(api.read_bytes(), EVENT_API, "EventBus API")
    tools = work / "eventbus-processor"
    generated = work / "eventbus-sources"
    tools.mkdir(mode=0o700)
    generated.mkdir(mode=0o700)
    path = [api]
    for rel, digest, _ in INPUTS:
        name = Path(rel).name
        if source is None:
            url = "https://repo.maven.apache.org/maven2/" + rel
            with fetch(url, timeout=90) as response:
                require(response.status == 200 and response.geturl() == url
                        and response.headers.get("Retry-After") is None, "Unexpected processor response")
                data = response.read(1024 * 1024)
        else:
            file = source / name
            require(file.is_file() and not file.is_symlink(), "Missing processor input: " + name)
            data = file.read_bytes()
        target = tools / name
        target.write_bytes(checked(data, digest, name))
        path.append(target)
    return ["-proc:full", "-processorpath", os.pathsep.join(map(str, path)), "-processor", PROCESSOR,
            "-AeventBusIndex=" + INDEX, "-s", str(generated)]
