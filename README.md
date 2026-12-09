# FingMi-Xray | 5.6.3-xray.2 正式稳定线

FingMi-Xray 是基于 [FongMi/TV](https://github.com/FongMi/TV) 的 Android TV 二次开发项目，安装后的应用显示名称为 **FongMi-Xray**。项目只长期维护播放会话内的 Xray 代理与 Android TV 网络恢复，不提供影视资源或代理服务。

## 双线归档与下载

两条产品线各自保留，不合并。下列为实际分支名；正式稳定线为默认分支。

| 产品线 / 分支 | 用途与验收 |
| --- | --- |
| 正式稳定线 / [`FingMi-Xray_5.6.3-xray.2`](https://github.com/rileyaaa/FingMi-Xray/tree/FingMi-Xray_5.6.3-xray.2) | FongMi/TV 5.6.3，正式版 `v5.6.3-xray.2`（563002），已签名双 ABI TV APK；[Release](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.6.3-xray.2) |
| 5.9.0 适配线 / [`FingMi-Xray_5.9.0-adapted`](https://github.com/rileyaaa/FingMi-Xray/tree/FingMi-Xray_5.9.0-adapted) | [5.9.0 真机测试版（已签名 prerelease）](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.0-xray.1-test)；[验收源码](https://github.com/rileyaaa/FingMi-Xray/tree/5bc9a497d0e3dcc4f5aa13c5aee5332ff88876a0)、[完整 CI #47088437801](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801)、[原四份 unsigned APK 工件 #15713054803](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801/artifacts/15713054803) |
 
5.9.0 测试版已沿用原 5.6 正式证书签名，四包静态验收和 16 KiB ZIP alignment 通过，尚未真机验收。TV 选 Leanback、手机/平板选 Mobile，并按设备系统支持的 ABI 选择 ARM64 或 ARMv7。其 versionCode `590` 低于 5.6.3 正式版 `563002`，不能正常覆盖降级安装；请用干净测试机，不卸除现用正式版。5.9.0 的长期下载入口为上述 prerelease（非 Latest），原 Actions 工件链接仅用于固定构建证据追溯。
**本页仅维护正式稳定线。** 已发布版本由 tag 和原始构建证据确定，而不是由后续归档文档提交确定。

### 正式版 v5.6.3-xray.2

- [固定正式 Release](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.6.3-xray.2)；构建源码 [`b4de568a614db061602e60821b1827405844c81b`](https://github.com/rileyaaa/FingMi-Xray/commit/b4de568a614db061602e60821b1827405844c81b)；[Actions #45654771289](https://github.com/rileyaaa/FingMi-Xray/actions/runs/45654771289) 成功。
- 2026-11-25 发布的两个正式签名 APK，包名 `com.fongmi.android.tv`，versionCode `563002`。与上一正式版 .1 保持同包名和签名；在满足设备安装条件时可覆盖升级。不支持降级覆盖更高 versionCode 的安装包；遗失签名的旧安装首次迁移需另行处理。
- 发布构建通过源码回归、双 ABI 构建、DEX/Manifest、原生库、固定证书签名及 16 KiB 对齐检查。电视真机覆盖安装、播放和待机恢复尚未实测。
- 冻结后的维护锚点 [`f03faa5d6e5abb1be87f66eab7e406094790457f`](https://github.com/rileyaaa/FingMi-Xray/commit/f03faa5d6e5abb1be87f66eab7e406094790457f) 及本次文档整理不是新 APK 构建，不修改既有 tag、Release 或附件。

| 下载 | SHA-256 |
| --- | --- |
| [ARM64 TV APK](https://github.com/rileyaaa/FingMi-Xray/releases/download/v5.6.3-xray.2/FongMi-Xray-TV-v5.6.3-xray.2-arm64-v8a.apk) | `132499ac2abc137345db19c8afd6a5c3ecc1edc7b73e1f2d57d97accb8d5140f` |
| [ARMv7 TV APK](https://github.com/rileyaaa/FingMi-Xray/releases/download/v5.6.3-xray.2/FongMi-Xray-TV-v5.6.3-xray.2-armeabi-v7a.apk) | `e8879fcdcde7102776a23c7e5e3637c10d5060783575d9f8730977cb49af117a` |

历史正式版：[v5.6.0-xray.5 黄金参考](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.6.0-xray.5)、[v5.6.3-xray.1](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.6.3-xray.1)。黄金 v7 APK 是历史恢复与 Xray 行为对照，并非绝对无缺陷规范；原发布说明保留在 [ORIGINAL_README.md](docs/ORIGINAL_README.md)。

### 来源与重建

| 项目 | 固定版本 / 基线 |
| --- | --- |
| FongMi/TV 公开源码 | 5.6.3（`c616c0aa3613e87529791587a9f71b78c278c991`） |
| FongMi/media / Media3 fork | 1.11.0（`3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d`） |
| libXray / Xray-core | v26.7.28 |
| Java / Gradle / AGP | 21 / 9.7.1 / 9.3.1 |
| compileSdk / targetSdk / minSdk | 37 / 37 / 24 |

固定源码身份见 [source-baseline.json](scripts/build/source-baseline.json)，其余依赖以 [version catalog](gradle/libs.versions.toml) 和 [Gradle wrapper](gradle/wrapper/gradle-wrapper.properties) 为准。18 个播放器 AAR 按固定公开媒体源码重建，Libass/native 兼容输入及黄金 Xray 恢复证据见 [DEVELOPMENT.md](docs/DEVELOPMENT.md) 与 [RECOVERY.md](docs/RECOVERY.md)。

需要重建时，从正式 tag 的固定源码开始，按 [现有构建验证流程](.github/workflows/01-当前源码编译与APK验证.yml) 取得并校验固定依赖、准备 AAR、运行回归和双 ABI 构建。签名所需的授权及配置、命令和校验见 [开发文档构建章节](docs/DEVELOPMENT.md#7-构建)。三个现有 workflow 均为手动入口；正式发布及续发必须另行授权。本次仅归档，不触发 CI，不重签或重发历史版本。

### 使用场景

影视接口、节目单和播放地址能正常取得、但部分媒体线路直连质量较差时，可只为当前播放会话临时启用 Xray，不为整台电视建立系统 VPN。正式 .2 新增直播分组/频道自动开启规则与手机扫码填写、连续命中时复用连接，并修复播放切换、旁路请求及待机恢复边界。

## 核心设计

- **稳定基线优先**：固定 FongMi/TV 5.6.3，重点维护 Xray 与 Android TV 网络恢复；普通业务、UI 与播放器默认不主动改动。
- **默认直连**：首页、搜索、详情、普通接口等仍使用 FongMi 原有网络。
- **按需开启**：默认由用户手动开启当前播放的 Xray；电视直播支持自定义分组/频道自动开启，默认不勾选内置清单，此时留空仍保持手动模式。
- **会话隔离**：切集、切频道、换线路、换源、换播放器等逻辑播放身份变化后，新播放默认重新直连；连续命中电视直播自动规则的可代理频道可复用同一 Core 和 HTTP client，但仍更新播放身份并取消旧媒体旁路任务；同一身份内的 parser / redirect / CDN 实际 URL 变化不重置 Xray。
- **媒体旁路一致性**：Xray active 时，DRM、RTSP / RTSPT、字幕、弹幕、EPG/XML 等与当前播放绑定的远程请求遵守同一播放网络身份；远程 artwork / logo 在无法安全复用该身份时按黄金行为阻断或抑制普通直连加载。
- **本地资源保持本地**：无 scheme 的本地路径以及 `file`、`content`、`asset`、`data`、`rawresource`、`android.resource` 等 Android 本地资源不会为了 Xray 被改成网络代理请求；其它无法完整保证播放网络身份的泛用协议会 fail-closed。
- **非全局代理**：不使用 Android `VpnService`，不接管其他应用或整台设备的网络。
- **独立进程**：Xray Core 运行在应用自己的 `:xray` 私有进程中，会话结束后收口相关网络与运行资源。
- **电视网络恢复**：另外保留针对部分 Android TV 长后台、待机或 Fast Start 后旧连接失效的网络恢复逻辑；这项能力与 Xray 播放代理彼此独立。
- **旧 Android 运行时兼容**：虽然源码使用 Java 21 编译，Xray 路径仍按 Android 12 / SDK 32 等旧 ART 的实际 API 能力约束，并由源码 guard 阻止 `StringBuilder.isEmpty()`、较新的 URL codec overload、`String.isBlank()` 等运行时不兼容调用重新进入关键路径。
- **不使用上游自更新**：Home 不自动检查 FongMi/Release，设置页版本号只显示信息，`Updater` 为 no-op，应用也不申请 `REQUEST_INSTALL_PACKAGES`，避免用户升级时被上游 APK 覆盖当前 Xray fork。

实际使用原则很简单：**直连正常就直接播放；直连卡顿时再尝试 Xray；开启后不适合当前线路就关闭。**

## Xray 节点

设置页支持保存和测试 Xray 分享链接，也可以在同一局域网内通过手机向电视导入较长的分享链接。

从正式版 `v5.6.3-xray.2` 起，同一设置页提供「直播自动开启分组」和「直播自动开启频道」，例如分组 `港台,海外`、频道 `翡翠台,东森幼幼台,东森*`。支持中英文逗号、换行、`*`（任意字符），分组或频道任一匹配即可。扫码页面可单独发送规则到电视输入框，再按保存生效。

本分支源码另提供「同时使用内置直播代理清单」（默认不勾选）。勾选并保存后，内置的香港、澳门、台湾频道名称与自定义规则任一命中即可；两张自定义输入表仍可编辑，不会被内置名称覆盖。内置只按核对过的频道名称及别名匹配，不按整个地区或分组开启，也不代表每条来源都必须用代理。要关闭自动开启，取消勾选、清空两张自定义表并保存。未命中、回看和点播继续原有行为；手动关闭当前频道后，刷新或换线不立即自动开启，换到其他频道重新判断。

主要兼容：

- VLESS
- VMess
- Trojan
- Shadowsocks
- Hysteria2 / hy2

兼容目标沿用冻结发布说明：**以 v2rayN 导出的标准单节点分享链接作为主要兼容与测试目标**。v2rayN 只是格式来源，不是项目依赖；其它客户端生成的非标准链接可能存在差异。

## 当前结构

早期黄金版本的 Xray 逻辑与当时 FongMi 播放代码耦合较深，不利于独立维护和持续跟随上游。当前重构已经完成，仓库现按以下职责边界维护：

- `:xray`：Xray 配置、Service / Binder、会话控制、SOCKS 网络资源与安全逻辑；
- `:libxray`：Android 侧 `libXray.aar` 依赖入口；
- `:tv-recovery`：独立 TV 前后台网络代际与恢复协调核心；
- `:app`：FongMi 的 VOD / Live 播放身份、播放器与 UI 接线；
- `:catvod`：普通业务网络、DNS / DoH 与 Spider；
- `compat/`：当前 5.6.3 构建仍需维护的媒体兼容源码与补丁；
- `recovery/`：历史发布版 faithful 恢复、native 动态 fixture 与节点兼容证据；其中经固定 SHA 验证的 v7 行为证据用于约束 current Xray parity；
- `docs/apk-reference/`：正式 APK 的最小可复核 JADX / Manifest / DEX 文本证据；
- `tests/`：当前 `FingMi-Xray_5.6.3-xray.2` 的源码 guard、JVM lifecycle、native chain parity 与测试 fixture。
- `website/`：随固定 FongMi/TV 上游保留的静态文档站源码；本 fork 不启用 Pages 自动部署，也不维护目录 README。

这样做的目的，是让项目自己的能力尽量集中在稳定边界内，减少对现有 5.6.3 稳定播放器的侵入式修改。

## 文档

- [PROJECT.md](docs/PROJECT.md)：项目设计、职责边界与长期架构约束。
- [DEVELOPMENT.md](docs/DEVELOPMENT.md)：当前源码、构建、测试与精选维护记录。
- [AI_COLLABORATION.md](docs/AI_COLLABORATION.md)：AI 协作执行限制；用户调整开发规则时同步维护。
- [RECOVERY.md](docs/RECOVERY.md)：`v5.6.0-xray.5` 的 faithful 恢复、APK/JADX/DEX/native 证据、二进制 provenance 与 Xray 黄金行为索引。
- [ORIGINAL_README.md](docs/ORIGINAL_README.md)：**冻结**保存的原 `v5.6.0-xray.5` 发布说明；除非用户明确解除冻结，不再修改。

## 说明

本项目不提供影视资源、点播源、直播源、Spider、第三方 Jar、Xray 节点、代理订阅或代理网络服务。用户自行导入的第三方资源由相应提供方负责，请自行判断其合法性、安全性和可用性，并遵守所在地法律法规。

FongMi/TV、XTLS/libXray、Xray-core 以及其他第三方代码分别遵循其自身许可证。仓库许可证见 [LICENSE.md](LICENSE.md)。
