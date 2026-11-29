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
