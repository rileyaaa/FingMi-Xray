# FingMi-Xray | 5.9.0 适配归档

基于固定公开 FongMi/TV 5.9.0 的独立适配线，保留 FingMi-Xray 的播放会话 Xray 与 Android TV 网络恢复能力。Stage 5 合批完整 Android 构建、四包签名及发布回读均已通过；当前私密真机测试预发版为 [`v5.9.0-xray.1-test`](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.0-xray.1-test)。**不是 5.6 正式稳定版的升级包，真机运行尚未验收。**

## TV 直播自动使用 Xray（当前适配分支源码）

在 TV 的 Xray 设置页，填入自订分组／频道后按「保存」。**使用内置清单**默认不勾选；不勾选且自订为空，不会自动选中任何频道。勾选后港澳台内置台名和自订规则同时生效，不会覆盖自订栏位；取消后只比对原自订清单。要使用自动规则，仍需有有效节点。点播、回看和手动选择的行为不变。此变更不代表既有 APK 已包含。

内置项目仅精确比对台名或显示名（忽略大小写、首尾空白），不匹配整组，不放宽到同品牌或海外版。不是所有港澳台直播源均需代理：这是自愿启用的选台预设，未收录的别名仍可自行填写。自订规则的分隔符及 `*` 语法维持不变。台名参考[香港通讯办](https://www.ofca.gov.hk/filemanager/ofca/sc/content_108/channel_list_chi.pdf)、[澳门广视](https://www.tdm.com.mo/zh-hant/live)、[台湾公广集团](https://www.pts.org.tw/ptsfamily)及各电视台节目表；清单不含线路或播放网址。

## 双线归档与下载

两条产品线分别保留，不合并；下列为实际分支名，正式稳定线是仓库默认分支。

| 产品线 / 分支 | 用途 |
| --- | --- |
| 正式稳定线 / [`FingMi-Xray_5.6.3-xray.2`](https://github.com/rileyaaa/FingMi-Xray/tree/FingMi-Xray_5.6.3-xray.2) | 固定 5.6.3 正式版，双 ABI 已签名 TV APK；[v5.6.3-xray.2 Release](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.6.3-xray.2)，[源码](https://github.com/rileyaaa/FingMi-Xray/commit/b4de568a614db061602e60821b1827405844c81b)，[正式 CI #45654771289](https://github.com/rileyaaa/FingMi-Xray/actions/runs/45654771289) |
| 适配线 / [`FingMi-Xray_5.9.0-adapted`](https://github.com/rileyaaa/FingMi-Xray/tree/FingMi-Xray_5.9.0-adapted) | Stage 5 full unsigned 已通过，[CI #47623674673](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47623674673)、[固定工件 #15979260668](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47623674673/artifacts/15979260668)；[已签名私密预发版](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.0-xray.1-test)（[签发 CI #47642032192](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47642032192)） |

### 5.9.0 真机测试版（已签发）

- [v5.9.0-xray.1-test](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.0-xray.1-test)（Release ID `471115539`，非草稿预发版，非 Latest）：四份已签名 APK 及 `receipt.json`。TV 选择 Leanback，手机/平板选择 Mobile，再按设备 ABI 选择 ARM64 或 ARMv7。
- 包名 `com.fongmi.android.tv`，versionName `5.9.0`，versionCode `590`，minSdk `24`。现有 5.6.3 正式版 versionCode `563002` 更高，不能正常覆盖降级安装。请用干净测试机，不卸除现用正式版。
- [最终签发 #47642032192](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47642032192) 两个 Job 全绿，固定 Build Tools 37.0.0 / Java 21、官方 apksig JAR 结构化身份验证（总体及 v2/v3 各唯一签者，正式证书指纹匹配、无错误、无轮换）与 CLI 验签、签后 16 KiB ZIP 对齐、身份及 payload 不变均通过；五附件逐 ID 下载回读 SHA-256 与字节数一致。历史失败、隔离诊断及最终证据见 [验收记录](docs/VALIDATION_5_9.md)。旧 #47501408407 / #47503501156 不作为当前工件或发布证据。
- 原 unsigned 工件 #15979260668 保留，API 到期时间 `2026-12-13T08:41:13Z`；正式稳定线继续使用原正式 Release。发布 Tag 固定指向下列 Stage 5 Source，未重新编译、未改签名材料，不以历史工件替换；预发版不是正式稳定版。

## 固定验收

- Source：[6c381bd75b7054ae362a56c4768c756ac0bed6d3](https://github.com/rileyaaa/FingMi-Xray/commit/6c381bd75b7054ae362a56c4768c756ac0bed6d3)；Trigger：[654bde2b11fba247c5b38378461ee8c59d3fd692](https://github.com/rileyaaa/FingMi-Xray/commit/654bde2b11fba247c5b38378461ee8c59d3fd692)；[固定回执](https://github.com/rileyaaa/FingMi-Xray/blob/2c36dfcfb429d296c3f5b8ff76e64188fa3e3224/ci/last-run-summary.md)（回执提交 `2c36dfcfb429d296c3f5b8ff76e64188fa3e3224`）。
- [Actions #47623674673](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47623674673)：candidate `146000184572` 和 receipt `146017488722` 均成功；2026-12-06 完成。
- [unsigned-host-release-47623674673-1](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47623674673/artifacts/15979260668)，artifact ID `15979260668`，352705431 bytes；正式 full 四包验收及上传通过（保留 ABI、R8、16 KiB ZIP/ELF、双 ABI AVIF 实际重编及逐包摘要门禁）。外层 ZIP SHA-256 `b8e66addb42b7dc43a7b96e2c5194c84871497de94715cc3ff986698cbbfb0d1`。
- Stage 5 的 19 项候选合批及定向修复已绑定上述全绿跑次；原有 TV Recovery、Xray 会话与证书、播放生命周期、ISO/Motion 等回归和两宿主实际构建仍以正式 full 门禁为准。
- 逐包 SHA-256、字节数、工件保留信息、原日志索引和设备验收边界见 [VALIDATION_5_9.md](docs/VALIDATION_5_9.md)。本次归档文档 HEAD 不替代以上固定 Source/Trigger/回执。

**尚未验收**：真机安装与实际运行、覆盖升级、实际 Android TV/手机播放与待机恢复、设备 GPU/DLNA/原生运行能力、全部媒体格式或受保护内容功能，以及最终第三方分发权利闭合。四包构建、签名和附件回读通过不代表真机通过；不以新版本号冒充升级兼容。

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
- 唯一现用 [01 候选验证 workflow](.github/workflows/01-当前源码编译与APK验证.yml) 仅手动触发（`workflow_dispatch`），分支门禁限定 `FingMi-Xray_5.9.0-adapted`。仅在另行授权重建时，在 Actions 选择该分支并点 Run workflow；`.ac-trigger` 仍是 scope 输入，但提交它不会自动运行。不签名、不发布；详见[验证手册](docs/VALIDATION_5_9.md)。
- 关键实现与检查保留在 `migration/`、`xray/`、`libxray/`、`tv-recovery/`、`tests/`、`recovery/`；固定输入、实际消费与验收门不能因归档删改。媒体与上游的许可证分别适用，仓库许可证见 [LICENSE.md](LICENSE.md)。

## 里程碑与历史证据

| 里程碑 | 固定证据 |
| --- | --- |
| 固定宿主、播放器/原生库与双 ABI 组合验收 | [full #47003094803](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47003094803)、[第二轮完整验收记录](docs/evidence/full-audit-round2-final-47003094803.md) |
| AVIF 原生预算与四项恢复/脱敏修正 | [#47056979239](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47056979239) 暴露 AVIF 入场预算；[合批 #47068902235](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47068902235) 真 AVIF 与内层四包过，但既有 DNS reset close mutation 漏拦（18/19），未交付 |
| 独立 AVIF 保底 | [源码 04288c49](https://github.com/rileyaaa/FingMi-Xray/commit/04288c49abeadb1a4714d0bdca285272b6f0c5a0)、[全绿 #47077451738](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47077451738)，只保留 AVIF 预算/禁止 fallback，作为历史验收而非最终包 |
| 最终四项合回与负控闭合 | [5bc9a497](https://github.com/rileyaaa/FingMi-Xray/commit/5bc9a497d0e3dcc4f5aa13c5aee5332ff88876a0)、[#47088437801](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47088437801)，四项产品内容保留，修复既有负控断言，全部正式 unsigned gate 通过 |
| Stage 5 合批与首次定向自愈 | [6c381bd7](https://github.com/rileyaaa/FingMi-Xray/commit/6c381bd75b7054ae362a56c4768c756ac0bed6d3)、[#47623674673](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47623674673)，四份 unsigned APK 全过；[最终签发 #47642032192](https://github.com/rileyaaa/FingMi-Xray/actions/runs/47642032192) 与五附件下载回读全过 |

原 README 的逐轮进展完整保存在 [归档前固定 README](https://github.com/rileyaaa/FingMi-Xray/blob/1694a767959881961d66d675f9b5581973b2544f/README.md)；逐轮详细来源、故障和局部/完整验证仍在 [依赖记录](docs/DEPENDENCIES_5_9.md)、[验证记录](docs/VALIDATION_5_9.md)、`docs/evidence/` 与 Git/Actions 历史，早期未运行或失败状态只描述当时阶段。

旧开发与实验分支名称只作为历史证据，不再是活动入口：原 `dev/fongmi-upstream-adaptation` 固定来源 `572fb8ecbb8ecd3382c358ebd02691ba633bfadb` 曾有独有提交；原 `archive/fingmi-5.9-four-fixes-edf53d02` 固定来源 `edf53d0245a8f827746e677f3a7c4ddbf71f1c83` 是本线祖先。相关固定来源与回执继续按历史 SHA 追溯，不重写原始证据。保留上述两条产品线；另有一次性签发历史分支 `test/sign-5.9-artifact-15979260668`，最终清理提交 `47c6f776052a0477d3baa46cc0f73894a1219884` 已去除本批所有临时签发与诊断入口，恢复原回执树 `4bc820162e10979c0d69f827c6e887973cbbd4f0`，保留分支和 Run 供用户手动处理。归档收尾只同步实际分支门禁与受其影响的精确 blob pin，不触发构建、签名、发布，不改变产品逻辑或验收范围。历史文档中的旧分支名及 unsigned 阶段结论属于当时记录。

本项目不提供影视资源、第三方 Spider、Xray 节点或代理服务。不因 unsigned 构建验收而声明第三方分发许可已完成。
