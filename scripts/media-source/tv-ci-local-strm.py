"""L04_LOCAL_STRM, an opt-in API30 TV candidate, not wired to any CI lane.

Call run only after a disposable ARM64 Leanback install has been verified and
this case marked STARTED. No product helper, media provider, site configuration
or special permission command. The activity match is ordinary package-scoped
ACTION_VIEW, and the ordinary per-app Android permission toggle is reused.
"""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import runpy
import secrets
import socket
import subprocess
import tempfile
from threading import Lock, Thread
import time

HERE = Path(__file__).resolve().parent
PKG = "com.fongmi.android.tv"
COMPONENT = PKG + "/.ui.activity."
ACTION = "android.intent.action.VIEW"
MIME = "text/plain"
CASE = "L04_LOCAL_STRM"
ABI = "arm64-v8a"
ACTIVE = 270.
CLEANUP = 100.
FILE_TAIL = 55.  # last reserve is for this run's exact files and reverse, not UI
MIN_OUTER = ACTIVE + CLEANUP + 10.
FIXTURES = (
    ("plain.strm", "Atlas593", "L04_STRM_PLAIN_PLAYED_AND_EXITED"),
    ("bom.strm", "AtlasStandby", "L04_STRM_BOM_PLAYED_AND_EXITED"),
)
CLEAN = "L04_STRM_CLEANED_AND_PERMISSION_REVOKED"
PID = re.compile(r"[1-9][0-9]{0,9}")
TOKEN = re.compile(r"[0-9a-f]{16}")
RANGE = re.compile(r"bytes=([0-9]{1,7})-([0-9]{0,7})")


def check(ok, code):
    if not ok:
        raise ValueError(code)


def media_path(nonce, index):
    check(type(nonce) is str and TOKEN.fullmatch(nonce) and type(index) is int
          and index in (0, 1), "STRM_FIXTURE_ROUTE")
    return f"/atlas-strm-{nonce}/{index}.mp4"


def pointer(port, nonce, index):
    check(type(port) is int and 1024 <= port <= 65535, "STRM_FIXTURE_PORT")
    # Only one ordinary first line; source and target are both synthetic.
    body = (f"http://127.0.0.1:{port}" + media_path(nonce, index) + "\r\n").encode("ascii")
    return (b"\xef\xbb\xbf" if index else b"") + body


def make_clip():
    # No input paths, commands from the launch or external protocols.
    data = subprocess.check_output(
        ("ffmpeg", "-v", "error", "-nostdin", "-f", "lavfi", "-i",
         "testsrc2=s=96x64:r=8:d=36", "-c:v", "libx264", "-threads", "1",
         "-pix_fmt", "yuv420p", "-map_metadata", "-1", "-movflags",
         "frag_keyframe+empty_moov", "-f", "mp4", "pipe:1"),
        stderr=subprocess.DEVNULL, timeout=15)
    check(4096 < len(data) <= 1024 * 1024 and data[4:8] == b"ftyp", "STRM_FIXTURE_MP4")
    return data


class Journal:
    def __init__(self, length, clock):
        self.length, self.clock = length, clock
        self.fence = [None, None]
        self.bad = [False, False]
        self.spans = [(), ()]
        self.completed = [None, None]
        self.lock = Lock()

    def arm(self, index):
        with self.lock:
            check(self.fence[index] is None and not self.bad[index], "STRM_GET_PREDATES_ACTION")
            self.fence[index] = self.clock()

    def begin(self, index):
        at = self.clock()
        with self.lock:
            fence = self.fence[index]
            if fence is None or not fence < at:
                self.bad[index] = True
        return at

    def sent(self, index, start, end, began):
        at = self.clock()
        with self.lock:
            f = self.fence[index]
            if (self.bad[index] or f is None or not f < began <= at or
                    not 0 <= start < end <= self.length):
                self.bad[index] = True
                return
            merged = []
            for a, b in sorted((*self.spans[index], (start, end))):
                if merged and a <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(merged[-1][1], b))
                else:
                    merged.append((a, b))
            if len(merged) > 24:
                self.bad[index] = True
                return
            self.spans[index] = tuple(merged)
            if self.completed[index] is None and self.spans[index] == ((0, self.length),):
                self.completed[index] = at

    def witness(self, index, at):
        with self.lock:
            check(not self.bad[index], "STRM_GET_PREDATES_ACTION")
            return self.fence[index] is not None and self.completed[index] is not None and (
                self.fence[index] < self.completed[index] <= at)


@contextmanager
def server(adb, clip, nonce, clock, *, cleanup_adb=None):
    if cleanup_adb is None:
        cleanup_adb = adb
    j = Journal(len(clip), clock)
    paths = {media_path(nonce, i): i for i in range(2)}

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(4)
            super().setup()

        def log_message(self, *_):
            pass

        def do_HEAD(self):
            self.reply(False)

        def do_GET(self):
            self.reply(True)

        def reply(self, body):
            index = paths.get(self.path)
            if index is None:
                self.send_error(404)
                return
            began = j.begin(index) if body else None
            ranges = self.headers.get_all("Range", [])
            hi, lo = len(clip), 0
            if ranges:
                m = RANGE.fullmatch(ranges[0])
                if len(ranges) != 1 or m is None:
                    self.send_error(416)
                    return
                lo = int(m[1])
                hi = min(int(m[2]) + 1, hi) if m[2] else hi
                if lo >= hi:
                    self.send_error(416)
                    return
            self.send_response(206 if ranges else 200)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Length", str(hi - lo))
            if ranges:
                self.send_header("Content-Range", f"bytes {lo}-{hi-1}/{len(clip)}")
            self.end_headers()
            if body:
                try:
                    self.wfile.write(clip[lo:hi])
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
                j.sent(index, lo, hi, began)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as h:
        port = f"tcp:{h.server_port}"

        def targets(bridge):
            return [parts[-1] for line in bridge("reverse", "--list", timeout=4).splitlines()
                    if len(parts := line.split()) >= 2 and parts[-2] == port]

        check(not targets(adb), "STRM_REVERSE_PREEXISTING")
        opened = False

        def claim(ack):
            nonlocal opened
            check(type(ack) is str and ack in ("", str(h.server_port)), "STRM_REVERSE_ACK_UNVERIFIED")
            opened = True

        try:
            adb("reverse", "--no-rebind", port, port, timeout=5, on_success=claim)
            check(targets(adb) == [port], "STRM_REVERSE_UNVERIFIED")
            worker = Thread(target=h.serve_forever, kwargs={"poll_interval": .1}, daemon=True)
            worker.start()
            try:
                yield h.server_port, j
            finally:
                h.shutdown()
                worker.join(timeout=2)
        finally:
            now = targets(cleanup_adb)
            if opened and now == [port]:
                cleanup_adb("reverse", "--remove", port, timeout=5)
                now = targets(cleanup_adb)
            check(not now, "STRM_REVERSE_CLEANUP_UNVERIFIED")


def absent(sh, path):
    # A dangling symlink is not a fresh name.
    for mode in ("-e", "-L"):
        r = sh("test", mode, path, timeout=3, check=False)
        check(r.returncode in (0, 1) and not r.stdout.strip(), "STRM_FIXTURE_PATH_UNVERIFIED")
        if r.returncode == 0:
            return False
    return True


def guest_folder(nonce):
    check(type(nonce) is str and TOKEN.fullmatch(nonce), "STRM_FIXTURE_ROUTE")
    return "/sdcard/Download/atlas-l04-" + nonce


@contextmanager
def files(sh, adb, scratch, port, nonce, *, cleanup_sh):
    folder = guest_folder(nonce)
    check(absent(sh, folder), "STRM_FIXTURE_DIR_NOT_FRESH")
    created = False
    owned = []

    def claim(ack):
        nonlocal created
        check(type(ack) is str and ack == "", "STRM_FIXTURE_DIR_ACK_UNVERIFIED")
        created = True

    try:
        sh("mkdir", folder, timeout=4, on_success=claim)
        with tempfile.TemporaryDirectory(prefix="atlas-l04-", dir=scratch) as tmp:
            for i, (leaf, _, _) in enumerate(FIXTURES):
                p = Path(tmp) / leaf
                payload = pointer(port, nonce, i)
                p.write_bytes(payload)
                path = folder + "/" + leaf
                check(absent(sh, path), "STRM_FIXTURE_FILE_NOT_FRESH")
                owned.append(path)
                adb("push", str(p), path, timeout=8)
                expected = sha256(payload).hexdigest()
                got = sh("sha256sum", path, timeout=4)
                check(re.fullmatch(expected + r"[ \t]+\*?" + re.escape(path), got),
                      "STRM_FIXTURE_BYTES_UNVERIFIED")
            yield tuple("file://" + path for path in owned)
    finally:
        ok = True
        for path in reversed(owned):
            try:
                cleanup_sh("rm", "-f", path, timeout=4)
                ok = absent(cleanup_sh, path) and ok
            except Exception:  # keep cleaning this run's other exact paths
                ok = False
        if created:
            removed = cleanup_sh("rmdir", folder, timeout=4, check=False)
            ok = removed.returncode == 0 and not removed.stdout.strip() and ok
        # If mkdir never acknowledged, even finding the name is not ownership.
        check(absent(cleanup_sh, folder) and ok, "STRM_FIXTURE_CLEANUP_UNVERIFIED")


def in_scope(tv, version):
    report = tv.get("REPORT")
    if type(version) is not int or not 1 <= version <= 255 or report is None:
        return False
    state = report.load()
    arm = state.get("tests", {}).get(ABI, {})
    return (state.get("v") == version and state.get("identity") == report.who
            and report.who.get("attempt") == "1" and state.get("phase") == "ANDROID_READY"
            and arm.get("install") == "VERIFIED" and arm.get("cases", {}).get(CASE) == "STARTED"
            and {name for _, name in socket.if_nameindex()} == {"lo"})


def boot_verified(sh):
    return tuple(sh("getprop", key, timeout=4) for key in
                 ("ro.build.version.sdk", "ro.kernel.qemu", "sys.boot_completed")) == ("30", "1", "1")


class Limits:
    def __init__(self, tv, clock, sleep, until):
        self.tv, self.clock, self.sleep, self.until = tv, clock, sleep, until

    def invoke(self, name, *args, timeout=4, on_success=None, **kwargs):
        remain = self.until - self.clock()
        check(remain >= .2, "STRM_DEADLINE")
        check(on_success is None or kwargs.get("check", True) is True, "STRM_OWNERSHIP_ACK_REQUIRED")
        out = self.tv[name](*args, timeout=min(remain, timeout), **kwargs)
        # Bookkeeping only: record checked success *before* rejecting a late
        # return. No operation/phase becomes eligible because of this ACK.
        if on_success is not None:
            on_success(out)
        check(self.clock() < self.until, "STRM_DEADLINE")
        return out

    def wait(self, predicate, label, seconds):
        end = min(self.until, self.clock()+seconds)
        while self.clock() < end:
            result = predicate()
            if result and self.clock() < end:
                return result
            self.sleep(min(.5, max(0., end-self.clock())))
        raise ValueError(label)

    def view(self):
        return {**self.tv, "shell": lambda *a, **k: self.invoke("shell", *a, **k),
                "adb": lambda *a, **k: self.invoke("adb", *a, **k), "wait": self.wait}


def form(source, title, nonce):
    check(type(nonce) is str and TOKEN.fullmatch(nonce) and
          (source, title) in {(f"file:///sdcard/Download/atlas-l04-{nonce}/{leaf}", t)
                              for leaf, t, _ in FIXTURES}, "STRM_VIEW_SCOPE")
    return ("-a", ACTION, "-d", source, "-t", MIME, "-p", PKG)


def send_view(d, source, title, nonce, fence=lambda: None):
    args = form(source, title, nonce)
    got = d.sh("cmd", "package", "resolve-activity", "--brief", *args, timeout=5)
    only = [row.strip() for row in got.splitlines() if "/" in row and not row.startswith("  ")]
    candidates = (COMPONENT + "ExternalActivity", PKG + "/" + PKG + ".ui.activity.ExternalActivity")
    check(len(only) == 1 and only[0] in candidates, "STRM_VIEW_RESOLVER_NOT_WITNESSED")
    check(d.owns(PKG, "HomeActivity") is not None, "STRM_VIEW_WRONG_WINDOW")
    fence()
    # ExternalActivity has Theme.NoDisplay and finishes immediately after
    # forwarding to Home. -W measures Activity launch visibility, not the
    # in-app handoff. This is one normal implicit dispatch, not evidence of
    # playback or permission: grant_for_pending_view/play enforce those next.
    ack = d.sh("am", "start", *args, "--es", "android.intent.extra.TITLE", title,
               timeout=5, check=False)
    check(ack.returncode == 0, "STRM_VIEW_DISPATCH_RC")
    lines = [line.strip() for line in ack.stdout.splitlines() if line.strip()]
    check(not any(x.startswith(("Warning:", "Error:", "Exception:")) for x in lines),
          "STRM_VIEW_DISPATCH_REJECTED")
    check(len(ack.stdout) <= 2048 and len(lines) == 1 and
          lines[0].startswith("Starting: Intent {") and lines[0].endswith("}"),
          "STRM_VIEW_DISPATCH_UNWITNESSED")


@dataclass(frozen=True)
class Read:
    window: tuple
    session: object
    stamp: float


def valid_dump(raw):
    if type(raw) is not str or not 0 < len(raw) <= 262144:
        return False
    lines = raw.splitlines()
    return lines[0] == "MEDIA SESSION SERVICE (dumpsys media_session)" and lines.count("User Records:") == 1


def read_in_player(d, proof, title, clock):
    window = d.owns(PKG, "VideoActivity")
    if window is None:
        return None
    observed = clock()
    raw = d.sh("dumpsys", "media_session", timeout=4)
    if not valid_dump(raw) or d.owns(PKG, "VideoActivity") != window:
        return None
    return Read(window, proof["parse"](raw, title), observed)


def candidate(r, pid):
    if r is None:
        return False
    s = r.session
    return (s.owner is not None and s.owner[0] == int(pid) and s.owner[2] == 0
            and s.record_tag is not None and s.active is True and s.title == "TITLE_MATCH"
            and s.status == "PLAYING" and s.speed == 1. and s.updated is not None
            and s.position is not None and 0 <= s.position < 24000)


def stop_witness(d, proof):
    where = d.owns(PKG, "HomeActivity")
    if where is None:
        return False
    raw = d.sh("dumpsys", "media_session", timeout=4)
    if not valid_dump(raw) or d.owns(PKG, "HomeActivity") != where:
        return False
    outcome = proof["parse"](raw, FIXTURES[0][1])
    return outcome.status == "SESSION_MISSING" or (
        outcome.active is False and outcome.status in {"NONE", "STOPPED"})


def release(d, proof, player_owner, limits):
    for i in range(4):
        if stop_witness(d, proof):
            return
        if d.owns(PKG, "HomeActivity") is not None:
            limits.wait(lambda: stop_witness(d, proof), "STRM_EXIT_SESSION_NOT_RELEASED", 8)
            return
        check(d.owns(PKG, "VideoActivity") == player_owner, "STRM_EXIT_WRONG_WINDOW")
        d.back(player_owner)
        limits.sleep(.75)
    limits.wait(lambda: stop_witness(d, proof), "STRM_EXIT_NOT_WITNESSED", 8)


def play(d, proof, j, title, index, limits):
    first = None

    def witnessed():
        nonlocal first
        r = read_in_player(d, proof, title, limits.clock)
        if first is not None:
            check(r is not None and r.window == first.window, "STRM_PLAY_WINDOW_CHANGED")
        if not candidate(r, d.pid) or not j.witness(index, r.stamp):
            return False
        if first is None:
            first = r
            return False
        a, b = first.session, r.session
        check((a.owner, a.record_tag) == (b.owner, b.record_tag), "STRM_PLAY_RECORD_CHANGED")
        if a.updated == b.updated:
            check(a.position == b.position, "STRM_PLAY_STALE_PUBLICATION")
            return False
        check(proof["publication_pair"](a, b, r.stamp - first.stamp) == "POSITION_ADVANCED",
              "STRM_PLAY_POSITION_UNWITNESSED")
        return r.window

    return limits.wait(witnessed, "STRM_BODY_TITLE_OR_PROGRESS_UNWITNESSED", 35)


def driver(storage, tv, until, nonce, *, cleanup_sh):
    class LocalDriver(storage["Driver"]):
        def approve_back(self, owner, fence):
            self.check()
            check(self.owns(owner[1]) == owner, "STRM_PERMISSION_WINDOW_CHANGED")
            fence()  # after the final ownership read, before the exact pending action
            call = self.sh("input", "dpad", "keyevent", "KEYCODE_BACK", timeout=4, check=False)
            check(call.returncode == 0 and not call.stdout.strip(), "STRM_PERMISSION_BACK_UNWITNESSED")

        def snapshot(self, pkg=PKG, cls=None):
            self.check()
            a = self.owns(pkg, cls)
            if a is None:
                return None
            self.serial += 1
            # Inside the acknowledged, exclusively created case directory.
            # The exact name is absent before we ask Android to write it.
            path = guest_folder(nonce) + f"/ui-{self.serial}.xml"
            check(absent(self.sh, path), "STRM_UI_TEMP_NOT_FRESH")
            try:
                dumped = self.sh("uiautomator", "dump", path, timeout=4, check=False)
                if dumped.returncode != 0:
                    return None
                raw = self.sh("cat", path, timeout=3, check=False)
                nodes = storage["clean_nodes"](raw.stdout, pkg) if raw.returncode == 0 else []
            finally:
                cleanup_sh("rm", "-f", path, timeout=3)
                check(absent(cleanup_sh, path), "STRM_UI_TEMP_CLEANUP_UNVERIFIED")
            return storage["Surface"](a, nodes) if nodes and self.owns(pkg, cls) == a else None
    return LocalDriver(tv, until)


def grant_for_pending_view(d, storage, journal):
    owner, sample = d.permission_switch()  # app owns pending request; inspect Android Settings
    onset = d.wait(sample, "STRM_PERMISSION_UNWITNESSED", 8)
    check(onset[1].get("checked") == "false", "STRM_PERMISSION_NOT_PRISTINE")
    check(d.owns(storage["SYS"]) == owner, "STRM_PERMISSION_WINDOW_CHANGED")
    d.grant_possible = True
    d.click(lambda n: n.get("class") == "android.widget.Switch" and n.get("checkable") == "true",
            pkg=storage["SYS"], anchor=owner)
    d.wait(lambda: (x if (x:=sample()) and x[1].get("checked") == "true" else None),
           "STRM_PERMISSION_GRANT_UNWITNESSED", 8)
    d.approve_back(owner, lambda: journal.arm(0))


def run(tv, scratch, report_phase, *, version, deadline, clock=time.monotonic, sleep=time.sleep):
    check(type(deadline) is float and MIN_OUTER <= deadline-clock() <= 1120
          and in_scope(tv, version), "STRM_NOT_RUN_WRONG_CASE_OR_BUDGET")
    started = clock()
    play_limits = Limits(tv, clock, sleep, min(deadline-CLEANUP, started+ACTIVE))
    clean_limits = Limits(tv, clock, sleep, min(deadline-5, started+ACTIVE+CLEANUP))
    wrapped = play_limits.view()
    clean = clean_limits.view()
    revoke_limits = Limits(tv, clock, sleep, clean_limits.until-FILE_TAIL)
    check(boot_verified(wrapped["shell"]), "STRM_NOT_RUN_WRONG_GUEST")
    nonce = secrets.token_hex(8)
    proof = runpy.run_path(str(HERE / "tv-ci-media-proof.py"))
    storage = runpy.run_path(str(HERE / "tv-ci-source-storage.py"))
    d = driver(storage, wrapped, play_limits.until, nonce, cleanup_sh=clean["shell"])
    d.pid = wrapped["shell"]("pidof", PKG, timeout=3)
    check(type(d.pid) is str and PID.fullmatch(d.pid), "STRM_NOT_RUN_NO_TV_OWNER")
    check(stop_witness(d, proof), "STRM_NOT_RUN_NOT_PRISTINE_HOME")
    # Cleanup is separate from the action budget, but must still fit the
    # outer runner's deadline. The coordinator must always uninstall the TV APK.
    with server(wrapped["adb"], make_clip(), nonce, clock, cleanup_adb=clean["adb"]) as (port, journal), \
            files(wrapped["shell"], wrapped["adb"], scratch, port, nonce, cleanup_sh=clean["shell"]) as uris:
        try:
            for i, ((_, title, passed), uri) in enumerate(zip(FIXTURES, uris)):
                check(stop_witness(d, proof), "STRM_VIEW_NOT_IDLE_HOME")
                send_view(d, uri, title, nonce, (lambda: journal.arm(1)) if i else (lambda: None))
                if i == 0:
                    grant_for_pending_view(d, storage, journal)
                owner = play(d, proof, journal, title, i, play_limits)
                release(d, proof, owner, play_limits)
                report_phase(passed)
        finally:
            if d.grant_possible:
                cleanup = driver(storage, revoke_limits.view(), revoke_limits.until, nonce, cleanup_sh=clean["shell"])
                cleanup.serial, cleanup.pid = d.serial, d.pid
                check(cleanup.revoke(), "STRM_PERMISSION_REVOKE_UNWITNESSED")
    report_phase(CLEAN)
    return True
