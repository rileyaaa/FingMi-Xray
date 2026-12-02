# 46802824671 Android compiler reconciliation (2026-12-02)

Fixed input head: `506c1ec19c61d61c02be0d2207f2ca468083d722`.
Original trigger: `1edfa93db1d2796e73d25cdd156ad8a069b8599d`.
[Original run 46802824671, job 143193326199](https://github.com/rileyaaa/FingMi-Xray/actions/runs/46802824671/job/143193326199).
The candidate job failed; receipt job 143214512786 succeeded. The original
HOST_JAVAC_SUMMARY (L10602) is visible=112, unique=28, emitted=28,
javac_reported_counts=[28,28,28,28], both LeanbackRelease and MobileRelease,
not truncated, and explicitly does not infer complete API closure.
The last actual AAR/host build remains this run. Source projection is NOT
a successful Android compile, nor a subtraction from the observed 28.

## All 28 diagnostic records

Paths below are relative to app/src/main/java/com/fongmi/android/tv.
S = a real source candidate exists, actual new AAR and host Javac not run.
O = an open production provider, not a missing-symbol stub.
P = partial source candidate; additional chained call is still open.

| Job line | Actual host source | Required call | Candidate or open provider |
| --- | --- | --- | --- |
| 10574 | App.java:105 | MpvLibrary.setLibraryLoader(BooleanSupplier) | S, mpv-disc-menu-state/ordinary-api-rows.json; calls verified host loader without alternate unverified library |
| 10575 | player/exo/ExoMediaSourceFactory.java:307 | MatroskaExtractor.FLAG_DEFER_SEEK_FOR_CUES | S, private-media-drm.py, fixed public ordinary Cues behavior; no fake flag |
| 10576 | player/exo/ExoPlayerEngine.java:300 | ExoPlayer.seekToPreloadedMediaItem(int,long) | S, private-media-drm.py, command-available public seekTo(index,position) |
| 10577 | player/exo/ExoPlayerSession.java:138 | DefaultPreloadManager.setDolbyVisionOutputPolicy(int) | O, runtime renderer capabilities and preload policy |
| 10578 | player/exo/ExoPlayerSession.java:139 | ExoPlayer.setDolbyVisionOutputPolicy(int) | O, runtime video renderer/decoder selection and output change |
| 10579 | player/exo/ExoPlayerSession.java:145 | DefaultPreloadManager.setAudioPassthroughEnabled(boolean) | O, actual preload audio capabilities |
| 10580 | player/exo/ExoPlayerSession.java:146 | ExoPlayer.setAudioPassthroughEnabled(boolean) | O, actual sink and renderer reconfiguration |
| 10581 | player/exo/ExoPlayerSession.java:280 | onPreloadPaused override | S, 39f owned Exo preload projection |
| 10582 | player/exo/ExoPlayerSession.java:312 | period-local resolveParametersForSelection override | S, 39f Exo selector projection |
| 10583 | player/exo/ExoUtil.java:111 | ExoRenderersFactory.setEnableSurfaceControlFrameRetention(boolean) | O, actual surface retention implementation absent |
| 10584 | player/exo/ExoUtil.java:113 | ExoRenderersFactory.setAudioPassthroughEnabled(boolean) | O, host custom buildAudioSink overrides base factory |
| 10585 | player/mpv/MpvPlayerEffect.java:29 | MpvPlayer.setAudioFilterListener(MpvAudioFilterCompletion.Listener) | S, mpv-audio-completion/player-row.json; native command completion, not PCM proof |
| 10586 | player/mpv/MpvPlayerEngine.java:108 | MpvPlayer.setDolbyVisionOutputPolicy(int): ListenableFuture<Boolean> | S, dovi-java-rows.json + dovi-native-row.json in this batch; actual native chain reinitialization receipt |
| 10587 | player/mpv/MpvPlayerEngine.java:115 | MpvPlayer.setAudioPassthroughEnabled(boolean): ListenableFuture<Void> | O, runtime audio-spdif capabilities, real AO transition, mutable filter policy |
| 10588 | player/mpv/MpvScriptSession.java:53 | MpvPlayer.setLogListener(int, listener) | S, mpv-log-provider/rows.json, native log observer delivery |
| 10589 | player/mpv/MpvScriptSession.java:83 | MpvPlayer.setLogListener(int,null) | S, same source; unregister/clear |
| 10590 | player/mpv/MpvScriptSession.java:120 | MpvPlayer.setStartupScripts(List<File>): boolean | O, owned startup client lifecycle including confirmed prior client exit |
| 10591 | player/mpv/MpvScriptSession.java:164 | MpvPlayer.loadScript(String, callback) | S, mpv-script-owner/player-row.json, actual 64-bit native client ID |
| 10592 | player/mpv/MpvScriptSession.java:201 | MpvPlayer.getScriptData(String): String | S, mpv-font-script-data/player-row.json, native JSON user-data |
| 10593 | player/mpv/MpvScriptSession.java:214 | MpvPlayer.getInputBindings(): String | S, same projection, native input bindings |
| 10594 | player/mpv/MpvScriptSession.java:262 | MpvPlayer.unloadScript(long) | S, mpv-script-owner with host session-token adoption |
| 10595 | player/mpv/MpvScriptSession.java:270 | MpvPlayer.unloadScript(long) | S, same provider, queue acceptance not exit proof |
| 10596 | player/mpv/MpvScriptSession.java:307 | MpvPlayer.getScriptData(String) | S, native JSON |
| 10597 | player/mpv/MpvScriptSession.java:333 | MpvPlayer.runScriptBinding(String) | S, mpv-log-provider/rows.json, actual native binding command |
| 10598 | player/mpv/MpvUtil.java:154 | MpvPlayerConfig.Builder.setDataSourceFactory(DataSource.Factory) | O, ordinary Java DataSource/HTTP/cache bridge; subsequent setDefaultFontDirectories has 39e candidate |
| 10599 | player/mpv/MpvUtil.java:205 | MpvSubtitleOptions.Builder.setFontFamily(String) | P, 39e family exists; chained setFontFile(SubtitleFontFile) exact file/face still open |
| 10600 | ui/activity/PlaybackActivity.java:1000 | PlayerSeekView.setDurationSupplier(LongSupplier) | S, ordinary-api-rows.json, actual duration path |
| 10601 | ui/dialog/VideoSettingPanel.java:146 | MpvPlayer.getPendingDolbyVisionOutputPolicy(): Integer | S, this batch, real outstanding owned DV request |

18 source-candidate records, nine open records and one partial record.
The nine open records are six Exo runtime/factory calls and MPV audio,
startup and general I/O. The partial font record also has a known latent
file/face call. No count of fixed real Javac errors is claimed.

## Fixed provider evidence and remaining boundary

* FongMi/media commit 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d:
  DefaultRenderersFactory.java 180705bee56a3d8b3ba0c983f20626ce034287d4,
  MediaCodecVideoRenderer.java 1243860787935d7ce47ab68df3137f2e588e00f2
  (policy in constructed renderer), AudioTrackAudioOutputProvider.java
  77d9af183a5c376ae86e28ed7901b869dcadae0c (actual encoded configure and
  passthrough support). ExoUtil.java in fixed TV d3a0b84b24cf6628d72a4dbc2be453875b005536
  is blob 3854f2c178a2a0c73af4a258543ccb3950de7da9; its custom audio sink
  bypasses a base-factory-only change. A setter must reach playback and
  preload renderer/sink and invalidate relevant capability/track selection.
  Surface retention requires actual surface/renderer lifetime, not a flag.
  Public main/release checked do not supply these missing methods. No
  unsupported replacement API or default return is admitted.
* MPV fixed f964d1495355d5c6626df3de1d3eeb90ddee2aba, player/command.c
  9eab98a5df85789f0b4934b13fe315c38b1ece36 L9181-L9186:
  UPDATE_AD uninitializes/reinitializes audio chain, audio-spdif also
  uninitializes AO. AUDIO_RECONFIG alone does not distinguish teardown
  from successful output. Need real negotiated AO observation and
  mutable effect policy, not merely ACK or requested option readback.
* Startup: fixed TV MpvScriptSession constructor/reloadStartupScripts
  produces generation-specific Lua wrappers. Fixed core player/scripting.c
  at the fixed core revision:
  load-script supplies owned client ID, unload-script sends shutdown, and
  automatic mp_load_scripts discards IDs. mp_client_id_exists in fixed
  player/client.c is a locked actual existence test. Need initial-start
  semantics and owned replacement after confirmed old exit, not duplicate
  pre-init/dynamic loading or success on queued shutdown.
* Ordinary I/O: fixed TV MpvUtil.java
  23a5812369a20c978b4cd7015af31c0cbb6a16f1 L139-L154 creates read-only
  CacheDataSource/OkHttp factory wrapped by ProgressiveIsoCache. Existing
  ISO-only MpvDiscStream is not an ordinary URI/HLS/SMB/child-I/O provider.
  Need real DataSource.Factory forwarding with request ownership, open,
  read, seek, close and cancellation while preserving native ordinary
  routing. Do not ignore the supplied factory or replace HLS with ISO.
* Font: native fixed sub/ass_mp.c uses ass_set_fonts(default_font,
  opts->font,...), and fixed default subfont.ttf and directory settings.
  Family and directory projection is insufficient to select a concrete
  font file plus collection face index; need actual file/face provider
  used by fixed TV ExternalFont.Item.subtitleFontFile(). No private
  AAR or unverifiable font-face selector is admitted.

## This batch: native DV candidate, not Android acceptance

Fixed core command.c L8916-L9059 update_video_output returns the real
video-chain-reinitialized bool. Existing callback L9119-L9128 consumes
and discards it. The new Android command uses the existing atomic
GPU-option self-notification convention, owner entry check, actual
update_video_output result, and native rollback on loss of existing
video chain. Native long-result map uses receipt 1 (policy applied,
no chain reinit), receipt 2 (chain reinitialized). Zero/missing result
and command failure are not success. Neither receipt proves a rendered
frame, decoded DV profile, or HDMI output. Java preserves display,
hardware decoder, video and OSD surface guards; a changed guard is
reconciled through further real receipts before preference commit.
A stale load/entry cancels the pending request. The public Future Boolean
is the accumulated real reinitialization result, not enqueue acceptance.
An initialized player without an owned loaded file is rejected; an
uninitialized player can store the next-initialization preference with
false (no native chain exists). Real device behavior, rollback on
surface change and complete Android compile remain unverified.

Exact fixed projection results (unique-anchor replay via connector):
- options/MpvOptions.java: 0d37e0adbb98582d994339dcb38a8a072182c061 -> f46351c4aac6fe2e150eabee89f1185907943ede
- nativebridge/MpvClient.java: ac2bc660966ef1d6d0ff9dc010c62c015b5f290c -> c170587e7ad48d9e08edc2e0904db7088e8bde21
- nativebridge/MpvCommandDispatcher.java: 712936b2745035363ece080241daf4339d58a680 -> 73c2ccabef3334ebaa10f5e621cdd15c90d0d97f
- MpvPlayer.java: 1448d36721042a480740b5ccd2533e3cc4d09078 -> 5804ee3aaceeda4b89b93cadea4ac585d9315f89
- player/command.c: 1a4ffab0f1112a86aca2e7dfceb8e2dcb6af9518 -> bbe324ad634312498f99dddc02434b0ef1b3a9cf

One explicit added MPV nested class:
androidx/media3/mpvplayer/nativebridge/MpvClient$DolbyVisionChange.class.
No change to the HDMV class allowlist. Existing actual Javac source
membership, independent exact family replay and complete delta remain
required. New real AAR javap gate requires the two host descriptors
and the generic Boolean future; real dual-ABI native build must contain
the registered command and result-map key. No sandbox Android build,
extra JVM matrix, CI run, APK, or device pass is claimed.

## HDMV exact gate remains independently RED in last actual run

Job 143193326199 L10330: RuntimeError: Android HDMV: exact HDMV class delta.
The old run's actual assembleRelease and dual ABI links succeeded, but
the class gate did not. The historical log does not identify the
offending class member or its bytes. Current
migration/build-android-disc.py blob a2c694452b0b37612ad3e1660684ff4b82df6549
contains bounded member/compiler inventory reporting and the unchanged
exact gate. Those new reports were not executed on Android.

Only these 16 classes under androidx/media3/exoplayer/source/iso/
are permitted additions (all with .class suffix):
HdmvNavigationSession, HdmvNavigationSession$Action,
HdmvNavigationSession$ReadResult, HdmvNavigationDataSource,
HdmvNavigationDataSource$EventSink, HdmvNavigationDataSource$DiscontinuityException,
M2tsPacketReader, HdmvMenuFrame, HdmvMenuFrame$Matrix, HdmvMenuCanvas,
HdmvNavigationOwner, HdmvNavigationOwner$Transition,
HdmvNavigationOwner$EventListener, HdmvPeriodMediaSource,
HdmvPeriodMediaSource$NoReplayPolicy, HdmvSourceClock.
The gate requires exact union, no collision, no removed class, and
byte-identical every old class. Existing resources/native payload and
consumer-rule checks are unchanged. Actual pre/post lib-exoplayer AAR
and JavaCompile raw class inventory from the failing runner are not
available through this connector; no offending class name is invented.
Need real paired AAR/compiler evidence (or an authorized focused
Android replay); do not approve broader deltas or use this gate as
a substitute for ordinary providers.

No new full trigger: the known ordinary providers and the real HDMV
gate are still unresolved. Do not infer the four unsigned R8 Release
APKs or dual ABI ELF/PT_LOAD/zipalign 16 KiB checks passed. All frozen
CI, signing, publishing, other branches, Portable, trust, ordinary
HLS/ClearKey/Xray/standby and CMG/ISO downgrade policy remain untouched.
