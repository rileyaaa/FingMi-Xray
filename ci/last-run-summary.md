# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46935642534/attempts/2
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: a3b0bb41e133e30d441c9badefca63156827cdc7
- Event: push
- Job Status: candidate = failure
- Job ID: 143695647707
- UTC: 2026-12-02T19:01:14+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: BUILD FAILED
- node: PASS_NODE_BRIDGE_AAR arm64-v8a
- node: PASS_NODE_BRIDGE_AAR armeabi-v7a
- node: NODE_LICENSE_AND_DEVICE_RUNTIME_NOT_PROVEN; NO_APK_NO_UPLOAD
- node: NODE_EXACT_TOOLCHAIN_VERIFIED
- CI_DIAG recovery exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG recovery ROBOLECTRIC_DEPENDENCY_PREPARATION_EXIT 0
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery FIXED_DEPENDENCY_RESULT robolectric-runtime-only-cache 1 CACHE_MISS
- CI_DIAG recovery FIXED_DEPENDENCY_RESULT robolectric-runtime-only-prepare 0 PASS
- CI_DIAG recovery FIXED_DEPENDENCY_RESULT robolectric-runtime-only-offline-verify 0 PASS
- CI_DIAG recovery RuntimeError: [message withheld]
- CI_DIAG recovery subprocess.CalledProcessError: [message withheld]
- CI_DIAG recovery END omitted=1

## Unsigned host APK export

- Status: NOT_RUN
- leanback-arm64_v8a.apk: NOT_RUN
- leanback-armeabi_v7a.apk: NOT_RUN
- mobile-arm64_v8a.apk: NOT_RUN
- mobile-armeabi_v7a.apk: NOT_RUN

Scope: full unsigned host candidate; no signing, release or distribution approval.
