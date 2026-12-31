# TV 598 isolated build inputs

**Current compiled product (2026-12-31):** `f44b60fbdaa4b97630d390d01bfa4e2646b2f1ad`, build Actions52924217209, APK artifact18311759133 (114737610 bytes, SHA-256 `66c52b0257acadfed91aaa11071c5d3f39c2ba12b235d7588d2ea090872f37ea`). Both signed APKs and all native files were independently checked. This pair includes the reviewed client-share parser corrections and MPV output-capability admission. Each ABI has15 native files:14 are byte-identical to4aa0 and only the rebuilt current-source Xray bridge differs. The13 Java JNI binding classes are unchanged. All27 ordinary exact-pair acceptance receipts and the four default-On clear-AC3 optical groups are verified; Android Xray results remain separately scoped in[TESTING](TESTING.md), not inherited from old packages.

## 给使用者的大白话结论

能公开核对的上游版本继续照上游，没有为了迁就旧代码把这些版本降回去。**但播放器里未随上游公开提供的私有组件，不能说我们已经拿到原版。** 当前用有完整源码、可重建的替代实现接上新版；它与原版的功能差异会继续验证并明确列出，不用“能编过”冒充“完全一样”。

| 范围 | 当前选择 | 原因与边界 |
| --- | --- | --- |
| 构建、Android API 与普通依赖 | 上游 Gradle 9.7.1 / AGP 9.5.3 / Java 21 / SDK 37，最低 API24；Room 2.8.5、OkHttp 5.5.1、jUPnP 4.0.0、Gson 2.15.0 等跟随原版本目录 | 原始 Gradle 与 Mobile 输入持续做差异检查，没有为了旧扩展降级 |
| Media3 公开实现 | 固定官方 1.11.1；必要字幕与播放所有权扩展有单独源码 | 不恢复整个旧 private API；实际 211 个媒体 Java 源已通过真实类型检查 |
| 原生媒体替代件 | MPV 0.41.0、FFmpeg 8.1.4、libplacebo 7.351.0、libass 0.17.5；来源见只读 593 的 `mpv.lock` / `ffmpeg.lock` | 沿用可重建输入，不宣称是未取得的官方私有二进制，也不宣称原版全部能力相同；EGL/Vulkan/直出、光碟 Java 菜单等差异见 FEATURE_PARITY.md |
| 我方 Xray | 固定现有源图；当前 TV 修改重新构建双 ABI，而非继续用修改前的旧产物 | 此项是我方新增，没有上游 App 对应版本；Android 原生行为仍要实测 |
| CI 生成测试片用的 FFmpeg | CI 系统软件包，单独记录工具版本 | 只生成测试图形和固定测试音，不进入 APK，不改变产品依赖 |

没有把“版本号相同”“来自旧分支的构建材料”“已编译”当作功能等价证明。下一步以实际入口和播放证据决定保留或重写，不为省事倒退版本。

This diagnostic applies `tv/overrides` only inside an untracked disposable copy. Original app/catvod/Mobile inputs remain identical to the clean upstream baseline. Only the Leanback debug variant is enabled; no production signer, tag, Release or ZIP replacement is involved.

Default versions in `gradle/libs.versions.toml` remain upstream 598 versions. Official public sources do not include all matching private Media3/MPV extension binaries. The current diagnostic uses the source-built 593 compatibility artifact plus checksummed stock Media3 1.11.1 and the reference TV caption patch to expose concrete API gaps. This was the initial diagnostic comparison. The current independently evaluated replacement and its explicit non-equivalent capabilities are recorded in FEATURE_PARITY.md; it is not the missing upstream private binary. New upstream functionality must not be silently dropped to make this build pass.

**Current durable copy verified 2026-12-31:** `resources/tv598/BUILD_INPUTS.json` and its four parts retain both complete input ZIPs. Bridge source `4d8fc50defb36e6a652696db18ad2a1a555f9b19`, Actions52923086509/artifact18313045970; ZIP25089311 bytes, SHA-256 `68dcc5eddc3ec250e83ff5fd3e8f500980268b3456b76677efdf9ce511347906`; AAR SHA-256 `e78295d196ee20b556b3f9c812236eec6d817e1dab6a31e3e033a4b9bb9339f2`. All10 production source files,13 unchanged Java binding classes and both f44b APK JNI files were checked. Durable archival commit3336e44 precedes this product. The137161679-byte media input archive is unchanged. Core26.11.9/libxray1.261109.0/Go1.27.5 stayed fixed. No system images, translator images, private keys or user nodes are archived. Earlier bridge archives remain history only.

The part limit is50331648 bytes (48MiB), not48 million bytes. Use `restore-build-inputs.py` to verify parts and reconstruct exact ZIPs; do not unzip isolated fragments. See[version comparison](DEPENDENCY_VERSIONS.md) for provenance and limits.


Artifact: Actions 52712948470 / 18225511894; ZIP SHA-256 `b692f49079270ca290dc421d79435d481f876a339b46548c21eaa37bbc7cea3e`, 137161679 bytes. Corresponding source archives, supplier materials and notices are retained in that artifact. `prepare-inputs.py` verifies both the ZIP and inner manifest. The fixed producer checkout is `8d50133253ad856672bff0b656a3a4b7ffdea421`, read only.

`TV598_INPUT_API_SURVEY.json` detects missing imported types only. It cannot prove method/API/resource compatibility. Actual Gradle compiler or assemble failures remain failed Actions runs. No stub app/component classes are generated. A later fully compiled APK still needs on-device/translated Android verification.

## Historical first input survey (not current build status)

Actions [#52716868002](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52716868002) verified and materialized 316 TV overrides plus one TV-only deletion, rebuilt the caption patch and indexed 3499 real input types. It reported 41 uncovered imports (including nested types), recorded in `migration/tv598/component-api-survey.json`. This is an incomplete import survey, not a method/signature typecheck. The first Gradle attempt failed in the diagnostic classpath task because upstream configuration caching forbids its execution-time closure; the retry disables caching for this disposable diagnostic only. No application compilation or APK success is claimed.

## Owned Java adaptation and retained history, not private upstream binaries

The 124 source files listed in `tv/media-source-overrides.json` are copied from the recorded 593 source commit into the isolated TV source layer. The input preparation checks each class's JVM SourceFile attribute, removes only classes recompiled from these owned source files, and preserves native payloads, unrelated classes and notices byte-for-byte. Signed class JARs are refused. This makes the real compatibility implementation editable and avoids duplicate DEX definitions; it does not assert API or runtime equivalence to inaccessible private upstream components. The stock Media3 control stays 1.11.1 for this diagnostic while the main upstream build/dependency declarations remain unchanged.

8dcb host results: Seek/PCM arithmetic 47 checks passed; bridge DNS ownership tests passed at 6f27. Neither proves Android behavior. The isolated 8dcb Android build still fails on unavailable upstream extension APIs; no installable APK is claimed.

### 目前特殊來源的引擎差異

当前可重建MPV没有上游私有 `MpvTrackSource` 接口，因此不编入仅为该接口服务的 `MpvSabrSource`。当前 `PlayerEngineFactory` 将SABR、分段媒体及需要受控来源身份的路径明确交给EXO，并保留SABR预载限制。这不是“MPV已通过SABR”的结论，也不是撤回三代我方新增；选择MPV的用户遇到此类来源仍会使用EXO，真实特殊来源播放未验收。该决定独立于普通MP4/MKV已实测通过，不降级版本。
