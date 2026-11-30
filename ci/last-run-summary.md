# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46464796459/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: df5145e29a45557c70d7cd9d35728dc013c9e2c0
- Event: push
- Job Status: candidate = failure
- Job ID: 142010433053
- UTC: 2026-11-30T16:43:07+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: MAVEN_CENTRAL_429
- recovery: GRADLE_OFFLINE_AFTER_RATE_LIMIT
- recovery: GRADLE_OFFLINE_AFTER_RATE_LIMIT
- recovery: BUILD FAILED
- node: GRADLE_OFFLINE_AFTER_RATE_LIMIT
- node: BUILD FAILED
- CI_DIAG recovery exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG recovery FAILURE: Build failed with an exception.
- CI_DIAG recovery BUILD FAILED in 11s
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery * What went wrong:
- CI_DIAG recovery Could not GET [Maven Central URL withheld]. Received status code 429 from server: Too Many Requests
- CI_DIAG recovery org.gradle.api.plugins.UnknownPluginException: [message withheld]
- CI_DIAG recovery subprocess.CalledProcessError: [message withheld]
- CI_DIAG recovery RuntimeError: [message withheld]
- CI_DIAG recovery END omitted=1
- CI_DIAG node exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG node BUILD FAILED
- CI_DIAG node END omitted=0

Scope: candidate library build only; no APK, signing, release or distribution approval.
