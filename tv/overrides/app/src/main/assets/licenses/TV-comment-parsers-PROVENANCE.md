# TV comment parser provenance

The QQ, MGTV and Youku parsers, Parser and Fetcher interfaces derive from the Apache-2.0 licensed source snapshot [bkhq/tvbox d54e381](https://github.com/bkhq/tvbox/tree/d54e38183fae27c8abbe8128903865b92cd54652/backup/media/libraries/ui_danmaku/src/main/java/androidx/media3/ui/danmaku). Original notices remain in each derived file; the license is included in TV assets. This public backup is a source reference, not a claim of an official 598 binary or of authorship verification beyond the published notices.

TV changes: finite timestamps, 8MiB input / 100000-row / 64-level JSON limits, cancellation checks, malformed-row isolation, bounded source gradients. IQIYI's nonencrypted comment protobuf field schema was checked against that snapshot; its bounded reader is new TV code. Bili uses the existing TV XML implementation, with external entity rejection and positioned-text normalization. These parse comments only, not protected video.

No provider is contacted by host tests. The parser contract uses the actual source and JSON-java tag 20250517, immutable commit 24fafcffebf2f217fe7aa2d60438019893a0a509; every downloaded source is checked against its recorded Git blob ID and size. JSON-java is a host-only test dependency, not shipped in the APK. Android's org.json compatibility remains subject to real Android tests.

Segmented loading is wired to the activity's explicit playback HTTP owner. It owns a separate cancellation dispatcher, checks request generation on publication, retains a bounded seek window and never falls back to a direct default HTTP client. Provider availability and runtime behavior are **not yet verified**.
