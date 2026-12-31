"""Offline validation of fixed events for one disposable, synthetic TV Wi-Fi test.

No ADB operation happens in this module. A later runner may supply a filtered,
PID-owned log snapshot before drop and another after. No raw text is emitted.
The hooks are additive and are NOT a production patch or an implicit enable.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re

TAG = "TV593N01Synthetic"
EVENTS = frozenset((
    "CALLBACK_LOST", "LOSS_ACTIVE_STALE", "LOSS_CONFIRMED", "ACTIVE_RETURN_CONFIRMED",
    "FOREGROUND_WAKE_CALLBACK", "ERROR_RECEIVED", "ERROR_ELIGIBLE", "VIDEO_ADMIT_REJECT",
    "VIDEO_ADMIT_ALLOW", "ERROR_CLAIMED", "ERROR_SURFACED", "RETRY_OWNER_REJECT",
    "PREPARE_REJECT", "PREPARE_ENTER", "PREPARE_RETURN",
    "DENY_NO_SCOPE", "DENY_NO_PLAY_WITNESS", "DENY_ALREADY_USED", "DENY_ERROR_KIND", "DENY_PLAYER_STATE",
    "ENGINE_HANDLED_REFRESH", "ENGINE_HANDLED_RECOVERED",
))
BANNERS = {"--------- beginning of main", "--------- beginning of system", "--------- beginning of crash"}
PID = re.compile(r"[1-9][0-9]{0,9}\Z")
MAX_INPUT = 4096
MAX_EVENTS = 40


@dataclass(frozen=True)
class Snapshot:
    pid: str
    events: tuple[str, ...]


def logcat_args(pid: str):
    """Only the documented read-only filtered Android logcat; no buffer clearing."""
    if type(pid) is not str or PID.fullmatch(pid) is None:
        raise ValueError("N01_TRACE_PID_INVALID")
    return ("logcat", "-d", "-b", "main", "--pid=" + pid, "-v", "raw",
            "-s", TAG + ":I", "*:S")


def snapshot(raw: str, pid: str) -> Snapshot:
    _ = logcat_args(pid)
    if (type(raw) is not str or len(raw) > MAX_INPUT or not raw.isascii()
            or any(ord(char)<32 and char not in "\r\n" for char in raw)):
        raise ValueError("N01_TRACE_INVALID")
    values = tuple(s for s in raw.splitlines() if s and s not in BANNERS)
    if len(values) > MAX_EVENTS or not all(value in EVENTS for value in values):
        raise ValueError("N01_TRACE_INVALID")
    return Snapshot(pid, values)


def classify(before: Snapshot, after: Snapshot, *, active_owner: bool) -> str:
    """Categorical cause evidence, never PASS and never absence-as-proof."""
    if not active_owner or before.pid != after.pid:
        return "N01_TRACE_OWNER_CHANGED"
    old, new = before.events, after.events
    if len(old) > len(new) or new[:len(old)] != old:
        return "N01_TRACE_WINDOW_LOST"
    t = new[len(old):]
    if t.count("ERROR_RECEIVED") != 1:
        handling = [kind for kind in t if kind in ("ENGINE_HANDLED_REFRESH","ENGINE_HANDLED_RECOVERED")]
        if "ERROR_RECEIVED" not in t and len(handling)==1:
            return "N01_TRACE_" + handling[0]
        return "N01_TRACE_ERROR_COUNT_UNKNOWN"
    at = t.index("ERROR_RECEIVED")
    if "PREPARE_ENTER" in t:
        if t.count("PREPARE_ENTER") != 1 or t.count("ERROR_CLAIMED") != 1:
            return "N01_TRACE_ORDER_UNWITNESSED"
        start, claim = t.index("PREPARE_ENTER"), t.index("ERROR_CLAIMED")
        if claim <= at or start <= claim:
            return "N01_TRACE_ORDER_UNWITNESSED"
        if not any(s == "ACTIVE_RETURN_CONFIRMED" for s in t[:start]):
            return "N01_TRACE_ORDER_UNWITNESSED"
        if t.count("PREPARE_RETURN") == 1 and start < t.index("PREPARE_RETURN"):
            return "N01_TRACE_PREPARE_RETURNED"
        if "PREPARE_RETURN" not in t:
            return "N01_TRACE_PREPARE_ENTERED_ONLY"
        return "N01_TRACE_ORDER_UNWITNESSED"
    if "ERROR_SURFACED" in t and "ERROR_CLAIMED" in t:
        return "N01_TRACE_ORDER_UNWITNESSED"
    if "ERROR_CLAIMED" in t[at+1:]:
        if not any(s == "ACTIVE_RETURN_CONFIRMED" for s in t):
            return "N01_TRACE_CLAIMED_RETURN_UNWITNESSED"
        if "PREPARE_REJECT" in t or "RETRY_OWNER_REJECT" in t:
            return "N01_TRACE_CLAIMED_RETRY_REJECTED"
        return "N01_TRACE_CLAIMED_PREPARE_UNWITNESSED"
    if "ERROR_SURFACED" not in t[at+1:]:
        return "N01_TRACE_ORDER_UNWITNESSED"
    end = t.index("ERROR_SURFACED", at+1)
    if "ERROR_ELIGIBLE" not in t[at+1:end]:
        why = set(t[at+1:end]).intersection(("DENY_NO_SCOPE","DENY_NO_PLAY_WITNESS","DENY_ALREADY_USED",
                                             "DENY_ERROR_KIND","DENY_PLAYER_STATE"))
        if len(why) == 1:
            return "N01_TRACE_" + next(iter(why))
        return "N01_TRACE_ERROR_NOT_ELIGIBLE"
    if "VIDEO_ADMIT_REJECT" not in t[at+1:end]:
        return "N01_TRACE_ADMISSION_UNWITNESSED"
    if "LOSS_CONFIRMED" in t[:end]:
        return "N01_TRACE_CONFIRMED_LOSS_ADMISSION_REJECTED"
    if "LOSS_ACTIVE_STALE" in t[at+1:end] and "CALLBACK_LOST" in t[:at]:
        return "N01_TRACE_ERROR_BEFORE_PROOF_STALE_ACTIVE"
    if "CALLBACK_LOST" not in t[:end] and "CALLBACK_LOST" in t[end+1:] and "LOSS_CONFIRMED" in t[end+1:]:
        return "N01_TRACE_ERROR_BEFORE_CALLBACK"
    return "N01_TRACE_ADMISSION_WITHOUT_PROOF"


def git_blob(data: bytes) -> str:
    return hashlib.sha1(b"blob "+str(len(data)).encode("ascii")+b"\0"+data).hexdigest()


# Exact known sources from v19; additions contain only fixed log strings.
# The TV-specific files are from the Leanback source set, the others ARE
# its generated TV projection, not app/src/main or Mobile.
BLOBS = {
    "recovery": "a6a69c6cde49fcb05b0384d220f5dd3c192b04a0",
    "video": "531064c3c83a37a068be6b19fab469ecbcd3e711",
    "manager": "1ed60c07aff1779426f046cfa7fca52ec1992937",
    "retry": "ac3417f9b22a54403e99aaef70c14bc66b6c3c80",
}


def call(event: str):
    if event not in EVENTS:
        raise ValueError("N01_TRACE_EVENT_INVALID")
    return f'android.util.Log.i("{TAG}", "{event}");'


def overlay(kind: str, data: bytes, *, synthetic_isolated: bool) -> bytes:
    if synthetic_isolated is not True or kind not in BLOBS or git_blob(data) != BLOBS[kind]:
        raise ValueError("N01_TRACE_WRONG_SOURCE_OR_SCOPE")
    original = s = data.decode("utf-8")
    added = []

    def anchor(before, events_at):
        nonlocal s
        if s.count(before) != 1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        # 'events_at' uses local offsets on a unique exact branch; only lines
        # are added. No dynamic values, flags or functional branches.
        after = before
        for offset, indent, event in reversed(events_at):
            trace = " "*indent + call(event) + "\n"
            added.append(trace)
            after = after[:offset] + trace + after[offset:]
        s = s.replace(before, after, 1)

    def first(before, indent, event):
        anchor(before, ((0,indent,event),))

    def following(before, indent, event):
        anchor(before, ((len(before),indent,event),))

    if kind == "recovery":
        first("            pendingVideoLoss = new VideoLossHint",12,"CALLBACK_LOST")
        # Single unconditional log immediately before the guarded return would be wrong,
        # so add a conditional log using the very same pure local comparison, no state change.
        before = "        if (hint.network().equals(active)) return;\n"
        if s.count(before) != 1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        trace = "        if (hint.network().equals(active)) " + call("LOSS_ACTIVE_STALE") + "\n"
        s = s.replace(before,trace+before,1)
        added.append(trace)
        following("            foregroundLoss = new ForegroundLoss(attempt, hint.at());\n",12,"LOSS_CONFIRMED")
        before = "                    defaultReturnedAfterVideoLoss = available.equals(manager.getActiveNetwork());\n"
        if s.count(before) != 1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        trace = "                    if (defaultReturnedAfterVideoLoss) " + call("ACTIVE_RETURN_CONFIRMED") + "\n"
        s = s.replace(before,before+trace,1)
        added.append(trace)
    elif kind == "video":
        # A block replaces the original single-line return only in the clone;
        # round-trip back to source below treats that as one exact insertion.
        before = "        if (mVod == null || !mVod.idleWithoutErrorFallback()) return false;"
        if s.count(before) != 1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        after = "        if (mVod == null || !mVod.idleWithoutErrorFallback()) {\n            " + call("VIDEO_ADMIT_REJECT") + "\n            return false;\n        }"
        s = s.replace(before,after,1)
        block = (before,after)
        following("        if (permit != null) {\n            pendingForegroundNetwork = permit;\n",12,"VIDEO_ADMIT_ALLOW")
        before = "        if (!TvNetworkRecovery.deferTerminalNetworkError(this)) return false;"
        if s.count(before) != 1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        after = "        if (!TvNetworkRecovery.deferTerminalNetworkError(this)) {\n            " + call("VIDEO_ADMIT_REJECT") + "\n            return false;\n        }"
        s = s.replace(before,after,1)
        block2 = (before,after)
        # One normal method, before general owner check; no release code touched.
        before = "            if (!TvNetworkRecovery.canRetryForegroundNetwork(this, permit)) return false;"
        if s.count(before) != 1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        after = "            if (!TvNetworkRecovery.canRetryForegroundNetwork(this, permit)) {\n                " + call("RETRY_OWNER_REJECT") + "\n                return false;\n            }"
        s = s.replace(before,after,1)
        block3 = (before,after)
        following("                () -> {\n                    ImgUtil.resetNetworkFailures();\n",20,"FOREGROUND_WAKE_CALLBACK")
    elif kind == "manager":
        following("    private void onFatalPlayerError(PlaybackException error) {\n",8,"ERROR_RECEIVED")
        following("        if (networkWakeRetry.eligible(scope, error)) {\n",12,"ERROR_ELIGIBLE")
        following("            if (token != null) {\n                // A single bounded foreground opportunity. If it stays offline, report normally\n",16,"ERROR_CLAIMED")
        first("        networkWakeRetry.invalidate();\n        callback.onError(engine.getErrorMessage(error));",8,"ERROR_SURFACED")
        before = """                case REFRESH -> handleRefreshError(e);
                case RECOVERED -> notifyDanmakuSourceChanged();"""
        if s.count(before)!=1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        after = ("                case REFRESH -> { " + call("ENGINE_HANDLED_REFRESH") + " handleRefreshError(e); }\n" +
                 "                case RECOVERED -> { " + call("ENGINE_HANDLED_RECOVERED") + " notifyDanmakuSourceChanged(); }")
        s = s.replace(before,after,1)
        engine = (before,after)
    elif kind == "retry":
        # Identical left-to-right acceptance, shorter-circuiting in exactly the
        # same order. No additional player getter is evaluated for diagnostics.
        # This branch is only in the disposable TV build.
        before = """        return live != null && live.same(playing) && !live.same(spent) && pending == null &&
                networkError(error) && originalFailure(live, error);"""
        if s.count(before) != 1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        after = ("        if (live == null) { " + call("DENY_NO_SCOPE") + " return false; }\n" +
                 "        if (!live.same(playing)) { " + call("DENY_NO_PLAY_WITNESS") + " return false; }\n" +
                 "        if (live.same(spent) || pending != null) { " + call("DENY_ALREADY_USED") + " return false; }\n" +
                 "        if (!networkError(error)) { " + call("DENY_ERROR_KIND") + " return false; }\n" +
                 "        if (!originalFailure(live,error)) { " + call("DENY_PLAYER_STATE") + " return false; }\n" +
                 "        return true;")
        s = s.replace(before,after,1)
        eligibility = (before,after)
        before = "        if (!matches(token, live, owner)) return false;"
        if s.count(before) != 1:
            raise ValueError("N01_TRACE_ANCHOR_NOT_UNIQUE")
        after = "        if (!matches(token, live, owner)) {\n            " + call("PREPARE_REJECT") + "\n            return false;\n        }"
        s = s.replace(before,after,1)
        block = (before,after)
        before = "        live.player().prepare(); // No setMediaItem(), seek, synthetic play intent or fallback.\n"
        anchor(before,((0,8,"PREPARE_ENTER"),(len(before),8,"PREPARE_RETURN")))
    clean = s
    for line in added:
        if clean.count(line) != 1:
            raise ValueError("N01_TRACE_LOG_NOT_UNIQUE")
        clean = clean.replace(line,"",1)
    blocks = (block,block2,block3) if kind=="video" else (block,eligibility) if kind=="retry" else (engine,) if kind=="manager" else ()
    for before,after in blocks:
        if clean.count(after) != 1:
            raise ValueError("N01_TRACE_LOG_NOT_UNIQUE")
        clean = clean.replace(after,before,1)
    if clean != original:
        raise ValueError("N01_TRACE_NOT_ADDITIVE")
    return s.encode("utf-8")


PROJECTION = {
    "recovery": "app/src/leanback/java/com/fingmi593/tv/TvNetworkRecovery.java",
    "video": "app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java",
    "manager": "app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java",
    "retry": "app/src/main/java/com/fongmi/android/tv/player/NetworkWakeRetry.java",
}


def add_to_disposable(project, checkout, *, synthetic_isolated):
    """Apply only to the existing per-run proof copy, after normal source verification."""
    if synthetic_isolated is not True or project.is_relative_to(checkout) or project.name != "proof":
        raise ValueError("N01_TRACE_WRONG_SOURCE_OR_SCOPE")
    pending = {}
    for kind, relative in PROJECTION.items():
        target = project / relative
        if (target != target.resolve(strict=True) or not target.is_file()
                or target.stat().st_size > 512*1024 or target.stat().st_nlink != 1):
            raise ValueError("N01_TRACE_WRONG_SOURCE_OR_SCOPE")
        pending[target] = overlay(kind,target.read_bytes(),synthetic_isolated=True)
    for target, contents in pending.items():
        target.write_bytes(contents)
