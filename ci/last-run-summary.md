# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46794286712/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: 68f867d27cf775fc40c8bfe2b73e6c271e9d0945
- Event: push
- Job Status: candidate = failure
- Job ID: 143164377769
- UTC: 2026-12-02T03:12:54+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: BUILD FAILED
- recovery: BUILD FAILED
- node: PASS_NODE_BRIDGE_AAR arm64-v8a
- node: PASS_NODE_BRIDGE_AAR armeabi-v7a
- node: NODE_LICENSE_AND_DEVICE_RUNTIME_NOT_PROVEN; NO_APK_NO_UPLOAD
- node: NODE_EXACT_TOOLCHAIN_VERIFIED
- CI_DIAG recovery exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG recovery RuntimeError: native step failed: mpv-log-mode-local-contract-exit-124
- CI_DIAG recovery FULL_CANDIDATE_GATE_FAILED HOST_ACTUAL_COMPILE
- CI_DIAG recovery FULL_CANDIDATE_GATE_NOT_RUN HOST_UNSIGNED_CANDIDATE SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE
- CI_DIAG recovery FULL_CANDIDATE_GATE_FAILED HOST_MPV_LOG_MODE_ADOPTION
- CI_DIAG recovery BUILD FAILED in 1m
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery RuntimeError: native step failed: mpv-log-mode-local-contract
- CI_DIAG recovery app/src/mobile/java/com/fongmi/android/tv/ui/activity/VideoActivity.java:1531: error: cannot find symbol | symbol: class DiscMenuState | location: class VideoActivity
- CI_DIAG recovery * What went wrong:
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java:12: error: cannot find symbol | symbol: class DiscMenuController | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java:13: error: cannot find symbol | symbol: class DiscMenuState | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/engine/PlayerEngine.java:6: error: cannot find symbol | symbol: class DiscMenuController | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java:189: error: cannot find symbol | symbol: class DiscMenuController | location: class PlayerManager
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/engine/PlayerEngine.java:27: error: cannot find symbol | symbol: class DiscMenuController | location: interface PlayerEngine
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/engine/PlayerEngineFactory.java:7: error: cannot find symbol | symbol: class CmgConfiguration | location: package androidx.media3.exoplayer.hls
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEngine.java:7: error: cannot find symbol | symbol: class DiscMenuController | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEngine.java:147: error: cannot find symbol | symbol: class DiscMenuController | location: class MpvPlayerEngine
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:31: error: cannot find symbol | symbol: class DiscMenuController | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:32: error: cannot find symbol | symbol: class DiscMenuState | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:132: error: cannot find symbol | symbol: class DiscMenuController | location: class PlaybackActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:137: error: cannot find symbol | symbol: class DiscMenuState | location: class PlaybackActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:212: error: cannot find symbol | symbol: class DiscMenuController | location: class PlaybackActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:221: error: cannot find symbol | symbol: class DiscMenuController | location: class PlaybackActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:471: error: cannot find symbol | symbol: class DiscMenuState | location: class PlaybackActivity
- CI_DIAG recovery app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java:23: error: cannot find symbol | symbol: class DiscMenuState | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:221: error: package DiscMenuController does not exist
- CI_DIAG recovery END omitted=88

Scope: candidate library build only; no APK, signing, release or distribution approval.
