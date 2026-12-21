# A06: clear and reload a single synthetic TV guide

The isolated Android 11 ARM64 scope `tv-settings-cache` uses the existing temporary stock APK and read-only TV helper. It never downloads or installs modules, loads real sources, or changes product/Mobile code. No app/provider data exists outside this disposable job. The build, trigger and single checked JSON artifact policy stay unchanged. This does not execute the older A06 settings tests, L06 warm/cold journeys, or any earlier playback/security scope.

The stock Settings editor saves one nameless synthetic M3U via its ordinary controls. Both Live visits require the same station, a new full clip response, owned published play progress, a literal guide title pair, normal Back and two release observations. An ordinary Settings click clears the app's synthetic cache. Before and after, the same live source is independently read through Settings, without editing it between visits. A06 requires nonzero size before and the exact English stock zero state after. On the second Live action the same origin/station serves a different XML body; it counts only after the exact owned action and with the new two guide titles visible. The ledger rejects unexpected early, pending, partial, or late XML and wrong series/owner. Output is three fixed facts, no screen or raw source material.

Local preflight:
- `python3 -I -B scripts/media-source/a06-cache/rehearse.py .`: the five product Git blobs are checked, then original cache/EPG methods run with actual local files and HTTP, but Android View, loader bridge and XML mapping are doubles.
- `python3 -I -B scripts/media-source/a06-cache/test-cache-readback.py`: the actual settings sidecar driving guest doubles with real-focus, one-clear and unchanged-source conditions.
- `python3 -I -B scripts/media-source/a06-cache/test-hosted.py`: ordinary app-flow doubles with actual localhost requests, range accounting, publication parser, two-read release, receipt and cleanup.

No claim of all A06 settings or Android 9/HISENSE. Do not treat a failed UI-only witness as an app defect, make additional keys when focus is uncertain, or treat an existing L06 result as this A06 test. A disposable helper, the one authorized reverse port and the stock trial APK are explicitly removed; no extra outputs.
