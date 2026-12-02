# Fixed TV 5.9.0 private media boundary (2026-12-02)

Base b213fca48d47d9093dd6a349706dcdaa842e1864; only dev/fingmi-5.9-clean.

## Read-only upstream evidence

TV d3a0b84b24cf6628d72a4dbc2be453875b005536: app/build.gradle blob 4db9cae3dcf725ee039bcfe8307dd320039d2f83 uses fileTree(dir: "libs", include: ["*.aar"]); only hook-release.aar (5816 bytes, 179856a41a3e03ce569f00a66b8a82ca1071830c) and tvbus-release.aar (3184 bytes, 2fda22082087a1702436717c72efe05b65efe5ca) are in app/libs. libs.media is androidx.media:media:1.8.0, not private Media3.

FongMi/media public Releases listing is empty; direct release-1.11.0-fongmi ref returned 404. Successful [31571172760](https://github.com/FongMi/media/actions/runs/31571172760) and [31570623136](https://github.com/FongMi/media/actions/runs/31570623136) have empty Artifacts lists. FongMi/Release 5.9.0 and module contain APKs/catalog, no AAR. Public repo license Apache-2.0 does not establish a license for unavailable private binaries. Repository-wide artifact/tag listing rejected by connector allowlist; not evidence of nonexistence. No AAR payload obtained, no ZIP/class/javap or SHA-256 claim, no APK reverse engineering or substitute binary.

Five complete public source trees inspected for the five exact class filenames and AAR filenames: 3c2cbe8a (9123 entries), 9dae39e9 (9166), 32c122e4 (9166), 2bc20785 (8613), 21fef476 (9201), no hits for the five classes or AAR. Source names are not binary evidence. Earlier menu candidate evidence remains unchanged.

## Reviewed host projection (source replay, not Android verification)

Late owned-host projection uses exact fixed source and staged recovery-port bytes. It does not alter upstream, recovery staging plan, Xray or existing native/ABI/signing gates. 39 unique source anchors replayed, Git blob hashes verified against original and staged inputs. Both ISO import variants checked. Results:

- `app/src/main/java/com/fongmi/android/tv/model/ModuleViewModel.java`: `551c2aaf56af718ec99f4bc8e064d79a3ff52100` -> `a765e22db8b5bceae59f4ec31ab73012b63e457b`
- `app/src/main/java/com/fongmi/android/tv/player/engine/PlayerEngineFactory.java`: `d01769375e7da9c488d23278fb59979e43f53424` -> `057b5b940cf6c8aa170451c10fb6ae8f3532a6a4`
- `app/src/main/java/com/fongmi/android/tv/player/media/MediaItemFactory.java`: `c62d527ae4c8e22f228055981957991ae1be3f40` -> `2214cacc5522779cfe05daa6a18be2a3cda20cf6`
- `app/src/main/java/com/fongmi/android/tv/player/exo/ExoMediaSourceFactory.java`: `591bac5944a2e1b95b3ac73a25dfa1eb678b4830` -> `bdea72d8d9c6c957674c7e9134494b4ca7b47cff`
- `app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerEngine.java`: `968e64bc90344a0053b2b1783ac5d42d5ac06489` -> `85d9e5eab30abe5fe076f7f317aadb25f62cb52f`; relocated `591539b00eec1f5a5eaf58b51e0ad14552ed3857` -> `4d846c471a308c5210b24a0e69f7667a52962f18`
- `app/src/main/java/com/fongmi/android/tv/player/PlayerManager.java`: `6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa` -> `2ba9aec7fa88ce9bdc7368105e036229d34c92a7`; relocated `8438623589ce64f6eca9589d9f5947c274d1a2c8` -> `da4215e39d80554ac8fa836f92beaea1cd740d73`
- `app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEngine.java`: `cdd833c714e878850c2a192d1fe426c3f0b5a532` -> `26037db80a4dd6596710c77fb2e165c4134cee48`

BD-J module is explicitly unavailable (no runtime receiver, test/install path or successful state); Exo private navigation removed, recognized ISO is rejected on Exo rather than silently opening as ordinary media. Existing MPV ordinary disc path is unchanged; actual disc/menu behavior is unverified. Explicit DRM selects Exo only; MPV rejects direct explicit DRM, and license acquisition failure no longer silently falls back. Standard DRM config retains scheme, license URI, headers, force flag and multisession, validates recognized scheme plus HTTP(S) or non-forced manifest URL, rejects local/inline/unknown license forms. No extractor key injection. Xray RTSP DRM rejected before source open; ordinary RTSP unchanged. Existing MediaDrm provider and proxy factory retained. A pure-JDK 16-case policy contract and 7 exact-source negative mutations are wired into the existing full host projection; not executed at source commit. No claim of full host or device verification.

## Deliberate unresolved blocker

CmgConfiguration.fromMediaUri is the only fixed TV CMG classifier; no public grammar/class or verified AAR. Removing the classifier or guessing a suffix could pass protected input as ordinary HLS. Retained existing import and classifier unchanged, so candidate remains compile-blocked until an authoritative fail-closed classification boundary is available. This is not a replacement implementation or a successful adaptation. No downgrade of any CI gate. Existing frozen workflow only produces unsigned candidate APK if all gates pass; signature/install/update/device verification remain separate and unrun.
