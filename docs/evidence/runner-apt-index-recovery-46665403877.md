# Full 46665403877: Ubuntu signed index transient recovery

Baseline: 99a10cd003a745d80fc81c9fb2735963f9f6fc25. Candidate 142705844345 failure, receipt 142735926527 success. Trigger d282d9a9840edf99c811d2763ccb57e1de636f14 matches the receipt and its direct parent. No new CI is requested by this batch.

## Actual evidence

- L1245–1329: runner's ordinary build tools update/install succeeds through its configured HTTP Azure Ubuntu mirror. This is not evidence of availability or a verified reusable cache for the separate HTTPS archive/security acquisition. Do not copy global lists, downgrade HTTPS, or introduce a new source on that basis.
- L3506–3557: media-ports-real-sdr-gl, signed Noble InRelease fetch fails with Could not wait for server fd - select (11: Resource temporarily unavailable). The original Mesa update accepts the warning and the subsequent solver cannot locate libegl1/libgles2/libegl-mesa0. L3539 step exit 1, 113.8 s.
- L4028–4061: libass font native Linux consumer's strict update fails with the same transport error, exit 100; no trusted package input. Earlier font AAR/JVM result is not native rendering acceptance.
- Previous candidate 142623681979 L3040–3050 and L3374–3384: the existing official HTTPS path has previously produced real Mesa/package provenance and exact libass9/libunibreak5 signed-index package pins and verified bytes. Those runner-local payloads are not available to this batch. The _apt warning was also present in that successful run; this batch does not change the sandbox or infer that warning is the EAGAIN cause.
- L4113–4116: menu adoption, host actual compile and unsigned host APK not run. Node both ABI AAR gates passed L4302/L4304. Do not infer new host diagnostics or APK success.

## Implementation

Only the two existing ordinary Ubuntu package preparation entry points change behavior. The shared fixed-blob runner-apt-update.py retries the same completed, exit-100 index acquisition once only for the exact observed HTTPS Noble InRelease EAGAIN diagnostic, if at least 30 s remain in the original 150 s aggregate budget. It keeps the command and sources unchanged; no retry on timeout, mixed authentication/signature/hash/TLS/HTTP or other-origin diagnostics. Successful update requires no reported failed fetch/partial success and the exact three nonempty, nonsymlink InRelease files. Mesa adds the same strict error mode, date/validity, weak-repository, TLS and isolated package-cache options already present in libass. APT still validates the original Ubuntu keyring, signatures and package hashes. Libass still selects and verifies exact per-run versions, size, SHA256, DEB control identity and linkage. Mesa's solver, install scope, dpkg ownership and loaded-library checks remain unchanged. No install/download/solver retry, no budget extension, mirror substitution, stale list fallback or third-party package source. All other modified Python files are only fixed identity updates (including the existing secondary-text provenance comment).

## Local regression, no real APT or Android

Executed Python syntax checks for the new helper and test, then the exact test file against mock subprocess and scratch release inventory. The new Git blobs match the locally tested bytes (helper f6061e8466f2b42e80c2c399073fab099c3870d8; test 41152827907c5f6ed2d67492b6b72ed4a096f11c).

Command: python3 migration/test-runner-apt-update.py

```
PASS first-success
PASS eagain-recovered
PASS eagain-still-fails
PASS signature-fail
PASS hash-fail
PASS tls-fail
PASS rate-limit
PASS other-origin
PASS wrong-exit
PASS partial-zero-exit
PASS missing-release
PASS subprocess-timeout
PASS budget-low
PASS_RUNNER_APT_UPDATE_LOCAL_FIXTURES 13 NO_REAL_APT
```

Actual runner package retrieval, SDR pixels, libass native consumer, downstream menu AAR and both host builds remain NOT_RUN for this batch. A persistent outage or exhausted budget must still fail. No new trigger; preserve existing receipt, frozen workflow, main, signing, release and all content-protection boundaries.
