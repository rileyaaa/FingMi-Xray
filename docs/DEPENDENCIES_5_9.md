# TV 5.9.0 依赖与迁移记录

当前状态：BOOTSTRAP_ONLY_UPSTREAM_NOT_IMPORTED。上游源码、独立补件、自有业务分别管理。精确 root/tree 与保留路径身份见 [UPSTREAM.lock.json](../UPSTREAM.lock.json)。

## 上游原件

- FongMi/TV 5.9.0，commit d3a0b84b24cf6628d72a4dbc2be453875b005536，tree 82953e314d3009f039bb220db05ca537e0eadc92；仓库 GPL-3.0。完整产品导入必须保留固定树中除上游 .github 外的全部 1363 个受追踪 blob 路径。各上游二进位仍需单独核对适用许可证与分发义务。
- Gradle 9.7.1、AGP 9.5.1、Java 21、compile/target SDK 37；API36 Robolectric 仅为测试运行时，不能代替 SDK37 编译。Build Tools 与 platform revision 以实际 runner 解析及 package metadata 为准。
- 导入前核查发现现有 fork 两个参考树只包含 654 个对应 blob 路径，709 路径（698 个独有 blob，100658732 bytes）没有可复用的现存对象证据；固定 TV tree 不能直接在目标仓库解析。正常 Git 对象导入及整树读回尚未完成，不用不完整的文字复制冒充完整源码。

## 自有模块

- xray、libxray：与维护锚点及旧开发分支的 subtree 一致，现有直播分组/频道规则、单播放会话、导入/安全边界保留。libxray 仅为依赖容器，不含已验证稳定版 AAR。
- tv-recovery：选择旧开发分支已审阅的独立模块 subtree；相对于维护锚点，仅 Coordinator 与其 JUnit 测试不同。恢复条件、过期回调与重复完成守门必须保留。宿主接线待固定 TV 导入后重新正向适配。
- tests/recovery 下仅保留必要合成回归、旧 JNI 行为 oracle 和对照源，不作为产品 Java/native 输入。旧 dev 中其余源审查与历史测试不迁入；待宿主接线时选取必要回归。历史结果不是本分支新运行结果。

## 独立补件

| 项目 | 当前来源及状态 | 构建/ABI/验收与回退 |
| --- | --- | --- |
| Xray Core 稳定版 | XTLS/libXray v26.11.9 (5a0f7d8d1c28b34afb5727b04b26a10f6dbac7e3, MIT)；XTLS/Xray-core v26.11.9 (676eaf66f8f05d4d558ee7a74b4736623d3feeb9, MPL-2.0)。正式 go.mod 要求 Go 1.27.3。 | 需同次构建匹配 bindings/JNI，arm64-v8a 与 armeabi-v7a，固定实际产物摘要；旧候选 23/26、API2/API3 与 TOFU 未闭合。VMess QR 相容层独立 4/4、37/37，不是本分支已迁移或正式 converter 已通。不预先替换既有 v26.7.28 维护基线。 |
| Media3 / MPV / FFmpeg | 固定 FongMi/media 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d；旧版本缺真实 setLibraryLoader、MpvDecoderMode、ProgressiveIsoCache 等 5.9.0 消费合同。 | 只允许匹配的合法同源实现或可验证真实源码重建；不得使用未知 AAR、空壳、删能力或无权分发 AV3A。完整 Java/JNI/双 ABI/许可证及实际媒体能力均待闭合，失败停止，不混装旧依赖。 |
| #114 真实 EPG 宿主 | 旧分支保留 fixed replay、历史定向 JVM 与数据层证据。 | 真实 Leanback App/Looper/LiveData、late worker/main queue 与 eager 单变异仍须执行。不能用合成测试替代真实宿主，不重跑明确拒绝的 F3/115/116 动作。 |

新增补件必须记录缺失原因、官方来源/版本/commit、实体 size/SHA-256、许可证、放置与构建方式、ABI、实际测试与回退。当前没有合格的新 APK 或稳定 Core 产品产物；安装/覆盖升级/设备验证均未完成。

## 最小回归入口（迁移后待执行）

- `python3 tests/test-tv-network-recovery-reentry.py`：真 Java Coordinator，受控 Hooks。
- `python3 tests/test-xray-normalizer-parity.py`：旧链接归一化对照。
- `python3 tests/test-xray-error-sanitizer.py`：错误脱敏。
- `python3 tests/test-xray-session-races.py`：真控制器，Android/Binder/config 测试边界为替身。

没有 Android Gradle 根工程或可直接执行的 APK 构建。沿用原 01 路径，当前只提供手动来源及构建前验收；完整上游源码、必要接线和匹配依赖到位后在同一入口增加产品编译，不带旧诊断、签名或发布工作流。

## 干净分支导入前验证

基准提交 `2b67fefa5d8048e2c63d855932f615b6233f118d`。正常 Git 2.47.3 对官方 TV 固定 commit 的一次浅 fetch 在当前容器止于 DNS（Could not resolve host: github.com），没有取得对象；不使用镜像、文字重建或跨仓库不存在的 tree。新增 `tests/verify-tv-import.py`，只在已正常获取真实 TV 对象的同一 Git object store 中，核对固定根 tree、1363 个 leaf、物理 Node 双 ABI，并在独立临时 index 生成精确候选 tree。上游 README 原 blob 放入 `docs/UPSTREAM_README.md`，保留 fork README；上游 .github 排除，其他源路径不变。无 commit/ref/push、无签名或产品执行。实际合成 Git 演练 4/4（完整 union 与原 index/ref 不变、冲突拒绝、gitlink 拒绝、共用对象库）；真实 TV 导入仍未运行，不能用合成 tree 替代。

### Node.js 双 ABI 来源

TV `970862c65bfe3eda1179759cfa7bc65aa584772a` 引入 modular runtime。固定 TV 的 `nodejs/build.gradle` 与 CMake（blob 838ab4d9b35c65211562262fa8603f825e2ae5af）要求两 ABI 的真实 libnode.so，node_bridge.cpp（0d6c982d5eb216c8c2812f9ab159d694a7f79c24）直接链接 node::Start。固定原件：arm64-v8a 48803656 B / Git 7d67394af0372548427e861114347e6823aa1024；armeabi-v7a 42630016 B / Git b3ee38e42c29663d4eca7d7fef290a2959603fa2。尚无物理 SHA256/ELF 证据。

同作者独立来源候选 [FongMi/nodejs-mobile](https://github.com/FongMi/nodejs-mobile/tree/ac92bb5aa74840aa9ba7f76ca9b812be442b6357)，fongmi 分支固定 ac92bb5aa74840aa9ba7f76ca9b812be442b6357，Node 24.20.0 lite，NDK r27d (27.3.13750724)、target API24、16KiB 链接参数、strip-unneeded。构建配方 blob d5594a485e2ff89799c9349dc12e0cad56cac4b5，android_configure.py blob 8310a9ffe850665f34a4369b27e785aa2e765115。LICENSE blob 9cc3315dd388a004c225620b30c5806bba3151d5（157609 B），根 MIT 条款及第三方通知须随匹配产物保留。lite 去除 ICU、inspector、sqlite、amaro，不默认等价于全功能版本。已查四个作者公开 Release（v24.20.0-android.0/.1/.2、v18.20.4-16kb-fongmi.1），双 ABI 文件大小均与固定 TV SO 不符；fongmi 分支 actions/runs 查询返回 0，无确证 lite 对应工件。独立来源/许可尚未闭合，不把同作者仓库当作字节匹配，不分发未核实 SO。正常 runner 先取真实 TV 物理 hash、ELF/Start/DT_NEEDED、16KiB，再核独立 producer 匹配、对应源码与完整 notices；不省略 Node、不混装 libc++。

### 新分支已实跑的模块证据

JDK 21.0.12.1，Linux 容器；通过 Git blob 重算验证新分支真实 Coordinator 657dd853d5cb93e317b3ab5d81c988c55dfc09b2（SHA256 736f4ce9fd4caacf33c33313dfcf4432badddf61499638d66d931c47bd383469）及 XrayLiveAutoRules 3c8e3896d8d94d394be4ca7cdeae00ce287fbd94（SHA256 7c0e7a64ce4baf3cd48e90e71a210c00e966e3b2da13c974fa2a38fb7d9a562e）。新增独立 `tests/CleanModuleSmoke.java`（SHA256 32ae29ccaaac0aaa21f6af84be34e9481a6fcffd385130e274f4e0da39aac0b8），真实 javac --release 21 与 java -ea：Coordinator 24/24、直播规则 18/18，共 42/42。四个实际负对照分别拒绝隐藏 Home 开始恢复、重复完成缩短 delay、过期 generation 提交、默认土耳其语 locale 替代 Locale.ROOT；均编译成功并在预期断言失败。受控 Hooks，不是 Android/真机。原大型 RecoveryReentryHarness 本地传输副本 blob 不符，未执行原 153/18，不能冒充该结果。完整保留的四个回归待正常 runner 从 Git checkout 执行。

### Xray 换核门

不换现用整套 v26.7.28。新分支 pin store blob fb0eb72e84431e45097b07f0a79190a719020d9b，share security blob 2ee1c193c72c7f6cf7bc39150eb69dea9cd9bf32，与维护基线一致。默认校验不得转 insecure；明确不安全节点才进入证书探测/TOFU，首次 pin 仅在所属操作成功时持久化，已有 pin 必须精确比较，改变拒绝。两固定 Core verifyPeerCert/verifyChain 相同仅为既有静态证据，候选 CA 池路径差异须实际验收。受控真实 TLS/Hysteria2 握手、默认信任 CA/主机名及不受信任拒绝、已有 pin、首次信任成功/失败不写、证书更换拒绝、旧分享链及 API2/3 行为与同次双 ABI bindings/JNI 全部通过才允许替换。不关闭校验、不用 mock 握手作为通过。当前这些新稳定版运行项均 NOT_RUN。

### 正常 Actions 验收入口

唯一入口 `.github/workflows/01-当前源码编译与APK验证.yml`，手动 workflow_dispatch，限定新分支，contents: read；本地 YAML 与四段 bash 语法检查通过。实际 runner 尚未执行。正常 Git 拉取当前分支固定 commit 与官方 TV 固定 commit，同一 object store 生成隔离候选 tree；首次标记 PASS_TV_SOURCE_TREE、NODE_PHYSICAL/NODE_ELF、PASS_TV_IMPORT_CANDIDATE_TREE。独立运行保留四个模块回归及预装 SDK37 package.xml/source.properties/android.jar 验证；不安装 SDK 或接受许可，不写 Git refs、不上传、不执行 Android Gradle 或发布。此入口不是完整产品构建或 Node 分发许可证明。

## 2026-11-29：真实来源预检与恢复接线批次

- GitHub [run 46220001967](https://github.com/rileyaaa/FingMi-Xray/actions/runs/46220001967)，job 141212343440，workflow_dispatch @ caf2563fe957b45364a993939f6466da6394c580，completed/success。原始日志确认 TV 固定树 82953e314d3009f039bb220db05ca537e0eadc92 / 1363 文件；真实 runner union tree def641acd8193136b268b141e3e237de5ac09339 / 1423 文件；JDK 21.0.13.1，完整保留四组回归 PASS（Coordinator 153 assertions/18 mutants）；SDK android-37.0 rev2 / android.jar 43044472 B / SHA256 bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177，Build Tools 37.0.0。没有源导入提交、Gradle 或 APK。
- Node ARM64 SHA256 2c591838e691f3d0f18f4c5e4232a75f467a08cea33d8637aa6ea5a8d47bc416；ARMv7 SHA256 e9a2f2e6489398fb8968134f75ed385e27563ff2c56ec614b224d354e298511b。两 ABI ELF、4 个 PT_LOAD 均 16384、node::Start export、16KiB congruence PASS，NEEDED libm/libdl/liblog/libc++_shared/libc。注意 nodejs 为独立 runtime 构建模块，固定 runtime/build.gradle 排除 libc++_shared.so，实际设备仍需匹配宿主共享 C++ runtime。另查同作者 nodejs-mobile 全部可见 runs 为 0，上游 nodejs-mobile/nodejs-mobile 可见 6 个 releases 未找到匹配 size/digest。精确 producer/完整许可证未闭合，公开仓库不提前推入未核实 Node SO；不删减完整 runner 候选中的任何 ABI，不分发。
- 已实查候选 tree 在目标 GitHub object endpoint 返回 404，原 runner 本地对象未持久化。当前容器 ServiceUnavailable，不能做正常 Git 传输或执行新脚本。没有假造源提交或重试原预检。正常导入使用 migration/stage-candidate.py：真实 Git fetch 固定 TV、已验 caf2563 基线与当前分支；先确认历史 union 精确 def641ac，再生成当前 raw tree 与 14 路径 ported tree。runner 只生成本地 commit/worktree，保留全上游对象与两 ABI。公开持久化需在独立分发门闭合后，由正常获准 Git 推送新分支非强推；不能把 runner tree SHA 当作服务器已有对象。
- migration/recovery-port.json：14 路径逐个复算真输入 blob、唯一 edit、结果 blob（其中 Home/Site、恢复适配、DLNA、Loader、OkHttp、OkDns、Glide、ImgUtil、回归、Gradle wiring）。只迁恢复宿主与三自有模块的依赖接线；保留原上游业务、原签名配置与版本参数，未迁完 Xray Live/VOD/114。ImgUtil 先在 5.6.3 真原件验证旧 fork 五处增量，再原样应用 5.9.0，保留上游 loadImage 修复。旧文件不覆盖；本批为真源 replay，不是 Java/Android compile。
- 唯一 01 workflow 改为下一阶段正常 module build：固定 Git candidate 本地提交、真实 catvod/tv-recovery library 与 JUnit（包括旧 proxy selector 16 例）、独立 Node bridge AAR 双 ABI，核真实 Node payload、JNI symbol、DT_NEEDED、ELF/16KiB；无上传或发布。真实 AGP 9.5 默认 NDK 28.2.13676358（官方 release notes），CMake 3.22.1，SDK 下载关、Gradle 9.7.1 ZIP 摘要固定，SDK37 jar 摘要与既验输入一致。两个独立模块步骤互不因 Node 缺工具而掩盖 recovery 结果。新脚本与新 01 未运行/未编译，本地服务不可用，不能宣布通过。原预检记录仍有效，不重跑其 JVM 或 SDK 枚举。
- 保持 Xray v26.7.28 整套基线；同一旧 AAR/bindings/JNI 仍需恢复至候选，换核证书安全门不变。Media3/MPV/FFmpeg 原缺口、真实 app Leanback、114 正反例、完整 APK/安装/覆盖升级/设备测试均未完成。main、旧分支、签名、tag、Release 不动。

## 2026-11-29：marker 触发、真实候选回执与工具链修订

- 01 触发改造 `2ffba16e4552426edf979571f941aca0bc360230`，只添加新分支 `.ac-trigger` push 条件及隔离回执 job，保留 workflow_dispatch。唯一 marker 提交 `6d4f3523a27f49c7921ba210b6785a2ab20f0cfc`；[run 46222989987](https://github.com/rileyaaa/FingMi-Xray/actions/runs/46222989987) attempt 1，event push，actor/triggering_actor rileyaaa，completed/failure。candidate job 141221649086；receipt job 141221723715 completed/success。真实 `github-actions[bot]` 回执 `02526c8771939208fb1ca63b7ac4afeb93bf09bb` 仅新增 `ci/last-run-summary.md`（blob 20033e66c6a3b6a48b991899fedd80d3e6862459），核对无递归 run。原回执明确 job log unavailable，不伪造日志。回执身份和 candidate 结果已读回。
- 原始 candidate 日志：PASS_PRIOR_CANDIDATE_IDENTITY；14 个 PORT_SOURCE 全通过；raw tree cec9a0cc265339f773b1afa50435f4ea3a93a863 / 1427 files；ported tree 1ac01a24c24d1f29a593603d77db404852099f60 / 1431 files；runner local commit 6f5ca64e8e96038178dd32cdcbcd2017340b62ec。此为真实 runner 本地 Git 对象和工作树，不是远端源码导入。
- Gradle 9.7.1 实际下载并启动，恢复/catvod 在 daemon 选择失败：固定 TV gradle/gradle-daemon-jvm.properties blob 5c34300fa6dcc608b3e326737a7a19e54a1910fd 要求 JetBrains JDK21，与预装 JDK 冲突且不自动 provision；尚未执行实际 compile/JUnit。Node 步骤独立失败：preinstalled AGP default NDK/CMake missing；该 run 映像 ubuntu-24.04 version 20261122.23.1 的[固定官方清单](https://github.com/actions/runner-images/blob/ubuntu24/20261122.23/images/ubuntu/Ubuntu2404-Readme.md) blob 695c232c4d7884d69b6d0c48fc56fffbba7d499a 列 NDK 27.3/29.0/30.0 与 SDK CMake 3.31.5/4.1.2，不列 28.2.13676358/3.22.1；不把清单当实体检查。
- 修订只改隔离验证：核固定 daemon criteria blob 后仅在 disposable library 副本删除该文件，显式 JAVA_HOME/Gradle daemon JDK21，关闭 toolchain auto-detect/auto-download，保留 Gradle checksum、SDK37 jar hash、源树。Node 优先精确 NDK28.2/CMake3.22.1；缺失时仅允许映像记录的明确诊断组合 NDK29.0.14206865/CMake3.31.5，并核实实际 package revision、clang++、CMake 版本、原 Node Gradle blob ce351d5dea5828a387bad7b61e9c52ffcc5912d1 后只修改隔离副本。原双 ABI、libnode 原件 SHA、ELF/16KiB、JNI、NEEDED 门不降；即便替代诊断成功也明确失败退出精确工具链门，不算原构建已过。无 SDK 安装、许可接受、工件上传或分发，C++ runtime/设备与 Node producer/license 仍未证明。
- 修订 01 不改变 trigger；候选只读 job 捕获三个阶段实际 stdout/stderr 临时日志，各最多检查最后 250 行、每阶段至多 4 个固定白名单标签，单日志超过 16 MiB 则省略。无原始日志通过 job outputs；隔离回执 job 复核最多 12 标签并仍检查真实 run/attempt/job 身份、branch tip，非强制唯一回执写入。无需同一运行内下载 job log API。局部本地合成验证通过：capture 白名单/敏感内容拒绝/阶段上限/清理及非法目录拒绝；toolchain 缺件、诊断组合、精确组合、revision drift 拒绝。不是新 Android/Actions 验收；本轮不再次更新 marker。
- 并行 Xray 宿主源复核：旧分支 reviewed_live_host.json blob 9fde26c6e9d5073dbe098c3d9f2c8da993558c88，固定 TV 三条真源逐一重算原/派生 Git blob，LivePlaybackController f2c114f8 -> c7f79c6e（9 edits），LivePlaybackHost 27324f62 -> b8774f56（3），LiveActivity 23900c3a -> f636c8e1（24）全部匹配；共享 OkHttp a1805002 -> ae6f304f（4 edits）与当前 recovery port 完全相同，后续合并不得重复应用。仅源重放核对，三条尚未写入新 port；需合批复核 VOD、settings/import/share、播放 owner、114、manifest 与新增文件，不把单独三条当完整宿主。保留 v26.7.28 Core+bindings/JNI，签名/覆盖升级及媒体缺件门不变。

## 2026-11-29：修后真构建与诊断回执

- 唯一 marker 5427e1c0c6815d8ebc4c76b178733a9f76601128（target e36067b3bbe59c3ea718f79baf3420aa55e3c330，UTC 04:08:35.647Z），[run 46223481613](https://github.com/rileyaaa/FingMi-Xray/actions/runs/46223481613) attempt 1，push，actor/triggering_actor rileyaaa，completed/failure。candidate 141223184776 failure，receipt 141223627857 success；bot commit 24d4cda661bb8406b497e2a300aa6a5f3ae7683e 仅修改回执，blob fccd975396fc58fc16cd9c4d613d53120e177ace，9 条真实白名单标签，0 artifacts。
- 真实 raw tree 5f937d048bb7f9f909f68aefbe1f4b6a612dcd5a / 1428 files，ported tree 95d343c685513028efab81744d41030ab6f71f08 / 1432 files，local commit b101254660e8c55efc6e624ec1c6d16f819cb26c，14 路径全过。JDK 21.0.13.1；Catvod、TV Recovery compileDebugJavaWithJavac/bundleDebugAar/assembleDebug 实际成功，Recovery NetworkRecoveryCoordinatorTest 2/2。Catvod 定向 testDebugUnitTest 在 debugUnitTestRuntimeClasspath 取 org.robolectric:nativeruntime-dist-compat:1.0.18.jar 时 Maven Central HTTP 429，16 例未执行，非断言失败。
- Node 精确 NDK28.2.13676358/CMake3.22.1 缺失；诊断 NDK29.0.14206865/CMake3.31.5 真构建 AAR 32025811 bytes / ea1d110f9fe2e06b1eb8151de1cd5833e57992b66c6c12e8f82ecfc0119c16a2；原 libnode 双 ABI SHA 不变，bridge arm64 1107096 bytes / d272da1b6e5f285778983942e185b0f119104a3f92cc4ba0842a02d072cd226a，armv7 704192 bytes / 95580e8ab0ca269a3d841f326210c68917e15e67c3fa1b28696c96b7e5a6e749，ELF/JNI/DT_NEEDED/16KiB 双 ABI 守门 PASS。按设计不算精确工具链通过，设备/C++ runtime/Node producer license/APK 未闭合，不分发。
- Catvod 修订仅在已构建的 disposable library 副本、运行定向 JUnit 前删除唯一不使用的 Robolectric testImplementation；固定 build.gradle blob 1a401c03e62cb84b2c5f14cf63578681386eccc7、唯一测试文件 blob fd7bafd2683b279e7790b16ba941cca15f94337a，16 个 @Test，真 OkHttp/socket，非 Robolectric runner。拒绝额外 test source set、文件、test.gradle override 或 blob drift。真实候选/产品依赖、16 例、生产代码、其他依赖、断言不变，不设 returnDefaultValues、不换替身。Python 本地固定真 Gradle 文件加合成测试内容 6/6（正例、额外文件、variant、override、test drift、Gradle drift），真实 Gradle/JUnit 待验；如实际需要 Android runtime 则保留失败。
- 并行已独立核对剩余 38 个 reviewed media 源重放、4 个自有新增文件及固定上游缺席；连同前批3个 Live 和共享 OkHttp，42条历史 reviewed media/live 全部精确复算，OkHttp 不重复。#114 后续4个 EPG edits 及3个 Browse/LiveMetadata diff 7/7 固定输出吻合；其计划 blobs 6d9036ef7056fb3dc5ecb2f123cadf8a08971f0f 和 0513216ae1c316c32bb6126884f9a4fa7b6ea9d9；合并时保留全部后续 edits，不退回旧 review。主 Manifest 旧 fork 唯一差异为移除 REQUEST_INSTALL_PACKAGES；5.9 新 RuntimeInstaller 依赖独立 runtime 包安装确认，不能直接删除或把权限视作已获准。reviewed Updater 保留 runtime notice、禁止主 app APK 自更新；主 Manifest、MpvPlayerEngine、五个 old-media-compat 路径仍未闭合。ProGuard 原 fork 增量为 gomobile 两条 keep 加说明，DanmakuApi 旧新上游 base 相同。合并 host 计划的单次连接器调度触及调用上限，尚未写入；不称为新 runner staging 或 Android 宿主已验。
- Xray 配方固定维护锚 f03faa5d：builder 53be6168ee484548549ef99ff558b6dc2cd3dfb2、fetch script c489ce7a184027cc7516c6ab462113007db71382；保留官方 v26.7.28 容器与黄金 v5.6.0-xray.5 配套 API v2 bindings/双 ABI JNI，不直接以官方 AAR 替代。官方 ZIP 和两份黄金 APK Release digest 与旧配方吻合，实体未取，AAR/JNI lock 仅为预期身份；换核仍需真实 TLS/HY2、TOFU/pin、旧分享和配套 bindings/JNI。
- receipt 完成后才写后续修订；本批无 YAML 变更、无第二次 marker 更新、无新 run。main、历史分支、签名、tag/Release 不动。

## 2026-11-29：单一 ac-run.log 回执冻结、精确 SDK 门与宿主计划落地

- 最后一次 01 YAML 修订 93f760e6c4cb272473e2e532f830c5a79cf9fc52，冻结 blob b1d1150202c02063651cc66632a24cb046186082；trigger 条件、candidate 只读与 receipt 写权限隔离不变。唯一 marker 564e50a1c2388bf35ab5938629999534e7bfdbb7（UTC 04:19:51.855Z），[run 46224324465](https://github.com/rileyaaa/FingMi-Xray/actions/runs/46224324465) attempt 1，push，actor/triggering_actor rileyaaa，completed/failure；candidate 141225842518 failure、receipt 141226213108 success。真实回执 962158a914bbfd2f49c50fa25e58f0dc87e373cd，仅修改 ci/last-run-summary.md，blob a0a2edb9eacd4841ef5c807368b9f66e67a1bdef；0 artifacts。
- 三阶段 stdout/stderr 通过 pipefail 管线进入同一个 runner-local ac-run.log，保留 producer 的非零退出码；16 MiB 硬存储上限，超限省略回执；每阶段尾部 250 行、最多4条固定白名单标签，合计最多12条。真实日志的 CI_AC_RUN_LOG_CAPTURED 20315 3 9 与回执9条逐项对应，含 recovery 2、catvod 16 的真实 PASS 和 Node 精确套件取得标记，Job Status 与 SHA 相符；CMake drift 未入白名单，不能视为回执已记录具体错误。原始 log 不作为文件/Artifact 上传，写 job 不读取原件。合成 log 测试6/6、toolchain/throttle 8/8，固定 helper identity 核对后提交。冻结 YAML 不再修改。
- 同次 runner raw tree 866adbc1dcf511163db780b5fc95f7a190371f93 / 1428 files，ported tree afa6d6c291eb16aab837d57ff78a28a8dbf17c0b / 1432 files，local commit 73f6240e0ea5cbdae163a2fb3ea4c7fd460e89b1，14 路径 staging。真实 JDK21.0.13.1，Catvod/TV Recovery library 构建成功；NetworkRecoveryCoordinatorTest 2/2 与 OkProxySelectorTest 16/16 JUnit 真实报告，CATVOD_TARGETED_JUNIT_NO_UNUSED_ROBOLECTRIC。未再发生 Maven 429，不重跑同一输入。后续仅在 recovery 真429或日志不可安全检查时将 Node Gradle 切离线，不新增镜像或主动重试。
- Node 精确工具链：缺少时只向官方 SDK Manager stable channel 安装所缺的 ndk;28.2.13676358、cmake;3.22.1，一次请求、stdin DEVNULL、不自动接受新许可证、已有 SDK license 文件 SHA 不变门通过。官方 package revision/path 均验证通过：NDK package.xml SHA256 1d901b6452ef3f759a7d7a09b0c3ea5d745a60a8ae9a5be06db24b893ebf8a9a，CMake package.xml SHA256 b240392c351d915ec94692aeb2076e0b486e935737997954b0454e2214b22aa9；真 Android clang 19.0.1 启动。真实首个失败 RuntimeError: Node CMake version drift；当次未记录 executable 版本原文，不能断言实际后缀或完整精确门已过。没有新 AAR；之前替代 NDK29/CMake3.31.5 的双 ABI 诊断证据保留，不再重复。
- Google [官方 AGP CmakeUtils](https://android.googlesource.com/platform/tools/base/+/studio-master-dev/build-system/gradle-core/src/main/java/com/android/build/gradle/external/cmake/CmakeUtils.java) 明确 SDK 自建 CMake 可能有 Git hash 后缀，例如 3.17.0-gc5272a5，AGP 提取数字部分。下一修订仍核精确 package revision/path、只接受第一行 3.22.1 或带 -g 加7至40位小写十六进制 Git hash 的正式 SDK 格式，拒绝 RC/其他数值/任意后缀；输出实际 version 第一行，隔离项目 local.properties 固定 cmake.dir。合成正负例8/8；实际失败是否就是此后缀与精确 Node AAR 仍待验。没有 YAML 改动、没有第二次 marker。
- 宿主计划分小批提交 15bbd018（44条）、f254f0e5（4个新增）、998ec0fd（Updater、ProGuard、DanmakuApi）；复用 migration/recovery-port.json，blob 84313f28efc294ef2661c9d1bd0f146e10babc33，原14 recovery rows 与 #46224324465 输入完全一致，新 host_rows 51 条、总65唯一，5个新增文件。固定上游 TV tree 与新分支 path/base blob 或缺席身份核对51/51，无冲突；42条历史 review 及 #114 后续7条原件重放证据保留，共享 OkHttp 去重。b01a8b01367eb519b9c64f5482a706d9d8319786 更新 stage-candidate.py 与 lock，下一 runner 会检查 plan blob/历史来源/14+51计数/7未解路径排除/每条 base 与 output blob/完整树一致。尚未执行该65路径真实 staging，旧14路径通过不代表新宿主已编译。没有远端完整源导入或产品 APK。
- MPV 宿主复核：旧 MpvPlayerEngine/MpvUtil 差异是旧 AAR 副字幕兼容层，非 Xray transport hook；固定 5.9 TV 已调用真实 SecondaryTextTrack、SubtitleOffsets 与新版字体选项，但固定 media 3c2cbe8a 公开 MpvPlayer/MpvSubtitleOptions 未提供完整对应方法，不覆写旧 compat 或虚报已解决。主 Manifest、MpvPlayerEngine 与5个旧 media compat 路径仍明确排除于65条计划，独立 runtime 安装边界、媒体真实依赖/许可、Xray 原配对 Core/bindings/JNI、完整双 ABI APK、签名覆盖升级和真机仍需闭合。
