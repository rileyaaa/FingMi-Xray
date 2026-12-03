# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/47003094803/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: a167ebde1c29ad6e7e9cc6449053d40c5623ea91
- Event: push
- Job Status: candidate = success
- Job ID: 143900791716
- Candidate execution attempt: 1
- Candidate execution job ID: 143900791716
- UTC: 2026-12-03T01:13:00+00:00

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
- Artifact: unsigned-host-release-47003094803-1 (ID 15674305718)
- leanback-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 47f581362a05aff90570764054ff91416fcb05e2f5a608d893461fd7bff23f0d | 92582161 bytes
- leanback-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 6b20f0c72d9a17edcc632b16eb4d80bd4c21d90e6221b2d2b3690be3760ceb9f | 83857371 bytes
- mobile-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 d0e91b5e34a0aca2637abbf460ea9902ebd9e30cae5e38a3412b92ff50842a3d | 92461660 bytes
- mobile-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 c4adce2791e5bf97533d2c4052d25a9f1588fd9c47fa3439244ba350e86fa1b5 | 83736870 bytes

Scope: full unsigned host candidate; no signing, release or distribution approval.
