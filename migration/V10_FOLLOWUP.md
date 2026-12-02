# V10 follow-up to 46802824671

## Evidence and admission

Previous source 698fc1d590aba7986d4896fa6680c463aa2893db; trigger
1edfa93db1d2796e73d25cdd156ad8a069b8599d; receipt
cc1097fba3e49a4844c4b927dc873517b3597183. Candidate job 143193326199 failed;
receipt 143214512786 succeeded (receipt only). No artifacts.
MPV 26 methods/8 negative controls, log-mode, deferred-seek and disc-menu-state
adoption succeeded (lines 9878–10266). No new timeout or total-budget increase.
Both HDMV native links and the real ExoPlayer AAR build succeeded; the exact class
delta gate failed at 10330–10331. The previous log lacks the actual class-name/hash
delta; there is no retained pre/post AAR or Javac output from that runner.
The exact 16-class and unchanged-old-class requirements, all existing payload,
resource, license, rollback and APK gates remain unchanged. No inferred
allowlist update or claim of successful HDMV adoption.

## Changes

* Before the HDMV strict gate and rollback, print actual pre/post AAR and
  classes.jar identities, added/removed/changed counts and bounded per-class
  receipts with class hashes, source blob when present, and available actual
  JavaCompile output hashes. This is diagnostic, not a repaired class delta.
* Native step receipts record the effective argv after scheduler transformation
  using an exact fixed-token allowlist (all arbitrary values, paths and URLs
  redacted, at most 64 arguments), remaining budget, effective timeout,
  elapsed time and exit status. No environment or credentials in receipts.
  Existing deadlines and failure/cleanup policy are retained. Added actual
  local-child success, nonzero, timeout and expired-deadline regression cases.
* Restore the ordinary MPV host module loader and SeekView duration-supplier
  interfaces as real source projections. Fixed input and output hashes,
  original/new actual JavaCompile and independent class-family replay are
  required by the existing adoption gate. No new class exceptions.
  The module loader delegates to the existing verified runtime module loader;
  rejection does not fall back to a different native library. SeekView uses the
  host duration when available and otherwise its existing timeline duration.
* Exo host uses the public Player seekTo(index, position) command on its
  existing attached preloaded item instead of the absent private seek method.
  Ordinary Matroska Cues seeking uses the public extractor default instead of
  the absent HTTP-only defer flag. These are standard API substitutions, not
  proof of the upstream private warm-start or deferred-Cues optimization.
* Explicit Xray stop(false) after an error detach now reaches PlayerManager
  even with no proxy. Its empty-proxy return retires the saved snapshot and
  generation once. Automatic ERROR/IDLE and preserving retry retain the
  snapshot; stale or duplicate START READY results cannot promote from IDLE
  or RUNNING. Existing release path and trust/transport policy unchanged.
  Added actual session/controller plus extracted fixed host-method JVM
  regression with deterministic owned transport/player doubles, including
  explicit stop, preserving retry, stop during retry and three negative
  mutations. Not Android playback, Binder, network or wake-up evidence.

## Known unresolved admission conditions

The previous incomplete-AAR compile reported 28 sites in each host, 28 unique
(lines 10396–10602). Four sites have source-level candidate changes above;
no new compile count is asserted. Remaining old sites include Exo dynamic
Dolby Vision/passthrough (player and preload manager), renderer surface-control
retention and passthrough configuration, two session listener overrides;
MPV audio filter callback, dynamic output setters and pending Dolby Vision
getter, ten script/log/binding call sites, data-source and subtitle-font
builder interfaces. Their real implementation/ownership and any chained
missing methods must still be established. The fixed public Media3 source
3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d does not provide these private host
interfaces as-is. No fake callbacks, no disabling working features to
satisfy compilation, no access-protection workaround.

This batch is source/receipt-preparation only. The new tests and real AAR
replay have not been run. Full trigger held: prior HDMV failure has no
inspectable actual delta and known ordinary host compile gaps remain.
Keep existing full admission, two Release/R8 hosts, four clean named APKs,
manifest debuggable=false, SHA-256, actual same-run AAR, ZIP 16 KiB and SO
PT_LOAD/ABI/ELF/R8 entrypoint checks, upload only after validation.
No change to workflows, trigger, signing, publication, certificates, TOFU or pin.


## Source follow-up on 2204af86 (local JDK evidence, not Android)

The old run 46802824671 remains the last actual Android result. No new full
trigger is authorized while ordinary interfaces and the real HDMV AAR delta
are unresolved. The previous artifact count was zero; no before/after
classes.jar, AAR or actual Javac directory survived. The existing native-media
scope does not call prepare_android_hdmv (full-only branch in
build-native-consumers.py); host-source is a source check and host-javac
requires the full structural adoption chain. No independent actual HDMV AAR
scope exists in the checked workflow/scopes. Do not use an old failing SHA
or run full solely to collect this diagnostic.

Local toolchain OpenJDK 21.0.12.1, Python. Direct normal git ls-remote failed
with "Could not resolve host: github.com"; fixed source was read using the
repository connector, not an alternate dependency or private AAR.

* Exact remote/local SHA-1 checked excerpts of the original producer and
  test-host-javac-scope.py: budget_regressions() and step_receipt_regressions()
  both executed and passed. Markers:
  PASS_FULL_NATIVE_ADMISSION_AND_APK_AUDIT_BUDGET_LOCAL_NO_GRADLE,
  PASS_NATIVE_STEP_RECEIPTS_LOCAL_CHILDREN_NO_GRADLE. No change to the budget.
* javac --release 17 and java com.fingmi.xray.session.StopAfterErrorTest:
  original 2204af86 production Session/Controller and fixed host methods,
  16 full source blobs checked, 23 assertions passed. Three actual JVM
  mutations rejected: old host early-return, missing explicit detach,
  late/duplicate READY. This is a local isolated replay with owned doubles,
  not full checkout verify(), SessionRace/SettingsLifecycle suite, Android,
  Binder or wake-up evidence.
* Fixed Media3 commonConfig.kt sets Java 8 source/target. Actual
  HdmvNavigationOwner.java and HdmvPeriodMediaSource.java compiled using
  javac --release 8 with test-only dependency signatures; javap -v confirmed
  ACC_SYNTHETIC on HdmvNavigationOwner$1.class and HdmvPeriodMediaSource$1.class.
  Original Java 8 produced seven family members, original Java 17 five.
  Two static nested factories retain the private constructors and identity
  gates; projected Java 8 produces exactly the five named family members.
  The executable regression is
  python3 migration/exo-disc-navigation/tests/verify_compiler_inventory.py
  (blob a8a8423111630c8e74d158e10a147547e08552c0, actually executed locally,
  exact original and projected source blobs verified). No native code
  executed. This demonstrates a real synthetic class source, not the lost
  runner's complete delta. Existing exact 16 class gate, native/resource
  checks and rollback remain unchanged.
* HDMV compiler evidence now derives the real Javac directory from the
  actual AAR parent (buildout/intermediates/javac/release/
  compileReleaseJavaWithJavac/classes), not the incorrect build directory.
  Receipts distinguish old/expected collisions, missing expected additions,
  unexpected additions, removed and changed classes; absent compiler output
  is explicit. Added unchanged old collision, removed old and unexpected
  new class negatives to the existing packaging selftest.
* Exo per-period audio selection: fixed DefaultTrackSelector.java
  0807e203dce4f8f44add1a79eb8c45715c9d73d4 -> adfeb7d95a77c10162b42595b9084e7ae96ce444.
  Host EpisodeTrackSelector.resolveParametersForSelection already uses
  requestMetadata identity and a real track restoration override. Provider
  now resolves once before selection and uses that immutable local parameter
  snapshot at all thirteen original reads. No mutation of playerParameters.
  Default path remains identity; null rejected. Fixed port manifest adds
  this owner to the existing exact original/projected JavaCompile family
  replay, sibling and AAR checks. The independent method replay
  python3 migration/exo-decoder/verify-period-selection.py passed with
  Java 8 test-only types: default, matched and unmatched periods,
  repeated periods, renderer disables, tunneling, offload, audio constraint
  and null. Two actual JVM negative mutations failed for period parameter
  identity and parameter consumer count. Test blob
  a058d87ebb45cf7641f2a9ee1be7b90624b4410e was executed with the identical
  old/new method excerpts (3321/3966 characters, FNV32 780c2bcf/3536dcae).
  No real Media3 compile, playback or codec test claimed.

Remaining provider gaps are not solved by adding signatures or turning off
ordinary features. Fixed Media3 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d:
ExoPlayerSession dynamic Dolby Vision/passthrough setters need true
ExoPlayer and DefaultPreloadManager owners; DefaultRenderersFactory has
initial Dolby Vision configuration, not the host's dynamic protocol or
setEnableSurfaceControlFrameRetention/setAudioPassthroughEnabled.
PreloadManagerListener has only onCompleted/onError, not onPreloadPaused;
do not fabricate readiness. MPV MpvEffectController/MpvCommandDispatcher
boolean filter results represent submission, not completed native command
success. MpvClient/MPVLib exposes request ID/error and log observation,
not the required script client-ID ownership/complete script lifecycle.
MpvPlayerConfig.Builder and MpvSubtitleOptions lack the host data-source,
default-font directories and external-font-file protocol; simply dropping
these calls would lose cache/transport/font behavior. Dynamic MPV output
futures and pending Dolby Vision getter remain unresolved. Existing
ordinary media and access boundaries unchanged. Five of 28 historical
diagnostic sites now have source candidates (four prior plus per-period
selector); no new Android Javac count asserted.


### 39 ordinary MPV native log listener (source candidate; full withheld)

Base `2812f3176b59853db14f89235ff9e580c92b02cd`. Fixed TV `MpvScriptSession.java` at
`99046f37515aa5d159ed93f59f40497fad2d7491` registers the error listener at
construction and clears it at release. The fixed Media3 MPV client already
has the actual MPVLib.LogObserver and records diagnostic failures. The new
provider preserves this diagnostic path, uses a distinct observer per native
session, forwards raw prefix/level/text via the player's application Handler,
and drops previously queued events when the registration or session changes.
The callback is not a script command reply; no client ID is synthesized.
The original motion/menu source checkpoints and exact independent real AAR
class-family replay remain required. Four explicitly inventoried new classes
are added in the same MPV adoption build, not another full build or a relaxed
payload gate.

Local JDK 21.0.12.1, javac --release 8, -Xlint:all,-options -Werror:
`PASS_MPV_LOG_DELIVERY 12 LOCAL_JVM_NOT_ANDROID_NATIVE`; three independently
compiled negative mutations rejected (inverted level, removed registration
guard, removed session guard). Production helper blob `c37e6690c8b40f8f0c561eade87e882920973c28`,
test blob `176a5d658e9c52ccec2036f23b50bbdb8d343c73`. Actual final projected Player, dispatcher,
and client compile, Android log events, and same-run AAR replay remain NOT RUN.
The runner must check exact predecessor blobs and anchors; local helper
evidence is not host Javac or native execution. No new Android diagnostic count.

Remaining blocks include Exo runtime renderer/passthrough/Dolby Vision and
preload-pause semantics; MPV actual audio-filter completion/ownership,
runtime output policy, full font file/face profile, user-script startup/load
client-ID/unload/data/bindings and native general DataSource/cache/IO.
The fixed core only proves sub-font/sub-fonts-dir/osd-fonts-dir, not the
selected file/face ABI; the existing disc DataSource is not an equivalent
ordinary source provider. Do not treat queue acceptance, default options,
or a font family string as completion or equivalent functionality.
Keep HDMV exact 16-class inventory and all original full/ABI/APK/device
gates. No trigger/workflow/signature/security policy change.


### 39b existing script-binding submission and independent exact log replay

Independently reconstructed the fixed upstream Java inputs through every
previous source-row SHA-1 checkpoint, including the just-committed log
projection. Actual projected blobs (not AAR classes):
`MpvClient.java` `2e0d092aff89867e64fb0925604551a8e602bb64`,
`MpvCommandDispatcher.java` `24f44564eb5477d43096b9238725e6445eacb04e`,
`MpvPlayer.java` `98a3e097e1893e4a6e50a6ab5f936cf31c138c24`.
These are now required checkpoints, not runtime-derived acceptance of prior
source drift.

Fixed TV `MpvScripts.java` blob `8da0852b9c2bc610cad7d6a9a2645452439d4713`
generates `tv_<id>/run`; fixed `MpvScriptSession` separately checks runner
generation and the monotonically increased completed value. Implement
`runScriptBinding(String)` using the same fixed CMD_SCRIPT_BINDING and
MpvClient.command path already used by toggleGeneralStats. Reject released
or uninitialized players and invalid binding syntax; propagate actual queue
acceptance or rejection, not script completion. No client ID, fake native
acknowledgement, or constant success. The raw argument is not split.

Local JDK 21 / --release 8:
`PASS_MPV_SCRIPT_BINDING 15 LOCAL_QUEUE_CONTRACT_NOT_NATIVE_EXECUTION`;
three compiled mutants (wrong command, ignored enqueue rejection, invalid
control characters) rejected. New helper blob `1e0566fc9bd634f1c17e73fac9d7f3cb2f27de40`,
test blob `fca67cda8c4e93012ff47e3e6f41ce4ea67e37e2`; five total precisely scoped new log/binding
classes in the existing same-run MPV AAR gate. Android/JNI/host compile NOT
RUN. These tests are a real production helper with a controlled queue, not
a native run.

The fixed three Lua assets (script-button `971b1457a43216c338392ae6d72db32d8800951d`,
script-startup `dd355b152ad225178f6a991d78212b3baa11dc6c`, command-button
`62c571ceb3568f171c83b68ee4375e9ceaf02d27`) use mp.set_property_native for
status maps, not JSON strings. getScriptData and getInputBindings still
require an actual node-to-JSON provider; do not return a made-up string,
empty map, or use queue acceptance as completed. setStartupScripts,
loadScript(String, callback(boolean,long)), unloadScript(long) still
require real dynamic script ownership/client-ID ABI. Full remains withheld.


### 39c ordinary user-script client-ID request and session ownership

Base `89014e3fb4ba9697d0a90462c94c1772716cc08a`. Actual Android run 46802824671,
candidate job 143193326199 (terminal failure), old receipt job 143214512786
(success): raw log L2895 gives the staged MPVLib Java bridge projection
36da8033843061ffbcbf560ed77566ffdca4dd98 -> 56c62dffb0a3c0e5c7ecd0d0a138df14f87e7693,
reference 58656ed251ddec0d07ac416149428cbb22524fc8. L2973/2974 report
PASS_MPV_JAVA_NATIVE_ABI_CONTRACT for both ABIs, 18 methods including
enqueueCommandLongResult and the (JIJ)V callback; L6747 records actual
owner AAR replay, L10197 actual MPV menu adoption. This is prior staging
evidence, not an AAR or JNI execution of the new script provider.

Re-read fixed FongMi/mpv@f964d1495355d5c6626df3de1d3eeb90ddee2aba
player/command.c blob 9eab98a5df85789f0b4934b13fe315c38b1ece36
(cmd_load_script returns positive int64 client_id in node map; unload uses
int64). player/scripting.c blob 386fe29b8b7455d0f7a630870a5b9f20f013ae60
mp_unload_script sends MPV_EVENT_SHUTDOWN, not a thread join.
FongMi/mpv-android@1bf892e3271e73d8649f2d209027f1fb17515d15
request.cpp blob 56d0d1cef76b582f472e21557cfee8a3d600c60b validates the
node map and exact int64 type, checks reply_userdata and event type,
returns MPV_ERROR_COMMAND for missing/wrong result; jni_utils.cpp blob
51a1ebfbf69ec871300a281a009f805a925d8f47 passes jlong/int/jlong.
MPVLib.kt blob 58656ed251ddec0d07ac416149428cbb22524fc8 already exposes
enqueueCommandLongResult. No new JNI export, native command or access change.

MpvClient uses its existing allocateRequestId, longResultQueue with
client_id and commandQueue with unload-script; three-argument reply is
consumed by the matching script request before other owner paths. Rejected
submission drops the pending entry. Positive load receipt grants the actual
ID before notifying the runner; errors, missing/nonpositive results and
duplicate IDs fail; matching unload receipt retires the ID, failed unload
keeps it retryable. Ordinary media loads do not reset script ownership.
Create/accepted destroy/native session completion/release clear the relevant
ownership. The fixed TV host runner stores an opaque context token with the
raw long ID, checks stale callbacks and polls, and passes the original
token on unload. New native contexts may reuse numeric client IDs; a stale
runner may not unload the new ID. The one-argument unload API is for
immediate current-context use only. Same-session replaced runners still
receive the real positive load reply so they can request unload. Neither
receipt asserts script initialization or completed shutdown; native script
thread/device behavior and lost-reply recovery are not proven.

Independent connector reconstruction checked every prior projection
checkpoint and all new anchors/results:
MpvClient e2383ac87b50d6f9972f2ebb991b726bd46295b4,
MpvCommandDispatcher 4129a7384521e51f90e8bea10d8295a74c52e3d9,
MpvPlayer 609f40752cc30dbde6d739dd1f421e535223e8b6,
TV MpvScriptSession 643ba60c2091c7c4a7b9bb7020fe89d64b8ae4ed.
Source rows pin these identities. Host projection applies only on the
reviewed MPV menu/provider adoption path. Four new classes exactly
enumerated in the same existing AAR replay; unchanged class/native/resource
proof stays mandatory. The native ABI gate additionally checks the exact
(JLjava/lang/String;[Ljava/lang/String;)I descriptor; existing bridge JVM
smoke now uses >32-bit request and result values and the legacy error reply.

Actually executed OpenJDK 21.0.12.1 javac --release 8 -Xlint:all,-options
-Werror and java on production MpvScriptRequests.java blob
8228d130af3ebed7574983e0aa14b581b4f28bd1 and contract blob
bdf68378fc6c8ba4eeb31c822fda5c1bf760e248: PASS_MPV_SCRIPT_REQUESTS 69
LOCAL_JVM_QUEUE_NOT_NATIVE. Seven individually compiled mutations rejected:
wrong key, narrowed client ID, missing result, lost session token,
uncleared pending load, unload failure ownership loss, queue rejection.
Compiled helper class inventory is exactly four. Controlled queue and
synthetic receipt tests, not a full Android/JNI/script execution or host
Javac run. The new integrated AAR and bridge smoke have not run.

setStartupScripts, getScriptData, getInputBindings remain unresolved;
native node serialization and startup script lifetime must be real.
The prior remaining Exo/MPV dynamic settings, font/profile, audio completion
and ordinary DataSource/cache gaps remain. HDMV exact 16-class repair still
awaits actual Android acceptance. No new diagnostic count, APK or full
admission. No trigger, workflow, protected branch, release, signing or
trust-policy change.


### 39d ordinary MPV audio-effect completion, owner-aware native command receipts

Base `50265554e28f86912c32d9d499c6f58019f4c990`. Previous run 46802824671 candidate
143193326199 terminal failure and receipt 143214512786 terminal success.
No new Android run or trigger. The fixed TV MpvPlayerEffect.java blob
01501ce3797fde9c3a4b68d3b119862f74c65e09 registers
setAudioFilterListener(this::onAudioFilterApplied), treats setAudioFilter
false as admission failure, and uses onAudioFilterApplied(boolean) to
update audioEffectFailed. Fixed Media3 MpvEffectController.java blob
b66bf75c2703a5027c7de6cff237eadebd75c58a previously assigned
appliedAudioFilter at load-option creation and after mere queue admission.
MpvAudioFilter.java upstream 96c7f38d8dfd9bec27de5fc8c905af08d11dc806,
MpvAudioFilterCommand.java 228fdcb08af60928837f861616bb9aad4b29fe53,
existing dynamic-normalization candidate retained. No fake listener
success or change to normal effects, ordinary playback or access controls.

Fixed FongMi/mpv@f964d1495355d5c6626df3de1d3eeb90ddee2aba:
player/command.c blob 9eab98a5df85789f0b4934b13fe315c38b1ece36
L5578-5602 set_filters checks reinit and preserves old option settings
on failure; L7400-7431 cmd_filter and cmd_filter_command expose actual
command success, with false when no output chain. options/m_option.c
blob 70818c6a78276a7f45047bd17f2278676e948800 L3664-3676
OP_ADD/OP_APPEND replaces the same label in place, rather than appending
a duplicate; L3480-3505 label removal is scoped, absent label warns.
Use the existing reserved media3_audio_effect label. Do not clear the
whole native af chain or invent another JNI command.

MpvAudioFilterCompletion implements one in-flight step at a time.
The real dispatcher uses existing MpvClient.allocateRequestId,
submitCommand and commandQueue; existing onCommandReply records the
actual error and delivers success only from the matched current pending
request. Audio ownership contains the actual native context token,
load request and typed loaded playlist entry. The request table drops
invalidated audio entries on file cancellation; disc-menu tracking alone
does not cancel audio entries. Typed FILE_LOADED delivery rechecks the
current load and entry after host callbacks before reconciling effects.
The TV listener is registered on the application looper and cleared at
player release. The existing per-file af-add remains for configured
non-passthrough initial filters, but it does not commit applied state;
a real loaded-file reconciliation and command receipt are required.

Retain changed af-command arguments for a confirmed matching graph and
compatible command identities. The state becomes confirmed only after
the last matching success. First or later queue failure and native
command error clear the confirmed graph; a later request rebuilds only
the owned label with af add, or af remove for EMPTY. If a newer target
supersedes a partial sequence, stop submitting old steps and reconcile
the newest target from unknown state. Superseded receipts do not emit
obsolete success or failure. Unknown output defers further steps.
Explicit release/reset/new owner prevents stale receipts and rejects
reuse of numeric IDs in another native context. Failed current target
is not retried in a tight loop by the coordinator; a later request can
retry. Passthrough's existing format-dependent policy is retained.

Local actual JDK 21.0.12.1, javac --release 8 -Xlint:all,-options -Werror,
java, production helper blob 7a364cc61bd74349af192b28d8945d78cca7e0f1,
contract blob e91556dad3d8010e1176575d022c41838165ffcf.
Executed the exact committed contract function with those two checked
source files: PASS_MPV_AUDIO_FILTER_COMPLETION 99
LOCAL_JVM_NOT_NATIVE_AUDIO and PASS_MPV_AUDIO_FILTER_JAVA8_CLASS_INVENTORY 6.
Eight individually compiled mutations rejected: enqueue-success,
partial-success, keep-confirmed, missing-owner, missing-session,
duplicate-step, superseded, release. Covers both complete two-step
success and later failure, replacement during pending steps, first and
second queue rejection, duplicate/foreign/stale replies, new owner,
native context with reused IDs, redirect, output unknown and release.
Queue and replies are controlled test inputs, not libmpv executions.
Production helper Java 8 class inventory is exactly six.

Independent connector reconstruction of all prior row checkpoints
through 50265554 and new exact anchors/results:
MpvClient ac2bc660966ef1d6d0ff9dc010c62c015b5f290c,
MpvCommandDispatcher 3fba0458bfbc5148abfd51773f10223ee4896ab9,
MpvPlayer 13c46dfb9cc0a525add08a8e7ad009ad0152447f,
MpvEffectController 2942a487f943e830193a83abcaebb09c69a6bc9f.
Source row preflight retains exact fixed TV listener, adds the effect
owner to the existing independent class-family replay and exactly six
new production classes to the same MPV adoption. No new Gradle stage
or expanded AAR payload allowance. The real consumer Android Javac,
same-run AAR proof and native audio chain/device tests are NOT RUN.

The completion signal means the matched native command sequence
succeeded, not decoded PCM, audible quality, or persistence across a
native audio-chain rebuild. The ordinary af command does not itself
carry an entry guard: the new application owner gate rejects stale
callbacks/next steps, but does not prove native execution isolation
during autonomous native transitions. Existing command queue ordering
is preserved. Lost replies outside known lifecycle invalidation and
device-side filter persistence are not established. Dynamic
setAudioPassthroughEnabled/setDolbyVisionOutputPolicy/getPendingDolbyVisionOutputPolicy
remain separate; font file/face and default directories, ordinary
DataSource, structured node getScriptData/getInputBindings and startup
lifecycle still require actual same-source providers, not stubs.
Exo runtime renderer/passthrough/Dolby Vision, preload pause and exact
HDMV actual AAR remain unresolved. No historical diagnostic deduction,
new APK, full admission, trigger, workflow, protected branch, formal
signing, publication or trust/access policy changes.


### 39e ordinary font preferences and actual native JSON script property reads

Base `0af74dee3eb1cb8beb4f55e356ff73519c5855c5`. Previous run 46802824671 candidate
143193326199 terminal failure and receipt 143214512786 terminal success.
No new trigger, no new Android result, no deduction from historical
diagnostics. Startup replacement/exit remains distinct from readback.

Fixed TV d3a0b84b24cf6628d72a4dbc2be453875b005536:
MpvUtil.java 23a5812369a20c978b4cd7015af31c0cbb6a16f1,
ExternalFont.java 6d91178353fbf391290c7820992e401fa03d39e7 and
AndroidFontConfig.java 8f682233617540e428c48fa4263a8ef409a145e4.
The builder receives the actual Path.font() directory for subtitle
and OSD defaults, and the independent font config enumerates both
that directory and Path.mpv("fonts"). The selected family and
SubtitleFontFile(file(), faceIndex) are distinct required consumers.

Fixed mpv f964d1495355d5c6626df3de1d3eeb90ddee2aba:
sub/osd.c blob 7994021cf83decd46416ede397813564c2f98b74 L45-76
declares font and fonts-dir; sub/ass_mp.c blob
b8e9e5aeabcc96544b001ac161465aa8717a475c L40-47, L78-105,
L125-140 passes the actual family to ASS style/fonts and the
directory to ass_set_fonts_dir. Without a directory it finds
the config fonts directory. DOCS/man/options.rst
57d4c01d8dd4591721e4eef15e6efec72e51b34d L3420-3427,
L5146-5147 documents sub-fonts-dir and osd-fonts-dir.
player/client.c 06323330b1962d0f68d26bb9a856dde80b0e18b5
L1044-1075 sets option nodes with flags=0; player/main.c
2fbb19d602ad57192bdfb8dca1ac7b8382108ca2 L340-370 reads
config during initialization. Existing config-ignore-options stays
unchanged; these Java defaults precede explicit pre-init options
and native config reading, not a forced post-init overwrite.

Implemented MpvPlayerConfig.Builder.setDefaultFontDirectories(File, File)
as independent optional validated absolute directory strings captured
in the immutable config, applied only through the existing pre-init
writer before explicit options. No directory creation, no replacement
of fonts.conf, no host setting removal. MpvSubtitleOptions.Builder
setFontFamily(String) captures the actual selected name (null omits
the managed option); MpvSubtitleOptionDefaults emits the real sub-font
option through addSubtitleStringOption. Existing MpvSubtitleController
0123a8ebc628e0c3005216ea39e9d68803b55840 owns runtime application,
per-file options, saved native originals and removal/restore. The
family implementation is not a claim of file or collection face
selection. The fixed native ASS path uses subfont.ttf fallback and
does not establish the host setFontFile(SubtitleFontFile) ABI; that
call and its actual file/face semantics remain a blocker.

Native structured read path independently established, not inferred
from a byte getter. Fixed FongMi/mpv player/command.c
9eab98a5df85789f0b4934b13fe315c38b1ece36 L140-142 defines udata_type
as CONF_TYPE_NODE, L4566-4579 input-bindings returns a node, and
L4637-4751 user-data traverses actual nested maps and returns copied
nodes; missing keys return M_PROPERTY_UNKNOWN. input/input.c
e15d4c60bde85358499bef22c2b9c4b8498bf8cc mp_input_get_bindings
builds an array of maps with owner/cmd/priority/keys etc.
player/client.c L1417-1440 MPV_FORMAT_STRING calls
M_PROPERTY_GET_STRING; options/m_property.c
95900ba2a5118f631a4d7abe3e9443683f1c66d7 GET_STRING reads the
property and calls m_option_print. options/m_option.c
70818c6a78276a7f45047bd17f2278676e948800 L3938-3946 and
L4061-4072 print_node invokes the real json_write; the node type
selects that print method. This is genuine native node-to-JSON,
not an arbitrary conversion of the display/OSD string or a guessed
string form of the structured property.

Fixed FongMi/mpv-android 1bf892e3271e73d8649f2d209027f1fb17515d15
app/src/main/jni/property.cpp f39455b1152d0854a0d72c9aa95c8d4d7d36e0d6
is pinned unchanged in native-media-dependencies.json:
getPropertyString uses MPV_FORMAT_STRING, calls utf8_to_jstring,
frees the actual native value and returns NULL on property failure.
jni_utils.cpp 51a1ebfbf69ec871300a281a009f805a925d8f47 handles
UTF-8/UTF-16. The byte getter expressly accepts only
MPV_FORMAT_BYTE_ARRAY and is NOT used. Existing real prior
dual-ABI ABI-contract log run 46802824671 L2973-2974 and source
lock retain this JNI export; add an exact getPropertyString
(JNI String -> String) descriptor requirement to the existing
same-run ABI gate. No new native protocol or JNI export.

Implemented MpvPlayer.getScriptData and getInputBindings through
the real MpvClient.getPropertyString and existing native context
token; released/uninitialized player, missing token and token
change during read return null. Only relative nested user-data
keys are addressed; invalid keys do not read. Root shape checked
(map/array), native JSON is returned unchanged; the TV's existing
JSONObject/JSONArray parse and generation/completion validation
remain responsible for fields/syntax. An actual empty native
map/array may pass; missing/error is never synthesized as an empty
result. Fixed MpvScriptSession 99046f37515aa5d159ed93f59f40497fad2d7491,
MpvScripts 8da0852b9c2bc610cad7d6a9a2645452439d4713 and the three
fixed Lua assets already publish native status maps and consume
their JSON shape. No script status, execution completion or
readiness is inferred from a read or load acknowledgement.

Local actual OpenJDK 21.0.12.1 --release 8 -Xlint:all,-options
-Werror, exact helpers and test:
MpvFontPreferences.java 1ce7199cd3f21b30af8d9acbe25a7082e25befe1,
MpvScriptData.java 0e07621ffdfc325fad3c60400237c2e771fbe359,
FontScriptContract.java 05ceeec6da0a6294b45c1d734b453499b6caa9f1.
Executed verify-local.py 4cff79960ee9832a2c565047d65d45994e1bc33c
under C.UTF-8 (initial raw invocation in C locale failed on Chinese
path; reran with intended locale, complete runner passes).
PASS_MPV_FONT_SCRIPT_DATA 45 LOCAL_JVM_NOT_NATIVE_JSON_OR_RENDERING;
PASS_MPV_FONT_SCRIPT_JAVA8_CLASS_INVENTORY 2.
Eleven independently compiled mutants rejected: wrong-sub-dir,
missing-osd, relative-path, wrong-font-option, force-default-family,
wrong-node-path, wrong-root, invalid-key, fake-empty, stale-owner,
scalar-as-map. Exact test helper class bytes compiled locally;
native JSON fixtures are controlled inputs, not live libmpv or
actual host compilation. No actual device font resolution claim.

Independent connector reconstruction of fixed upstream sources and
existing projected predecessors through 0af74dee:
MpvPlayerConfig 5cfff5e1f8d45fca28bab0dc9634ccf5d5b77467,
MpvSubtitleOptions 47e438c6430f87385b9fe42dfd9ad49bfabf1922,
MpvSubtitleOptionDefaults 435e7d16213afbe6d0a676bc199a97aff1757f2d,
MpvPlayer 1448d36721042a480740b5ccd2533e3cc4d09078,
MpvCommandDispatcher 712936b2745035363ece080241daf4339d58a680.
Integrate in the existing combined MPV AAR stage, exact two new
production class names and two additional changed owners; same-run
family replay, native/resource checks and rollback retained. Actual
new consumer compile/AAR/JNI execution and native JSON/font rendering
NOT RUN.

Startup-specific blocker: fixed player/scripting.c
386fe29b8b7455d0f7a630870a5b9f20f013ae60 L202-219,
L261-264 and L287-298 loads scripts, returns actual ID for dynamic
load, and mp_unload_script sends MPV_EVENT_SHUTDOWN but does not
synchronize script exit. The pre-init scripts pathlist invokes
mp_load_user_script and discards IDs; it is not a replaceable set
of managed startup IDs. Fixed TV regenerates startup Lua files and
requires replacement/reload. Existing long-result path alone does
not expose a positive observation that the old client has exited;
mp_client_id_exists is internal to the native core, not an existing
Java/JNI property. Do not fake setStartupScripts or duplicate
the automatic loads with pre-init scripts plus dynamic loads. Need
an owned exit observation or explicit, proven replacement protocol
and per-startup generation lifecycle before claiming full hot reload.
Other unresolved: real font-file/face provider, dynamic MPV output
policy and audio passthrough, ordinary DataSource IO/cache, Exo
runtime renderer/Dolby Vision/passthrough/preload-pause semantics,
actual HDMV 16-class Android AAR. No full admission, no changes
to workflow, security, signing or release controls.


### 39f ordinary Exo preload pressure pause, resume and owned attempt

Base `e1212cd9880e8dabcc18ce9d300a19185213b4f0`. Remote run 46802824671 candidate 143193326199
terminal failure, receipt 143214512786 terminal success. No new trigger.
No new Android build or diagnostic subtraction.

Fixed FongMi/media 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d:
BasePreloadManager.java e6382bf2cef1bf5a54f2d0237010a0e3b43edc8a
maintains the priority-list lifecycle, dispatches terminal events on the
application handler, and advances after completion/error/skipped.
DefaultPreloadManager.java 91634a58db6757fed410ddfc6c6fd2a5865477e7
L842-928 delegates source/track/range state, and onLoadingUnableToContinue
clears a lower-priority source or returns false. PreloadMediaSource.java
20cedc7349d7709692bb1e6ff52d99357dfc4ff9 L299-480 owns preparation,
same-period reuse, release, and the preload error poll; L490-650 owns
track selection and continueLoading/retry, including the 100 ms
pressure retry after LoadControl declines. DefaultLoadControl.java
218fec437b72470d35431e8ede5c18e11b47ae5a L764-773 explicitly limits
PlayerId.PRELOAD by allocated buffer bytes. ProgressiveMediaPeriod.java
6c73c4a3544c068e41cb2c484fa2e4b315778dc6 L543-546 and L1344-1348
distinguishes the open loading condition from the pending loader.
PreloadManagerListener.java 6996e6e718ddbe91129ad3952484587ddbccbe6b
has no pause event at the fixed base.

Actual staged TV ExoPlayerSession.java 1361170eb1591ddccdca79251fd6cd6d0b17da9c
L186-195 creates one preload request; L197-203 invalidates for audio
preference changes; L212-232 obtains and removes its source; L275-301
calls onPreloadReady on both completion and onPreloadPaused.
ExoPlayerEngine.java 968e64bc90344a0053b2b1783ac5d42d5ac06489
L293-303 already guards attach by the exact request MediaItem instance,
idle/ended, and attachment state; L425-429 only cleared the queue on stop.
This pause is a prepared/track-selected source handoff opportunity,
not completion of the requested 10 seconds, a promise of a positive
buffer duration, or application playback pause.

Added package-private PreloadAttempt (Apache-2.0):
321ecf5a597bdecdc04f8450681197c85ebc2e52. Actual source identity
and independent token per priority-list attempt; synchronized current,
work, terminal and pressure-epoch state. After lower-priority memory
reclamation is unavailable, the real prepared, track-selected and
not-loading period issues one pressure-pause event for the current
epoch; it retains the same source/period and original retry mechanism.
A genuine LoadControl allowance clears the epoch and continues actual
loading, rather than rebuilding the source. A completed period on
a delayed retry is terminal, not paused. This new terminal guard and
volatile release flag close additional source-timing issues found
while reviewing the prior pending projection.

The source callback owns both its attempt and its actual period.
Invalidation retires the previous attempt before starting a new
one even for the same source; release requests retire synchronously,
clear checks the actual active attempt, and delayed callbacks do not
restart retired work or remove a newer preload request. Completion,
error, skip, and pause on the application handler require the same
current attempt and source; terminal claims are deduplicated, and
advancement rechecks ownership after reentrant listener notification.
Pressure eviction is also checked against that attempt under the
manager lock. Legacy MediaItem pre-cache completion/error callbacks
are not redesigned here; no claim about separate disk caching races.

TV keeps the existing ready attach and consume paths, with one ready
notification per actual request; source handoff requires the same
request MediaItem, not a newly constructed equal item on explicit
replacement. stop now calls clearPreload (queue and session manager)
and clears the old audio preference. A previously consumed preloaded
item is still handed off through the existing consumePreload path.
Do not revive a pending request after stop. Existing standard media,
HLS, ClearKey, Xray, ISO boundary, public seek, and standby paths
are unchanged except this ordinary preload ownership.

Reproduced original local failed negative with old test
fab1f4e676373c69bc702f51b37acb01f914b603 and runner
506cc93748dfa56c28e012513974a43872fe9fec: baseline 37 and
first four mutants passed; stale-pause (resume no-op) failed first
at "new pressure epoch", not its expected "resumed stale pause".
The original trace had already claimed that pause, so pauseDelivered
masked the missing resume cleanup. Do not change the production
token for that test artifact or accept arbitrary assertion failures.

Preserved all original 37 checks. New contract
f87a5f5c25a19e6fd3bffefd4927d72e50e66c3c and verify-local.py
e27acc783e02830f59446c3234a0568dfe4fe82d run exact OpenJDK
21.0.12.1 --release 8 -Xlint:all,-options -Werror.
Production compiled separately before test classes, exact one
PreloadAttempt.class and class major 52 for baseline and mutants.
Executed baseline and isolated traces:
PASS_EXO_PRELOAD_ATTEMPT 52 LOCAL_JVM_NOT_ANDROID_LOADING
PASS_EXO_PRELOAD_JAVA8_CLASS_INVENTORY 1
PASS_EXO_PRELOAD_TRACE resume 4
PASS_EXO_PRELOAD_TRACE attempt 6
PASS_EXO_PRELOAD_TRACE epoch 5
Eleven independently compiled negative runs, exact first assertion
and exit 1:
equal-source: identity not equals
duplicate-pressure: retry not duplicate pause
duplicate-delivery: duplicate pause delivery
ignore-resume-owner: foreign resume ignored
stale-pause: resumed stale pause
same-source-retired-pause: retired attempt late pause rejected
same-source-late-pause: same source old attempt event rejected
stale-epoch: old epoch rejected
stopped-work: stopped no work
duplicate-terminal: duplicate terminal
retire-missing: retired owner
Same-source old-attempt and old-epoch tests run separately even
when testing the same removed event-identity guard. Both verify
an unclaimed old event cannot consume the current event; the
unmodified positive path accepts the new event exactly once.
Actual token and controlled callback queues, not an Android
Looper/LoadControl/MediaPeriod integration run.

Independent connector exact source replay, unique anchors and blobs:
BasePreloadManager aa87ac9d906ae56892ef9333001ed718d9f3ca9b (11);
DefaultPreloadManager fe80b10fd4fd980d6c8b2fbf82eeec2924e8ca08 (2);
PreloadMediaSource 947736916d0bf8669077ec6efee23187dd235f7d (30);
PreloadManagerListener 47d1bf8c5ba76ba7392b1b34aab53511258eb92b (1);
TV ExoPlayerSession 1c7ecf26b9c931f71a476ff9e7020d4f9e654b30 (6);
TV ExoPlayerEngine late ordinary variants
88b7437708476cfd5fea8d93c09e7978991e7ecc ->
b180a316fbb5fe5596a8994760952210cdd2dcb7 and
4d6f1fa5e1b828a9c03e9781c7a876782efcdc14 ->
6fa42a2bc214b0783cc8ec5fe853fa281d4fdcb5 (one stop edit each).
The variants were replayed after the exact existing private-media
and standard-DRM/seek overlays. Fixed manifests are unchanged.

Integrate four original source owners and exactly one new production
class into existing Exo decoder AAR adoption and independent scoped
entry, with original exact same-stage raw/packaged replay, typedef
recipe, no unrelated resource/native/class changes, import delta,
rollback, and real Android JUnit gates retained. Run local contract
through the existing producer step and require all 16 exact markers.
Host-only changes replay on the owned host copy after the standard
DRM projection. Full and scoped entry pins synchronized, including
the stale scoped producer pin. No CI or transport policy changes.

Actual integrated Exo/TV Javac, raw/packed AAR, real Android
LoadControl/Looper/MediaPeriod/codec, physical preload buffer handoff,
and APK gates NOT RUN. A loader operation already in progress
cannot be recalled by an attempt token; native period release and
player takeover retain their original execution path. No claim
of zero in-flight IO after retirement. The separate startup
exit, font-file/face, MPV general DataSource and dynamic output,
Exo renderer/Dolby Vision/passthrough and actual HDMV 16-class
gate remain open. No full admission, no changes to frozen
workflow, main, signing/release, certificate/TOFU/pin or Portable.


## 39g - real Android diagnostic reconciliation / MPV Dolby Vision candidate (2026-12-02)

- Starting HEAD 506c1ec19c61d61c02be0d2207f2ca468083d722, latest actual run 46802824671 (candidate job 143193326199 failed, receipt job 143214512786 succeeded). Original trigger 1edfa93db1d2796e73d25cdd156ad8a069b8599d; no new trigger.
- Exact 28-row evidence map, fixed upstream sources and all remaining providers: [ANDROID_JAVAC_46802824671.md](ANDROID_JAVAC_46802824671.md) (blob c896a80734d0caf5c0b3e1aa693a1d7fc7675dfb). 18 source-candidate records (including two new DV calls), nine open, one partial font record with a latent file/face call. This is not a reduction of the 28 actual diagnostics.
- MPV DV production projection uses existing native video-chain update return, owner entry guard, real long-result receipt, and app policy/surface reconciliation. Five exact source replays succeeded. No new Android build. Added only the declared MPV nested class, native dual-ABI command/key check and actual AAR javap signature check. Existing class-family/delta checks remain strict.
- HDMV remains unresolved at last real exact-class-delta gate; no broadened 16-class allowlist or altered existing payload. Actual old/new runner AAR/compiler evidence is unavailable here. Remaining Exo runtime/factory, MPV audio-spdif, startup, ordinary I/O and exact font file/face not admitted. Full not triggered; no signing, CI workflow or release changes.
