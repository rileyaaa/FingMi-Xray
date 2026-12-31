# SPDX-License-Identifier: GPL-3.0-only
"""JVM only. Use a verified local Maven layout; no downloads and no external endpoint."""
from hashlib import sha256
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TV = ROOT / "app/src/leanback/java/com/fingmi593/tv"
ANDROID = "{http://schemas.android.com/apk/res/android}"
MANIFESTS = [ElementTree.parse(ROOT / f"app/src/{flavor}/AndroidManifest.xml").find("application")
             for flavor in ("main", "leanback")]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify_boundary():
    require(all(app is not None and ANDROID + "process" not in app.attrib for app in MANIFESTS),
            "changed application process")
    activity, = [e for app in MANIFESTS for e in app.findall("activity")
                 if e.get(ANDROID + "name") == ".ui.activity.SettingActivity"]
    service, = [e for app in MANIFESTS for e in app.findall("service")
                if e.get(ANDROID + "name") == "com.fingmi593.tv.TvXrayService"]
    require(ANDROID + "process" not in activity.attrib and service.get(ANDROID + "process") == ":fingmi_xray"
            and service.get(ANDROID + "exported") == "false", "test and playback processes must be separate")
    owner = (ROOT/"app/src/leanback/java/com/fongmi/android/tv/ui/activity/SettingActivity.java").read_text()
    require("TvXraySettings.open(this, () -> new com.fingmi593.tv.TvLatencyService.Request(this)," in owner and
            "getLifecycle().getCurrentState() == androidx.lifecycle.Lifecycle.State.RESUMED" in owner and
            "cancelXrayMeasurement.run();" in owner, "review foreground measurement wiring")
    probe, = [e for app in MANIFESTS for e in app.findall("service")
              if e.get(ANDROID + "name") == "com.fingmi593.tv.TvLatencyService"]
    require(probe.get(ANDROID+"process") == ":fingmi_latency" and probe.get(ANDROID+"exported") == "false"
            and not len(probe) and "TvLatencyCheck" not in owner, "private measurement process required")
    isolated = (TV / "TvLatencyService.java").read_text()
    require("packet.sendingUid != Process.myUid()" in isolated and "message.sendingUid != Process.myUid()" in isolated
            and "new TvLatencyCheck()" in isolated and "check.cancel();" in isolated
            and "linkToDeath(job, 0)" in isolated and "TvXrayStore" not in isolated, "measurement isolation changed")
    source = (TV / "TvLatencyCheck.java").read_text()
    for clause in ['.proxy(new Proxy(Proxy.Type.HTTP, new InetSocketAddress("127.0.0.1", http)))',
                   '.followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)',
                   '.callTimeout(10, TimeUnit.SECONDS)', 'Bridge.stop(owner);',
                   'Bridge.start(owner, link, pin, socks, http, user, password, udp, fragment);']:
        require(source.count(clause) == 1, "inspect measurement contract")
    require(not re.search(r"hostnameVerifier|sslSocketFactory|setDefault|ProxySelector|System.set|Log\.",source),
            "review any new network or logging behavior")
    bridge = (ROOT/"native-bridge/bridge/library.go").read_text()
    for clause in ['if owner <= 0 || currentOwner != 0 {', 'if owner == 0 || owner != currentOwner {',
                   'selected["targetStrategy"] = "ForceIP"', 'doc{"loglevel": "none"}']:
        require(bridge.count(clause) == 1, "review native ownership, DNS or logging changes")
    return source


def classpath(directory):
    # Accept either the CI verified stock TV fixture directory or the full
    # Maven layout. Do not mix versions or call a network resolver.
    names={"okhttp-jvm-5.5.1.jar","okio-jvm-3.18.1.jar","kotlin-stdlib-2.1.21.jar"}
    flat = (directory/"okhttp-jvm-5.5.1.jar").is_file()
    jars=[]
    for row in (ROOT/"scripts/media-source/assemble-maven.lock").read_text().splitlines():
        if not row or row.startswith("#"):continue
        pin, size, _, rel = row.split()
        if Path(rel).name not in names:continue
        path = directory / (Path(rel).name if flat else rel)
        require(path.is_file() and path.resolve().is_relative_to(directory)
                and path.stat().st_size == int(size) and sha256(path.read_bytes()).hexdigest() == pin, "jar mismatch")
        jars.append(path)
        names.remove(path.name)
    require(not names, "missing pinned jar")
    return os.pathsep.join(map(str,jars))


if __name__ == "__main__":
    src = verify_boundary()
    deps = classpath(Path(sys.argv[1]).resolve(strict=True))
    declaration, = re.findall(r"(?ms)^    public interface Measurement \{.*?^    \}",
                               (TV/"TvXraySettings.java").read_text())
    for projected, cases in [(False, ("parallel","timeout")),
                             (True, ("before","start-cancel","rejected","portal","redirect","http-failure","no-handshake","stop-failed","pass"))]:
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            (out/"TvXraySettings.java").write_text("package com.fingmi593.tv; class TvXraySettings {"+declaration+"}")
            (out/"Bridge.java").write_bytes((HERE/"host/LatencyFixture.java").read_bytes())
            if projected:
                marker=".callTimeout(10, TimeUnit.SECONDS).build();"
                require(src.count(marker)==1, "missing fixture seam")
                # Synthetic status classification only. Never change production TLS or system trust.
                src=src.replace(marker, ".callTimeout(10, TimeUnit.SECONDS).addInterceptor(LatencyReceipt::receipt).build();")
            (out/"TvLatencyCheck.java").write_text(src)
            subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-encoding","UTF-8",
                            "-source","17","-target","17","-proc:none","-Xlint:all,-options,-classfile","-Werror",
                            "-cp",deps,"-d",d,*sorted(out.glob("*.java")),HERE/"host/LatencyReceipt.java"],check=True)
            for case in cases:
                subprocess.run(["java","-cp",d+os.pathsep+deps,"com.fingmi593.tv.LatencyReceipt",case],
                               check=True,timeout=20)
    print("TV_LATENCY_PASS 2 loopback (including two JVM owners) + 9 synthetic; JNI/Android and external TLS NOT_RUN")
