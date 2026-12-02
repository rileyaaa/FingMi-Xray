# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46850712018/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: d8aa7ca6fa7896542789d8468e7996f0f1c71098
- Event: push
- Job Status: candidate = failure
- Job ID: 143354388640
- UTC: 2026-12-02T09:30:52+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: BUILD SUCCESSFUL
- recovery: GRADLE_OFFLINE_AFTER_RATE_LIMIT
- recovery: BUILD FAILED
- node: GRADLE_OFFLINE_AFTER_RATE_LIMIT
- node: BUILD FAILED
- CI_DIAG recovery exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG recovery FIXED_DEPENDENCY_PUBLISHED_CHECKSUM_HTTP org.robolectric:pluginapi:4.16 sha1 429
- CI_DIAG recovery ROBOLECTRIC_DEPENDENCY_PREPARATION_EXIT 1
- CI_DIAG recovery MANDATORY_ROBOLECTRIC_TEST_DEPENDENCY_GATE_UNCLOSED
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery FIXED_DEPENDENCY_RESULT robolectric-runtime-only-cache 1 CACHE_MISS
- CI_DIAG recovery FIXED_DEPENDENCY_RESULT robolectric-runtime-only-prepare 0 PASS
- CI_DIAG recovery END omitted=1
- CI_DIAG node exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG node BUILD FAILED
- CI_DIAG node END omitted=0

## Unsigned host APK export

- Status: NOT_RUN
- leanback-arm64_v8a.apk: NOT_RUN
- leanback-armeabi_v7a.apk: NOT_RUN
- mobile-arm64_v8a.apk: NOT_RUN
- mobile-armeabi_v7a.apk: NOT_RUN

Scope: full unsigned host candidate; no signing, release or distribution approval.
