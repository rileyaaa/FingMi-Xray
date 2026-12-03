# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: 78d806caa1b80cd0e73996ab4c77034c2e21b36e
- Event: push
- Job Status: candidate = success
- Job ID: 144190661590
- Candidate execution attempt: 1
- Candidate execution job ID: 144190661590
- UTC: 2026-12-03T11:26:17+00:00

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
- Artifact: unsigned-host-release-47088437801-1 (ID 15713054803)
- leanback-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 7c43b33517264d30649e6e9f15a3bdea5338ad44017961ee17c65e845467e6c3 | 92582161 bytes
- leanback-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 9c7d926231d17f8375d7cdfbc8a865a2db63a8ace945a849cae1add22a012d34 | 83857371 bytes
- mobile-arm64_v8a.apk: PASS_UNSIGNED | SHA-256 c5ef45b03a2eaa4716e4287f219359646599f6f85fcb0601741db291f8f14064 | 92461660 bytes
- mobile-armeabi_v7a.apk: PASS_UNSIGNED | SHA-256 9a9fb71a2698ba533926d6e6304446070bff74c27b0b3ea104addd77f7c8814e | 83736870 bytes

Scope: full unsigned host candidate; no signing, release or distribution approval.
