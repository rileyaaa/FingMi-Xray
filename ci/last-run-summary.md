# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/47623674673/attempts/1
- Branch: FingMi-Xray_5.9.0-adapted
- Trigger SHA: 654bde2b11fba247c5b38378461ee8c59d3fd692
- Event: push
- Job Status: candidate = success
- Job ID: 146000184572
- Candidate execution attempt: 1
- Candidate execution job ID: 146000184572
- UTC: 2026-12-06T08:41:34+00:00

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
- Artifact: unsigned-host-release-47623674673-1 (ID 15979260668)
- leanback-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 9ce77cc7b3434502e95af578204f86a8e3663736cf2467878c95b8f384504c32 | 92598645 bytes
- leanback-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 f35466d4d1d9f63dcad1f807fad94b9681f258ac3cd2fd2a24823ac2f5b0a56e | 83873855 bytes
- mobile-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 f9740ffc75fdb2349e0c8b0febe6fddcf4e433b4ea5b340f640532fa15c9c2b8 | 92478120 bytes
- mobile-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 294e861c2fa15b94c31012e7615063ce4799f104c3feafbb96a6b80ce305ea5d | 83753330 bytes

Scope: full unsigned host candidate; no signing, release or distribution approval.
