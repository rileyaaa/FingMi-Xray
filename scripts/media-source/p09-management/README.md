# TV P09: top comments and its row limit

Test-only sidecar; no self-trigger, release, permissions, product changes or alternate playback provider.
Product comparison uses the exact TV source at febe01d6. The old Android 11 #50350139634
cross-episode late document test (5/5) is not repeated or extended by this case.

## Real user contract

Video fullscreen MENU only when the strip is stably hidden -> actual Danmaku control ->
actual Select danmaku window -> Settings gear -> Density / Display. On Leanback,
SettingPanelViews.bindTabs selects the panel on actual tab focus. Material Components
1.14.0 BaseSlider (ade35e4e...) handles one focused right/left step without Enter.
DanmakuSettingPanel.setupSlider only saves user changes; setupSwitch saves actual
checked changes. The selected document belongs to current playback; the two knobs
are normal **global** preferences. No claim that the app supports per-title density,
global master on/off, all comment types, or restores across process/device replacement.
The Display switch in this case controls **fixed top comments**. The bottom row
is an independent positive control while top is OFF, not a blank-screen inference.

Each authored burst contains three individually expiring five-second comment
occurrences, without changing the player's configured duration. A frame must
still be inside seconds 1–3 of an exact occurrence; adjacent occurrences
cannot pair. That gives a second bounded choice when two-second polling lands
late in the first. The affirmative picture, clock and window gates are
unchanged. During a failure, finite diagnostic categories can distinguish
wrong surfaces, frame clock, outline or timing, without publishing a frame.

Two affirmative images must now come from a single read-only UiAutomation
invocation. The same foreground window/root and exact anchored geometry
must remain unchanged before, during and after both shutters. Intermediate
pictures are released at once; the helper sends only the same fixed picture
type, embedded second and bounded elapsed-time numbers privately to the test.
The host correlates both shutters independently with the same active stock
MediaSession and outer guest time, and still requires two distinct advancing
images in the same occurrence. No changed seek, timing tolerance, scoring rule,
public data or permissions.
For comment-bearing stages the existing independent playback publication now
aims the first shutter at a bounded window 1.15–1.75 seconds into one authored
occurrence. No stock setting, seek or input changes. Both elapsed bounds travel
as decimal-only internal arguments; the helper refuses a late slot instead of
taking an unlabelled exposure. The host checks the reported first shutter and
occurrence against the planned slot as well as all original evidence. Clear
still uses the original bounded read. Failure logs only fixed buckets for no
slot, missed slot, wrong kind, expired occurrence, clock or nonadvancing frame.
The 28s polling ceiling for a comment-bearing stage accommodates a 24s authored
cycle; the original global deadlines and cleanup reservation remain unchanged.

Normal sequence, with fresh synthetic config and default prefs:
1. Exact episode, fresh lookup/XML and complete MP4; real clear interval, then 3 top
   bands plus an independently colored bottom band with advancing embedded frame clock.
2. Set Max top rows Auto -> 1 with one ordinary Right on the witnessed slider.
   On the original episode and native window, see 1 upper plus bottom.
3. Toggle top OFF with one normal Center, see only bottom, exit through detail to
   the ordinary catalog and positively prove both session and playback service release.
4. Select the exact same catalogue card and episode via the retained catalog.
   Require the same PID, a different VideoActivity window, a new detail and
   full same-episode MP4, a second per-round XML URL with the same authored content,
   check the Display state and see only bottom. A cached old request is not proof.
5. Turn top ON and read the still-saved row limit of 1; independently see one upper
   band and the bottom control.
6. Restore max rows to Auto with one ordinary Left, see 3 plus bottom again,
   Back through detail and confirm session AND service removed.

Each screen input is bound to two read-only snapshots plus a last stability/owner
check. Same stock app verified in the disposable A01 gate. Dialog transitions can
change WMS token only along the observed owner chain, with same PID and unique
actual structure; no tap, fallback dialog, raw tree or screenshot attachment.
The game's synthetic labels are ASCII-only server data. Android only returns a fixed
envelope of role IDs/positions/state for controls, and a fixed enum plus 0–187
clock seconds for the film. Keep both internal to the isolated test; artifacts
only carry finite stage names. Each optical stage needs two actually advancing
anchored frames against same-episode, same-record Android media/uptime brackets.
Partial transport, color patches outside actual lanes, missing bottom control,
title-only publication, stale frame, or reshown controls cannot satisfy evidence.

## Optional integration into the existing Android TV runner (not armed)

- Retain one authorized, nonoverlapping Hosted API30 ARM64 translated stock run,
  scoped to **P09_COMMENT_MANAGEMENT**. No edits to current marker/workflow/general
  runner, no second run or trigger, no pack/upload/diagnostic for other variants.
  Caller must assign a future unused receipt version and only admit this case
  after real A01 stock SHA/ABI/package checks; explicit version and hash required.
- On the existing package-only job, build original stock and WholeProof as before.
  Call companion.build(gate,sdk,...,deadline=...) in that same job from the existing
  private owner directory. It uses the already pinned SDK37/Build Tools and JBR,
  Java17/D8/aapt2/zipalign, no fetches. Its *separate* signed cap is 64KiB, original
  WholeProof cap unchanged. Companion is a single unique self-target instrumentation
  with no permission, app components, exported receiver, native library or assets.
  Inside the **existing temporary test key lifetime** only, stage the extra
  v2-only signed file next to the owned scope (do not alter the original pair).
  Verify with companion.sealed(gate,signed,cert,payload_pin) and attest signed SHA
  and owner for this job/attempt. No stable key, persist or upload. Verify manifest
  and both archive member bytes, not just names. This candidate never signs anything.
- Inside the existing private loopback run, start the exact-ABI, SHA-attested
  stock and existing WholeProof. Keep its VOD_DETAIL/OWNED_FULLSCREEN only. Pass
  companion.with_helper(...) as a context for only P09_MGMT_UI/P09_MGMT_PIXEL;
  it refuses a preexisting/corrupt/foreign companion, compares installed bytes
  and unique self-target; only removes the exact own install. Caller cleans the
  original signed package, key and work at all exits. Do not add entitlement.
- Run case.entry(tv,vod,proof,codec,controls,signal,settings,storage,v06,
  version=...,apk_sha=...,mkv=...,deadline=...,emit=...). Modules are unchanged
  tv-ci-vod.py, tv-ci-media-proof.py, tv-ci-vod-codec.py, tv-ci-comment-settings.py,
  tv-ci-source-storage.py and v06-profile/profile-journey.py. Supply existing
  checked synthetic MKV bytes as the legacy fixture constructor requires; that
  file is **not served** or an extra measurement. Only the generated P09 MP4
  and round-bound XML are served, no other episode path. Pending work can save
  the current fixed phases; only the caller closes the case VERIFIED if all six
  phases and existing outer cleanup succeed. No raw packets in receipt.
- At entry require >=724s left of the untouched <=1120s deadline (650s active +
  74s cleanup). Companion packaging needs a separate >=82s from the existing
  package stage; installation/status readback within the existing runner guard.
  Each bounded read/action is refused if deadline passed. The movie is 192s per
  view; near EOF cases can go NOT_RUN/NOT_PROVEN rather than retry or extend.
  This budget is a host safety bound, not yet empirically timed on an AVD.
- Local host lacks the pinned SDK37 Android jar + Build Tools 37; no download,
  signing, Android use or CI triggered. Actual release-sized DEX/manifest, exact
  helper registration on ART, three real focus transitions, same-episode Android
  pacing/optical results and actual setting persistence remain NOT_RUN. JVM and
  FFmpeg prove individual predicates, not Android. No app change is proposed.

## Local replay

From scripts/media-source/p09-management, using only a private, pinned source
projection and existing 593 tester:

  python3 -I -B -Werror test-source-contract.py ENV_PRIVATE_REF
  python3 -I -B -Werror test-optics-http.py PATH_TO_EXACT_tv-ci-vod.py
  python3 -I -B -Werror test-remote-case.py
  python3 -I -B -Werror test-companion.py

The source test verifies Git blobs itself. The companion can be syntax-compiled
using an existing public Android API reference; that does not certify API30
behavior or package size. No test executes a native component or unrelated app.

## The single Hosted integration

Scope `tv-comment-management`, receipt v71, attempt 1, ARM64 only. Keep the
existing trigger, isolated emulator unit, ephemeral run key and JSON artifact.
The host can use the existing stock package path and one exact synthetic sealed
132,458-byte MP4; it does not install FFmpeg or download a test asset. The three
locally signed APKs (stock, original WholeProof, small read-only P09 companion)
are scoped to the same job and never uploaded. A failed Android cleanup cannot
produce the final phase. Build/cold-SDK failure remains NOT_RUN.

Start only with 981 seconds in the existing test budget: 137 setup, 724 for
the stock case (650 active, 74 internal reserve), 120 outside the case for
the three APKs and an owned reverse cleanup. The runner/job timeouts do not
increase. No raw accessibility text, leaf paths, screenshots, Android logs or
user media can enter the single receipt. Package rehearsal is host-only:

```sh
python3 -I -B scripts/media-source/p09-management/hosted.py preflight
python3 -I -B scripts/media-source/p09-management/test-hosted.py
```
