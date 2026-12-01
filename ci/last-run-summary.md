# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46642117974/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: 8aea899436d5dd024dccb40461fab66d26604a41
- Event: push
- Job Status: candidate = failure
- Job ID: 142623681979
- UTC: 2026-12-01T12:47:02+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: BUILD FAILED
- recovery: BUILD FAILED
- node: [no allowlisted lines in final 250 lines]
- CI_DIAG recovery exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG recovery HOST_JAVAC_SCOPE_GATE_FAILED HOST_ACTUAL_COMPILE
- CI_DIAG recovery HOST_JAVAC_SCOPE_GATE_NOT_RUN HOST_UNSIGNED_CANDIDATE FULL_VALIDATION_REQUIRED
- CI_DIAG recovery HOST_JAVAC_SCOPE_GATE_FAILED HOST_MPV_DISC_MENU_STATE_ADOPTION
- CI_DIAG recovery BUILD FAILED in 1m 1s
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:31: error: cannot find symbol | symbol: class DiscMenuController | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:32: error: cannot find symbol | symbol: class DiscMenuState | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:132: error: cannot find symbol | symbol: class DiscMenuController | location: class PlaybackActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:137: error: cannot find symbol | symbol: class DiscMenuState | location: class PlaybackActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:212: error: cannot find symbol | symbol: class DiscMenuController | location: class PlaybackActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:221: error: cannot find symbol | symbol: class DiscMenuController | location: class PlaybackActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:471: error: cannot find symbol | symbol: class DiscMenuState | location: class PlaybackActivity
- CI_DIAG recovery app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java:23: error: cannot find symbol | symbol: class DiscMenuState | location: package androidx.media3.common
- CI_DIAG recovery app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java:1521: error: cannot find symbol | symbol: class DiscMenuState | location: class VideoActivity
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/model/ModuleViewModel.java:20: error: package androidx.media3.exoplayer.iso does not exist
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerEngine.java:26: error: package androidx.media3.exoplayer.iso does not exist
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:221: error: package DiscMenuController does not exist
- CI_DIAG recovery * What went wrong:
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java:12: error: cannot find symbol | symbol: class DiscMenuController | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java:13: error: cannot find symbol | symbol: class DiscMenuState | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/engine/PlayerEngine.java:6: error: cannot find symbol | symbol: class DiscMenuController | location: package androidx.media3.common
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java:190: error: cannot find symbol | symbol: class DiscMenuController | location: class PlayerManager
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/engine/PlayerEngine.java:27: error: cannot find symbol | symbol: class DiscMenuController | location: interface PlayerEngine
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/engine/PlayerEngineFactory.java:7: error: cannot find symbol | symbol: class CmgConfiguration | location: package androidx.media3.exoplayer.hls
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/engine/PlayerEngineFactory.java:8: error: cannot find symbol | symbol: class MpvDrmSupport | location: package androidx.media3.mpvplayer.media
- CI_DIAG recovery RuntimeError: [message withheld]
- CI_DIAG recovery END omitted=80

Scope: candidate library build only; no APK, signing, release or distribution approval.
