# TV V09: same-title / same-ID site ownership

Dormant test-only entry. App reference
`640602205aece76dc5514804327bba6209356e20`. Do not enable by adding a
workflow marker here, or run V02/V06 again.

- Both Type-1 loopback sites offer the same title and raw VOD ID. The page
  must show two separately badged cards. Choose North using normal D-pad,
  wait for its detail request to be held, Back, then choose the identical
  South title. Delay begins **on the wire**, not at a guessed sleep.
- The exact new South detail HTTP body must finish **before** the first
  of two matching UI samples, on the same host monotonic clock. Only then can
  the fixture release the old North response. The same ordering applies to
  both new C search bodies. After the old body is fully written and
  a 700 ms minimum observation buffer elapses,
  reverify the same PID/window/fields in two samples; open and close the
  ordinary synopsis dialog to check the South text. Return to the results,
  reopen North from a **new** request and window, and read its distinct fresh
  title, one episode and synopsis. No media request is allowed.
- Use ordinary keyboard search B, then Back and search C, holding old B's
  second provider. After both C bodies and two matching C visible results,
  release B and prove C still owns the screen. Repeated/stale snapshots, wrong
  window or site, partial/aborted or timed-out fixture still do not prove the
  late-response stage. Normal Back and exact adb reverse-map restoration are
  required to record the final step.
- The product's 30-second search/detail timeout stays unchanged. Each latch
  is held at most 25 seconds. A normal Back can legitimately cancel the old
  socket. If the old body is not written in full, record late delivery
  **not witnessed**, not product failure or a passed phase. The host tests
  use short latches and are not a runtime estimate.

## Future one-case Android 11 trial

After existing identical same-job TV ARM64 installation and no-external-
network verification, use isolated API 30, disposable app data, one attempt.
The existing driver dictionary and unmodified VOD helper are inputs:
`run(tv, vod, ("V09","arm64-v8a",30,"1",True,True), report, deadline=deadline)`
from `runpy.run_path("scripts/media-source/v09-local/normal.py")`.
The two flags assert that the caller has verified the exact stock APK and
fresh state; never infer this from version text alone. Scope requires a
loopback-only network namespace. Reserve at least 380 s (preferably 500 s)
after installation, within the existing 1120 s budget; keep the outer
cleanup and uninstall. The only five fixed markers are in `FROZEN`;
do not publish XML/synopsis/raw ADB output. This code requests no new
device privileges; an ordinary Android UiAutomator idle timeout may prevent
a real witness and must not trigger a UI/permission bypass.

## Host evidence

`python3 -I -B test-loopback.py` uses real in-process TCP/HTTP at 127.0.0.1,
not real Android. The device composition is a double; the real normal-path
layout readers, exact accepted scopes and negative wire/window gates are
executed. `python3 -I -B test-product.py EXACT_DIR` separately compiles the
pinned real Java search and task runners plus actual extracted Leanback
methods and checks same-key reopens under a controlled callback queue. Its
source mutations are isolated negative controls, not product proposals.
`EXACT_DIR` contains the flat source names recorded with their pinned Git blob
IDs in the test. No app source change was needed based on this scope.
