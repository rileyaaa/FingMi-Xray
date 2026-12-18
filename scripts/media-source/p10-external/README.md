# P10: Android 11 TV external playback and same-episode return

Isolated test sidecar, not an active Actions lane or a product change. It sends no data outside a throwaway loopback emulator and emits at most one finite small result; no screenshot, UI tree, URL, timestamps, or input data are recorded.

## User path

1. In fresh stock 593 TV playback, load the fixed synthetic episode through the existing TV catalog. Require the complete exact MP4 response after Select, same episode MediaSession, actual position, ABI/package and lifecycle.
2. Open the actual fullscreen remote control strip, choose the player chip, and choose **Other** in the real TV engine dialog. Only send a single activation at verified focus; every directional step has two stable owned readbacks before the next key. Seek ordering is not inferred from labels alone.
3. On the actual Android chooser, require both explicitly named *own* targets before any selection. Cancel with one Back and prove it did not launch the helper. On subsequent visits, select only **Atlas P10 fixture player**. The other target is inert; it exists to prevent Android auto-launching a sole choice. Never select other installed apps. If the emulator groups or hides these labels, reports a different chooser, or cannot produce a trustworthy UI snapshot, stop as unwitnessed; never fall back to launching by component or touching another app.
4. The companion verifies ordinary ACTION_VIEW, original TV calling package, fixed loopback URI shape, exact synthetic title, empty headers, and result request. It **never** dereferences the supplied URI or accepts private data. It opens a silent embedded copy of the same pinned H.264 film using standard VideoView, with no permissions. Controls become actionable only when its real local play clock advances.
5. Test four fresh journeys on the exact original episode/process/window/session: chooser cancel, RESULT_OK with **no** position, explicit **integer 0**, explicit **long 6200 ms**. Read independently published playing positions bracketing the return with the guest clock and require a new increasing publication. Zero and nonzero bands are disjoint, and neither absence nor cancellation may rewind. Unknown or stopped session, stale publication, or wrong title does not satisfy the case.
6. Use normal Back to the same episode detail and then to TV home/catalog; verify the session stopped/released. Uninstall the helper, check it is gone and check ADB reverse state returned to its original mapping. XML snapshots stay in uniquely named disposable guest scratch files and are removed in a finally block.

Android 11 primary AOSP sources `android-11.0.0_r48`: ChooserActivity `796a557f…` may auto-launch a single target; ResolverListController `2b59907c…` groups by component; ChooserListAdapter `57006680…` exposes activity sublabels, not just the shared application title. DisplayResolveInfo `fe0e7d01…` adds `FLAG_ACTIVITY_FORWARD_RESULT`; ActivityStarter `54ad4aca…` forwards to the original result owner. These facts support the design; actual labels, forwarded caller, D-pad behaviour and stock Android lifecycle remain Android NOT RUN.

## Compile and hand off

`build.py --host-reference-only --java <resolved JDK java> --android-jar <local Android framework reference>` checks Java without making an APK. The separate **unsigned-only** entry, to be used at the future reviewed job boundary, requires the exact existing pinned Android platform, currently the repository's Android 37.0 compiler SDK, and existing 37.0.0 build tools. Runtime remains emulator API 30:

```sh
python3 -I -B scripts/media-source/p10-external/build.py \
  --java "$JAVA_HOME/bin/java" \
  --android-jar "$ANDROID_HOME/platforms/android-37.0/android.jar" \
  --build-tools "$ANDROID_HOME/build-tools/37.0.0" \
  --output "$RUNNER_TEMP/p10-fixture-unsigned.apk"
```

This contained source has an unsigned build entry only; it cannot sign, install, boot Android, publish, or select a case. If authorized and owned by a later test run, the existing disposable signing/provenance pipeline verifies the final test-only helper bytes, package, empty permission set, ordinary SDK and its exact TV target. The production APK remains separately attested by the regular TV stage. Bind the independent `run(tv, vod, proof, controls, scope, helper, emit, *, deadline)` to these attested stock/companion SHA-256 values for the single isolated ARM64 case with verified Android11 x86_64 translation; require at least 205 s of remaining per-case room, with hard 280 s sidecar ceiling. The TV APK stays bit-for-bit unchanged for the test. When the exact isolated external-search scope is active, the existing test signer retains the companion under the same staged pair and cleans the owned work on normal or early termination. This local sidecar adds no trigger. Do not force a broader lane or share an emulator with other concurrent use. Failures are bounded P10 codes or missing environment witnesses. No general acceptance row is updated from host evidence.

Locally, `test-p10.py scripts/media-source` uses the real MediaSession and VOD episode parsers, Java result code and a fake Android driver; negative controls include wrong or shadowed chooser, unprepared substitute, invalid recovery, stale/wrong PID/MediaSession/episode, and cleanup on failed recovery. `test-p10-media.py scripts/media-source` independently decodes the authored MP4 at four positions with actual FFmpeg and validates the exact VOD body route over localhost. Only the two authored byte-pinned assets are accepted. No files from any user or external player included.
