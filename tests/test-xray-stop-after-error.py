"""Run the actual session/controller and extracted fixed PlayerManager stop methods.
Owned JVM lifecycle fixture; no real network, Android playback, or certificate assertion.
"""
import hashlib
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "migration/xray-explicit-stop.py"
assert hashlib.sha1(b"blob %d\0" % HELPER.stat().st_size + HELPER.read_bytes()).hexdigest() == "9520bae881e4bbaf606fab9d3a2810a5f1951f40"
mod = runpy.run_path(str(HELPER))
original = mod["staged"](ROOT)
projected = mod["project"](original)
SIGNATURES = (
    mod["SIGNATURE"],
    "public synchronized boolean hasInstalledPlaybackProxy(XrayHttpClient expected)",
    "public synchronized void clearPlaybackProxyPreservingState()",
    "private boolean ownsXrayTransition(long transition, PlaySpec expected)",
    "public synchronized boolean hasXraySession()",
    "public synchronized boolean isXrayPlaybackSuspended()",
    "private boolean engineHasProxy()",
    "private void reconcileProxyEngine()",
    "private XrayRestore captureXrayRestore()",
)
HARNESS = r"""
package com.fingmi.xray.session;
import android.content.Context;
import android.os.Handler;
import com.fingmi.xray.network.XrayHttpClient;
import com.fingmi.xray.service.XrayOperation;
import okhttp3.OkHttpClient;

public final class StopAfterErrorTest {
    static int assertions;
    static void check(boolean ok, String label) {
        assertions++;
        if (!ok) throw new AssertionError(label);
    }
    static class C { static final long TIME_UNSET = -1; }
    static class Constant { static final long TIMEOUT_PLAY = 1; }
    static class App { static void removeCallbacks(Runnable ignored) {} }
    static class PlaySpec {
        PlaySpec checkUa() { return this; }
        void setIsoEditionIndex(int ignored) {}
    }
    static class Player {
        boolean isCurrentMediaItemLive() { return false; }
        boolean isCurrentMediaItemDynamic() { return false; }
        long getCurrentPosition() { return 123; }
    }
    static class PlayerEngine {
        enum Type { EXO, MPV }
        Type getType() { return Type.EXO; }
    }
    static class ExoPlayerEngine extends PlayerEngine {
        final XrayHttpClient proxy;
        ExoPlayerEngine(XrayHttpClient proxy) { this.proxy = proxy; }
        XrayHttpClient proxy() { return proxy; }
    }
    static class PlayerEngineFactory {
        static PlayerEngine create(Object ignored) { return new PlayerEngine(); }
    }
    static class Timeshift {
        void cancelForPlaybackTransition() {}
        boolean isReplaying() { return false; }
    }
    static class Callback { void onXrayTransitionStarted() {} }
    static class PlaybackSnapshot {
        static PlaybackSnapshot capture(Host owner) { return new PlaybackSnapshot(); }
        long positionMs() { return 123; }
        int selectedIsoEditionIndex() { return -1; }
        void restorePlayerState(Host owner) { owner.restoreCalls++; }
    }
    record XrayRestore(PlaySpec spec, PlaybackSnapshot snapshot, long pendingPositionMs,
            long timeshiftMediaPositionMs, boolean dynamicLive, PlayerEngine.Type engineType) {}
    // Actual methods copied verbatim from the projected fixed host.
    // Player and transport operations are deterministic test doubles only.
    static class Host {
        XrayHttpClient playbackProxy;
        boolean playbackProxyInstallConfirmed;
        XrayRestore xrayRestore;
        long xrayTransition;
        PlaySpec spec = new PlaySpec();
        Player player = new Player();
        PlayerEngine engine = new PlayerEngine();
        final Timeshift timeshift = new Timeshift();
        final Callback callback = new Callback();
        final Runnable runnable = () -> {};
        final Object listener = new Object();
        long pendingStartPositionMs = 123;
        int starts, restoreCalls;
        boolean isReleased() { return player == null; }
        boolean isEmpty() { return spec == null; }
        void clearPreload() {}
        void replaceEngine(PlayerEngine next) { engine = next; player = new Player(); }
        void ensureEngine(PlaySpec ignored) {
            if (playbackProxy != null && !engineHasProxy()) replaceEngine(new ExoPlayerEngine(playbackProxy));
            else if (playbackProxy == null && engineHasProxy()) replaceEngine(new PlayerEngine());
        }
        void setMediaItem(long timeout, long pos, boolean fresh) { starts++; }
        void restartMedia(boolean changed, long pos, long shifted) { starts++; }
        __METHODS__
    }
    static class Owner implements XrayPlaybackSession.Listener {
        final Host host = new Host();
        final XrayPlaybackSession session = new XrayPlaybackSession(new Context(), new OkHttpClient(), this);
        final XraySessionController controller;
        int detach;
        Owner() throws Exception {
            Handler.reset();
            var field = XrayPlaybackSession.class.getDeclaredField("service");
            field.setAccessible(true);
            controller = (XraySessionController) field.get(session);
            session.begin("owned");
            session.mediaUrlChanged("https://example.invalid/fixture");
        }
        public void onProxyChanged(XrayHttpClient client, boolean preserve) {
            if (client == null && !preserve) detach++;
            host.setPlaybackProxy(client, preserve);
        }
        public void onProxyError() { host.clearPlaybackProxyPreservingState(); }
        public void onStateChanged(int state, String message) {}
        XrayServiceClient.Request start() {
            check(session.enable(), "enable fixture");
            return XrayServiceClient.last.latest();
        }
        void ready(XrayServiceClient.Request request) {
            controller.onResult(new XrayResult(request.operationId, request.operation, true, 12345, 0, ""));
        }
        void error(XrayServiceClient.Request request) {
            controller.onConnectionFailure(request.operationId, "synthetic connection failure");
        }
        void coreLost(XrayServiceClient.Request request, String reason) {
            controller.onResult(new XrayResult(request.operationId, XrayOperation.CORE_LOST, false, 0, -1L, reason));
        }
    }
    static void explicitStop() throws Exception {
        Owner o = new Owner();
        var first = o.start(); o.ready(first);
        check(o.host.hasXraySession() && o.host.hasInstalledPlaybackProxy(o.session.resources()), "initial proxy installed");
        Player oldPlayer = o.host.player;
        o.error(first);
        check(o.host.isXrayPlaybackSuspended() && !o.host.hasXraySession(), "error retained snapshot");
        check(o.host.player != oldPlayer, "failed engine retired");
        long generation = o.host.xrayTransition;
        int starts = o.host.starts, restored = o.host.restoreCalls;
        o.session.stop(false);
        check(!o.host.isXrayPlaybackSuspended(), "explicit stop discarded pending snapshot");
        check(o.host.xrayTransition == generation + 1, "explicit stop retired generation exactly once");
        check(!o.host.ownsXrayTransition(generation, o.host.spec), "late transition cannot own media");
        check(o.detach == 1, "explicit detach forwarded exactly once");
        o.session.stop(false);
        check(o.detach == 1 && o.host.xrayTransition == generation + 1, "repeat stop idempotent");
        o.ready(first);
        check(!o.host.hasXraySession() && o.session.resources() == null, "late READY did not reinstall proxy");
        check(o.host.starts == starts && o.host.restoreCalls == restored, "late READY did not restart old media");
        o.session.close();
    }
    static void transientRetry() throws Exception {
        Owner o = new Owner();
        var first = o.start(); o.ready(first); o.error(first);
        XrayRestore saved = o.host.xrayRestore;
        long generation = o.host.xrayTransition;
        int starts = o.host.starts;
        check(saved != null && o.detach == 0, "automatic IDLE did not detach pending snapshot");
        // Automatic ERROR/IDLE, not an explicit OFF, owns the retry snapshot.
        check(o.session.state() == XraySessionListener.IDLE && o.host.xrayRestore == saved
                && o.host.xrayTransition == generation, "automatic idle kept retry snapshot");
        var retry = o.start();
        check(o.host.xrayRestore == saved, "START kept pending snapshot until ready");
        o.ready(retry);
        check(o.host.hasXraySession() && !o.host.isXrayPlaybackSuspended(), "valid retry consumed snapshot");
        check(o.host.starts == starts + 1, "valid retry restarted once");
        int n = o.host.starts;
        o.ready(retry);
        check(o.host.starts == n, "duplicate READY did not promote twice");
        o.session.close();
    }
    static void explicitPreservingStop() throws Exception {
        Owner o = new Owner();
        var first = o.start(); o.ready(first); o.error(first);
        check(o.host.isXrayPlaybackSuspended(), "pending snapshot before preserving OFF");
        int starts = o.host.starts, restored = o.host.restoreCalls;
        long generation = o.host.xrayTransition;
        o.session.stop(true);
        check(!o.host.isXrayPlaybackSuspended() && !o.host.hasXraySession()
                && o.host.starts == starts + 1 && o.host.restoreCalls == restored + 1,
                "explicit preserving OFF restores saved playback exactly once");
        check(o.host.xrayTransition == generation + 1, "preserving OFF retires generation");
        o.session.stop(true); o.ready(first);
        check(o.host.starts == starts + 1 && o.host.restoreCalls == restored + 1
                && !o.host.hasXraySession(), "duplicate OFF and late READY cannot restart");
        o.session.close();
    }
    static void stopDuringRetry() throws Exception {
        Owner o = new Owner();
        var first = o.start(); o.ready(first); o.error(first);
        var retry = o.start();
        int n = o.host.starts;
        o.session.stop(false);
        check(!o.host.isXrayPlaybackSuspended(), "stop while retry STARTING cleared snapshot");
        o.ready(retry);
        check(!o.host.hasXraySession() && o.host.starts == n, "retired retry READY ignored");
        o.session.close();
    }
    static void binderAliveCoreLossClearsHostProxy() throws Exception {
        for (String reason : new String[] {"Xray core stopped", "Xray local SOCKS listener unavailable"}) {
            Owner o = new Owner();
            var first = o.start(); o.ready(first);
            check(o.host.hasXraySession() && o.session.resources() != null, "owned proxy before loss");
            o.coreLost(first, reason);
            check(!o.host.hasXraySession() && o.session.resources() == null
                    && o.host.isXrayPlaybackSuspended(), "CORE_LOST did not retire actual host proxy");
            long generation = o.host.xrayTransition;
            o.coreLost(first, reason); o.ready(first);
            check(!o.host.hasXraySession() && o.session.resources() == null
                    && o.host.xrayTransition == generation, "duplicate/stale owner restored proxy");
            o.session.stop(false);
            check(!o.host.isXrayPlaybackSuspended(), "explicit STOP after CORE_LOST kept snapshot");
            o.session.close();
        }
    }
    public static void main(String[] args) throws Exception {
        explicitStop(); transientRetry(); explicitPreservingStop(); stopDuringRetry(); binderAliveCoreLossClearsHostProxy();
        System.out.println("PASS_XRAY_EXPLICIT_STOP_ACTUAL_SESSION_AND_HOST_METHODS " + assertions
                + " JVM_DOUBLES_NO_DEVICE");
    }
}
"""
FIXTURES = {
    "okhttp3/OkHttpClient.java": "package okhttp3; public final class OkHttpClient {}",
    "com/fingmi/xray/network/XrayHttpClient.java": """
package com.fingmi.xray.network;
import okhttp3.OkHttpClient;
public final class XrayHttpClient implements AutoCloseable {
    final OkHttpClient client;
    public XrayHttpClient(int port, OkHttpClient client) { this.client = client; }
    public OkHttpClient client() { return client; }
    public void close() {}
}""",
    "com/fingmi/xray/network/PublicPlaybackDestinationInterceptor.java": """
package com.fingmi.xray.network;
// Only the synthetic fixture address is accepted in this no-network lifecycle test.
public final class PublicPlaybackDestinationInterceptor {
    public static boolean isPrivateOrReserved(String host) { return !host.equals("example.invalid"); }
}""",
}
def run(text, session_text=None, controller_text=None):
    actual = ROOT / "xray/src/main/java/com/fingmi/xray"
    names = ("XrayPlaybackSession.java", "XraySessionController.java", "XrayResult.java",
             "XrayOperationIds.java", "XraySessionListener.java", "PlaybackIdentityGate.java", "XrayPlaybackAddress.java",
             "XraySettingsController.java", "XrayDeletionCoordinator.java")
    with tempfile.TemporaryDirectory(prefix="owned-xray-stop-") as d:
        tmp = Path(d)
        harness = tmp / "StopAfterErrorTest.java"
        harness.write_text(HARNESS.replace("__METHODS__", "\n".join(mod["method"](text, sig) for sig in SIGNATURES)))
        sources = []
        for name in names:
            source = actual / "session" / name
            replacement = session_text if name == names[0] else controller_text if name == names[1] else None
            if replacement is not None:
                target = tmp / name
                target.write_text(replacement)
                source = target
            sources.append(source)
        sources += [actual / "service/XrayOperation.java", actual / "util/XrayErrorSanitizer.java",
                    actual / "config/XraySecureState.java", actual / "config/XrayLiveAutoRules.java", actual / "config/XrayBuiltinLiveCatalog.java"]
        sources += sorted((ROOT / "tests/xray-session").rglob("*.java"))
        for name, body in FIXTURES.items():
            path = tmp / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body)
            sources.append(path)
        java = Path(__import__("os").environ["JAVA_HOME"]) / "bin"
        subprocess.run([str(java / "javac"), "--release", "17", "-d", d, str(harness), *map(str, sources)],
                       check=True, timeout=45)
        return subprocess.run([str(java / "java"), "-cp", d, "com.fingmi.xray.session.StopAfterErrorTest"],
                              text=True, capture_output=True, timeout=25)
def main():
    baseline = run(projected)
    if baseline.returncode or not baseline.stdout.startswith("PASS_XRAY_EXPLICIT_STOP_ACTUAL_SESSION_AND_HOST_METHODS "):
        raise AssertionError("baseline failed: " + baseline.stderr[-1800:])
    print(baseline.stdout.strip(), flush=True)
    # Negative controls must execute, then fail a lifecycle assertion, not just fail compilation.
    session = (ROOT / "xray/src/main/java/com/fingmi/xray/session/XrayPlaybackSession.java").read_text()
    controller = (ROOT / "xray/src/main/java/com/fingmi/xray/session/XraySessionController.java").read_text()
    a = "if (resources == null && errorDetached)"
    b = "if (state != XraySessionListener.STARTING) return;"
    assert session.count(a) == controller.count(b) == 1
    assert projected.count(mod["AFTER"]) == 1
    for label, result in (
            ("old host early-return", run(projected.replace(mod["AFTER"], mod["BEFORE"]))),
            ("lost preserving OFF", run(projected, session.replace(a, "if (!preservePlayback && resources == null && errorDetached)"))),
            ("lost explicit detach", run(projected, session.replace(a, "if (false)"))),
            ("duplicate/stale READY", run(projected, controller_text=controller.replace(b, "")))):
        if result.returncode == 0 or "AssertionError" not in result.stderr:
            raise AssertionError("negative control accepted or not executed: " + label)
    print("PASS_XRAY_EXPLICIT_STOP_NEGATIVES 4 JVM_DOUBLES_NO_DEVICE", flush=True)
if __name__ == "__main__":
    main()
