# Run 46688258707: exact four-consumer disc-menu annotation contract

Baseline `14f7f3efc5e11c90590a213b11bbc299b896b425`, direct parent/receipt Trigger `4438a5db8d2c1f5067bc37a65dc77cab9100b074`. Candidate 142788168965 failure, receipt 142821613579 success. No candidate artifacts; no new CI requested or run for this source batch.

## Actual source and runner evidence

Raw candidate log L10106 records the actual five-member nested ZIP pair with only androidx/media3/common/annotations.xml changed, four before/after anchors, and lexical_projection_equal=true. SHA-256 before 14233a3ca848ee82e44876a37fe93fcbdab5ffafac034d8dba70b785119e7458, after c8b588614003a73bcc53b5bb83f728c6533ae4fb945aa5f8147e192653a8f51d. XML lengths 266824 -> 267068, before SHA-256 2cec7ad9c05ccfcaa4f862b1b35a83a323228b2d222c1582279fbfa5d572935f, after d6c1d68e25160d594526e01160b87eba8129ef6fd585adbd24c3187f3f6e4e26.

All four consumers in the actual log are androidx.annotation.IntDef, val name=value:
- androidx.media3.common.Player.Event
- androidx.media3.common.Player.Events boolean contains(int) 0
- androidx.media3.common.Player.Events boolean containsAny(int...) 0
- androidx.media3.common.Player.Events int get(int)

Re-read fixed FongMi/media 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d Player.java and recomputed its Git blob 68cef5bf4661a43a1b3a710294d674c56c98b61a. Replayed the four exact common-rows.json edits, recomputed 7279c0929b484ddbdba277c96563d989e3f050f6 and checked Event values expand exactly 33 -> 34 by appending EVENT_DISC_MENU_STATE_CHANGED=33. L10127-28: the existing three-method-only gate rejects the typedef itself and rolls back the otherwise constructed menu AAR. Actual runner ZIP bytes are unavailable here; no claim of new AGP adoption.

The sole production contract change adds the exact typedef, requires all four consumers and removes the unobserved int[] identity alias. Before/after source and ZIP hashes, independent lexical projection, nested member equality, fixed class inventory and rollback remain unchanged. No AAR is edited. All other production changes are exact recursive Git blob pin substitutions.

## Local verification in this source batch

- Replayed the 51-test independent synthetic XML/ZIP handoff suite against annotations.py blob f53ad2e11ef7966bca72208c089660ce1fa30db3: 51 passed, 0 failures. The original implementation rejects the real four-consumer fixture and the mutation test detects the obsolete whitelist.
- The existing adoption test annotation section was run from its exact source prefix, updated to an independent four-consumer list and independent expected byte projection: PASS_MENU_ANNOTATION_FIXTURES 4 18 NO_ACTUAL_AGP_AAR. The unchanged shared-host JVM harness was not rerun.
- The complete existing evidence test candidate blob 9bd3cdd235c7190010d648524ccea4324eea39b9 ran 14 fixture checks, including each of four missing consumers, wrong annotation/value identity, unknown/extra consumers, exact array alias rejection, lexical and ZIP member drift. PASS_MENU_ANNOTATION_EVIDENCE_FIXTURES 14 NO_ACTUAL_AGP_AAR.
- All original changed-file Git blobs were checked against actual fetched bytes. Every pin-only replacement was reversed and compared to its original bytes; fixed source references now point to these exact updated blobs.

| File | Before | After |
| --- | --- | --- |
| migration/mpv-disc-menu-state/annotations.py | 9a748fbe049a24ce6a8e1c342bc7b8ef592042a3 | f53ad2e11ef7966bca72208c089660ce1fa30db3 |
| migration/adopt-mpv-disc-menu-state.py | 87f86b9fdc2620b15e300a12c616fa43c1adb727 | 60efdd1ed3393d015300ebfe2c3374d7b8942c97 |
| migration/build-full-candidate.py | e1082b5778ba425a8dab4445a1e5f8aa6e2470f9 | aec5ee671507f4530a745643f11a8d06ac3a4b9b |
| migration/build-native-consumers.py | 88072410cb8c06466e04ac0c4adb367a77cd09d2 | 7ff37a6c5eba204415a46eb548708d95fa800619 |
| migration/build-native-producer.py | cee13fa846343da6fd1a7c45502149c697d76d00 | a8afa503950c347f3f4bfec91fddfb23f30cb6bc |
| migration/native-source-transport.py | b7c7068ae2bdf102670fcd0f6a0aeda37b6c24a8 | 72a75744e0476b15e5098071db0260cfa5c34cfd |
| migration/build-libraries.py | 8ff9281f933a6098ac3fe9c94af26b4eef67e7e0 | 882dfd41ba2aee9ed7bd5d5ab91680d7793470bd |
| tests/test_menu_annotation_adoption.py | d7f8df9cd806a52448794ec295fa668151d7ad48 | 9c4898fb32bd5a37758501809f4334202d5858ad |
| tests/test_menu_annotation_evidence.py | f6d0ec5e8c0db75835d6ceedf6d989c0312debb4 | 9bd3cdd235c7190010d648524ccea4324eea39b9 |

## Remaining host and native acceptance

The same actual run passed the existing libass View JUnit (L8461) and APT preparation; do not redo or infer later outcomes. Actual Javac for both release flavors reported 26 each, 104 visible with repeated diagnostics and 28 unique coordinates, no bounded truncation. Classification (source-relative to app/src/{main,leanback,mobile}/java/com/fongmi/android/tv):
- 12 DiscMenuController missing symbols (PlayerManager.java:12,190; player/engine/PlayerEngine.java:6,27; player/exo/ExoPlayerEngine.java:10,189; player/mpv/MpvPlayerEngine.java:7,147; ui/activity/PlaybackActivity.java:31,132,212,221), plus PlaybackActivity.java:221 missing package. PlayerManager path is player/PlayerManager.java.
- 8 DiscMenuState missing symbols (player/PlayerManager.java:13; ui/activity/PlaybackActivity.java:32,137,471; leanback VideoActivity.java:23,1521; mobile VideoActivity.java:34,1531). The prior menu AAR rollback is established; do not deduct these without new actual compile.
- 3 ISO package/controller diagnostics (model/ModuleViewModel.java:20; player/exo/ExoPlayerEngine.java:26,54). HOST_EXO_HDMV_TRANSPORT_ADOPTION did not run because menu adoption was incomplete. Its ordinary-media path remains subject to existing real prerequisites; no BD-J or content-protection implementation.
- 4 protection-related missing symbols remain excluded from this work (player/engine/PlayerEngineFactory.java:7,8; player/exo/ExoMediaSourceFactory.java:6; player/media/MediaItemFactory.java:11). No replacement, stub, removal or authorization bypass.

Static review: the fixed TV app model and buildSrc AbiApkPackaging, MpvNativeLibraries, VerifyMpvNativeTask retain two device flavors and two ABI splits, runtime-library exclusions, shared C++ library identity/duplicate checks in the paired AAR input, and the native merge dependency. The existing unsigned host projection runs actual separate Leanback/Mobile release Javac and assemble tasks; the existing final four APK gates check exact names/identity/ABI, duplicate archive names, uncompressed native entries, ELF class/machine/PT_LOAD alignment, zipalign -c -P 16, critical library bytes and absence of signing. No new concrete packaging fault established; no gate relaxed and no guessed Gradle, JNI, manifest or ProGuard patch. Full static resource/dependency audit and real four-APK assembly remain unverified. Runner budgets and cleanup remain unchanged; the 629-second compile window and prior real failure are not proof of a successful later build.

Existing TLS trust regression actual log: 95 Java assertions and 6 rejected mutants, not native/network/device proof. No certificate strategy, keys, signing, publishing, frozen YAML, main, .ac-trigger, Tag, Release or other repository changes.

Next ordinary full run after explicit authorization: real menu AAR adoption and downstream ordinary-media adoption, both actual host Javac tasks, then existing four unsigned APK gates if all mandatory prerequisites close. Protected dependencies remain unresolved/out of scope. No overall green or final TV APK claimed.
