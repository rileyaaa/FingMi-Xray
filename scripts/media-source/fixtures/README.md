# Synthetic Android test media (v1)

This fixture was generated from the checkout's `tv-ci-media-assets.py`
recipe: the deterministic-pattern `testsrc2` source, synthesized sine
tones and the tiny `Atlas593` subtitle written by that recipe. It contains
no input from a user or an external site, and no APK, key, credentials
or third-party program. The ZIP contains only relative media filenames,
stored without compression and with fixed entry metadata; their exact bytes
and locally verified stream characteristics are recorded in the adjacent lock.

The hosted synthetic-media lane checks the versioned bytes and local
manifest references before using them. A matching hash is not an Android
playback pass. The emulator still has to independently prove foreground,
actual HTTP responses, progress, MKV pause/resume and any track/cue results.
The HLS-only and full lanes keep their original fixture paths.

If the fixture must change, generate, probe and review the new set offline,
update its lock and the separately pinned lock digest in the same commit,
and validate the runner's negative cases.
This is test data, not a media download or a dependency replacement.
