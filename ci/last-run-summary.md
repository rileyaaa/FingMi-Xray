# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/47011209463/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: 41b41e41cf2330803f8a07c195207036cacc0241
- Event: push
- Job Status: candidate = success
- Job ID: 143929245212
- Candidate execution attempt: 1
- Candidate execution job ID: 143929245212
- UTC: 2026-12-03T02:09:39+00:00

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
- Artifact: unsigned-host-release-47011209463-1 (ID 15678276467)
- leanback-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 225d536a1f4663f10cb78c55c61d50b259795a6551d16f29c03fcaa094800a82 | 92582169 bytes
- leanback-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 9b2a79d3ab1e6cc2800995e6b18be1ac152cc7f1951dedeed575d22a13698e95 | 83857379 bytes
- mobile-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 60096e438afdd7f39e152ffdb899e23051068191c7c48d64e269f56c5bb13af0 | 92461668 bytes
- mobile-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 170a7bd0273c19e892410c4429be67a273bcdbd71376960ddfdf5083e927fa2f | 83736878 bytes

Scope: full unsigned host candidate; no signing, release or distribution approval.
