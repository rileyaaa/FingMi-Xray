# Full 46676778148: libass view fixed input and disc menu annotation evidence

Baseline afa02f7290c69c0d64a4ae4a5676e28f6fd9298a; direct parent and receipt Trigger ce323f83ae0ee0b8488465783a7f92974229d8a2. Candidate 142746725864 failure; receipt 142775607470 success; artifact count 0. No new CI authorized.

## Actual results

- L3500–3521: Mesa actual loaded package provenance and software rendering lane pass. L3988–3989 and L4101–4102: both signed index updates succeeded on attempt 1; L4018: Linux libass native consumer pass. No change to APT.
- L8363–8366: real libass View AAR replay/adoption pass. L8373–8381: its Android JUnit entry failed before JUnit, at fixed input migration/adopt-host-ui.py: expected 858e545b43dba470762693751cb711ec52ad8f93, actual 0230abad50a00203561f29ce8cacc7e30c024461. Independently recomputed both Git blob identities from actual fetched UTF-8 bytes. The 33035-byte new file equals the old file with exactly three previously reviewed helper pin substitutions, nothing else. Restore the exact new pin, retain fixed() and the test/model checks.
- Checked all 127 migration Python files, 73 migration JSON files, and 14 test/entry/config/lock files at the baseline. Among the 19 old APT-batch identities the sole stale executable reference found is the libass View pin. Historical entries in UPSTREAM.lock.json (latest_libass_font_batch and native_media_candidate evidence) retain their original identities; inspected lock-consuming build/import entry points use other fixed manifest/host/upstream keys. Do not rewrite prior evidence. The pin chain for this batch is updated through menu helper, full, native consumers, producer, transport and libraries.

## Menu: independently verified source, actual ZIP bytes unavailable

L10016–10018: independent real lib-common class replay/inventory (415 to 419 classes, 4 expected additions, 17 changed, no unexpected classes). L10017 old AAR SHA256 95d9adc9d5bbc0d3e4eaa9364be6f8234432e25770016b9ed783b905073a1d20; new e74dd894ba97c039eb5f85d0a32f3626a391e3fdca2a54b1f0e8eba29fd78d8c.
L10041: sole non-class delta annotations.zip: 14233a3ca848ee82e44876a37fe93fcbdab5ffafac034d8dba70b785119e7458 -> c8b588614003a73bcc53b5bb83f728c6533ae4fb945aa5f8147e192653a8f51d, same as run 46642117974.
L10042–10063: rollback; review's exact source and ZIP hash and snapshot checks reached project_xml; line 122 rejects unexpected Event annotation consumer. The outer AAR/member observations do not identify the actual inner XML consumer or annotation identity. Runner-local AAR bytes are unavailable; no uploaded artifacts. Do not claim inspection of the nested XML.

Independently read fixed public FongMi/media 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d Player.java. Recomputed Git blob 68cef5bf4661a43a1b3a710294d674c56c98b61a; applied the four exact fixed common-rows edits and recomputed 7279c0929b484ddbdba277c96563d989e3f050f6. Both sources have identical @Event use sites at lines 206 (contains parameter), 216 (containsAny varargs), 245 (get return), and Event expands 33 -> 34 values by appending EVENT_DISC_MENU_STATE_CHANGED=33. This proves source scope, not AGP XML spelling.

Keep ITEMS, project_xml, verify_nested, fixed source/ZIP identities, strict payload delta and rollback unchanged. Add bounded read-only report_nested inside review AFTER fixed source/ZIP and snapshot checks, BEFORE strict verification: changed nested member paths and exact sizes/digests; original/candidate matching source Event value consumer item, annotation type, value attribute name and digest; exact lexical anchor counts and lexical projection equality. It reports only source-derived matching values and never changes acceptance or supplies expected payload. Any unknown consumer stays rejected. This enables a subsequent ordinary run to supply the missing actual inner evidence without a separate probe or raw upload. No new allowlist and no claim that menu adoption now passes.

Local syntax check and exact fixture test passed. Tested blobs: annotations.py 9a748fbe049a24ce6a8e1c342bc7b8ef592042a3, test_menu_annotation_evidence.py f6d0ec5e8c0db75835d6ceedf6d989c0312debb4.

    PASS known-consumers unchanged gate
    PASS unexpected-consumer visible but rejected
    PASS unexpected-annotation visible but rejected
    PASS unrelated-member visible but rejected
    PASS lexical-drift visible but rejected
    PASS stale-candidate visible but rejected
    PASS DTD rejected
    PASS_MENU_ANNOTATION_EVIDENCE_FIXTURES 7 NO_ACTUAL_AGP_AAR

The original acceptance regression file is unchanged, not rerun in this batch. No actual Android/AGP/AAR re-execution.

## Remaining actual host diagnostics

L10064–10065: EXO_HDMV_TRANSPORT_ADOPTION not run; HOST_ACTUAL_COMPILE diagnostic only with three unclosed prerequisites. L10142 and L10279 each 26 errors. L103xx HOST_JAVAC_SUMMARY: 104 visible, 28 unique/emitted, reported counts [26,26,26,26] including repeated output; two actual flavor tasks. Grouped exact source paths below (relative to app/src/{main,leanback,mobile}/java/com/fongmi/android/tv):

- 12 unique DiscMenuController missing-symbol: player/PlayerManager.java 12,190; player/engine/PlayerEngine.java 6,27; player/exo/ExoPlayerEngine.java 10,189; player/mpv/MpvPlayerEngine.java 7,147; ui/activity/PlaybackActivity.java 31,132,212,221. One missing-package DiscMenuController at PlaybackActivity.java:221.
- 8 unique DiscMenuState missing-symbol: main PlayerManager.java:13, PlaybackActivity.java:32,137,471; leanback VideoActivity.java:23,1521; mobile VideoActivity.java:34,1531. Menu common AAR rollback is an established upstream failure; do not pre-deduct any diagnostics.
- 3 unique ISO namespace/controller diagnostics: model/ModuleViewModel.java:20 (BdjRuntime import); player/exo/ExoPlayerEngine.java:26 (IsoNavigationPlayerController import), :54 (missing class). Ordinary navigation remains unresolved; upstream BD-J/protected functionality not implemented or changed.
- 4 protection-related missing-symbol diagnostics remain outside scope: player/engine/PlayerEngineFactory.java:7 (CmgConfiguration), :8 (MpvDrmSupport), player/exo/ExoMediaSourceFactory.java:6 and player/media/MediaItemFactory.java:11 (LocalClearKeyLicense). No stubs or bypass.

L10341–10343: host actual compile failed and final unsigned host APK not run. L10519/L10521: both Node AAR ABI gates passed; not APK/device/distribution evidence. No host APK or complete ABI/ELF/16 KiB result from this run.

No .ac-trigger change, no YAML/main/signing/release/Tag/Portable changes; no change to media protection code. Next review needs actual ordinary menu nested member/consumer evidence, real libass-view JUnit, downstream menu and HDMV adoption, both host javacs and any subsequent unsigned APK gates.
