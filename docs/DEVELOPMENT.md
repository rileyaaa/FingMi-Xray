# 593 TV acceptance contract
Pinned FongMi/TV source commit: `cdc311120b03c310f8b475ae89108b6e178a052d`.
Candidate Xray-core: official stable `v26.11.9`, `676eaf66f8f05d4d558ee7a74b4736623d3feeb9`.
Only Leanback TV ARM64 and ARMv7 are supported. This line does not modify old branches or the upstream Mobile experience.

A planned result is not evidence. Maintain these separately:
1. JVM/Go local contracts on synthetic non-routable data and loopback only.
2. Cold clean packaging and artifact identity for the exact revision and both TV ABIs.
3. Physical TV acceptance (clean install, saved settings, reference links, actual playback, Hisense sleep/long background/ordinary re-entry and DNS/network changes). A successful computer-only APK must not be called a passed Hisense test.

The station table records owner-approved exact Hong Kong/Macau/Taiwan names and aliases only. Default OFF is custom-only. ON is a union. Catch-up, manual mode and VOD are distinct conditions; the built-in table must never enable these itself. Never put usable shares or playback URLs in the repository or validation logs.

## Build inputs and current evidence

- Xray-core commit `676eaf66f8f05d4d558ee7a74b4736623d3feeb9` and upstream libXray API source commit `5a0f7d8d1c28b34afb5727b04b26a10f6dbac7e3`. In the Go graph these are `v1.260327.1-0.20261109052709-676eaf66f8f0` and `v1.261109.0`, fixed independently of release labels. Check `native-bridge/go.mod` / `go.sum`. The project bridge reimplements the needed legacy transformations; it does not reuse an old packaged JNI binary.
- Go 1.27.5, host Java 21, official Android SDK/NDK and Gradle as resolved in the final unsigned entry. Do not treat an unavailable SDK or an old media AAR as a passing build.
- Verified locally: synthetic JVM policy and HTTP message-chain contracts; actual pinned Go Core accepted all 44 legacy synthetic configurations and preserved the asserted KCP, Reality, TLS and URI semantics. Seventy-three policy checks and nine separate scoped HTTP checks use exact JVM dependencies and perform no network I/O. Older explicitly insecure shares that lack a trusted pin are not usable after reinstall until trust is deliberately established.
- Host integration, CTS/device compatibility and fresh TV builds are separate gates. The supported products are only ARM64 and ARMv7 Leanback APKs.

## Packaging permission boundaries

The upstream Pages deployment workflow is not part of this TV product and is omitted from this branch only. No workflow has been triggered. Only when the exact candidate has passed its offline matrix may an intentional `.ac-trigger` change on this branch run one unsigned, read-only validation. Other pushes do not run signing and this path never receives key material or publishes a release. Manually signed builds and release promotion are separate; GitHub's manual entry must exist at an existing path in the default branch. Do not change retired product branches to add a trigger.

Repository Actions Secrets are the planned ephemeral CI source. Do not place their values in shell traces, Git, ordinary test reports, or chat. The contemplated repository recovery material must be encrypted, with unlock information in separate owner custody; no key or recovery material has been generated here. Before release verify the recovered certificate equals the APK signer, both ABI identities, absence of private inputs, and separate owner permission. Same package/new signer is intentionally a clean installation and not an in-place transition.

## Local checkpoint: 2026-12-09, not an APK

- SDK input: official Google repository manifest r02 `platforms;android-37.0` SHA-1 `ed8ebf7f8822a4de5686d427f237d2fa30ff7410`; Build Tools 37.0.0 `70954e99f4c3d9d46ee70fa32624672fe7cd6ebe`; r30 NDK 30.0.16248370 `5107f898313790e449e87eee2183d9a20602dee9`. Package hashes were checked before use.
- Current real Android Xray AAR SHA-256 `62397cd726ebca37a9ddf5fc42497b76978f6b6583e31ccbe5ae0086452da154`, generated from `scripts/fingmi593-native.sh` using official Go/NDK inputs. Verified embedded classes.jar, ARMv7 (ELF32 ARM) and ARM64 (ELF64 AArch64) with all ELF LOAD segments aligned to `0x4000`, and manifest API floor 24. Preliminary AAR `903fea9d…` is superseded. The owned Settings/Store/Service and HTTP factory compile against the real current AAR, SDK37 and upstream-matched OkHttp JVM jars using `scripts/fingmi593-jvm.sh`; full Gradle APK and the rest of the host are outside that result.
- Expanded Go/Core suite: 44 successful synthetic share projections and explicit negative cases for unusable or untrusted profiles. 26 historical native cases plus 13 v2rayN and five synthetic real-shape cases. This is a buildable offline configuration proof, not TLS/live playback/interoperability evidence.
- Full TV blocker: public FongMi/TV `cdc3111` only includes hook and tvbus AARs; the app expects extra matching Media3/MPV binaries in its fileTree, without a public dependency coordinate. Official FongMi/media `b1af1b8` / `2bc2078` scans and [upstream issue 817](https://github.com/FongMi/TV/issues/817) do not supply the missing matched set. Simple source scan reported 80 nonmatching imported names for the main/Leanback host (including nested types), not a count of all incompatible signatures. The issue predates 593; the actual 593 build keys and public source were independently checked. Upstream latest release is not a usable build-input substitute.
- Missing examples: MPV EDL/native audio capture and subtitle visibility, Libass player/subtitle session and font controls, ISO/BD-J preparation, new audio-clip/type/transcript utilities, decoder/track settings and preload queues. The 590 patched media assemblies do not build the 593 consumer contract. `scripts/fingmi593-media-preflight.py` rejects missing source receipt, missing matched bytes or missing foundational APIs; a passing input gate would still need real full Android compile.
- A genuinely open Exo-only compatibility route would require explicit new scope, real ordinary formats and owned TV feature tests, and separately mark unsupported inherited MPV/disc/translation/advanced subtitle features. Do not ship a cut-down pretend 593. Exact compatible AARs plus verified origin/distribution status are the path to full parity.
