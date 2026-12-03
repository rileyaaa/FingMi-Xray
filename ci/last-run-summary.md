# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/47077451738/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: 98c24255cb8a909429e714fde1ac7e465f52ca41
- Event: push
- Job Status: candidate = success
- Job ID: 144152285286
- Candidate execution attempt: 1
- Candidate execution job ID: 144152285286
- UTC: 2026-12-03T10:28:00+00:00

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
- Artifact: unsigned-host-release-47077451738-1 (ID 15709680795)
- leanback-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 0353326911115fa1f644d33d04e6803ff81eb9b29f780015a8a44472435319b3 | 92582173 bytes
- leanback-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 920c4f0fc0d20a4872666d15e6271c1691d0f497dcbdfb776e6a54dc1132d594 | 83857383 bytes
- mobile-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 85abe3c3ab18158a4c03fd7d2e2875e7b786743472e4fe3be2b69dd3e00543d6 | 92461672 bytes
- mobile-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 e6ba1084a8a44f7185821ee7706fe28312f9c3988d76cf5a5035de3e718ea527 | 83736882 bytes

Scope: full unsigned host candidate; no signing, release or distribution approval.
