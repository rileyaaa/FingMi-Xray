"""Build and exercise a real subscriber index in a disposable JVM, not the Android app."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
gate = runpy.run_path(str(HERE / "tv-event-index.py"))
require, processor_args = gate["require"], gate["processor_args"]
PROBE = """package probe;
import com.fongmi.android.tv.event.*;
import org.greenrobot.eventbus.EventBus;
import org.greenrobot.eventbus.Subscribe;

public final class EventProbe {
    private int seen;
    @Subscribe public void server(ServerEvent event) {
        if (event.type() != ServerEvent.Type.SETTING || !event.name().equals("tv") ||
                !event.text().equals("local")) throw new AssertionError();
        seen++;
    }
    @Subscribe public void state(StateEvent event) {
        if (event.type() != StateEvent.Type.CONTENT) throw new AssertionError();
        seen++;
    }
    public static void main(String[] args) {
        EventIndex index = new EventIndex();
        if (index.getSubscriberInfo(EventProbe.class).getSubscriberMethods().length != 2)
            throw new AssertionError("Subscriber index not generated");
        EventBus bus = EventBus.builder().addIndex(index).installDefaultEventBus();
        EventProbe listener = new EventProbe();
        bus.register(listener);
        ServerEvent.setting("local", "tv");
        StateEvent.content();
        bus.unregister(listener);
        if (listener.seen != 2) throw new AssertionError("Missing event");
        System.out.println("PASS official EventBus index and delivery: ServerEvent, StateEvent");
    }
}
"""


def main(root):
    with TemporaryDirectory() as td:
        base = Path(td)
        api = base / "eventbus-java-3.3.1.jar.classes.jar"
        api.write_bytes((root / "eventbus-java-3.3.1.jar").read_bytes())
        probe = base / "EventProbe.java"
        probe.write_text(PROBE)
        src = gate["REPO"] / "app/src/main/java/com/fongmi/android/tv/event"
        units = [probe, src / "ServerEvent.java", src / "StateEvent.java"]
        compiler = ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "21", "-target", "21",
                    "-XDrawDiagnostics", "-encoding", "UTF-8", "-cp", api, "-d", base]
        control = subprocess.run(compiler + ["-proc:none", *units], cwd=base, capture_output=True)
        require(control.returncode == 1 and b"EventIndex" in control.stderr, "Missing negative control")
        with patch.dict(os.environ, FINGMI_CENTRAL_LIMIT="1"):
            try:
                processor_args(None, base, [api])
            except ValueError as exc:
                require("backoff" in str(exc), "Wrong error")
            else:
                raise AssertionError("Expected backoff")
        flags = processor_args(root, base, [api])
        require(flags[4] == gate["PROCESSOR"] and "-proc:full" in flags, "Wrong processor")
        subprocess.run(compiler + flags + units, cwd=base, check=True)
        index = base / "eventbus-sources/com/fongmi/android/tv/event/EventIndex.java"
        require(index.is_file() and "probe.EventProbe" in index.read_text(), "No generated owner")
        subprocess.run(["java", "-cp", os.pathsep.join(map(str, [base, api])), "probe.EventProbe"],
                       cwd=base, check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
