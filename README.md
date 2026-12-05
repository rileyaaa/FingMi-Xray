# FingMi-Xray | 5.9.0 适配归档

基于固定公开 FongMi/TV 5.9.0 的独立适配线，保留 FingMi-Xray 的播放会话 Xray 与 Android TV 网络恢复能力。已完成指定源码的完整 Android 构建、四份 unsigned APK 验收，以及原正式证书签名与私密真机测试版发布；**不是 5.6 正式稳定版的升级包，真机运行尚未验收。**

## 双线归档与下载

两条产品线分别保留，不合并；下列为实际分支名，正式稳定线是仓库默认分支。

| 产品线 / 分支 | 用途 |
| --- | --- |
| 正式稳定线 / [`FingMi-Xray_5.6.3-xray.2`](https://github.com/rileyaaa/FingMi-Xray/tree/FingMi-Xray_5.6.3-xray.2) | 固定 5.6.3 正式版，双 ABI 已签名 TV APK；[v5.6.3-xray.2 Release](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.6.3-xray.2)，[源码](https://github.com/rileyaaa/FingMi-Xray/commit/b4de568a614db061602e60821b1827405844c81b)，[正式 CI #45654771289](https://github.com/rileyaaa/FingMi-Xray/actions/runs/45654771289) |
| 适配线 / [`FingMi-Xray_5.9.0-adapted`](https://github.com/rileyaaa/FingMi-Xray/tree/FingMi-Xray_5.9.0-adapted) | [5.9.0 真机测试版（已签名 prerelease）](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.0-xray.1-test)；[最终 CI #47088437801](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801)，[原 unsigned 验收工件 #15713054803](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801/artifacts/15713054803) |

### 5.9.0 真机测试版

- [GitHub Release（非 Latest）](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.0-xray.1-test) 提供四份沿用 5.6 正式证书的 APK 和原 `receipt.json`；TV 选择 Leanback，手机/平板选择 Mobile，再按设备系统支持的 ABI 选择 ARM64 或 ARMv7。
- 包名 `com.fongmi.android.tv`，versionName `5.9.0`，versionCode `590`，minSdk `24`。现有 5.6.3 正式版 versionCode `563002` 更高，不能正常覆盖降级安装。请用干净测试机，不卸除现用正式版。
- [签名验收 #47501408407](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47501408407) 与 [发布验收 #47503501156](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47503501156) 均成功，四包原签名、Manifest、ABI、lib/ 字节摘要及 16 KiB ZIP alignment 已验证；发布的五个附件均逐 ID 下载复核。测试 tag 指向原验收 Source，不指向归档、签名或发布提交。
- Release 附件是长期下载入口；原 Actions 工件保留固定历史链接供追溯，有保留期限，不能拿其他跑次的 APK 冒充本次产物。正式稳定线继续使用原正式 Release；真机测试版不设为 Latest。

## 固定验收

- Source：[5bc9a497d0e3dcc4f5aa13c5aee5332ff88876a0](https://github.com/rileyaaa/FingMi-Xray/commit/5bc9a497d0e3dcc4f5aa13c5aee5332ff88876a0)；Trigger：[78d806caa1b80cd0e73996ab4c77034c2e21b36e](https://github.com/rileyaaa/FingMi-Xray/commit/78d806caa1b80cd0e73996ab4c77034c2e21b36e)；[固定回执](https://github.com/rileyaaa/FingMi-Xray/blob/1694a767959881961d66d675f9b5581973b2544f/ci/last-run-summary.md)（回执提交 `1694a767959881961d66d675f9b5581973b2544f`）。
- [Actions #47088437801](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801)：candidate `144190661590` 和 receipt `144216613464` 均成功；2026-12-03 完成。
- [unsigned-host-release-47088437801-1](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801/artifacts/15713054803)，artifact ID `15713054803`，四包全过 ABI、R8、16 KiB ZIP/ELF、同跑次 AVIF ARM64/ARMv7 真重编及逐包摘要校验。工件外层 ZIP SHA-256 `501928f873133c945665b4751ff1046a46755971335601ab66b683bbcf6e98a3`。
- TV Recovery 真 Java 212 项断言、既有 19/19 变异拒绝；Spider 实际投影正反例、LinkProperties 与 DLNA 21 项受控断言、错误脱敏 4910 个合成测例通过。真实 Android 两宿主编译与四份 unsigned Release APK 另有完整构建证据。
- 逐包 SHA-256、字节数、工件保留信息、原日志索引和设备验收边界见 [VALIDATION_5_9.md](docs/VALIDATION_5_9.md)。本次归档文档 HEAD 不替代以上固定 Source/Trigger/回执。

**尚未验收**：真机安装与实际运行、覆盖升级、实际 Android TV/手机播放与待机恢复、设备 GPU/DLNA/原生运行能力、全部媒体格式或受保护内容功能，以及最终第三方分发权利闭合。四份 APK 的正式证书签名和静态完整性已通过，不能据此宣称真机通过。编译、受控 JVM/Android 测试、APK ABI/ELF/ZIP 与真机运行是不同证据；不以新版本号冒充升级兼容。

## 固定来源与重建

| 输入 | 身份与用途 |
| --- | --- |
| FongMi/TV | 5.9.0；commit `d3a0b84b24cf6628d72a4dbc2be453875b005536`，tree `82953e314d3009f039bb220db05ca537e0eadc92` |
| FongMi/media | 固定 `3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d`，依实际消费合同进行受审源码投影和 native/AAR 重建 |
| Xray | 保留 v26.7.28 对应已验证黄金 JNI 行为和 retained AAR 输入，不将其他候选 Core 当成已采用 |
| 构建 | Java 21；TV Gradle 9.7.1 / AGP 9.5.1；SDK37 编译，固定媒体工具链、ABI 与实物摘要依锁及脚本 |
| AVIF | 固定同源 JNI、libavif/dav1d/libyuv 真链，ARM64/ARMv7 实际重编并绑定到两宿主；不回退不合格旧库 |

此分支保存独立模块、精确上游来源锁、迁移脚本和回归，不在 Git 工作树中复制一份完整 TV 宿主。正常构建从固定公开树物化候选，再执行受审 port、实际依赖和同跑次产物验证；不是把 5.6.3 改版本号，也不是只 clone 后直接 assemble。

- 来源、license、固定 blob 和历史依赖证据：[UPSTREAM.lock.json](UPSTREAM.lock.json)、[DEPENDENCIES_5_9.md](docs/DEPENDENCIES_5_9.md)。
- 唯一现用 [01 候选验证 workflow](.github/workflows/01-当前源码编译与APK验证.yml)：分支门禁限定 `FingMi-Xray_5.9.0-adapted`，保留手动入口与仅 `.ac-trigger` 的 push 路径；物化固定树、`migration/build-libraries.py`、完整 native/AAR/宿主构建、无签名导出。只在另行授权重建时按 [验证手册](docs/VALIDATION_5_9.md) 使用正常入口和匹配新 source 的 full 门铃；不修改历史门铃或回执来冒充新验证，不签名、不发布。
- 关键实现与检查保留在 `migration/`、`xray/`、`libxray/`、`tv-recovery/`、`tests/`、`recovery/`；固定输入、实际消费与验收门不能因归档删改。媒体与上游的许可证分别适用，仓库许可证见 [LICENSE.md](LICENSE.md)。

## 里程碑与历史证据

| 里程碑 | 固定证据 |
| --- | --- |
| 固定宿主、播放器/原生库与双 ABI 组合验收 | [full #47003094803](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47003094803)、[第二轮完整验收记录](docs/evidence/full-audit-round2-final-47003094803.md) |
| AVIF 原生预算与四项恢复/脱敏修正 | [#47056979239](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47056979239) 暴露 AVIF 入场预算；[合批 #47068902235](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47068902235) 真 AVIF 与内层四包过，但既有 DNS reset close mutation 漏拦（18/19），未交付 |
| 独立 AVIF 保底 | [源码 04288c49](https://github.com/rileyaaa/FingMi-Xray/commit/04288c49abeadb1a4714d0bdca285272b6f0c5a0)、[全绿 #47077451738](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47077451738)，只保留 AVIF 预算/禁止 fallback，作为历史验收而非最终包 |
| 最终四项合回与负控闭合 | [5bc9a497](https://github.com/rileyaaa/FingMi-Xray/commit/5bc9a497d0e3dcc4f5aa13c5aee5332ff88876a0)、[#47088437801](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801)，四项产品内容保留，修复既有负控断言，全部正式 unsigned gate 通过 |

原 README 的逐轮进展完整保存在 [归档前固定 README](https://github.com/rileyaaa/FingMi-Xray/blob/1694a767959881961d66d675f9b5581973b2544f/README.md)；逐轮详细来源、故障和局部/完整验证仍在 [依赖记录](docs/DEPENDENCIES_5_9.md)、[验证记录](docs/VALIDATION_5_9.md)、`docs/evidence/` 与 Git/Actions 历史，早期未运行或失败状态只描述当时阶段。

旧开发与实验分支名称只作为历史证据，不再是活动入口：原 `dev/fongmi-upstream-adaptation` 固定来源 `572fb8ecbb8ecd3382c358ebd02691ba633bfadb` 曾有独有提交；原 `archive/fingmi-5.9-four-fixes-edf53d02` 固定来源 `edf53d0245a8f827746e677f3a7c4ddbf71f1c83` 是本线祖先。相关固定来源与回执继续按历史 SHA 追溯，不重写原始证据。当前只保留上述两条产品线。归档收尾只同步实际分支门禁与受其影响的精确 blob pin，不触发构建、签名、发布，不改变产品逻辑或验收范围。历史文档中的旧分支名及 unsigned 阶段结论属于当时记录。

本项目不提供影视资源、第三方 Spider、Xray 节点或代理服务。不因 unsigned 构建验收而声明第三方分发许可已完成。
