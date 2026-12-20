# P08: subtitle offset in the TV player

This is a test-only sidecar used only by its explicit receipt scope. It does not
start an emulator, does not sign anything and does not change the app. The
current review baseline is TV app tree `6888c6ce74a1a692ed91acc353e5cbf82d45bf43` at
`b1a7bdf356d1757474a6d9bc9b769ca9789989a7`. Never count a local result as Android.

## One opt-in Android trial

The existing explicit `tv-subtitle-offset` scope uses receipt schema 36.
It runs only this case, with the existing ARM64 API 30 same-job stock APK,
single temporary test signature, matching installed SHA, and read-only
`WholeProof` modes on the disposable emulator. No marker or other scope changes
ship with this sidecar. Load `offset-case.py` with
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
use normal remote input and the existing bounded projected accessibility
packet on the disposable guest, not a shell UI dump. Only the same isolated
loopback catalogue is available. Do not reuse a prior job's device or newer/older
APK, loosen isolation, add another ABI, or rerun P08 selection/external SRT.

An already visible, stable player strip is navigated directly, without MENU.
Only two matching clean hidden-surface reads, the existing no-overlay
fullscreen helper and a last same-window read authorize one MENU. A visible
but incomplete/duplicate strip, stale focus or a foreign window never means
hidden. After the normal subtitle gear, the TV side sheet's three known tabs may
overlap by their 1.5 dp outlines. Read their ordered, same-row bounds and
real input focus; accept at most a 6 px adjacent overlap and never skip a tab.
The stock Leanback focus listener selects each tab, so a missing Offset body
never authorizes a speculative Center. The scoped player PID, episode and
MediaSession must still match at each popup key. If the uniquely witnessed
Appearance reset button has focus, its normal Down target is Appearance; it
is never activated in this test. The remote then witnesses the active
single-track offset panel, focus and exact amount, sends one normal long key
per sign, and does not guess.
At 1×, the same playing title/PID/session and bounded guest-time interval must
prove **empty → glyph → empty** for each phase. Cue times are 40–54 s unchanged,
70.100–84.100 s delayed, 9.900–23.900 s advanced, and 40–54 s after reset. The
timing margins and late clock/pixel rejection are in `SLICES`. End using normal
Back and record exit only after release and reverse-map readback. Emit only
the five fixed stage codes; do not print UI snapshots, pixels or device logs.
If controls or UiAutomator focus are not witnessed, report that Android gate
as not witnessed, not as a product defect or a passed phase. Finite
failures distinguish popup owner, input focus, tab geometry, projection and
expected readback; only actual pulse and pixel proofs advance the receipt.

Source-only lifetime observation: same Exo session media preparation does not
zero subtitle delay; a newly allocated libass session defaults to zero. This
trial alone does not test offsets across an actual episode change, a fresh
player owner after exit, a dual track, MPV or Android 9. Already proven Android
selection/cue/sidecar behaviours are separate.

## Offline checks

From the project root, run:

```sh
python3 -I -B scripts/media-source/p08-offset/test-offset-sidecar.py scripts/media-source
python3 -I -B scripts/media-source/p08-offset/test-offset-loopback.py
python3 -I -B scripts/media-source/test-tv-ci-offset-plan.py
python3 -I -B scripts/media-source/p08-offset/test-native-tab-mechanics.py EXACT_DIR OLD_OFFSET_REMOTE
python3 -I -B scripts/media-source/p08-offset/test-offset-pixels.py EXACT_DIR
```

`OLD_OFFSET_REMOTE` is the unmodified controller from this review baseline. `EXACT_DIR` is the scratch projection of the pinned Java /
Python inputs, AOSP API 30 Input and Material 1.14.0 excerpts named by the
tests. The sidecar driver double does not emulate Android; the pixel test
actually renders the synthetic movie in FFmpeg/libass and reads those frames
using the exact project `CuePixels` classifier. The Java tests project the
exact timing expressions rather than claiming Android engine execution.
