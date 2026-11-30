# Latest CI receipt

- Run URL: https://github.com/rileyaaa/FingMi-Xray/actions/runs/46491423716/attempts/1
- Branch: dev/fingmi-5.9-clean
- Trigger SHA: 4a2a2e757608f93ba923b7e8154cf910c3c4a522
- Event: push
- Job Status: candidate = failure
- Job ID: 142104724127
- UTC: 2026-11-30T19:06:10+00:00

- Log source: runner-local ac-run.log (16 MiB cap; no raw upload)

## Redacted candidate log tail (allowlisted labels and structured diagnostics)

- stage: PASS_PRIOR_CANDIDATE_IDENTITY
- stage: PASS_LOCAL_TV_PORTED_TREE
- stage: LOCAL_PORTED_COMMIT
- recovery: BUILD FAILED
- node: [no allowlisted lines in final 250 lines]
- CI_DIAG recovery exit=1 source=CHILD_STDOUT_STDERR
- CI_DIAG recovery BUILD FAILED
- CI_DIAG recovery subprocess.CalledProcessError: [message withheld]
- CI_DIAG recovery END omitted=0

Scope: candidate library build only; no APK, signing, release or distribution approval.
