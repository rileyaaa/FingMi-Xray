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

### Visual subtitle fixture (Android 11, MKV narrow lane)

`synthetic-cue-v1.mkv` is a 66-second, 320×180 H.264 test pattern with two
colour fiducials, silent mono AAC, and one English SubRip cue, `Atlas593`,
from 27 to 48 seconds. It is separate from the existing track fixtures.
`tv-ci-cue.py` checks the fixed byte count and SHA-256 before opening the
owned loopback route. The fixed player must show no cue pixels before and
after the interval, and text-shaped pixels during it. Guest screenshots
are examined in memory, immediately recycled, and never emitted or saved.
The receipt witnesses a visible overlay from the synthetic cue; it is not
an OCR transcription or a sound test.

The fixture was generated locally with FFmpeg using `color=c=0x182C57:s=320x180:r=6`,
green `drawbox=x=32:y=24:w=48:h=18:color=0x24994E:t=fill`, red
`drawbox=x=240:y=24:w=48:h=18:color=0xC04D2A:t=fill`, and
`anullsrc=r=44100:cl=mono`. Mapped video/audio/the generated SRT with
`-c:v libx264 -pix_fmt yuv420p -threads:v 1 -g 12 -c:a aac -b:a 24k -c:s srt
-map_metadata -1 -metadata:s:a:0 language=eng -metadata:s:s:0 language=eng
-disposition:s:0 default -t 66 -fflags +bitexact -flags:v +bitexact -flags:a +bitexact`.
Do not replace the pinned bytes without rechecking timeline, stream types,
and the three local decode controls.
