# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46971549193/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: 44b3a74664c28e105187a2513de4804881726312
- Event: push
- Job Status: candidate = success
- Job ID: 143787313350
- Candidate execution attempt: 1
- Candidate execution job ID: 143787313350
- UTC: 2026-12-02T22:12:24+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: HOST_UNSIGNED_APK_AUDIT R8=PASS NATIVE=PASS
- recovery: Gradle build failed
- recovery: BUILD FAILED
- recovery: BUILD SUCCESSFUL
- node: PASS_NODE_BRIDGE_AAR arm64-v8a
- node: PASS_NODE_BRIDGE_AAR armeabi-v7a
- node: NODE_LICENSE_AND_DEVICE_RUNTIME_NOT_PROVEN; NO_APK_NO_UPLOAD
- node: NODE_EXACT_TOOLCHAIN_VERIFIED

## Unsigned host APK export

- Status: PASS_UNSIGNED
- Artifact: unsigned-host-release-46971549193-1 (ID 15659113323)
- leanback-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 1b78ac17fd8ccf14c9f8b163f62a94bb1e34722827a91c7f85baeb3e180f01d6 | 92582157 bytes
- leanback-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 2a4589dddd46632c62b57737473e7c5236f88b0ba10afd37e74fa606ff55f970 | 83857367 bytes
- mobile-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 a48f98290eca398f8428c58a6ee482fa37243799c75c5699f18c3becfba32757 | 92461656 bytes
- mobile-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 e023c336c2a53022117a40f01e3f0eb082eefe862b591ef77214752868da8f18 | 83736866 bytes

Scope: full unsigned host candidate; no signing, release or distribution approval.
