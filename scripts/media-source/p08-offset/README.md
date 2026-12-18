# P08: subtitle offset in the TV player

This is a test-only sidecar used only by its explicit receipt scope. It does not
start an emulator, does not sign anything and does not change the app. The
review baseline is TV app tree `7ce31abc74ce25e86a0a600a53f4617243e6700a` at
`23489b38eab2161faaad1a438497a63f2c253476`. Never count a local result as Android.

## One opt-in Android trial

After the existing ARM64 API 30 same-job stock APK identity and install are
verified on a disposable emulator, wire only this case and the existing
read-only `WholeProof` modes into a caller. Load `offset-case.py` with
`runpy.run_path` and call
`run(tv, vod, proof, codec, controls, scope, known_mp4, report, deadline=deadline)`.
The first five arguments use the existing driver env, `tv-ci-vod.py`,
media-session proof, `tv-ci-vod-codec.py` and owned helper respectively.
`scope` is that module's `Scope("arm64-v8a", 30, "P08_OFFSET", "1", True, True)`,
constructed only after the caller verifies exact stock and fresh-install state.
`known_mp4` is the source-controlled `fixtures/synthetic-sidecar-intro.mp4`;
this is a pinned unused catalogue entry, not the observed episode. The only
observed video is the pinned `data/timed.mkv` (75,206 bytes, SHA-256
`1c55bda41554d4a9f53b244e362056429f394b1c1926a883851d82bacca25998`), generated
from solid colour tiles and the included one-cue `timed.srt`.

Budget: at least 620 seconds to start this case, preferably 900 seconds left
after exact stock installation and helper setup (no separate A02 rerun), within the existing 1,120-second overall emulator
bound. The actual four observation spans total up to 257.3 seconds of video.
The rest is for ordinary source/catalogue navigation, four settings/replay
sequences and cleanup, including a 24-second sidecar reserve. The caller keeps
its existing outer timeout and uninstall/reverse cleanup. No new permissions:
use the existing normal remote input and bounded UiAutomator read on the
disposable guest, with only a temporary per-read guest file and the same
isolated loopback catalogue. Do not reuse a prior job's device or newer/older
APK, loosen isolation, add another ABI, or rerun P08 selection/external SRT.

An already visible, stable player strip is navigated directly, without MENU.
Only two matching clean hidden-surface reads, the existing no-overlay
fullscreen helper and a last same-window read authorize one MENU. A visible
but incomplete/duplicate strip, stale focus or a foreign window never means
hidden. The remote then witnesses the active single-track offset panel, focus
and exact amount, sends one normal long key per sign, and does not guess.
At 1×, the same playing title/PID/session and bounded guest-time interval must
prove **empty → glyph → empty** for each phase. Cue times are 40–54 s unchanged,
70.100–84.100 s delayed, 9.900–23.900 s advanced, and 40–54 s after reset. The
timing margins and late clock/pixel rejection are in `SLICES`. End using normal
Back and record exit only after release and reverse-map readback. Emit only
the five fixed stage codes; do not print UI snapshots, pixels or device logs.
If controls or UiAutomator focus are not witnessed, report that Android gate
as not witnessed, not as a product defect or a passed phase.

Source-only lifetime observation: same Exo session media preparation does not
zero subtitle delay; a newly allocated libass session defaults to zero. This
trial alone does not test offsets across an actual episode change, a fresh
player owner after exit, a dual track, MPV or Android 9. Already proven Android
selection/cue/sidecar behaviours are separate.

## Offline checks

Run `test-offset-sidecar.py EXACT_DIR` and `test-offset-pixels.py EXACT_DIR`
with isolated Python. `EXACT_DIR` is the scratch projection of the pinned Java /
Python inputs, AOSP API 30 Input and Material 1.14.0 excerpts named by the
tests. The sidecar driver double does not emulate Android; the pixel test
actually renders the synthetic movie in FFmpeg/libass and reads those frames
using the exact project `CuePixels` classifier. The Java tests project the
exact timing expressions rather than claiming Android engine execution.
