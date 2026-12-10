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

## Source-built Java 21 host toolchain (Linux x86-64)

The tracked [Gradle daemon criteria](../gradle/gradle-daemon-jvm.properties) remain `JETBRAINS` and major `21`; the platform Foojay URLs are fallback download locations, not proof that a JDK was used. The original Linux URL selected a JetBrains 21.0.10 JBRSDK with JCEF provisioning package that was unavailable in this environment. We did not switch vendor, install an older SDK or change that file. A complete, local headless SDK was instead rebuilt from [`jbr-21.0.13.1+9`](https://github.com/JetBrains/JetBrainsRuntime/commit/03394265dd30a62b87d02d6e2e3145a3f5813bb3), commit `03394265dd30a62b87d02d6e2e3145a3f5813bb3`, tree `2f2b7e18ae9e495833ebf251b46b36b39c0355ec`. The same tag/object was confirmed on [JetBrains Git](https://github.com/JetBrains/JetBrainsRuntime) and [Google's AOSP mirror](https://android.googlesource.com/platform/external/jetbrains/JetBrainsRuntime.git/+refs). The source object is independently pinned, not a signed JetBrains binary or a substitute for one. Headless describes the Linux build JDK, **not** an Android TV feature change.

### Rebuild inputs and recipe

1. Use a disposable checkout of that exact JBR source. Confirm the commit and tree above before applying [the local diagnostic-only patch](../scripts/fingmi593-jbr21-diagnostic-api.patch), SHA-256 `cf1788bf8879d14b1bc54d03a039079fbce7f4ca4a4a01ffa38416f5885469b2`. The unmodified tag failed in `jvmtiEnhancedRedefineClasses.cpp` because six old diagnostic calls across that file and `vmError.cpp` still used the no-argument memory-query API. The patch only adapts those log/report calls to `os::available_memory(out)`; it does not change VM memory decisions, trust, or application sources. It is not an upstream release patch.
2. Use an authenticated boot JDK and C toolchain, not a JRE alone. Replayed on Debian 13 x86-64 with `openjdk-21-jdk-headless` and `openjdk-21-jre-headless` `21.0.13.1+2-1~deb13u1` (bootstrap only), GCC 14.2.0, GNU Make 4.4.1, autoconf 2.72 and m4 1.4.19. Use Debian archive-key verified `InRelease`, verify the `Packages.xz` digest from it, then each package's `Size` and `SHA256`. The build had X11/Xext/Xrender/Xtst/Xt/Xi/Xrandr and associated protocol/transport headers, ALSA, fontconfig, D-Bus and CUPS. Include **both** `libcups2-dev` and `libcupsimage2-dev` of the same version (`2.4.10-3+deb13u2` tested); the latter contains `cups/raster.h`. No package maintainer scripts ran in the isolated replay. If using a local extracted prefix, relocate autoconf's data and trailer paths to that prefix (`autom4te_perllibdir`, `AC_MACRODIR`, `AUTOM4TE`, `AUTOM4TE_CFG`, `trailer_m4`, `M4`) and point CUPS, fontconfig, X11, ALSA and D-Bus configure paths to the verified headers/libs. Do not put external `jpeglib.h`, `jmorecfg.h`, `jerror.h` or multilib `jconfig.h` ahead of JBR's **bundled** headers: they have different symbol names. The replay kept those external headers outside the include prefix and rebuilt the two affected JPEG objects.
3. From the isolated JBR root, `git apply --check /path/to/fingmi593-jbr21-diagnostic-api.patch` and then `git apply` it. Representative Linux build with trusted normal system headers (for an isolated library prefix supply the package paths as noted above):

   ```bash
   bash ./configure --with-conf-name=fm593-jbr21-local --with-debug-level=release \
     --enable-headless-only --with-vendor-name='JetBrains s.r.o.' \
     --with-vendor-version-string='JBR-21.0.13.1+9-fm593.source.0339426' \
     --with-version-pre= --with-version-build=9 --with-version-opt=fm593.source.0339426 \
     --with-vendor-vm-bug-url=https://youtrack.jetbrains.com/issues/JBR \
     --with-boot-jdk="$BOOT_JDK" --enable-cds=yes --disable-warnings-as-errors \
     --with-freetype=bundled --with-jvm-features=shenandoahgc --with-native-debug-symbols=none \
     --with-jobs=6 --with-memory-size=7600
   make CONF=fm593-jbr21-local images
   ```

4. Run `bash scripts/fingmi593-jbr21-smoke.sh "$JBR_SRC/build/fm593-jbr21-local/images/jdk" "$FRESH_SMOKE_OUTPUT"` from 593. The local build exited 0, `javac --release 21` compiled real Java and the headless JPEG round trip was `13x7 / 651 bytes`. The [JetBrains advisory](https://support.jetbrains.com/hc/en-us/articles/40457160195602-Compromised-eMudhra-certificates-update-and-verify-JetBrains-IDEs) aliases were absent from its default public SDK trust store. The tested Linux `lib/modules` digest was `e714be3930246f5ccde4be65b4c895349979ef6f1b7cb41354a5763d164ab5c8`; per-build hashes are evidence, not a bit-reproducibility guarantee.

The verified Gradle 9.7.1 distribution SHA-256 was `acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a`. In a fresh `GRADLE_USER_HOME`, set `org.gradle.java.installations.paths` to the rebuilt SDK, `org.gradle.java.installations.auto-detect=false`, and `org.gradle.java.installations.auto-download=false`. Launch Gradle with the Debian boot JDK and `--offline --no-daemon --info :app:help`; require that **Starting process 'Gradle build daemon'** names the rebuilt SDK's `bin/java`, rather than relying on `--version`. It did so on exact 593 `f90ec860a5faf7ce2c9aa36336cab8435922363b`; settings resolution then stopped at uncached Foojay `1.0.0`. This proves daemon selection, not App compilation. Actual Leanback compilation still needs the pinned public build dependencies and the approved coherent media input set, including the real MPV class/API combination and both native ABIs. No binary, APK, signing material, changes to the daemon criteria or other branches are included.

### Verified Leanback build bootstrap

A follow-up offline run against unchanged 593 source `8e6fed038e6eba1b55be72897ae445c8c71ccaf2` used that JBR, resolved the exact Foojay 1.0.0 plugin, and executed `:buildSrc:compileGroovy`, `:buildSrc:classes`, and `:buildSrc:jar` successfully while attempting `:app:compileLeanbackDebugJavaWithJavac`. Commons Compress 1.28.0, its exact Codec 1.19.0, IO 2.20.0 and Lang 3.18.0 dependencies, both parent POMs, and their JUnit BOM were checked against the published [Maven Central checksums](https://repo.maven.apache.org/maven2/org/apache/commons/commons-compress/1.28.0/) and byte-compared with [Google's Central mirror](https://storage.googleapis.com/maven-central/maven2/org/apache/commons/commons-compress/1.28.0/). Neither the Gradle distribution's other library versions nor stub POMs were substituted.

For a narrow clean-room replay, [the bootstrap SHA-256 list](../scripts/fingmi593-public-bootstrap.sha256) records 20 **public build inputs**, not a complete dependency lock or a release receipt. Collect the files from Maven Central, [the Gradle plugin portal](https://plugins.gradle.org/plugin/org.gradle.toolchains.foojay-resolver-convention/1.0.0), [Google Maven](https://dl.google.com/dl/android/maven2/com/android/tools/build/gradle/9.5.3/) and the official Android repository corresponding to their relative paths. Use `m2/` for the Maven layout, `gradle/` for the distribution ZIP, and `sdk/` for Android ZIPs. Verify exact bytes from that staging directory with `sha256sum --strict -c /path/to/fingmi593-public-bootstrap.sha256` before extraction or execution. Keep the file Maven repo scoped to this build and use a fresh Gradle user home. It supplies official POM/Gradle metadata, not fabricated replacement metadata. There is no tracked build configuration change.

The SDK archives were verified against the official [SDK XML](https://dl.google.com/android/repository/repository2-3.xml) checksums and sizes: API 37.0 revision 2 plus Linux Build Tools 36.0.0/37.0.0. Both extracted `aapt2 version` commands ran. AGP 9.5.3's entry JAR and published Gradle metadata matched Google, but an App compile using the verified SDK still stopped at AGP classpath dependency resolution. The lock does not establish that AGP's public transitive graph or a complete matching custom player dependency set has been acquired. Keep those two gates separate; there is still no compiled Leanback App or test APK from this run.
