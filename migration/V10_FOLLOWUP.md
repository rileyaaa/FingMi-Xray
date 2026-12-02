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
