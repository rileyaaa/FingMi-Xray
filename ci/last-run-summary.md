# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46837699739/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: c47d1f9c784124343d49f97718c61afa04a80a71
- Event: push
- Job Status: candidate = failure
- Job ID: 143310129036
- UTC: 2026-12-02T08:09:20+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: BUILD SUCCESSFUL
- recovery: BUILD FAILED
- node: PASS_NODE_BRIDGE_AAR arm64-v8a
- node: PASS_NODE_BRIDGE_AAR armeabi-v7a
- node: NODE_LICENSE_AND_DEVICE_RUNTIME_NOT_PROVEN; NO_APK_NO_UPLOAD
- node: NODE_EXACT_TOOLCHAIN_VERIFIED
- CI_DIAG recovery exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery END omitted=1

Scope: candidate library build only; no APK, signing, release or distribution approval.
