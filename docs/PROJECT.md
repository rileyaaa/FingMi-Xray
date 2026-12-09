# FingMi-Xray 5.9.3 TV design

This branch starts from official FongMi/TV 5.9.3 commit `cdc311120b03c310f8b475ae89108b6e178a052d`. It adds private, session-scoped Xray playback and foreground network recovery to the inherited Leanback host. Catalog data is names only and optional. The stable and 590 branches are kept unchanged and are never source layers in this build.

## Component ownership

- `tv-extension`: deterministic catalog/custom decision, warm foreground eligibility, playback ownership. Keep fields free of Android-specific plumbing so real host behavior also has a testable pure policy.
- `native-bridge`: pinned upstream Go core, small compatibility projection for a single share, offline validation, local session startup. No remote subscription ingestion, shared network service, or global route.
- Leanback host owns settings, user-confirmed trust and Android lifecycle integration. The inherited host retains ordinary media and navigation. Add small, documented hooks, not a parallel version of upstream Live/Video.
- The ordinary API/DNS runtime and a playback-owned connection are distinct. Failed or retired proxy sessions cannot quietly turn required playback into direct traffic. Local content stays local.

The [parity ledger](RECOVERY.md) records the prior observable behaviors and separates policy, native offline, Android packaging, and physical tests.

## Narrow integration seams

- `SettingActivity`: one TV entrance, independent encrypted and validation-owned slot.
- `HomeActivity`, `LiveActivity`, `VideoActivity`: one foreground lifecycle hook, plus explicit TV playback admission for Live and VOD. Boot receiver is intentionally absent from the Leanback manifest.
- `ExoMediaSourceFactory` and the `PlaySpec`/MediaItem/engine selection boundary: optional private in-memory call factory provided by the owning TV session; ordinary host and Mobile paths have no scoped factory. Retire scoped calls and keep direct and scoped cache/pool identities distinct. No unsafe matching network/DRM/parser fallback is enabled to claim parity.
- `catvod/OkHttp`: first-party foreground network retirement; only Home resets ordinary API and Spider. Idle player connections can retire without canceling an active media session.
- `App`: isolated Core process does not set up launcher runtime handlers. `TvXrayService` is non-exported and listens on authenticated loopback only when owned. This path still needs actual Android lifecycle/playback verification.

Open acceptance includes pre-resolution and auxiliary-route wiring, same-station reuse, safe RTSP/DRM, phone import, actual certificate handshake cases, and physical Hisense/DLNA behavior; do not conflate owned Java code with a functional integrated product.
