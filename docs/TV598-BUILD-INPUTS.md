# TV 5.9.8 构建与可重建输入

本项目在独立临时目录物化 TV 版，不修改原上游、Mobile 或旧产品源码。上游起点 **FongMi/TV `230763ca99d8f99d25f7674d6845210d01cbd397`（5.9.8）**；原验收候选产品 `f44b60f`，新正式版保留该 TV 实现，使用本仓库固定正式签名。具体正式版、兼容性和自动化入口见 [RELEASE_BUILD.md](RELEASE_BUILD.md)。

## 可重建的固定材料

`resources/tv598/BUILD_INPUTS.json` 记录两份完整 ZIP 和四个分片的精确大小/摘要；每个分片至多 48 MiB（50331648 字节），不是单独可解压的 ZIP。材料含组件、对应源码、构建配方和授权说明，不依赖旧分支存在或旧 Actions artifact 尚未过期。

| 材料 | 大小 / SHA-256 | 对应来源 |
| --- | --- | --- |
| 媒体组件材料 | 137161679 / `b692f49079270ca290dc421d79435d481f876a339b46548c21eaa37bbc7cea3e` | 公开固定版本 Media3、MPV、FFmpeg 等及有源码的兼容层 |
| 当前 Xray 桥接材料 | 25089311 / `68dcc5eddc3ec250e83ff5fd3e8f500980268b3456b76677efdf9ce511347906` | 对应源图 `4d8fc50defb36e6a652696db18ad2a1a555f9b19`，内含 AAR、源及构建配方 |
| 当前桥接 AAR | SHA-256 `e78295d196ee20b556b3f9c812236eec6d817e1dab6a31e3e033a4b9bb9339f2` | 运行核心 26.11.9，libxray v1.261109.0、Go 1.27.5 |

`resources/tv598/reference593/REFERENCE.json` 是固定旧源码中的必要公开构建/测试帮助器和合成测试基线，核对每文件摘要再还原，不依赖旧 `593` 分支。`resources/tv598/UPSTREAM_INPUTS.json` 逐文件固定上游与手机输入（1337 份），防止维护 TV 误改其他目标。

## 重建顺序

推荐使用 `.github/workflows/tv-ci.yml` 的双架构测试构建或 `.github/workflows/tv-release.yml` 的正式构建。GitHub Hosted Runner 使用 Java 21、Android SDK 37、Build Tools 37.0.0 和官方 checksummed Gradle 9.7.1。正式签名只在编译之后的独立步骤发生，使用仓库 Secrets，不让签名值进入 Gradle 或普通测试。

本地开发可参照 `scripts/tv598/build-tv.sh` 顺序，使用足够空间的新临时目录：

1. `verify-upstream-inputs.py` 检查原上游和手机版。
2. `materialize.py <临时工程绝对路径>` 还原 TV overlay；正式未签名构建另加 `--release`。
3. `restore-build-inputs.py <新材料目录>` 按分片清单重新组合并校验两份 ZIP。`prepare-reference.py <新参考目录>` 校验并还原必要的独立旧参考。
4. `prepare-inputs.py` 按已固定材料字节及锁文件准备实际 AAR/JAR，`install-current-bridge.py` 安装与当前源图相符的双 ABI 桥接库。
5. 按 `build-tv.sh` 的官方 Gradle SHA-256 校核、SDK 和 Java 环境，执行 `:app:assembleLeanbackDebug`（分开的候选包）或 `:app:assembleLeanbackRelease`（原包名、非 debug 的正式未签名包）。不要启用 Mobile 或另外替换依赖来凑编译通过。
6. `package-test-apks.py` 对独立测试包使用临时测试签名；正式 `package-release-apks.py` 先核对两份非 debug APK，随后仅正式 CI 的 Secrets 签名步骤生成正式包并要求固定公开证书匹配。

本地只进行源码/材料和物化验证，不把它写作本地完整 SDK 编译；完整双 ABI 实际编译、签名与运行收据见 [TESTING.md](TESTING.md)。

## 版本及实现边界

公开普通依赖跟随 5.9.8，版本对照见 [DEPENDENCY_VERSIONS.md](DEPENDENCY_VERSIONS.md)。上游的未公开私有播放器组件采用可重建的公开实现，不能宣称原二进制原封不动。旧的特殊封装仅在所需功能有依据时重写或适配（详见 [FEATURE_PARITY.md](FEATURE_PARITY.md)）。SABR/部分受控分段源交给 EXO，不用缺失的 `MpvTrackSource` 私有接口强行冒充兼容；默认 MPV 音频能力不足时自动普通解码。此次正式构建另将相同回退横幅 PNG 作为正确的 `mipmap` 资源，保持画面内容和 API26 自适应图标，不关闭 release lint。

不保存 Android 系统映像、厂商转译库独立下载、签名私钥或用户节点。所有精确来源、原完整验收和调试档案可通过新分支的最初完整快照 `bdd75f9007ea55ff8f95f08a9a836c921f1ba4cf` 追溯。
