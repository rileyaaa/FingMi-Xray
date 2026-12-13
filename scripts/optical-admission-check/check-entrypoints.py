# SPDX-License-Identifier: GPL-3.0-only
"""Static guard ordering for inherited player classes absent from the public build inputs."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
main = root / "app/src/main/java/com/fongmi/android/tv"
lean = root / "app/src/leanback/java/com/fongmi/android/tv"

def section(path, first, next_method):
    s = path.read_text()
    start = s.index(first)
    return s[start:s.index(next_method, start + len(first))]

def ordered(s, *marks):
    prev = -1
    for marker in marks:
        index = s.index(marker, prev + 1)
        assert index > prev
        prev = index

activity = section(main / "ui/activity/PlaybackActivity.java", "private boolean commitScopedHttpPlayback(", "protected void scopedPlaybackBlocked()")
ordered(activity, "allowedOwner) return false", "OpticalPlaybackAdmission.optical(", "Notify.show(OpticalPlaybackAdmission.BLOCKED_MESSAGE);",
        "return false;", "onError(", "updateNavigationKey", "player().start(", "return true;")
assert "IsoDiscPreparation.isIso(pick)" in activity and "MediaItem.Builder().setUri" in activity
# Live direct, Live deferred and VOD have separate ownership contracts.
# Check inside the corresponding method; a discard in a later callback
# does not make the first launch safe.
live = lean / "ui/activity/LiveActivity.java"
direct = section(live, "public void startPlayback(", "private void startHeldLivePointer(")
ordered(direct, "LiveSourceAdmission.Ticket lease = liveSources.current();", "if (!isBindingOwner()) return;",
        "String previousKey = mPlaybackKey;", "mPlaybackKey = key;", "if (!startScopedHttpPlayback(",
        "mPlaybackKey = previousKey;", "fingmiPipe.discardIfInstalledFactory(calls);",
        "if (lease.isCurrent() && isBindingOwner()) scopedPlaybackBlocked();")
live_commit = section(main / "ui/activity/PlaybackActivity.java", "protected boolean startScopedHttpPlayback(",
                      "protected boolean startScopedVodPlayback(")
ordered(live_commit, "!lease.isCurrent()", "!lease.protectsRemotePointer()", "result.getHeldRemoteStrm() != null",
        "!key.equals(result.getRealUrl())", "return false;", "return commitScopedHttpPlayback(")
held = section(live, "private void startHeldLivePointer(", "private boolean startWebPlayback(")
ordered(held, "mPlaybackKey=pointer;", "if (!startScopedLivePointerPlayback(",
        "mPlaybackKey=previousKey;", "fingmiPipe.discardIfInstalledFactory(calls);")
vod = section(lean / "ui/activity/VideoActivity.java", "public void startPlayback(", "public boolean preloadPlayback(")
ordered(vod, "mVod.captureResolvedSource(result);", "if (lease == null || !isBindingOwner()) return;",
        "if (!startScopedVodPlayback(key, result, timeout, position, metadata, calls, lease))",
        "fingmiPipe.discardIfInstalledFactory(calls);", "if (isBindingOwner() && lease.owns(result))")
vod_commit = section(main / "ui/activity/PlaybackActivity.java", "protected boolean startScopedVodPlayback(",
                     "protected boolean startScopedLivePointerPlayback(")
ordered(vod_commit, "if (lease == null || !lease.owns(result)) return false;", "return commitScopedHttpPlayback(")

pm = section(main / "player/PlayerManager.java", "private void startMediaItem(", "private void prepareMediaStart(")
ordered(pm, "spec.getScopedCalls() != null", "OpticalPlaybackAdmission.decide(", "browseItemReady = false", "App.removeCallbacks(runnable);",
        "stop();", "Notify.show(OpticalPlaybackAdmission.BLOCKED_MESSAGE);", "return;",
        "ensureEngine(", "loadMediaItem(", "App.post(runnable")
assert "callback.onError(" not in pm
e = section(main / "player/exo/ExoPlayerEngine.java", "public boolean setMediaItem(", "public SubtitleTrackInfo getSubtitleTrackInfo(")
ordered(e, "IsoDiscPreparation.isIso(item)", "OpticalPlaybackAdmission.decide(", "Decision.REJECT) return false;",
        "navigation.prepareMediaSource", "session.createMediaSource(item, prior)", "OpticalPlaybackAdmission.legacyInput(",
        "() -> ExoMediaSourceFactory.createDataSourceFactory", "player.setMediaSource")
p = section(main / "player/exo/ExoPlayerEngine.java", "public boolean preload(", "private void onPreloadReady(")
ordered(p, "OpticalPlaybackAdmission.decide(", "Decision.REJECT) return false;", "preloadQueue.expect(")
m = section(main / "player/mpv/MpvPlayerEngine.java", "public boolean setMediaItem(", "public void stop()")
ordered(m, "spec.getScopedCalls() != null) return false;", "player.setDiscDataSourceFactory(", "player.setMediaItem(")
t = section(root / "app/src/leanback/java/com/fingmi593/tv/TvPlaybackPipe.java", "TvOpticalInput prepareScopedOptical(", "public void stop()")
ordered(t, "!bound.owns()", "OpticalPlaybackAdmission.bindImage(item, bound.media, auth, image,",
        "bound.open.get() && hasSourceLease.getAsBoolean()", "new TvOpticalInput(authorized, bound.media, OkHttp::withPlaybackAuth)")
assert ".open(" not in t
for flavor, expected in (("main", 0), ("leanback", 1)):
    directory = root / "app/src" / flavor / "java"
    all_source = "\n".join(p.read_text() for p in directory.rglob("*.java"))
    assert all_source.count("prepareScopedOptical(") == expected
print("OPTICAL_SOURCE_ORDER_PASS exact activity/manager/engine edges; dormant permit has no live caller")
