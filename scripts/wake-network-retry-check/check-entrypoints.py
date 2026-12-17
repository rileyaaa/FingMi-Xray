# SPDX-License-Identifier: GPL-3.0-only
import sys
from pathlib import Path

root = Path(sys.argv[1]) / "app/src"
main = root / "main/java/com/fongmi/android/tv"
lean = root / "leanback/java/com/fongmi/android/tv/ui/activity"

def body(text, sig):
    loc = text.index("{", text.index(sig))
    depth = 1
    for end in range(loc + 1, len(text)):
        depth += (text[end] == "{") - (text[end] == "}")
        if depth == 0:
            return text[loc + 1:end]
    raise AssertionError(sig)

manager = (main / "player/PlayerManager.java").read_text()
scope = body(manager, "private NetworkWakeRetry.Scope wakeRetryScope()")
for required in ("callback.networkWakeOwner()", "engine.getType() != PlayerEngine.Type.EXO",
                 "parseJob != null", "browsePreparing", "timeshift.isActive()", "spec.getScopedCalls() != null",
                 "spec.getDrm() != null", "item.localConfiguration.tag instanceof PlaybackNetworkScope",
                 "OpticalPlaybackAdmission.optical(item, IsoDiscPreparation.isIso(item))",
                 "new NetworkWakeRetry.Scope(owner, player, item, spec", "playbackId, playbackAttempt"):
    assert required in scope, required
fatal = body(manager, "private void onFatalPlayerError")
assert fatal.index("networkWakeRetry.eligible") < fatal.index("callback.admitNetworkWakeRetry()") < fatal.index("networkWakeRetry.expire")
assert "case FATAL -> onFatalPlayerError(e)" in manager and "case REFRESH -> handleRefreshError(e)" in manager
for method in ("release", "pause", "stopPlayback", "clearMediaItems", "prepareForReplacement", "clear", "beginPlaybackAttempt", "setPlayer"):
    scoped = body(manager, method + "(") if method == "release" else body(manager, "void " + method + "(")
    assert "networkWakeRetry.invalidate()" in scoped or "networkWakeRetry.reset()" in scoped, method
retry = body((main / "player/NetworkWakeRetry.java").read_text(), "boolean retry(")
assert retry.index("pending = null") < retry.index(".prepare()")
assert all(x not in retry for x in (".play()", ".setPlayWhenReady(", ".seekTo(", ".setMediaItem("))
service = (main / "service/PlaybackService.java").read_text()
assert "if (callback == owner) callback.onNetworkWakeRetryExpired(msg)" in service
activity = (main / "ui/activity/PlaybackActivity.java").read_text()
assert "boolean supportsTerminalNetworkRecovery() { return false; }" in activity
assert "player().retryNetworkWake(mPlayerCallback)" in activity
assert "getCurrentState().isAtLeast(Lifecycle.State.RESUMED)" in body(activity, "public boolean admitNetworkWakeRetry()")
for ctl, title, local in (("Live", "live", "mLive"), ("Vod", "vod", "mVod")):
    controller = (main / f"playback/{title}/{ctl}PlaybackController.java").read_text()
    gate = body(controller, "boolean idleWithoutErrorFallback()")
    assert "state.getPendingRequest() == null" in gate
    assert ("!LiveSetting.isChange()" if ctl == "Live" else "!host.isSiteChangeable()") in gate
    host = (lean / ("LiveActivity.java" if ctl == "Live" else "VideoActivity.java")).read_text()
    wake = body(host, "protected void onResume()")
    assert wake.index("refreshForegroundNetwork(false)") < wake.index("hasActivePlaybackSession()")
    if title=="live":
        assert f"{local}.idleWithoutErrorFallback() && TvNetworkRecovery.deferTerminalNetworkError(this)" in host
        assert wake.index("refreshForegroundNetwork(false)") < wake.index("retrySamePlaybackAfterWake()") < wake.index("hasActivePlaybackSession()")
        assert "deferForegroundNetworkError" not in host and "resumedVideo(" not in host
    else:
        admit=body(host,"protected boolean canDeferTerminalNetworkError()")
        assert admit.index("mVod.idleWithoutErrorFallback()") < admit.index("deferForegroundNetworkError(this)") < admit.index("deferTerminalNetworkError(this)")
        assert wake.index("refreshForegroundNetwork(false)") < wake.index("retryOwnedVideoNetwork()") < wake.index("hasActivePlaybackSession()")
        assert "resumedVideo(this" in wake and "this::currentForegroundMedia" in wake
        capture=body(host,"TvNetworkRecovery.MediaAttempt currentForegroundMedia()")
        assert all(v in capture for v in ("mVod.idleWithoutErrorFallback()","isNativePlaybackCurrent()",
            "manager.getPlayer()","manager.getCurrentMediaItem()","manager.getPlaybackId()","manager.getPlaybackAttempt()"))
        spend=body(host,"boolean retryOwnedVideoNetwork()")
        assert spend.index("canRetryForegroundNetwork(this, permit)") < spend.index("pendingForegroundNetwork = null") < spend.index("retrySamePlaybackAfterWake()")
        assert "lostVideoFocus(this)" in body(host,"public void onWindowFocusChanged(boolean hasFocus)")

print("WAKE_TERMINAL_SOURCE_ORDER_PASS actual Exo/error and host owners, separate existing and foreground VOD paths; Android app not linked")
