# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46802824671/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: 1edfa93db1d2796e73d25cdd156ad8a069b8599d
- Event: push
- Job Status: candidate = failure
- Job ID: 143193326199
- UTC: 2026-12-02T04:20:12+00:00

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
- CI_DIAG recovery FULL_CANDIDATE_GATE_FAILED HOST_ACTUAL_COMPILE
- CI_DIAG recovery FULL_CANDIDATE_GATE_NOT_RUN HOST_UNSIGNED_CANDIDATE SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE
- CI_DIAG recovery FULL_CANDIDATE_GATE_FAILED HOST_EXO_HDMV_TRANSPORT_ADOPTION
- CI_DIAG recovery BUILD FAILED in 1m
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerSession.java:139: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerSession.java:145: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerSession.java:146: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoUtil.java:111: error: cannot find symbol | location: class ExoRenderersFactory
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoUtil.java:113: error: cannot find symbol | location: class ExoRenderersFactory
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java:1000: error: cannot find symbol | location: class PlayerSeekView
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/ui/dialog/VideoSettingPanel.java:146: error: cannot find symbol | symbol: method getPendingDolbyVisionOutputPolicy
- CI_DIAG recovery * What went wrong:
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoMediaSourceFactory.java:307: error: cannot find symbol | symbol: variable FLAG_DEFER_SEEK_FOR_CUES | location: class MatroskaExtractor
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerSession.java:280: error: method does not override or implement a method from a supertype
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerSession.java:312: error: method does not override or implement a method from a supertype
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:53: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:83: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:120: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:164: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:201: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:214: error: cannot find symbol | symbol: method getInputBindings
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:262: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:270: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:307: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvScriptSession.java:333: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/App.java:105: error: cannot find symbol | location: class MpvLibrary
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEngine.java:108: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEngine.java:115: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEffect.java:29: error: cannot find symbol
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvUtil.java:154: error: cannot find symbol | location: class Builder
- CI_DIAG recovery app/src/main/java/com/fongmi/android/tv/player/mpv/MpvUtil.java:205: error: cannot find symbol
- CI_DIAG recovery RuntimeError: [message withheld]
- CI_DIAG recovery END omitted=74

Scope: candidate library build only; no APK, signing, release or distribution approval.
