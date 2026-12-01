# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46665403877/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: d282d9a9840edf99c811d2763ccb57e1de636f14
- Event: push
- Job Status: candidate = failure
- Job ID: 142705844345
- UTC: 2026-12-01T14:59:47+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: BUILD SUCCESSFUL
- recovery: BUILD SUCCESSFUL
- recovery: BUILD FAILED
- node: PASS_NODE_BRIDGE_AAR arm64-v8a
- node: PASS_NODE_BRIDGE_AAR armeabi-v7a
- node: NODE_LICENSE_AND_DEVICE_RUNTIME_NOT_PROVEN; NO_APK_NO_UPLOAD
- node: NODE_EXACT_TOOLCHAIN_VERIFIED
- CI_DIAG recovery exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG recovery FULL_CANDIDATE_GATE_NOT_RUN HOST_ACTUAL_COMPILE SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE
- CI_DIAG recovery FULL_CANDIDATE_GATE_NOT_RUN HOST_UNSIGNED_CANDIDATE SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE
- CI_DIAG recovery FULL_CANDIDATE_GATE_FAILED ISO_URI_SDR_SOURCE_ADOPTION
- CI_DIAG recovery FULL_CANDIDATE_GATE_FAILED LIBASS_FONT_CONFIG_ADOPTION
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery Err:1 https://security.ubuntu.com/ubuntu noble-security InRelease
- CI_DIAG recovery Could not wait for server fd - select (11: Resource temporarily unavailable)
- CI_DIAG recovery Err:2 https://archive.ubuntu.com/ubuntu noble InRelease
- CI_DIAG recovery Err:3 https://archive.ubuntu.com/ubuntu noble-updates InRelease
- CI_DIAG recovery W: Failed to fetch https://archive.ubuntu.com/ubuntu/dists/noble/InRelease Could not wait for server fd - select (11: Resource temporarily unavailable)
- CI_DIAG recovery W: Failed to fetch https://archive.ubuntu.com/ubuntu/dists/noble-updates/InRelease Could not wait for server fd - select (11: Resource temporarily unavailable)
- CI_DIAG recovery W: Failed to fetch https://security.ubuntu.com/ubuntu/dists/noble-security/InRelease Could not wait for server fd - select (11: Resource temporarily unavailable)
- CI_DIAG recovery RuntimeError: native step failed: media-ports-real-sdr-gl
- CI_DIAG recovery Err:1 https://archive.ubuntu.com/ubuntu noble InRelease
- CI_DIAG recovery Err:2 https://archive.ubuntu.com/ubuntu noble-updates InRelease
- CI_DIAG recovery Err:3 https://security.ubuntu.com/ubuntu noble-security InRelease
- CI_DIAG recovery E: Failed to fetch https://archive.ubuntu.com/ubuntu/dists/noble/InRelease Could not wait for server fd - select (11: Resource temporarily unavailable)
- CI_DIAG recovery E: Failed to fetch https://archive.ubuntu.com/ubuntu/dists/noble-updates/InRelease Could not wait for server fd - select (11: Resource temporarily unavailable)
- CI_DIAG recovery E: Failed to fetch https://security.ubuntu.com/ubuntu/dists/noble-security/InRelease Could not wait for server fd - select (11: Resource temporarily unavailable)
- CI_DIAG recovery subprocess.CalledProcessError: [message withheld]
- CI_DIAG recovery RuntimeError: [message withheld]
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS MPV_UNSIGNED_APK
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS PUBLIC_MEDIA_EXTENSION
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS AUDIO_SOURCE_ADOPTION
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS AUDIO_EFFECTS_AAR_REPRODUCTION
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS AUDIO_EFFECTS_ADOPTION
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS ISO_URI_SDR_AAR_REPRODUCTION
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS AUDIO_EQUALIZER_SOURCE_ADOPTION
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS ISO_SUBTITLE_AAR_REPRODUCTION
- CI_DIAG recovery FULL_CANDIDATE_GATE_PASS ISO_SUBTITLE_ADOPTION
- CI_DIAG recovery END omitted=3

Scope: candidate library build only; no APK, signing, release or distribution approval.
