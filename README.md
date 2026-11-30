# FingMi-Xray 5.9.0 clean development

本分支从冻结维护历史 `f03faa5d6e5abb1be87f66eab7e406094790457f` 建立。旧开发分支 `572fb8ecbb8ecd3382c358ebd02691ba633bfadb` 只读参考，不合并其历史或整棵源码。

**当前是自有模块的干净迁移起点，不是可构建的 5.9.0 产品。** 本提交只保留 Xray、TV 待机恢复、必要回归及来源锁。实际产品底树必须完整导入 FongMi/TV 固定 `d3a0b84b24cf6628d72a4dbc2be453875b005536`，不得用 5.6.3 源码更改版本号替代。旧 app、签名目录及所有旧 Actions 入口不进入本分支当前树。

- [固定上游及迁移身份](UPSTREAM.lock.json)
- [5.9.0 依赖与验收记录](docs/DEPENDENCIES_5_9.md)

最终验收：arm64-v8a 与 armeabi-v7a 可安装、兼容更新的 APK；保留上游媒体能力、现有 Xray 导入/分享/播放/直播自动规则、待机网络恢复；正式稳定 Xray Core 与旧链接相容。编译、合成测试与设备实际行为分别记录。不得绕过依赖来源、许可证、签名或此前明确停止的边界；不自动发布，不修改 main、tag 或既有发布。

沿用原 01 文件路径作为唯一 Actions 验收入口：保留手动 workflow_dispatch，仅新分支 `.ac-trigger` 的 push 可自动触发；构建只读，隔离回执只写 `ci/last-run-summary.md`。#46225866517 真实65路径、Recovery/Catvod JUnit 2/2、16/16、现用 Xray 黄金配套 AAR/双 ABI ELF 与 Xray library/JUnit 3/3、精确工具链 Node 双 ABI AAR、单一 ac-run.log 回执通过，非 APK。01 YAML 冻结。下一批限定302个固定 Media3 source blob（5 Java AAR、原 catalog/Gradle、真实 timeline snapshot）及正式 MPV runtime 只读兼容审计入口已提交，尚未真实运行；不采用官方 runtime、旧 AAR 或无授权 AV3A。#46226851260 已实证 library-only 修订通过，65路径、Recovery/Catvod、retained Xray 与双 ABI Node 真库通过；Media3 固定302源已取到但 release unit test task 缺失，MPV signer 旧文本解析失败。已准备 AGP9 host test model 守门、真实 apksig signer API 与无 AV3A 干净祖先+86固定差量来源投影、unified consumer 接线，修订后的真 runner 尚未通过。完整宿主/媒体 native/安装/覆盖升级/签署身份/许可与真机仍未闭合。

#46227688946 已实证五个 Media3 Release AAR/5项 timeline JUnit、MPV 只读审计及 FFmpeg 无 AV3A 精确源投影/两 ABI cross-configure-only；不采用官方 runtime。新 native producer/consumer 候选固定25依赖、71作者构建/JNI/patch、1278 Media3 source，接原真实 TV AAR 输入契约；新构建未验证，非 APK。允许白名单 native-media scoped 验证，正式验收必须全量。

#46229135710 在实际 native producer 开始依赖编译前被 NDK shaderc 许可布局门拒绝；已按固定 r30 封装源码修订为精确安装源锚点 + NOTICE.toolchain 全文 + 固定上游许可原件守门。修订未实跑，未产出新 native 二进制/AAR/APK，分发仍未批准。

#46229493538 实际通过固定 NDK shaderc NOTICE 与双 ABI 无 AV3A 统一 FFmpeg native producer（两 ABI 16KiB ELF 真 SO）；整体在 libbluray 内嵌 libudfread 错误许可路径处失败，未产 MPV/JNI/AAR/APK。已按固定 gitlink 与真实 contrib 路径补齐已知嵌套源/许可预检，提前独立真实 FFmpeg JNI lane，待真 runner。

#46230443551 实际通过25项 native preflight（含固定 libudfread）、两 ABI FFmpeg/JNI、ARM64 MPV/player pair；ARMv7 MPV ELF 过但预编 NDK libc++_shared.so 未过项目16KiB门。已准备固定同NDK archive relink 与原件/ABI/notice/真实 consumer 强校验，未实跑，失败不放行 AAR；无 APK、分发或真机验收。

#46232262744 再次实编双 ABI FFmpeg/JNI 通过，MPV 被 libdvdread 官方分流 HTTP 重定向拒绝阻塞，ARMv7 runtime relink 未执行。已修订两个 VideoLAN 档案为同哈希官方 HTTPS 直连，增加精确大小及脱敏 source transport/终止诊断；本地10项合成自测通过，真实下载及后续 native/AAR 未验。

#46233568703 真实官方25依赖、双 ABI FFmpeg/JNI/MPV/Player/完整 renderer 已过；ARMv7 原 runtime 4KiB、API24 archive relink 16KiB 且2338公开导出精确一致，但11个新增或签名不同的 imports 拒绝；无 paired AAR/APK。已准备同 NDK API21+GC、仅真实 LTO 证据允许的条件第二模式、早期 fail-closed 与实际四 consumer 后置守门；9项本地 ABI 合成测试过，真实新重链未验。Node scope 跳过；详细 receipt 仍受冻结 allowlist 限制。

#46235913641 真 API21+GC ARMv7 runtime 16KiB、2338 exports/166 imports 完全匹配、两 ABI 实际4 media consumers、完整 renderer、11 AAR（两配对 AAR 真双 ABI 同次字节）均通过；host_contract 错将合法审定移植 app Gradle 当 drift 拒绝。已实现固定上游/计划/重放/候选对象逐层核验，提前真 buildSrc preflight、同次真实 VerifyMpvNativeTask/PrepareRuntimeTask 双 ABI payload，14项真源 replay 与10项合成 payload 本地检查过；新实际 host/payload、全 app/runtime APK 和设备未验，Node scope 跳过。

#46238001276 真 native-media candidate/receipt 成功：16项宿主身份、11 AAR 同次双ABI配对、真 TV native contract/MPV runtime payload 全过；NO_APK/NO_UPLOAD。实际596 Java源仍有76项 explicit imports 缺口。新 full scope 候选已准备同固定版本7公共模块（701源码）、4 JVM/Recovery/Catvod/现用Xray/Node完整库回归、同次 unsigned MPV双ABI APK、完整TV/手机源真实编译和条件unsigned split APK验证；不执行产品签名配置或读取凭据、不装/不发布，完整定制API与真机/覆盖/许可仍未闭合。新真实构建尚未跑。

#46240139664 真 full candidate failure / receipt success：18 AAR、PUBLIC_MEDIA_EXTENSION、双ABI无签名 MPV runtime APK 与 Node AAR、既有回归均过；唯一红门 HOST_UNSIGNED_CANDIDATE/full-host-actual-compile，596源仍51个 explicit imports（49外层类型），39条完整尾部javac诊断，非全部缺件。新增同源 AudioChannelMix/AudioChannelMode 独立实作候选与当前移植 Live/EPG/VOD JVM回归、未来 full 有界诊断；scope=host-source 尚待实跑，不采用局部AAR，不重跑已过native链。完整定制源码及来源许可、整包/各runtime/签名/安装覆盖/双ABI真机仍未闭合。精确最小来源交接清单见依赖文档。

#46243715957 真 host-source candidate/receipt 成功：当前移植 Live/EPG/VOD JVM 和 1118 项同源音频对照通过，common AAR 668779 B / 54a6b7fa3208acbd6ffd13c6c5783731f893567735e644657273392a45bf1710；未采用产品 AAR，未跑 Node/native/APK。新增 full scope 同跑次 common/MPV 实源重建接线、完整 class/native/payload 差量守门、真实两 AAR oracle、同跑次 explicit-import 差量及原两 flavor javac。尚未实跑新接线；余下定制 Media3（ISO/BD-J、libass/字幕、音视频效果等）仍未闭合，原签名、安装/覆盖、真机及分发不批准。详细来源与边界见依赖文档。

#46244669021 真 full candidate failure / receipt success：同跑次两个声道 API 接入及真实 MPV delegate、1118 项、其余 classes/native/payload 和16 AAR 不变通过，explicit imports 51→49；双 ABI 无签名 MPV runtime APK、Node AAR通过，完整两 flavor javac 仍红（231/233 errors，225去重脱敏诊断）。新软件 PCM source port 固定原作者6类实现、真实 common AAR 与实际5.9 AudioConfig JVM/8项 Robolectric PCM 验收、后续 full 同跑次接线已准备；scope=audio-effects 待真跑，不重跑 native/Node。硬件EQ、MPV loudness、其他定制源码、完整APK/签名/设备/覆盖/许可仍未闭合。

#46247719803 真 audio-effects scope candidate/receipt 成功：684198 B / 2018d2a01368eded120ea87665df0499e283a03d8a2d350ae13a04fb33725292 common AAR 恰9个新PCM class，固定宿主16项 JVM 和8项真实 Robolectric/JUnit通过；非完整宿主、Node未跑、无APK。新 full 候选锁定这一实证AAR，接入固定ISO edition URI/真实producer和六个同源SDR视频效果类、实际AAR delta、真实ISO工厂/固定宿主REDRAW JVM与Mesa GLES像素门，尚未执行。完整ISO缓存/导航/BD-J、libass副轨、解码器/其它效果、完整APK/签名/设备/覆盖/许可仍未闭合。

#46248778783 真 full 红：同跑原生宿主、18 AAR、MPV 双 ABI unsigned、声道1118与PCM精确 AAR复现及固定宿主配置通过；PCM JUnit 的固定 nativeruntime-dist-compat 1.0.18 Maven Central 429，Node offline 缺 nanohttpd 2.3.1；ISO/SDR与完整宿主未跑。新普通脚本在native前用原固定Gradle/可信源准备依赖并offline回读，429不重试不换源，Node实依赖离线核验，Robolectric使用本轮校验本地SDK；PCM复现与测试门拆分，独立ISO/SDR仍可验，全部门未绿禁止完整宿主。新修复未实跑。

#46251456142 真 full候选红：NanoHTTPD准备/离线/实际Node同摘要与双ABI、精确工具链通过；Robolectric detached runtimeWarm 无法选择Guava 33.4.8-jre 的JRE/Android runtime variant（无429），未跑native/PCM/ISO/SDR/完整宿主。新修复使用固定Media3 302源的实际AGP release单测compile/runtime配置，保持原生产依赖和JUnit/Robolectric版本，记录实际consumer/variant/缓存内容，online/offline与同跑次PCM图比较；不再手工构造Robolectric runtimeWarm。新修复尚未真跑。

#46252255544 真full红：原Guava variant错误未复现，实际AGP前置在固定SDK28 instrumented JAR HTTP429停止，Node准备/离线/双ABI过；无新native/PCM/ISO/SDR/host结果。未找到可复用已核摘要SDK制品，本次full-sdk-cache-only仅核现有正常Gradle缓存及offline元数据，缺失保持必需JUnit门未验/失败，不在线重试大JAR；继续独立真实AAR、ISO fragment纯JVM、视频profile及真实GLSL验证，允许结构已核同跑次AAR实际host javac诊断但全部门未绿禁止host APK。新源码/接线未真跑。

#46253321910 真full-sdk-cache-only红：两固定SDK无缓存、PCM JUnit未跑；真实原生/MPV双ABI验证模块/18 AAR、声道1118、PCM精确复现与固定配置过，显式import实测51→49→47。ISO/SDR真实assemble过、lib-exoplayer严格class delta失败，原log未列差异类。新同源ISO补丁保持原行布局（仅54/90..97），A/A'不变源、B原失败布局、C新布局同跑offline clean javac及差异摘要/行号归因，最终仍只允许外部IsoMediaSource.class替换，所有内类原字节不变；独立ISO fragment/实际GLSL前移，原强制Android测试不降。新修复未跑。

#46256540126 真full红：ISO行号归因实证及严格10新1改、43显式import、ISO3092/SDR profile309及3 GLSL常量过；libEGL.so.1缺失未进OpenGL，SDK28/36缺失原JUnit未跑，真实host双flavor javac200诊断（179 symbol/21 package），无host APK。新增普通scope java-media-effects，仅固定10 Java模块重现原3 AAR SHA/严格delta，供可信Noble Mesa软件EGL/GLES并验证实际加载库/原12像素，同时同源真实DynamicsProcessing均衡器移植与AAR/1023 JVM/bytecode门。无native/Node/SDK下载重复；全部full门保留。新代码未真跑。


#46259770662 真局部绿：固定原 ISO/SDR AAR，真实 Mesa GLSL 3、像素 12、加载包来源 7；均衡器真实 AAR 两新 class/1023 JVM/宿主 API 与真实硬件调用 bytecode 过。故意像素失败负控、Android session/JUnit、完整 host/APK/安装/设备未验。下一批接入真实 ISO bounded sector cache 及 SubtitleOffsets 值契约，严格 2 新 2 改 class、49 JVM＋5 JUnit，固定 SDK 缓存优先/官方一次准备，429 不重试。新代码未实编；不改冻结 YAML，原 full 门仍强制。详见依赖文档及 `docs/evidence/java-media-effects-46259770662.json`。


#46261326999 实际局部红：candidate 141341461704、receipt 141341520077 success，trigger 9e22bf6b0ccb977115b96bdaebe1081c5d2ad2e8、receipt ef67baea03525b250663297485a3c20fa52eac8b，原始证据 `docs/evidence/iso-subtitle-preflight-46261326999.json`。物化时真实 PORT_SOURCE ExoMediaSourceFactory base d2fdb8706c3261feb5687d676278c676e12289c1 → result 591bac5944a2e1b95b3ac73a25dfa1eb678b4830；新预检误 pin 未移植原件，尚未进入重建/SDK/JVM/JUnit。已回读固定 recovery-port manifest blob 84313f28efc294ef2661c9d1bd0f146e10babc33 的实际 row 及真实 result blob，直连 cache 调用不变，proxy 不共享直连 cache（原 GuardedPlaybackDataSource）。修复只 pin 实际 result 并核原/result manifest 及两个调用路径，不改 recovery port 或 TLS、Xray、缓存功能实现；新 helper 88ddb1cef6400e0e37fc3372153c628bf9338316，上层 pin 同步，未复跑。原 SubtitleOffsetUtil 不在 port rows，固定原 blob 不变。匹配回执后解锁，仅单次修复验证。


#46261510555 真局部红：ISO/SDR 精确复现、Mesa 12、均衡器和新 ISO/subtitle AAR 严格 2 新 2 改/8 其余 AAR 不变、49 JVM 过；实际 Gradle 在线解析 exit 0，但 pluginapi 4.16 cache 身份校验失败，Android JUnit NOT_RUN。官方 Gradle9.1/9.7 cache 目录 stripLeadingZeros 与旧 40 位假设冲突；旧日志无真实路径/摘要，未认定具体前导零。独立 Robolectric 官方 Bazel + JetBrains 固定可信清单取得 16 个预期 SHA256，新普通脚本 canonical SHA1 + 独立 SHA256 + 原 Central pluginapi 双摘要验证、9 正负例，保留实际离线图及强制 JUnit。新修复尚未跑；详见 `docs/evidence/gradle-cache-identity-46261510555.json` 及依赖文档。

#46262880607 真局部红：candidate 141346275661 failure、receipt 141347978639 success，trigger e17fa36f43c59c2b4e67fed31d3efc526cf5aa37 / receipt 113f1922edb80f29b4dadea1d1ecacbdf95049ef 直接父一致。ISO/SDR、Mesa 12、EQ、ISO/subtitle AAR 严格 2 新 2 改/8 其余 AAR 不变、49 JVM 过。12:39:14Z 真 Gradle online exit 0，pluginapi 两实际 classpath 的 canonical SHA1 与独立 SHA256 均匹配；12:39:15Z 旧 closure 将两个独立 SDK configuration 的同 G:A 不同固定版本合并后禁止共存，源码可证必拒，完整旧 manifest 未保留，不臆断其他缺项。新 helper 按实际配置严格检查、SDK 各唯一固定 JAR、拒 SDK 混入实际 classpath、保留真实 runtime/离线图/独立摘要/原 Node 门；16 项 Python 正负例待 runner。证据 `docs/evidence/gradle-scoped-closure-46262880607.json`，新 helper `ac2e62cb789295e5eb36862e701daa1522119b88`。仍只定向 java-media-effects，全部 Android JUnit、完整宿主/整包/签名/设备待验，无全量 native 重跑。

#46264079541 真局部红：16 项新 closure Python 自测实过，原 Central 固定 nativeruntime-dist-compat:1.0.18 HTTP429 阻止实际 SDK 配置闭包/强制 Android JUnit，原 ISO/SDR/Mesa12/EQ/ISO-subtitle AAR 2/2/8 与49 JVM仍过。无可核历史缓存或 artifacts，不重刷。新独立 libass-font scope 移植固定同作者 Apache-2.0 MpvAndroidFontConfig 到真实 TV AndroidFontConfig.write 消费契约，保 Android system/product、用户/Mpv 目录与 fallback aliases、原 host 原子 rename；真实 source JVM＋native host Fontconfig 正负对照，再实际 exoplayer AAR 严格新增1 class、common 不变，full 同跑接线及原强制门保留。新执行待验，非 Android libass/双轨/整包。证据 `docs/evidence/gradle-rate-limit-46264079541.json`。

#46265563136：真实 source 字体配置24 JVM及 Linux native Fontconfig 发现通过，AGP common/exoplayer 基准和新增源 AAR 均构建成功，原 class inventory/旧class字节门通过，原 non-class/native payload delta 红。历史无 artifacts，未见精确成员、不能预批准。此次只重现同一基准 SHA 双包、采集前后 AAR/classes.jar 与变化嵌套 ZIP 成员身份/AGP 中间文件匹配，原字节门零豁免；并真实 Linux libass9 独立消费 Java 配置渲染两个独立位置及空配置/过期负控，非 Android 双轨或完整 APK。新增验证未运行。证据 `docs/evidence/libass-font-aar-delta-46265563136.json`。

#46266621810 同输入 AAR 真复现：source JVM24/原生 Fontconfig discovery 过，外层172/旧 JAR962成员精确不变；仅新增 libass/ 零字节目录（Gradle/Javac）和预期4096B class。新精确占用目录门保原共享 class/nonclass/native 比较，固定完整目录元数据/新class SHA/定向候选AAR和jar SHA，1正20反真实合成ZIP对照，零其他豁免。runner Ubuntu24.04.5 libass9未装，真 native未跑；已接可信已装包或官方 Noble 签名索引先钉选定版本/SHA再下载并复核DEB、仅临时解包/实际链接，未运行，不装系统、不重跑生产native/Android/整包。证据 `docs/evidence/libass-font-exact-directory-46266621810.json`。

#46267499601 字体配置实际绿：source/AAR各24 JVM、占用目录1正20反、严格AAR/原class/资源/native不变、官方Noble libass9 0.17.1 与实际 Fontconfig 栅格两上下文及空配置负控通过，非 Android。新 `libass-position` 仅重建已验字体AAR作为输入，不重跑旧fixture；同作者Apache Java/MIT JNI、实际宿主 LibassConfiguration.Builder、两独立真实track、带符号位置位移/同时间刷新/裁切恢复/清空/关闭/字体栅格；实际新AAR严格新增6 class，Linux JNI消费，尚未执行。完整session/controller/Android JNI、强制Android JUnit及双ABI APK/安装/覆盖更新仍待验；最终APK门要求实际producer双ABI libmedia3ass.so的AAR字节及ELF/16KiB。证据 `docs/evidence/libass-font-pass-46267499601.json`。

#46268707941 定向位置 AAR 真严格新增6 class（1802378B / e0779ebb...），实际 Linux JNI 50 断言和 1750/2232/2812 像素通过，最终证据门误把 fontselect 的 PostScript 名称当路径要求而红。新最小证据判定分别核两次实际字体加载路径、完整 family/weight/slant/index/PostScript 选择、provider、唯一50及真实正像素，1正19反、加载副本SHA，不推断最终物理路径。并接同作者16处纯插入 Matroska ASS/SSA回调＋6处监听器编辑，保实际已配置 extractor 实例；同一 per-media 双选轨 native state、独立位置/offset、switch/flush/close，真AGP AAR严格增量与40 Linux JNI断言待跑。完整宿主session/transcript/selector/PlayerView及 Android实际提取/JNI/JUnit/双ABI APK/安装仍未验。证据 `docs/evidence/libass-position-evidence-46268707941.json`。

#46269969788 位置AAR精确复现、1正19反及真实Linux JNI 50/1750/2232/2812/字体选择联合门已真绿；Matroska固定源投影及新AGP构建通过，但首个 exoplayer class inventory delta 红（实际名单未输出且零 artifacts）。新局部门先记录两AAR全部实际增/缺/改及SHA，核 AGP Javac 成员归属，再以固定原码和实际 JavaCompile JDK8目标/boot/classpath/flags 独立逐字节复编，唯一可能的每owner Java8 synthetic $1 必须证空ACC_SYNTHETIC及实际构造描述符，其余共享严格门不变；Matroska原nested源体不变、实际ABI报告，4正17反和真实callback描述符、40 JNI待验。局部先新class门，之后只重现已验Linux JNI SHA作为新状态输入，不重跑旧50；全量旧门不减。Android提取/JNI/JUnit、完整session/controller/PlayerView、双ABI APK/安装更新/真机仍未验。证据 `docs/evidence/libass-state-inventory-46269969788.json`。

#46271178848 真state AAR集合及AGP Javac成员已记录：exo 944→951（仅新增7，额外为LibassMediaState$1），extractor 569→571（新增2、变6、缺0，旧$1不变），无其他载荷delta；4正17反过。独立复编前真实path门红，旧日志无逐path存在性；实际SDK36两boot、Kotlin NO-SOURCE及最后classpath输出均可核。新同一真实JavaCompile doFirst/doLast逐path存在/类型/SHA及生产任务状态取证，保留确证唯一同模块NO-SOURCE路径原样，不代填、不删除、真SDK/JAR缺失拒绝；新2正15反未跑。局部精确重现两AAR后，即使独立class证明仍失败也独立推进实际回调ABI/新40 Linux JNI，必需门失败仍红，不作产品通过；full不降标准，不重跑已过位置50。证据 `docs/evidence/libass-javac-inputs-46271178848.json`。

#46272100965 真通过libass state：实际JavaCompile 24+2/20+2、仅同任务NO-SOURCE空位、原/新完整class独立重编、回调ABI5/1/5、真实Linux JNI 40/2231/3746/2319/1561；非Android或APK。下一批真实TV双字幕选择源：保留原DecodeTrackSelector委托与AV/primary结果，实际第二TextRenderer能力选择、活跃/请求/候选/提升状态、同媒体代际手动、独立CueGroup输出；固定新common+1/exo+7严格delta、真AAR策略19745断言、Android真实选择器6项全量必需JUnit待验。局部仅一遍重建已通过state AAR精确SHA输入，不重跑旧JNI/验证；完整session/controller/PlayerView、Android提取/JNI/双ABI APK/安装更新/真机仍开放。证据 `docs/evidence/libass-state-pass-46272100965.json`。

#46273504537 真双文字选择 AAR 绿（TV 7源契约、common+1/exo+7、10调用边、19745策略断言），非Android。新批次接真实libass Session/Clock/Parser/Controller：同作者固定库加载、实际source所有权与代际选择、预载保留/取消、真实外部ASS与普通parser输出；全量新增严格AAR delta/调用边和5项Android所有权门，仍保原6项与全部门。用原 full-sdk-cache-only 取得实际双flavor宿主javac诊断，固定SDK缓存不足仍红，不绕429。Transcript/PlayerView/实际Android JNI与提取/双ABI APK/安装更新仍未闭合；历史.2两公开APK文件SHA不等于证书指纹。见 [依赖与验收记录](docs/DEPENDENCIES_5_9.md)。

#46274712559 实际全量：Session exo+10改1/13实际调用边真绿；固定SDK9/16空缓存致五组Android JUnit未运行（GLES12像素已过），真双flavor host javac 137/139 errors，137报告去重，未产host APK。新批次字体实际SFNT/TTC face与PlayerView唯一弹幕owner、LiveDanmaku主线程及代际/解绑，真实AAR+1/+3/+1与36字体JVM、4 Android view JUnit门；局部先验新改动再按原Maven来源正常恢复固定SDK一次，429停；全量门不减，冻结YAML不动。详见 [依赖与证据](docs/DEPENDENCIES_5_9.md)。

#46278753253 实证：字体/弹幕 AAR +1/+3/+1、36 JVM、10字节码边已过，固定Robolectric SDK9/16及原依赖正常取得离线核验过（同runner），真 lib-ui release task未注册而非测试逻辑失败。现修正目标 :lib-ui 的专属 release builder/model/task/execution 与原4例XML，不用ui-danmaku替代；新增真实音轨ID命令 common选择/禁用/auto/逆序与6项测试，保持所有强校验。下一轮正常 full，不动冻结YAML，详见 [依赖与证据](docs/DEPENDENCIES_5_9.md)。

#46279918340 原始实证：固定SDK与PCM8/ISO3+host video1/cache4+offset1/音轨6过；真实lib-ui task运行，四项同一view.setPlayer NPE。双字幕因已配置ISO测试模型未运行，会话未运行。现复用精确ISO model、保留各自测试/完整栈；UI测试只补stock Robolectric SurfaceHolder Rect契约，并加原stock负对照重放实际栈。独立补真VideoTransform/PlayerView十处精确改动（含缩放裁剪与恢复），新增严AAR与4例真实view测试。本轮定向host-android，不重跑已过的独立原生/PCM/ISO/音轨/字体测试；整包仍需全部原门与新门、130条历史javac未闭合。详见 [依赖与证据](docs/DEPENDENCIES_5_9.md)。

#46284274948 实际：固定Robolectric恢复过，三个Android任务因真实jacocoAgent 0.8.13离线CACHE_MISS未跑；视频Common恰+1，UI原PlayerView+3内部类字节变，通用audio delta前缀并非PCM失败。新增实际module agent原版本/发布JAR及POM核验、正常Gradle缓存/离线真实消费；视频使用真实UI JavaCompile输入、原/port独立Javac完整raw bytes和三内部类签名核验，不把观测变化直接白名单化。保留全强制门、原源/测试，不重复无改动的已过测试，继续定向host-android。详见 [依赖与证据](docs/DEPENDENCIES_5_9.md)。

#46285687086 实证：两实际module的JaCoCo 0.8.13正常缓存及覆盖开启、视频严格AAR 1/4/14通过；四组真实JUnit均在各module runtimeClasspath离线解析失败，XML为0。新增两实际release test compile/runtime/agent的联合闭包准备、固定缺失四件独立摘要、同runner全部选中外部工件/解析边与实际Test消费严格离线复核。不是四件手工缓存、非换源、不关coverage。host-android先完成四组真实JUnit；全量仍要求完整双ABI及所有旧门，历史130宿主诊断未重测，新核心保留当前组合。详见 [依赖与验收记录](docs/DEPENDENCIES_5_9.md)。

#46287620886 真红：联合在线解析 exit0，Exoplayer实际固定51/47工件检查过，UI compileClasspath旧(coord,filename)身份键冲突，未进入离线回放或四组JUnit；视频实际1/4/14仍绿。固定Gradle9.1源码证明完整artifact ID与物理文件名不等价；新检查保持真实逻辑ID/variant/边与内容，只有同一已验证正常缓存文件的不同合法ID才允许物理投影，真实重复ID/同名异内容/转换与项目产物混入拒绝。2正15反及1正11反本地实际过，真实Gradle未验；原冻结YAML不改。独立MpvConfigFileInspector缺口完成源契约核对及Java8语法阶段19断言，未接产品，未减少130历史宿主诊断。详见[依赖记录](docs/DEPENDENCIES_5_9.md)。

#46289265500 实际依赖闭包、双字幕6、弹幕4与stock SurfaceFrame负对照、几何4均过；仅Libass Session 4/5，旧fixture在init后setParameters却忽略真实参数失效通知，未激活playerParameters。固定源证实应按实际回调payload先onParametersActivated再selectTracks/onSelectionActivated。修正测试生命周期并增加旧参数、待激活、同URI不同代际、迟到旧激活及null清空断言；原产品源与五项XML门不变，真实重验待跑。UI实际core:1.7.0双ID别名同AAR/SHA，116逻辑/114物理，闭包已真过。详见[依赖记录](docs/DEPENDENCIES_5_9.md)。

#46290554231 定向真绿，固定闭包89/221、116/319，双字幕6、Libass所有权5、弹幕4及SurfaceFrame负例、几何4均过。下一轮转原full，不再单独重复定向。集中补固定宿主DefaultPositionMediaSource/EndTrimMediaSource两个真实接口：有限可seek VOD起点及单period动态真实ClippingMediaPeriod裁剪，原媒体/period身份、原始时长及释放代际不丢；直播/未知/多period/ads等保留TV原手动ending回退（未证明多period无缝裁剪等价）。真实AAR严格delta及六项实际Android JUnit待full验证；历史130诊断不预扣。Android libmedia3ass双ABI生产仍未闭合。完整候选、四APK、签名/覆盖与设备实测顺序见[5.9实测手册](docs/VALIDATION_5_9.md)。

#46292012191 唯一独立红门为固定 Robolectric SDK28 Maven Central HTTP429；Node 双ABI真实通过，VOD/宿主未运行。新同一实际Gradle工程分离SDK28/36、运行时及最终完整联合离线回放；每SDK缺件最多一次在线，不重试429；缓存完整优先offline。新增同次原生Android libmedia3ass双ABI构建/实际Exoplayer AAR及JNI/R8守门，固定libass/字体整形源与许可，不用Linux SO。当前选择既有full-sdk-cache-only，不再次下载SDK，缺SDK则真实测试门保持红，独立媒体/宿主诊断可继续。实测待跑，见依赖证据与验证手册。


#46293583044 冷缓存复验真红：NanoHTTPD固定POM 429，两SDK无缓存，离线buildSrc缺commons-compress。不再重复cache-only或探测限流服务；未找到可直接复用的已验证缓存/已批准Maven镜像，连接器不支持cache清单。独立补实际TV的MpvConfigFileInspector：固定源码词法、静态profile/include、额外字体目录与界面选项冲突，JDK21 Java8目标19+37项真实本地回归通过（非native/AAR/宿主）。新增同次真实MPV AAR严格+8 class与实际jar回归门，保留所有旧门；动态/内置profile及native完整语义待验。普通源码提交，不触发新AC，等原依赖恢复证据。

# 独立 MPV 解码模式源适配（冷缓存停跑期间）
固定 TV 的 Common DecoderMode、MPV 三模式以及真实 MpvPlayer/Builder、MpvOptions 和 MpvPlayerHosts 接线已准备；AUTO 恢复原配置 hwdec/默认3帧回退，HARDWARE 固定 MediaCodec 列表/禁止软件回退，FFMPEG hwdec=no/恢复允许回退。初始化、播放器线程切换、每文件加载与原 Dolby Vision 顺序均有实际源码连接；旧二态调用未选新模式时保持旧路径。JDK21 Java8目标40项策略实测通过，三固定消费源14处精确重放；新 same-run Common/MPV AAR 与实际 Javac 原/新 family 字节证明、其他 AAR/native payload不变及实际 jar 策略回归为 full 必需门，尚未真跑。不是 Android 解码/完整宿主；Exo DecoderManager 仍缺。无新 AC，原429停跑条件不变。见 [证据](docs/evidence/mpv-decoder-policy-local.json) 与依赖/验证文档。

# 独立字幕内容读取（冷缓存停跑期间）
固定 TV 5.9.0 的 PlaybackContentPanel/SubtitleFileContent 真消费契约补入 SubtitleContent、DefaultSubtitleContentLoader 与 MpvSubtitleContentLoader 接口；真实外置文件读取使用原注入 DataSource、固定 Media3 SubtitleExtractor 的字符集处理与 DefaultSubtitleParserFactory，捕获原 Cue 起止时间/文本/图像标记，不另造字幕解码器。4MiB 输入、20000条、100万字符上限，明确 PARTIAL/TRUNCATED/UNSUPPORTED，保留异常/中断/资源关闭，不改原Xray直连/代理工厂。JDK21 Java8目标值模型/有界读取20项与本地jar复验真实通过；Android loader/真实解析未编译运行。新增 full 严格Common/Exo/MPV AAR与5项真实解析JUnit必需门；仍缺内嵌Transcript/会话代际/预载/偏移/重试及MPV实际setter消费。历史130 javac不扣减，无新AC。见 [证据](docs/evidence/subtitle-content-local.json)。

# 外置字幕 Transcript Session（冷缓存停跑期间）
固定 TV 的 SubtitleTranscriptSession 已接共享 Common loader、实际 SubtitleFileContent(proxy)、源代际/预载提升与取消、已选轨过滤、异步重试、主副偏移和稳定不可变快照。真实 Media3 MergingMediaPeriod 把外置 track Format.id 变为 configIndex+1:external:…，严核子源身份/MIME，拒绝重复/错误ID。只对原点0、单period、非动态/直播/placeholder的外置文件时间基准交付；内嵌采样绝对时间仍缺真实 producer，parser factory 保留原渲染解析器而非伪造 transcript。JDK21 Java8目标旧20、新59实测、十次连续、local jar与三负对照；真实Android未编译执行。原内容门 Common/Exo/MPV 严格6/4/1，新Session Exo+10与5项实际Android JUnit必需门待验，历史130不扣减。详见 [证据](docs/evidence/subtitle-transcript-local.json)。无新 AC，不碰原429暂停条件。

# 独立媒体源格式解析（冷缓存停跑期间）
固定 TV 的 ContentTypeResolvingMediaSource 真消费接线：原 MediaSource.Factory/DataSource.Factory，不另造播放器或网络客户端。已知格式/本地/RTSP 不探测；仅未知 HTTP(S) MIME/后缀一次4KiB有界识别，标准 manifest MIME 或 HLS特征/MPD/SS根，原普通M3U/未知内容保留原source。真实 Loader/CompositeMediaSource 负责生命周期和迟到拒绝；仅内部子source MIME变化，原公开 MediaItem/requestMetadata/period UIDs 保留。JDK21 Java8目标43项、local jar连续10次、3负控、helper本地执行与两Android源语法解析通过；真实Android未编译运行。新增 Exo+5严格AAR和5项真实Android JUnit必需门待验。历史130不预扣，原429停跑条件不变，无新 AC。见 [证据](docs/evidence/content-type-local.json)。

# 内嵌文本字幕实际采样（冷缓存停跑期间）
固定 TV 的 PlaybackContentPanel → SubtitleTranscriptSession 现有消费接线：仅单静态非直播内容 period 的已选 Matroska/WebM SSA/SRT/VTT merge 文本，真实 TextRenderer 在消费 read 前取得代际/轨道 ticket、原 CueDecoder 与 cuesResolver 后交付，不另解码；真实播放 periodId 含 windowSequenceNumber、原 MediaItem/requestMetadata、完整选中 Format（含 merged ID）核对。windowUs=renderer sampleUs-streamOffsetUs+period.positionInWindowUs，已知区间裁剪、主副 offset 各一次；迟到/取消/重选/映射漂移拒绝。仅已消费样本 PARTIAL/TRUNCATED，绝非全文件或原生 ASS overlay。JDK21 Java8目标47项、本地产物jar连续5次、旧20/59回归、3负控通过；真实Android/AAR及新4项和旧10项JUnit未跑。新增两必需门，历史130不扣减，无新AC，原429暂停不变。见 [证据](docs/evidence/embedded-transcript-local.json)。

# 原生 Libass 选轨、时钟与实际 source 归属（冷缓存停跑期间）
用实际 ProgressiveMediaPeriod 原始 TrackGroup、MergingMediaPeriod 的真实合并别名和 TimeOffsetMediaPeriod offset；实际已确认 playbackInfo 的选轨/period clock、TextRenderer 已应用 offset；每个真正初始化 extractor 独立 native state，period release 先撤销 route。固定 TV 的旧 clock renderer/MediaItem preload 归属调用仅在后置 scratch host port 移除。JDK21 Java8目标41项、独立 jar 五次与3负控、本机系统 Libass 0.17.3直接光栅11项通过（不是产品JNI）。新后置 AAR、最终 AAR真实 Linux JNI、Android JUnit 三门 NOT_RUN，实际 PlayerView/字体样式/双offset公开接口仍开，不能称原生显示完成。历史130不扣减，原429暂停不变，无新AC。见 [证据](docs/evidence/libass-route-local.json)。

# 双字幕偏移和原生帧呈现基础（冷缓存停跑期间）
实际 ExoPlayer 独立主副 offset API、原 handler 消息和 logical text RendererHolder 分发的后置源码候选；旧单 offset 仍广播两槽，真实 TextRenderer 的已应用值继续供上一批 native route 使用，不另减偏移。新增单槽 LibassFramePresenter，消费固定 LibassFrame/LibassImage 的 null、changed=false、changed=true 空帧和有像素帧，执行有界裁剪/反向 alpha/source-over，并隔离主副缓存。JDK21 Java8目标本地 22+28 项、3 负控通过，非 Android/产品 JNI。新 AAR 与 Android JUnit 门未跑；Presenter 尚未接入 PlayerView，普通字幕实际 View 回退、强制样式/所选字体 face、SubtitleView 设置接口、MPV 双 offset 和设备仍未闭合，不宣称本批完整显示链通过。见 [证据](docs/evidence/subtitle-presentation-local.json)。不新发 AC，历史130不扣减。

# Libass PlayerView 实际绑定候选（冷缓存停跑期间）
固定 TV ExoSubtitleController → LibassPlayerViewController → 真实 PlayerView/SubtitleView 双槽：同一绑定代际、setPlayer 同步解绑、窗口分离/重新挂载、换源/seek/切轨即时清屏，原生 null/空/unchanged 分别处理；正常 cue 缓存不被 native 画面覆盖。沿用已选 route/实际 period 时钟、上一批帧合成及双 offset，未改 MPV。普通主副 SubtitleSetting 真 configurator、基础字号/bitmap brightness 真输出接线；无 exact JNI forced style/字体 face 时保留普通解析器真实回退，不宣称原生样式等效。JDK21 Java8 绑定代际/样式策略40项与3负控实际通过；固定5个Media3 UI和1个TV源精确投影。真实UI AAR/实际View JUnit、原生帧JNI/真实设备与普通renderer迟到cue完整归属尚未验收，现有 setBackendPlayer/ISO 等宿主缺件不删除。见 [证据](docs/evidence/libass-view-local.json)。无新AC，历史130不扣减。

# Libass 字体/强制样式边界与设置生命周期（65d38f59 后续）
已按固定 libass a6613d25 源码核实公开接口不能直接绑定用户的 TTC face；FULL_STYLE 仍跳过显式定位并允许行内标签覆盖。系统 libass 0.17.3 用生成的同名双 face TTC 和独立光栅对照实际通过21项，不是产品 JNI。Exo 现一次发布同一 CaptionStyleCompat、已选文件/index/host revision、持久选择存在性和两槽布局；未解析选择不误恢复 native，样式/字体更新取消旧调度，清除选择才恢复原生资格。原 native/JNI 和非 Exo 原设置消费不变，不扩大字体访问。纯 Java 43项及四负控通过，实际 UI AAR/Android/固定产品原生样式与设备仍未验收。见 [本轮证据](docs/evidence/libass-appearance-local.json)，不发 AC，不扣历史130。


普通字幕 renderer 归属候选（79f2f133 后）：固定 TV 双逻辑 TextRenderer 以生产时 period、真实 SampleStream 与 reset generation 标记 ordinary cue/clear，由实际 playing holder 选择并随 PlaybackInfoUpdate 进入原应用线程确认序列。未确认的旧批次不重放；最终确认仅恢复实际所选槽快照，已确认批次保留生产顺序。主副输出区分主动边界清屏与普通解码 clear，普通字幕及显式字体/样式回退保留。JDK 21 Java 8 合同 39/39，六负控均拒绝；真实 AAR、两项实际 TextRenderer 样本 fixture、完整播放器异步链路/设备仍未验收。见 [证据](docs/evidence/ordinary-cue-local.json)；不发新 AC，不扣历史 130。


# MPV 主副字幕独立偏移（冷缓存停跑期间）
固定 TV 的双偏移面板、MpvPlayerEngine、PlaybackSnapshot 原消费不改；MPV 同源六处生产源码补独立 player-owned 请求值，原生 sub-delay / secondary-sub-delay 分别对应 sub_delay[0]/[1]，ms 转 signed seconds，沿原 JNI command queue 而非新增 JNI。每次 loadfile 明确携带两槽（含0），FILE_LOADED 重新应用本实例最新值；同实例切轨/切源/重开保持逻辑槽偏移，新实例默认0、由原宿主快照显式恢复。旧 MPV scalar 仅主槽，Exo/普通 cue 不变。本地实际 Java 合同25/25、固定 MPV 三个时钟/选轨函数最小 C fixture 26/26、8负控拒绝，完整 --local 入口实际通过。新 HOST_MPV_OFFSET_ADOPTION 为必需同次严格 AAR 门，真实 AAR/Android/原生受理回执读回及双轨出画仍 NOT_RUN；getter 是请求值、两次 native 写不是原子事务。见 [证据](docs/evidence/mpv-offset-local.json)。无新AC、不扣历史130。


# 全量依赖恢复判定与 Exo 原始 image output 绑定（07fa76be 后）
重新读取 46293583044 原始 job：18:10:07 AGP 9.5.1 library plugin 首先解析失败（无确证 HTTP 原因）；18:10:37 NanoHTTPD POM 429 后全局离线；SDK28/36 缓存缺席；commons-compress 1.28.0 的真实 buildSrc compileClasspath 离线缺版本。四历史跑次无保留 artifact，冻结 YAML 无跨跑次 cache transport；未取得 runner 恢复证据，不发 AC。固定坐标、官方来源、独立预期摘要与恢复条件见 [依赖证据](docs/evidence/dependency-recovery-46293583044.json)。
独立兼容候选：固定 TV 的逻辑 navigation Player → PlayerView.setPlayer，再传 raw ExoPlayer 给 setBackendPlayer；补真实单一 ImageOutput 绑定，主线程检查输出 ticket，旧 View 不得清除新的同一 raw 输出。普通命令/Surface/字幕/MPV/弹幕仍走原逻辑 player，不冒充 ISO 导航或完整 wrapper。JDK21 Java8 合同25/25、四负控拒绝，九锚点固定投影；实际 UI AAR/Android image output/设备待验。见 [绑定证据](docs/evidence/backend-image-local.json)。不扣历史130，不改冻结 YAML、main、签名或发布。


# ISO 宿主路由与导航边界（8f22868a 后）
固定 TV 的 ISO 预载排除、片尾裁切绕开、edition 快照依赖 IsoDiscPreparation.isIso；补真实公共判定并让现有 DefaultMediaSourceFactory 同用（固定 FileTypes.ISO 或精确 VIDEO_ISO，先排除 SSAI/externally-loaded image）。不探测盘内容、不把 .iso 当菜单可用、不改变现有 IsoMediaSource 或普通播放。固定 FileTypes 原函数与真实候选 Java8 本地50/50、6独立负控，Android Uri/MediaItem/factory JUnit 与真实 AAR仍待。
固定 MPV 原生实际是 discnav 命令及 disc-navigation-active / disc-menu-supported / disc-menu-active 三独立属性。Java 固定 START_FILE 仅有 event ID；实际 MpvLoadGeneration 源码合成反例 A/B请求后迟到A START_FILE均归2，不能作为完整菜单事件归属。三项 DiscMenuController/DiscMenuState/IsoNavigationPlayerController、BD-J运行时、真实双ABI导航均保持未闭合，未放空壳。见 [ISO证据](docs/evidence/iso-disc-preparation-local.json)。原依赖恢复边界不变，无新AC，不扣历史130。


# MPV 文件事件归属基础（0db70a6e 后）
固定 MPV loadfile 的真实命令结果为 playlist_entry_id；START/END携原生64位ID，FILE_LOADED无payload，按同一native event thread关联最近有效START，END/queue overflow清除关联，未知为0。新增成对固定源投影及JNI eventFileLifecycle，保留原observer兼容回调（每事件一次）；接入已有native producer/Media3 consumer准备脚本及新增descriptor门。既有long-result命令入口不另造队列。独立 owner 按 requestId + entryId 匹配回执，拒绝旧请求/旧事件、缺失回执、未知ID和越界早到队列。本地实际投影Java bridge + JDK JNI合成合同30/30，7独立负控拒绝；不等于libmpv实际事件、Android/AAR/APK或设备。owner尚未接入MpvClient/MpvMediaLoader/MpvEventAdapter，旧播放路径仍保留，同URI实际快切归属未闭合，禁止据此宣称菜单可用。另修正两处已过期的full helper固定blob pin（实际e7197034），不改变门或该helper内容。见[证据](docs/evidence/mpv-load-identity-local.json)。无依赖恢复证据、不发新AC、不扣历史130。


# MPV 文件事件真实消费者接线（a0c33486 后）
固定 loadfile 请求在 MpvClient 登记实际 request ID，再走已有 long-result 命令取 playlist_entry_id；MpvMediaLoader/MpvCommandDispatcher/MpvEventAdapter 在原应用 looper 交付匹配的 START/LOADED/END。拒收无身份事件、旧 ACK/旧 entry，限制早到队列64项；stop/release/fail 撤销归属，pending load 即使 native idle 也需实际 stop。REDIRECT 使用固定 END payload 的插入 ID/数目限定后继 entry，不按 URI、最新请求或任意下一个 START 猜测；旧普通命令回执与既有 per-file options 保留。完整四个固定消费者候选 Java8 与实际 JDK JNI 合成驱动48项、5独立负控通过；两个宿主类及三个 native 文件固定源重放，尚未 Android 实编。新增 HOST_MPV_OWNER_ADOPTION 在已有 offset gate 后，严格 AAR class family/nonclass/native/其余17 AAR 差异门保留。真实 libmpv/Android JNI/双ABI/AAR/APK/设备未运行；单次合法后继归属不等于完整多项 native playlist 行为，其他无身份属性/seek/restart 仍旧路径，track 读取时的 native 归属仍待实证。无可信依赖恢复，不发 AC，不扣历史130，不开未验菜单。见 [证据](docs/evidence/mpv-load-owner-local.json)。


# MPV 有序播放事件与提前 playlist 通知（aa28b207 后）
固定 loadfile.c 在 END/REDIRECT 前通知 playlist 更新，client.h 明示可能先看到插入项。候选不订阅 playlist，现拒绝未登记 property 的状态刷新；REDIRECT 归属仍只用原 entry 与 END 确认的插入范围。固定 playloop.c 的 SEEK/PLAYBACK_RESTART 是同一播放流的有序通知，现经 typed START/END 关联 entry 后进入既有 request/entry owner；SEEK 需已 START、RESTART 需已 LOADED，早到事件仍按原回执顺序交付，旧请求/stop/overflow 不可触发新媒体 seek/restart。保持普通命令、audio reconfig 与已登记属性处理；position/track 等即时属性读值的真正原生归属仍未证明。固定四消费者投影重放通过；原 48/5 保留，新增单一定向顺序合同16项与2独立负控拒绝，纳入同一 HOST_MPV_OWNER_ADOPTION；没有真实 libmpv、Android SDK、实际 AAR/两ABI/APK/设备运行，不扣历史130、不开放菜单、不发 AC。见 [证据](docs/evidence/mpv-ordered-events-local.json)。

### 5.9.0 Exo 四档解码策略候选（待实际 AAR）

固定 TV 已有两种 VOD MediaSource 候选，本轮不重复引入。针对历史真实 javac 缺失的 Exo `DecoderMode` / `DecoderManager`，在固定 Media3 的 `DecodeTrackSelector`、主/预热渲染器和 MediaCodec 生命周期接入四档策略。实际候选 Java 本地边界 32 项、独立负控 3 项通过；新增强制 `HOST_EXO_DECODER_ADOPTION` / `HOST_EXO_DECODER_ANDROID_JUNIT` 尚未执行。未补 FFmpeg 插帧工厂、未证明设备解码切换、未扣减历史 javac 130。详见 [本轮证据](docs/evidence/exo-decoder-policy-local.json)。

### 5.9.0 Motion SDK 同源边界（尚未接入 Exo 插帧）

固定 TV 的 FfmpegMotionRenderersFactory / FfmpegMotionInterpolationController 未在固定 Media3 或作者可见 main/release 找到。已确认同源 GPU 核心是固定 mpv 的 libmpv-motion.a、motion.h 和 motion_clock.h，而非以 FFmpeg minterpolate 替换。历史双 ABI SDK export 有真实日志；本轮原作者时钟测试、21 项微秒边界、4 个独立 clock 负控及真实 ELF fixture 校验 3 正7反通过。新增同跑次 SDK 独立 Android 链接诊断，未执行、不包装、不启用插帧；真实控制器、双帧调度、GPU/设备和宿主编译仍缺。详见 [证据](docs/evidence/motion-sdk-boundary-local.json)。


### MPV GPU 输出运行时切换（源码候选）

固定 TV 的 `VideoOutputOption` 已有实际设置/Engine 消费，但旧 Media3 MPV 缺接口。本轮沿原 `android-set-gpu-output` 实现增加 entry-bound 同源命令与 Java 请求回执接线，成功才更新后续 loadfile 的三项配置，拒绝直通/无实际 GPU 输出，换源/redirect/stop/release 取消过期请求。实际 Java 消费者本地36项+3负控、固定 C 命令体26项+2负控通过；真实双 ABI native 编译/AAR/设备仍未跑。新增 `HOST_MPV_GPU_OUTPUT_ADOPTION` 强制门。VideoTransform 已有历史 AAR/几何 JUnit，不重复采用；实际 MPV native 几何委托和像素/Surface 生命周期尚未闭合。Motion 阻断保持原样。详见 [证据](docs/evidence/mpv-gpu-output-local.json)。

### MPV Surface 登记归属修复（3949ce98 后）

固定 Media3 的实际 MpvSurfaceTarget 同时服务视频和 OSD，各实例原本重复使用同一个 callback。以相同 holder/texture 重新登记时，已排队或晚到的旧 callback 可能修改新 Surface 或尺寸。本轮只修实际登记所有权：每次登记独立 callback，进入与 player looper 内均核对身份，撤销先于平台移除。完整原类本地6项正常通过、7个旧回调反例复现；完整投影13项通过。新增强制 HOST_MPV_SURFACE_TARGET_ADOPTION，同次真实 AAR 编译/字节差异尚未运行。未启用 native geometry delegation、未改变 OSD 布局、未接 native frame token；不把登记身份当作 native wid 或 media identity。VideoOutputOption、Motion、Xray、历史130及依赖恢复状态不变，无新 AC。见 [证据](docs/evidence/mpv-surface-target-local.json)。

### MPV video Surface 原生附着确认（88c063da 后）

固定 JNI 原串行队列为 video attach/replace 增加独立 request ID，匹配的 SET_PROPERTY_REPLY 成功才回传该请求真实 wid；初次 attach 仍非阻塞，replace/detach 保持原同步边界，普通命令和 OSD 不变。MpvClient 拒绝旧/失败回执，MpvNativeSurface 在实际附着失败后的下一次同对象回调可以重试。本地完整 C++ 源7组+2负控、完整 Java 两消费者34项+3负控；MPVLib 仅精确源投影。新增 HOST_MPV_SURFACE_ATTACHMENT_ADOPTION 与两ABI JNI symbol 强制检查，未真跑。确认仅为 core wid 设置成功与 JNI 引用边界，不是 VO/ANativeWindow、媒体帧或屏幕呈现证明；frame token、native geometry 与满视口 OSD 仍未接。两ABI设备矩阵补录 GPU 旧回执丢弃后 redirect/app-owned load 实际输出分岔。详见 [证据](docs/evidence/mpv-surface-attachment-local.json) 与 [验收矩阵](docs/VALIDATION_5_9.md)。无依赖恢复，不发 AC，历史130不减，Motion/Xray不动。

### MPV attached wid 到 owned frame 提交回执（fd26cce9 后）

在既有 Surface attachment 与 file owner 后接真实串行 JNI 请求派发、core 执行点 playlist entry/wid/尺寸核验、实际 VO draw/submit 发布及 Java fresh property read；command ACK 只表示请求装入，不能当成已渲染。新 token 只观察普通 Surface size，不覆盖 resize；取消/seek/切源/重绑/尺寸变更撤销旧 owner，同一 JNI handle 无法证明新附着时拒绝受管回执。原 legacy frame 命令、普通渲染、OSD 和 first-frame 路径保留。完整实际 JNI 源本地 28/2、实际 core/VO 函数 42/3、完整 Java Client/NativeSurface/FileOwner 43+7/3；其余三个 Java 类及完整 core 为固定源精确投影，不是 Android 编译。新强制 HOST_MPV_OWNED_FRAME_ADOPTION 和双 ABI core/JNI 构建门待执行。详见 [证据](docs/evidence/mpv-owned-frame-local.json)。不启用 native geometry/满 viewport OSD；真设备 GPU/直通/生命周期与屏幕呈现仍未验，无新 AC，不扣历史130。

### MPV 同属主 geometry/transform-active/独立 OSD（dac52787 后）

保留原 PlayerView 的实际 scale/pan/resize/aspect 与 Exo 路径，新增完整未裁切宿主矩形与字幕基准比例的 VideoGeometry；以实际 video/OSD 输出身份走 MpvPlayer/SurfaceController/MpvClient 的既有 attachment/media/token 队列。在固定 mpv 的同一受管 frame 节点原子绑定 geometry，支持的 Android GPU/next 才委托完整视频图像至 Surface，不改旧 geometry flag/普通帧尺寸；非中性 native script 配置、直通、未知/失败、过期 owner 保留/恢复原路径。确认当次 command ACK + exact frame receipt + transform-active 后才请求全 viewport OSD；原 OSD 有效尺寸不符时使用原几何，旧回调只唤醒当前 owner 查询。同一 SurfaceView 切换布局，不宣称 OSD 或 compositor 已呈现。本地实际 C 函数53/4、完整 JNI12/1、实际 Java owner31/2、实际 OSD bridge13/1 正/负通过。PlayerView、Controller、EventAdapter、MpvPlayer、MPVLib 和完整 core 仅精确源码投影；整合 runner、真实 lib-common/lib-mpvplayer/lib-ui AAR、双 ABI 和设备尚未运行。新增强制 HOST_MPV_GEOMETRY_ADOPTION，原门不放宽。详见 [证据](docs/evidence/mpv-owned-geometry-local.json)，无可信依赖恢复，不发 AC、不扣历史130。

### MPV 远程 ISO 原 DataSource 接线（本地 83 正 / 7 负）

固定 TV 的 `setDiscDataSourceFactory` 不再是缺失的消费入口：HTTP(S) 普通 ISO 使用原 headers/auth factory、已有隔离 ISO cache namespace 和独立 load-owned `media3iso` cursor；保留普通/本地/无 factory/DRM 配置媒体原路径。真实 Java 源与自制文件本地合同 83 正、7 负已执行，含 64 位 seek、EOF/error、旧 owner 与取消。仅新增原消费能力，不宣称完整光盘导航；同跑次 datasource/MPV AAR、R8/JNI、双 ABI 与设备仍 NOT_RUN。固定依赖没有可信恢复，不启动新全量。见 [证据](docs/evidence/mpv-disc-stream-local.json)。


### MPV 动态响度正規化（固定 TV 实际消费）

新增固定 Media3 缺失的 addDynamicNormalization，保持既有音效开关、filter graph/commands 路径；实际用已启用的 FFmpeg dynaudnorm，不用旧 loudnorm 替代。完整固定 Java 原码本地 27 项合同、旧版编译负控和唯一 Builder class 差异通过（依赖为测试 stub）；系统 FFmpeg 合成 PCM 对照通过，非固定 Android producer。新增强制 HOST_MPV_DYNAMIC_NORMALIZATION_ADOPTION 尚未运行。ISO 跨后端 edition 映射、真实双 ABI AAR/设备、完整 APK 和固定依赖恢复仍未验，不发新 AC。见 [证据](docs/evidence/mpv-dynamic-normalization-local.json)。


### MPV 字幕外观原消费与完整构建入口修复（4e5b3fae 后）

固定 TV MpvUtil 的六个缺失外观方法已接入原 MPV option writer：主副垂直位移、图像字幕亮度、副字幕位置/ASS override、默认非强制样式。旧 secondary-sid 只由原选轨 API 写入；本地两完整固定源码 80 项合同（含 26 拒绝）及七个变异负控、原版缺方法编译负控通过。真实 Android AAR/设备、字体文件/face 与真实选轨/内容 loader 尚未闭合。修复 producer/consumer 两处 stale full helper blob pin，保原严格守门；新 HOST_MPV_SUBTITLE_LAYOUT_ADOPTION 待真运行。历史130逐条对应记录、固定依赖阻塞及证据见 [记录](docs/evidence/mpv-subtitle-layout-local.json)。无新 AC。

### 5.9.0 MPV 主副字幕与内容面板（源码候选）
固定 TV 的九个 MPV 消费入口已精确投影，复用现有 `SubtitleFileContent` / `TranscriptLoads`，不新增网络或原生依赖。主副轨以实际 native slot、当前 entry 和源代际核对，副轨使用 file-local option；面板仅加载与宿主批准 URI 精确对应的外部字幕，其他内容退回 unsupported，原生播放不替换。本地真实 Java 组合合同 39 项通过（含拒绝路径，另完整复跑三次）；Android/native/mapper 读取及实际 AAR 未运行。新强制门 `HOST_MPV_SUBTITLE_SESSION_ADOPTION`；详见 [本地证据](docs/evidence/mpv-subtitle-session-local.json)。固定依赖仍未恢复，不触发全量 AC。

### 5.9.0 MPV 诊断日志会话（源码候选）
补齐固定 TV `LogSession` 实际调用的 `setVerboseLoggingEnabled(boolean)`，沿既有 native msg-level/terminal-default 通路；未主动设置保留原配置，显式开启 all=v、关闭 all=info，保留普通诊断。初始化和已接受 FILE_LOADED 使用最新请求，释放后不再写入。不新增日志服务、上传、JNI 或依赖。本地精确新增方法/接线片段 JVM 26 项及 8 独立负控通过，真 AAR/native/设备未验。新强制门 `HOST_MPV_LOG_MODE_ADOPTION`；[证据](docs/evidence/mpv-log-mode-local.json)。固定依赖恢复仍未证实，不触发全量 AC。

### 5.9.0 MPV 加载期间的 seek 恢复（源码候选）
修复同一文件未完成加载时的 pending seek 被 FILE_LOADED 的相同位置优化吞掉、原始时钟被乐观位置污染、提前 ENDED 三个实质问题。复用原 mapper、命令和已接受事件边界，不改普通已加载 seek、宿主 timeshift、ISO/DRM、依赖或架构。七个完整固定 Java 源本地前后对照：原版三处复现失败，新版 36 项与 4 个独立负控通过。真 AAR/JNI/设备未验，新强制门 `HOST_MPV_DEFERRED_SEEK_ADOPTION`；[证据](docs/evidence/mpv-deferred-seek-local.json)。无新依赖恢复依据，不触发 AC。


### 单次固定依赖可达性与冷缓存诊断
新增普通 `dependency-probe` scope，经原 recovery 入口一次执行，node 明确 NOT_RUN；在 SDK/构建准备前分流。仅原 Google Maven 两个 AGP 9.5.1 POM 与 Maven Central NanoHTTPD、Robolectric SDK28/36、commons-compress 固定 POM（128 KiB 上限、8 秒请求、180 秒整段门、遇 429 全部后续网络请求停、不重试或换源），检查已有正常 Gradle 缓存的 POM/JAR、canonical SHA1 与既有独立摘要；未知 pin 只记观察。原仓库顺序和固定 catalog 的真实 Gradle 9.7.1 插件 DSL 仅离线解析，若 runner 无现成固定 Gradle 则 NOT_RUN，不为探针 bootstrap wrapper 或下载 JAR。原始 job 输出为详细证据，冻结回执仍为原白名单；本 scope 不证明完整依赖恢复、构建、Android、APK 或设备，不减原 mandatory gate。真实 #46330980266 / candidate 141560470576 failure / receipt 141560541651 success，Trigger d819293d、回执 a864cfd7 直系一致，已终态解锁、artifact 0。2026-11-30 00:47:25Z 六个固定 POM 均 HTTP 200；Nano POM SHA256、commons POM SHA512 匹配；AGP marker→固定插件、其余 POM 坐标正确，仅记录未知 pin 的实测 SHA256。11 项已有正常缓存 POM/JAR 全 ABSENT；runner 仅 Gradle 9.9.2，固定 9.7.1 离线插件 DSL NOT_RUN，无 wrapper/JAR 下载。探针真实自测与终态输出完成、exit 1 表示恢复门未满足，不是产品编译错误。详见 `docs/evidence/dependency-probe-46330980266.json`。不重跑 POM 或冷缓存 full；原来源元数据本次可达，不等于真实 JAR、原 Gradle 图、buildSrc/SDK 离线闭合。后续仅推进真实固定依赖准备和同跑次原 full 门，不能假设冷 runner 跨次缓存复用。main、冻结 YAML、签名与发布不动。


### 正常 full 同跑次依赖恢复（46330980266 后）
复用既有 full 入口、固定 TV wrapper 9.7.1 及原分发 SHA256、实际 Recovery/Catvod AGP 和离线 help、NanoHTTPD 原正常 Gradle 准备/实际 Node 消费、Robolectric 两独立 SDK 与联合实际图。recovery/node 共用同一 runner 的新自有 Gradle home，不恢复旧缓存、不换仓库。对已取得的 Nano 与 commons POM/JAR 在原正常 cache 复核既有独立 pin；commons 实际 buildSrc compileClasspath 在原编译之前核固定版本/路径/摘要，原 `help` 后同一图离线重编并核对证据。仅临时 buildSrc 原支持的 test.gradle 增加校验，固定源不改。明确 Gradle 429 后停止后续在线门，保留独立已经完成的证据，未闭门不得打完整 APK。不从单次观测派生新 AGP/SDK POM 信任锚。原 full 所有验收门不减；首次真实运行待回执，不能把本次代码修改当作依赖恢复/产品验收。


### 实际 full #46333255601：依赖恢复、宿主级联失败与内嵌字幕精确重编修正
- 真 candidate 141567686226 failure、receipt 141581952780 success；c0c8b523 直接父为 Trigger 56091479，已解锁、artifact 0。正常 Gradle 9.7.1/固定分发 SHA256、Recovery/Catvod、AGP 离线 help、NanoHTTPD 固定 POM/JAR 与真实 Node 消费、Robolectric SDK28/36 固定实体及联合离线图、common 80 项图复核、真实 buildSrc commons 1117221 B/独立摘要与离线重编均过；双 ABI Node、保留 Xray 及独立无签名 MPV runtime 验证 APK 均真过。本次不是 Maven 429；不承诺跨 runner 缓存。
- 原 full 内层 37 PASS / 3 FAILED / 23 NOT_RUN。最早两独立红门：01:33:44Z 双 ABI media3ass 已实编链接和 ELF16KiB，但 `actual libass imports not satisfied by selected runtime`，故 HOST_ANDROID_LIBASS_ADOPTION 红；尚不知空交集或具体符号差异，保持原严格门，仅在既有失败点输出实际交集与差量。01:54:43Z `embedded-transcript-real-aar-assemble` exit 0，随后 `audio adoption: unexpected class byte delta`，回滚旧 AAR 仅作诊断；未输出具体类名，不能猜定类或删除强校验。之后内嵌字幕 JUnit、Libass route/view、ISO preparation、Exo decoder、MPV geometry 至 deferred seek 等 22 门级联 NOT_RUN，另完整 APK NOT_RUN。原 TV 两 flavor javac 真失败，56 去重诊断、每 flavor 54，最后 explicit imports 15 项；DecoderManager/DecoderMode、Libass UI、IsoDiscPreparation 等尚未进入后续采用，DiscMenu/ISO navigation、Motion host API 仍是独立缺口；不以缺类清单伪造接口，不处理 DRM。Motion 仅真实双 ABI link，不是 host/GPU/播放。
- 本批最小实质修复：保持固定 TV 消费与原八个 Java 源变更/新增投影，沿用已验证的 class-proof helper（只扩临时副本固定模块枚举）；先实际 original common/exoplayer JavaCompile 捕获并独立重编旧四源，确认旧 AAR family 原字节；再原精确投影、实际 AAR 编译，分别捕获新真实输入并独立重编，日志输出具体 class delta。必须保留原七个新增 class、原四必变 class，且旧/新两个实际 family 与独立 javac 完全相等，才从独立重编得到确切变更名；整 AAR 原 delta 仍拒绝任何非目标类/新增/丢失、native/非 class、其他16 AAR 漂移。新增 2 正8负合同在 runner 执行；现阶段新真实编译/负控均 NOT_RUN，不宣称根因类名已证实或修复通过。新 full helper 和原两入口精确 pin 同步，完整门不减、冻结 YAML 不动。
- 结构化原日志、全部门状态、56 真实 javac 诊断与固定输入见 `docs/evidence/full-host-46333255601.json`。完整 TV APK、签名、安装覆盖、EPG/弹幕/直播/原生字幕/双 ABI 设备仍未验，不扣历史130。新复验只用原 full 门铃一次。


### full #46338362027 实际首因与最小产物链修正
- 真实 candidate 141583869390 failure / receipt 141600074504 success；3d96c20a 的直接父和回执 Trigger 都是 fab26f6d，artifact 0。固定 Gradle、NanoHTTPD、SDK28/36 联合图、commons buildSrc 及 Node 双 ABI 仍过；原 37 PASS / 3 FAILED / 23 NOT_RUN，宿主真实 javac 仍 56 去重诊断/15 explicit imports；独立 unsigned MPV runtime APK 不是完整 TV APK。
- 02:28:08Z libmedia3ass 两 ABI 实编链接/ELF16KiB 真过，arm64 133 imports / 2337 original+selected exports，ARMv7 138 / 2338；两者原 exact-name intersection=0、mismatch=[]，ARM64 原/选定运行库字节完全一致，实败是原 require 的非空交集而非某个已证缺失的 C++ 符号。原日志完整未匹配名（@LIBC、zlib、log、memfd_create 等）归档，不猜绑定或提供者。本批以原 clang++ 为同源真链接对照，实际候选改 C driver，保留全部 archive/obj、SONAME、-z defs、exports map、16KiB、独立固定 NDK runtime/full export ABI、正确 @/@@ 版本匹配。必须证明唯一 NEEDED 差异是 libc++_shared.so 且全部导入/JNI 导出身份不变；实际 API24 stubs 按符号版本记录提供者与 SHA、真实 ELF version info。仅既有 memfd_create 若实证为未解析 WEAK 可单列可选 API，任何其他未解或强符号均拒；若出现真实 libc++ 导入则本 C lane 停。原运行库不换、不降 ABI。Linux 合成同 object 对照实际导入表一致、C++ 驱动附带 libstdc++/libgcc_s，-z defs 强未定义负例真失败；仅方法对照，不等同 Android。
- 02:49:29Z 内嵌字幕先于移植失败：上游 content-type 真实编译、extractReleaseAnnotations/syncReleaseLibJars/bundleReleaseAar、5 JUnit 通过，原 family 2/8 自测通过，common 原始 Javac/AAR 匹配；exo prior direct intermediate/AAR mismatch。旧日志未输出具体类、无实体存档，不能认定具体差异已经证实。固定 TextRenderer blob 148a7198 确有 SOURCE-retention private @IntDef ReplacementState；AOSP LibraryAarJarsTask 公开源码和 48abf153 的 TypedefRemover namespace 变更说明真实包装链可能剔除该类型及改外类，并非 AGP 9.0.1 实体证明。修正错误的阶段比较：先输出旧 raw/packaged 具体类差量；旧、新均在实际任务捕获 JavaCompile、extract recipe、sync 输入和 jar，使用实际安装插件公开 getter/constructor/filter 对同一 raw 复制流进行独立 typedef 变换，核 recipe 来源、tool SHA、sync jar 与 AAR classes.jar 全字节相等；严格仅准固定 TextRenderer$ReplacementState.class 去除和 TextRenderer.class 变换，需实际 recipe 与 transformer 完全复现，其余 raw/packaged 差异拒绝。旧 AAR/原 raw 完整身份、原七新增/四必变、旧新独立 raw javac、whole AAR 差量、所有现有 JUnit 均保留；真实 API 不符、任何其它差异或原 SHA 不同即失败。不把假设当实测，原/新投影与运行逻辑不动。
- 新版仅普通生产/验证脚本及原 full 精确 pin，新增原生 provider 5正6负、packaging 2正5负待真实 runner。源码机制、两次真实失败、全部门状态、56 javac 诊断与 Linux 对照见 `docs/evidence/full-host-46338362027.json`。本轮完整宿主 APK、签名/安装/覆盖、EPG/弹幕/直播/真机双 ABI 全部未验；DiscMenu/ISO navigation、Motion host API 保留独立阻塞，跳过下游不作额外根因，不处理 DRM。冻结 YAML/main/签名/发布不动，仅正常 full 单次复验。


### full #46344503765：Libass 真通过、旧 AAR 重建所有权与精确原件比较
- 真实 candidate 141603549393 failure / receipt 141620751018 success；13fae607 直接父及正文 Trigger 均为 9614f84d，artifact 0。固定 Gradle、NanoHTTPD、SDK28/36 联合图、commons buildSrc、Node 双 ABI 仍过；full 38 PASS / 2 FAILED / 23 NOT_RUN。03:46:09Z `HOST_ANDROID_LIBASS_ADOPTION` 真 PASS：双 ABI C/原 C++ 驱动真实对照，导入 133/138 完全不变，API24 提供者 132/138，ARM64 仅原 `memfd_create` NOTYPE WEAK DEFAULT 可选未解析，未解强符号 0；唯一 NEEDED 差异为冗余 libc++，ELF16KiB、AAR 两 native 成员及 12 JNI 描述符/R8 均过。真实 native SHA ARM64 055182d783b6333cfe5830021d745bfc4baf74fa10eb72202b5bbcf754ed4ba1 / ARMv7 24ba02f71531f315dcecc31eac53c1186a436c399d62836c007a96a33a3727b8。原 native 脚本 blob d22f1a66 不动，不算 Android load 或设备。
- 原先 Javac/AAR mismatch 已实证：03:51:51Z common 无差；exo 唯一 raw-only 为 `TextRenderer$ReplacementState.class`，外层 TextRenderer.class raw c1a080f409b6aff652d33fdce7dd48c5ca5b350e578eba95f2ba2bf241d638e1 → packaged 2f8769a27e6882c1ea8cedb13d4cc3fc662da8a596d780e416fca560e62e24de；真实 `lint-typedef-remover-32.0.1.jar` SHA 0710eba41387b5d9fbdaaf061e52cb9a56e40cdda5a01db37d1497fee019aa78，真实 recipe/同插件转换与 sync jar family 一致（实际 task 成功）。原重建 sync classes.jar SHA c97b1817100d24308205bdb4d7f1a690215e1920c90ea7b135b0af1dd70f0036。03:52:18Z 原真实 baseline assembly exit0，110 tasks / 8 executed / 102 up-to-date，显式重跑两个模块 javac/extract/sync/bundle，实际 bundle 写回生产输出；随后在新投影前 `original compiler capture altered prior AARs`，旧断言把生产重建输出当原始参考。原回滚证明另外16个 AAR 未变，两个目标至少一个整体 SHA 变；旧日志缺各自前后 SHA、成员/metadata，不能断定具体包或 ZIP 时间戳、顺序、内容变化，实体无留档。
- 本批修正普通脚本：复用 full 已创建并 SHA 校验的两份独立原 AAR rollback，显式传给 adopt，核真实独立路径/inode，不以重建输出覆盖信任锚。真实 configured/Javac/extract/sync/bundle 前后记录各目标完整 AAR SHA，绑定实际声明 bundle output。旧重建与原件对照完整 class、jar 非class、AAR native/resource/所有非classes.jar条目 SHA；嵌套 classes.jar 每条目完全相等，中央/本地 ZIP metadata、权限/comment/extra 严格，顺序、时间戳、偏移、压缩数据摘要等布局变化逐项报告。只接受完整成员字节相等且可识别的容器表示差异作为独立重建 witness，不把新 ZIP SHA 当原始 SHA；其他内容/元数据漂移拒绝。保留真实 sync jar/AAR 完整字节、同插件变换、独立旧/新 raw Javac、实际重建 SHA 在 replay 内不变；证毕从原备份恢复两个原始 AAR 并核全部18原 SHA，再改源码、真实投影 AAR；所有原 class 差量/非class/native、其他16 AAR及 JUnit 门保留。
- 本地真实合成 ZIP/AAR/JAR 对照 3 正10负实际通过；原字节、外/内 ZIP布局正例；class/非class/native/manifest、增量、comment、权限、同inode、错误原SHA负例。测试插入块本地 Git blob b915f80d317829bfcd25f2dd2ff3e18753e7f7fd 与构造时远端 blob 完全一致；仅本地 ZIP 方法证据，新增真实 AGP 阶段 hook、重建实际条目及旧/新独立 Javac、embedded AAR/JUnit 未运行。原两入口精确 pin 同步，native 修复保留，冻结 YAML 不动。
- 结构化原日志、双 ABI provider 完整证据、旧/新失败及56 javac诊断见 `docs/evidence/full-host-46344503765.json`。DiscMenu/ISO navigation、Motion 宿主 API 未闭合，23 NOT_RUN 不当独立根因。完整 TV APK、签名、安装/覆盖、EPG/弹幕/直播/真机双 ABI 均未验；不触碰 DRM、main、签名/发布。


### full #46350961901：SDK28 429 与独立原 AAR ZIP 记录修正
- 真实 candidate 141624139641 failure / receipt 141625841520 success；b9dd7fd0 直接父/回执 Trigger 都为 443a5605，artifact 0，解锁。恢复/Catvod、AGP offline help、Nano POM/JAR 准备与保留 Xray AAR input 实际过。与 #46344503765、#46338362027 原日志逐项对照：三次均新自有 full-gradle-home，Nano `runtimeWarm` 初次 CACHE_MISS 后正常在线解析、同次 offline replay、固定 POM/JAR pin 均过（JAR 51211 B / de864c47818157141a24c9acb36df0c47d7bf15b7ff48c90610f3eb4e5df0e58）；三次两个 SDK 初始均 ABSENT。此前两次正常在线实际取得 SDK28/36，再逐个严格离线与联合实际图 2/45；并非跨 runner cache 命中。本次 04:09:55Z SDK28 原 Central JAR HTTP429，`fingmiSdk28Warm-prepare 1 RATE_LIMIT`，按原门停止；SDK36 缺件未在线尝试，runtime joint、host buildSrc、native、字幕、实际 Node assembly 及 full inner gates 未运行（0个 inner gate 记录），不把原 AAR 修复记成真红/真绿，也不拿旧56诊断冒充本次。原 #46344503765 Libass 双ABI实际 AAR/R8/导入/16KiB PASS 保留。
- 两个既有固定 JAR pin：SDK28 106130412 B / dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7；SDK36 213431622 B / 16f1f751643d1d3d5592008846bbdfc1e57cff15e6ec303d26584de3b6ac25ec；独立参考仍为 prepare-gradle-deps.py 固定 robolectric/robolectric-bazel 49302783。三历史跑次 artifact0、冻结 workflow 无 cache transport；当前本地 Gradle executable/正常 Gradle modules-2/Maven cache 无实体，未发现已证可用的批准镜像。固定摘要非实体；不发新 Maven 请求、不换端点、不写缓存/伪造 Gradle metadata、不再盲发 full/cache-only；既有同源、固定实体、真实解析、standalone/joint offline 和429停止门原样。
- 独立推进内嵌字幕原件链：真实本地 JDK21.0.12.1 javac/`jar` + Python3.13.5 ZIP 对照，固定旧比较块 Git blob e000986f、原 archive/delta b2232025，确证旧比较器把不一致的 local CRC、附加 prefix、尾随字节+时间戳变化、错误 descriptor+时间戳变化、嵌套JAR prefix 共5个非布局差异判为允许。实际修复 `verify-package.py` 比较器：仅对非同字节 outer/inner ZIP 增加真实 EOCD EOF、central raw record、local header CRC/size、descriptor 与 central 值一致及未解释 prefix/gap/tail 字节身份；差异仍需全部旧 member/nonclass/native/metadata gate 通过。非同字节且不支持的 record/ZIP64 形态拒绝，不猜等价；原完全字节相等及原始 SHA/重建 SHA/actual AGP typedef/sync/bundle/独立 Javac/恢复原件后再投影规则不变。保持旧参考独立、不给新包改原 pin。真实 Android 包具体差异仍未取得，不断言本地反例是旧实败成因。
- 本地对照6正6负（其中5个旧误接受均新拒绝，原 native payload负例仍拒；包含 JDK `jar --date` 真嵌套重打包、普通/stream descriptor、外/内ZIP表示正例）；原3正10负复验及新增3正5负实际通过。新比较块 Git blob 600edd64、新记录块 584540f4、新自测 0a5ddedd 与实际本地代码一致，原入口及两处 full 精确 pin 更新；固定 native/deps/build-libraries/YAML 不动。仅本地归档/编译方法证据，不算真实 AGP、Android/AAR/JNI 或设备；详见 `docs/evidence/dependency-recovery-46350961901.json`。本轮无新跑次，分支解锁；ISO菜单/Motion/真实 embedded adoption 仍未闭合，完整TV APK/签名/覆盖/设备验收门不变，不涉及DRM/main/签名发布。


### ISO 菜单宿主请求与手势归属（4ecdf69e 后）
固定 TV `PlaybackActivity` 原先仅按同一 controller 与 STARTED 接受 open 回执，换片/重绑复用 controller 或重复请求时缺独立归属；触控 UP/MOVE 缺本次 DOWN 和 Surface 身份。完整源码按原 TV、recovery、host-ui 三层 blob 精确重放，修正实际候选宿主：只允许当前绑定且未被替换的 native owner；open 使用一次性 ticket，最新请求优先、同步完成不重复提示；触控要求 controller、Surface、downTime 同一序列，取消、多指、退出菜单、换片、重建、解绑及停止失效。不改原动作、坐标变换、长按阈值或错误提示分类。明确不是 native 命令撤销；仍假定 controller 的 UI 回调在 Activity 线程。
本地 JDK 21.0.12.1 / release17 实编独立 helper 合同 19 项，4 个独立变异均断言拒绝；原 Activity 的精确源码重放通过。新增原 full 宿主投影与合同（非 Android），同步 producer/consumer 原 full pin；真实 Android Activity/Javac、普通无加密 ISO 实际素材播放/菜单 VM/触控、双 ABI 实机、DiscMenuController/DiscMenuState/IsoNavigationPlayerController 及 Motion 仍未闭合。未扣历史56诊断；未触发 AC，SDK28 429 恢复条件不变，未动 DRM、YAML、main、签名及发布。证据：[disc-menu-host-ownership-local.json](docs/evidence/disc-menu-host-ownership-local.json)。


### 固定 SDK28 单次 JAR 复核及 MPV 菜单 owner 状态链（6d577ffe 后）
- 原 frozen YAML 的 dependency-probe scope 只换普通入口为一次固定 SDK28 JAR GET。真实 #46354641253 candidate 141635780389 failure、receipt 141635835298 success，回执 d74bdb41 直接父及 Trigger 3aae3cec 一致，artifact 0，解锁。04:39:38.5941042Z 原 Maven Central 精确 JAR HTTP429，POM/JAR cache 均 ABSENT，未取得实体（0 B），原 106130412 B / SHA256 dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7 保留；不重试、不换源、不写 cache。固定探针局部7个合成响应检查非远端证据。SDK36、AGP、整包未跑，不能推断其他构件现在状态。
- 固定 MPV command.c + discnav.c 实际投影：单次 STREAM_CTRL_GET_NAV_STATE 与 playing entry 合并为只读 disc-menu-owner-state；真实 VM state 变化/重置通知，沿原 JNI STRING property 回调。MpvClient/MpvEventAdapter 使用原 MpvFileEventOwner 已确认加载 entry，迟到旧 entry 拒绝且不读取；同 entry 通知仅唤醒重新读，读后核同请求/entry，FILE_LOADED 初始化，stop/redirect/release 失效。实际 MpvPlayer builder→SimpleBasePlayer state/listener/event 与两 forwarding 类接线。固定 TV PlaybackActivity 前批 owner 投影后直接绑定当前本地 Player 的菜单 listener，不假定 MediaSession 会传该扩展；解绑/旧 listener 拒绝，复用原 ended 判定。普通 player EMPTY；不生成假的 OPENING/成功/BDJ。仍缺 entry-bound action、DiscMenuController、IsoNavigationPlayerController、触控映射/真实打开回执及 Motion；没有删功能或使未闭合候选可发布。
- 本地实际 C11 256 flags，JDK21 Java8 113 合同、3独立编译变异拒绝；原 owner 源精确 ca148ee3，C struct/MPVLib 常量是隔离 fixture，非 libmpv/Android。独立发现并重放原 GPU dispatcher 5176e635 与 ISO stream 陈旧 b2db839d 基线冲突；同一源合并得到 c8c64412 保留 GPU 与 DataSource，原 local-contract pin、下游5 helper pin及 full 两入口同步；旧83/7 未重跑。新增严格两个 AAR 同跑次门、native 双 ABI 实编注册检查及本地 host 投影；实际编译/真设备均 NOT_RUN。证据详见 docs/evidence/iso-menu-owner-46354641253.json。冻结 YAML/main/签名/发布/DRM 不变；不扣历史56诊断、不发 full。


### MPV ISO 菜单命令与真实回执候选（0e21748a 后）
固定上游命令 `discnav` 保留；新增仅供现有 TV 导航消费者的 `discnav-for-entry`，core 在取 VM 状态前及真正 `STREAM_CTRL_NAV_CMD` 前核对 playing entry/stream，原生失败或非菜单状态拒绝。方向/确认/返回和 root/title/popup 复用既有 VM，不改保护、源、许可或 BD-J。触控用已有 Activity 手势归属与 PlayerView 当前绑定，逆 View/父矩阵取得实际 Surface viewport 点，再走 native VO 线程同一几何快照、原 source/dest/rotate/vflip 映射及边界，非全屏坐标猜测。原 `discnav` 鼠标映射共用数学路径，实际 VO/设备未验。
`MpvPlayer` 实现固定 TV 已使用的 `DiscMenuController`，原 `MpvPlayerEngine` 返回实际 player 不换引擎。保留只读 owner 状态链；新增 opening 请求态、真实 native command receipt + 同 entry ACTIVE 才 OPENED，10s timeout；同 entry 重复开、换片/redirect/stop/release、发布重入会退休旧请求/定时器，旧 entry 回复不更新当前 lastResult。已处于 ACTIVE 时只能证明 VM 接受该动作且当前菜单仍 active，不能证明具体菜单页面或已实际渲染。失败 UNAVAILABLE/TIMED_OUT；不凭空报 BD-J RUNTIME_MISSING。Exo 的独立 IsoNavigationPlayerController、BD-J 与 Motion 仍未闭合。
本地 JDK21 实编修改后只读状态113及命令63合同，5个独立变异正确拒绝；C11 79项（entry/VM许可/裁切旋转翻转）和3个变异正确拒绝。先前 bounds 变异被第二层边界挡住而未检出，补了裁切源可落合法域的黑边负例后通过。固定原始与各层投影精确重放，实际 Android/VO/VM 未运行。保留原 full 状态 adoption 门并合并 Common、MPV、UI 三个真实 AAR 的精确编译/差异/回滚要求，双 ABI core 注册检查新增命令名；同步现有 full 两入口 pin，不另起 workflow。尚未实际跑这些新门，不扣历史56诊断、不宣称 APK 或真机通过。SDK28 上次46354641253 HTTP429 保留，本轮不 GET、不触发 AC。证据 docs/evidence/iso-menu-command-local.json。


### ISO edition 播放归属与 Motion 播放入口（本地源级候选）

基于 `1d6a0dff`，固定 `IsoMediaSource` 的普通 title/edition 路径不等于互动导航 VM。本轮修正其真实 period 路由：每次 preparation 的 child identity 与原始 UID 共同构成对外 UID；创建、事件映射和释放依据实际所属 child，不再以当前选中 edition 作为兜底。旧 child/loader 回调不能覆盖新 preparation，原 IsoUri 解析及普通播放路径保留。并未补齐 `IsoNavigationPlayerController`，也未以 MPV 冒充 Exo 后端。

TV 的实际 `MpvUtil` 入口复用已存在的 MPV pre-init/app-owned option 写入接口：60/120 写入 `motion-interpolation`、`video-sync=display-resample`、`display-fps-override=0`，使用真实检测刷新率而非目标插帧率；0 不覆盖用户自定义配置。Motion 设置面板按 player、MediaItem identity 和播放事件归属处理异步回执，切片/idle/释放后不再接受旧回执写入设置。此处只闭合初始选项和 UI 回执归属；MPV 动态更新/状态监听（含 `setAllowMotionInterpolationOutputChange`）和 Exo Motion factory/controller 仍需真实实现，未增加空接口。

本地 JDK 实编合同：ISO owner 21、Motion startup 32、Motion receipt 12，九个独立变异均拒绝。Timeline 等为最小边界 fixture，不是 Android/光盘 VM/renderer 真测。新增 ISO 类族纳入原 `HOST_ISO_DISC_PREPARATION_ADOPTION` 精确 AAR 重编与回滚门；原 full 入口 pin 同步。实际 AGP、双 ABI APK 与设备均 NOT_RUN；历史 56 条宿主诊断不扣减。SDK28 延续 46354641253 的 HTTP 429 实证，本轮未再 GET、未触发 AC。详见 `docs/evidence/iso-motion-playback-local.json`。


### MPV Motion 動態控制（基線 a2d22ea1）

源碼投影將原生 `android-set-motion-for-entry`、`android-motion-owner-state` 接入實際 MpvClient、MpvPlayer、MpvOptions 與 MpvPlayerEngine。只有 native reply、同一 load/entry/Surface 與 VO 發布的 token、目標 FPS、健康 renderer 設定一致才完成 Future。500 ms 按需讀取，10 s 回執期限；切片、Surface 重建、釋放使舊回執失效。禁用保留已知原 timing 選項，GPU 偏好由既有宿主重建恢復；超時不等於立即原地回滾，設定成功也不等於已輸出插幀。

本地實編 Java 42/42、C 1025/1025；Java 六個與 C 四個變異全部拒絕。實際 AAR、雙 ABI libmpv、宿主 javac、APK、GPU 幀、真機均 NOT_RUN；新增實際 AAR class-family 與 native binary command/property 門未執行。原驗收門不降級。詳見 [本地證據](docs/evidence/mpv-motion-control-local.json)（根 README 路徑為 docs/evidence/）。

依賴沿用已核實的 46354641253 SDK28 HTTP 429、0 實體 bytes；SDK36 在上次全量缺失且本探針未覆核；NanoHTTPD 2.3.1 曾恢復但無跨 runner 持久實體。無已批准鏡像、不重新 GET、不觸發 AC。46344503765 的 56 條去重 host 診斷不作預扣；Exo ISO 導航 VM/controller、Exo Motion factory/controller、BD-J 真實 runtime 與完整宿主編譯仍未閉合。


### 普通 ISO 独立真实库验证入口（基线 bba86f19）

新增普通脚本固定 `iso-library` scope，沿冻结 YAML 的原 .ac-trigger/父提交校验入口运行；原 full/native-media/其他 scope 与验收门不变。选固定 Media3 manifest 中九个非原生生产模块，1159 文件 / 11719892 bytes；先实际原始 AAR，后既有 IsoUri 严格增量，再实际 factory 路由与 IsoMediaSource edition owner 增量；捕获真实 JavaCompile，独立重编精确类族，禁止无关 AAR/类/非 class payload 漂移。以新 AAR classes.jar 运行纯 Java owner 17 项，不重编产品类。固定原 factory 的三个 ISO-only edits 精确重放；full 的 Libass-aware factory 不变。

本地新测试确用固定产品 owner 源编成 JAR，17/17；不是 AGP AAR。定向真实 AAR、Android runtime、full host、双 ABI APK、真机在此提交均未运行；定向 AC 结果以后续原 job/receipt 为准。本 scope 只作独立生产库编译/类证据，不启动 SDK28/36 instrumented runtime 获取，也不替代原 JUnit、native、host、APK 门。既有 `native-media` scope 同样不直接依赖 SDK28，但不会进入所有后续 Java adoption。

Exo 互动 ISO navigation/BD-J 与 Motion backend 仍缺：固定 FFmpeg renderer 只有实际 Surface 单帧队列和 libplacebo 单帧输出，不能以 MPV SDK link 或空 controller 冒充。可追溯替代为同源 MPV Motion SDK 与既有普通 disc VM 实现的真实接口，须接入 Exo 自己的 frame/clock/owner 与 navigation handoff，保留许可与 ABI 约束。本轮不处理 DRM，不扣历史 56 条宿主诊断。SDK28 延续最后实际 429，无重复探针。详细源身份与边界见 `docs/evidence/iso-library-scope-local.json`。

### ISO library #46361019523：真实 AAR payload 门失败与同源 clean 对照

- 真实 candidate 141655958254 failure / receipt 141657511887 success；回执 e1c9d607 的直接父及 Trigger 均为 56c879b7，artifact 0。固定 Media3 1159 源/11719892 bytes/9 production 模块，原、URI、owner 三次 assemble 均 exit 0；URI 严格 AAR delta 通过，Exo 937→942 classes，实际 JavaCompile 24 classpath/2 bootstrap 前后字节一致，旧/新独立 javac 均 exit 0。05:43:39.7726666Z 在 verify-iso-library.py:239 → adopt-audio-source-port.py:109 的非 class/原生 payload 全量相等门失败，class inventory/byte delta 已过；后续实际 AAR owner JVM17 未运行。原 Exo URI SHA a0ecc650c36b91598b1a2f534b4c90ec47a361218ecd88d9ed6fd72e3b77366a，owner SHA ef9974d96aaf2753f741692fadbd42766b4fb1fddc142538e6a8780d6e9bdd6c。旧 runner 无成员字节留档，不知道具体 entry，不能推断 annotations.zip、目录项、资源或真实回归。
- 本批只修普通 iso-library 验证/产物对照：保留 URI 实际 AAR 字节并绑定 SHA，逐一比较 classes.jar 非 class 及外层 AAR 的真实成员字节，记录增删变名称/大小/SHA/ZIP metadata；变化嵌套 ZIP 额外比较其成员字节和可见 metadata。仅在真实 payload 不同且完整 class/replay/实际编译中间产物门已过时执行一次原 module offline clean + 同源 assemble，重新捕获、独立重编、检查完全一致的 class 字节及其余 AAR SHA；最终仍调用原未修改严格 delta，不允许删/改 AAR 或以 ZIP 布局等价代替 payload 字节相等。若 clean 恢复精确原 payload 才可通过；仍变化即红，供下一步根因修复。不是已确定旧 run 根因。
- 本地真实合成 AAR/ZIP：7 种 payload 对照、1 正2负 snapshot 通过（class-only、META 修改/删除、目录新增、native 修改、内嵌 ZIP 布局及真实内容差异）；helper Git blob d428a71713bb42b0260fac4a416be1bdbcd6045c 与远端创建对象相同，测试 5ff8aaa436d0840bc79f0b91ab2545cde409ef4a。新真实 scope 集成与 clean 分支尚未跑，证据见 docs/evidence/iso-library-46361019523.json。固定源、许可、full/原 delta、冻结 YAML 不动。SDK28 仍以上一次 #46354641253 HTTP429 为准，不是本次首因，无新 GET。MPV Motion 双 ABI native-media 可独立验证原真实 ELF 注册门，但不是 GPU/Java adoption；此次优先完成 ISO 新证据，单次触发后锁定到匹配回执。Exo 导航/Motion、全量、双 APK、签名/覆盖/真机仍未验，不扣历史 56 诊断，不动 main、发布、签名或 DRM。

### ISO library #46362835140：实际目录项根因与原 package 布局复用

- 实际 candidate 141661657103 failure / receipt 141663332867 success；15fcfbf4 的直接父和 Trigger 均为 1042b42f1a44e11c15164696128a182ad1952035，artifact 0。原始、URI、owner AAR 分别 937/937/942 classes，URI 严格门过；增量与同源 clean 的实际 owner AAR SHA256 都为 ef9974d96aaf2753f741692fadbd42766b4fb1fddc142538e6a8780d6e9bdd6c。外层 payload 0 变化，classes.jar 唯一非 class 新增为 androidx/media3/exoplayer/iso/，0 bytes、CRC 00000000、SHA256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855。两次实际 class 差量和独立 Javac 均过（24 classpath/2 bootstrap 前后字节相等），最终 PERSISTENT_DELTA 1/1；不是缓存，真实 AAR owner JVM17 仍未执行。
- 本批选择保留原严格成员比较：将尚未交付的 IsoDiscPreparation.java 移入已存在的 androidx.media3.exoplayer.source.iso，方法体/签名/语义不改；新源码 ac036d0026df065ab343161fd1cda8c9fc70f94a。固定 Media3 原 factory + full Libass-aware factory 两套原始及投影均精确重放，新 result b01057ae799f865125b7ec780663dc9fe202d057 / 9bd89da5464d19285b8d9c2e370c37f95a064a88。真实固定 TV recovery 后 ExoPlayerEngine、PlayerManager 仅改各一条 import（新 blob 591539b00eec1f5a5eaf58b51e0ad14552ed3857 / 8438623589ce64f6eca9589d9f5947c274d1a2c8），四个原调用保留。全量对明确的宿主引用闭包作 fail-closed 核验；实际 relocated class 到位后才在真实 source copy 应用相同 import 投影并统计 inventory，不把旧 FQCN 当别名，不改 staging 固定原树；全量宿主实际编译同样在 ISO gate 成功后做此投影，旧类名未承诺二进制兼容。测试 package 与原 JUnit 用例同步。
- 本地 JDK21 实际编译新旧 helper + test-only Android/MediaItem/FileTypes 与既有 package fixture：非 class 成员严格相等、新 class 正确，旧 package 恰新增原同名零字节目录；路由等价 121 项、public method descriptor 一致、旧 import javac 拒绝。可重跑 python3 migration/iso-disc-preparation/test-package-layout.py，已实跑 Git blob 8f730b4460a9e90f7bb0db5744e56307c48de444；不是 AGP AAR、Android 或实际宿主 javac。原 50 项路由合同与 6 个 mutant 仍保留并接入新 scope，尚未实跑新 package 的该组合同。
- 新 scope 明确核对实际 URI AAR 的既有 source/iso/ 零字节目录及旧 iso/ 缺席；不重复 clean，只实际重编、逐成员 byte evidence、原/新 JavaCompile 独立 replay、原 delta、真实 AAR owner 17 项。无任何目录忽略/白名单/产物后处理/全局门改动。新真实 scope、full host/JUnit、MPV Motion 双 ABI/native/GPU、Exo 互动导航/Motion、APK/签名/安装覆盖及真机均 NOT_RUN；SDK28 最后实证仍 #46354641253 HTTP429，无新 GET、不扣历史56诊断。冻结 YAML/main/签名/发布/DRM 不动。原证据及精确来源见 `docs/evidence/iso-library-46362835140.json`。

### ISO library #46364525489：真实定向闭合；下一独立验收为 native-media

- 真实 candidate 141667007372 success / receipt 141668658278 success；回执 050109d8fc0f560b8e3df133c6ae11ec52d284cd 的直接父与 Trigger 均为 322188b047b2ac6d380e39df8c216bd710c9063a，artifact 0。固定 1159 源、11719892 bytes、9 production AAR；原、URI、owner 三阶段真实 assemble 全部 exit 0，原 URI 严格 delta 通过。新 owner AAR 1797495 bytes、942 classes、SHA256 fd3fb7bbbc659ce96116c60307738c5800ab049f9f63c530a1d2571a614a9e14；实际既有 source/iso/ 目录门通过，owner-relocated 的外层 payload 与 classes.jar 非 class 均为 0 变化。实际 class 新增 5、改变 6，其余不变；真实 JavaCompile 同任务 24 classpath/2 bootstrap 前后字节一致，原/新独立 Javac 与 AGP class family 完全相等。原 50 项路由 fixture 与六个变异拒绝全部通过，实际 AAR classes.jar 的 owner JVM17 全过，非 Android runtime。真实 scope exit 0，不重复已闭合的 ISO 定向或 clean。27 个 AAR 摘要、class 精确 SHA 和原日志锚点见 `docs/evidence/iso-library-46364525489.json`。不将此结果替代 full Libass-aware factory、宿主 javac 或 Android JUnit。
- 下一次独立运行沿原冻结入口的 scope=native-media。目标为 bba86f19 已纳入的 MPV Motion native 源投影、双 ABI 真 libmpv/libplayer、FFmpeg JNI 以及同次 AAR 装配闭合。保持固定 Media3 3c2cbe8a、FongMi/mpv-android 1bf892e3、FongMi/mpv f964d149、FongMi/libplacebo dc98e2fc、NDK 30.0.16248370 / API24 / CMake3.31.5 和已锁定完整 source/license/recipe 清单；现有 native 入口及两个 producer/consumer 脚本不改。逐 ABI 检查实际 PASS_MOTION_NATIVE_BUILT、libplayer JNI symbol 与 libmpv 依赖、PASS_FFMPEG_NATIVE_JNI、ELF/16KiB/DT_NEEDED、C++ runtime 和同一运行 AAR native bytes/class/bridge 证据。Motion SDK 静态 consumer link 为可独立报告的诊断，不等于 Exo renderer。此 scope 不调用 full 的后续 Motion Java adoption（PASS_MOTION_ACTUAL_AAR_CLASS_PROOF）、不获取 SDK28 仪器包、不产 APK、不上传。仅此真实独立目标触发一次并守锁；结果以实际 job/receipt 为准，文档提交时尚 NOT_RUN。
- full Android/JUnit、Exo 互动导航及 Motion backend、MPV 真设备 JNI/renderer 帧、完整 host 双 ABI APK、签名/安装覆盖/设备播放与 EPG/弹幕/待机均仍未闭合；最后 SDK28 实证仍为 #46354641253 HTTP429，未作新 GET，不扣历史56诊断。普通未加密样例边界不变，不触及 DRM、main、冻结 YAML、签名或发布。

### Native media #46365371628：双 ABI 实际构建闭合；后续 Exo Java adoption

- 真 candidate 141669733461 success / receipt 141677202540 success；回执 f6acf16390032612aed9b4f322e4c3c73de55fdf 的直接父与 Trigger 均为 85fca12d63ddf16c8209b058db035fcafe3164af，artifact 0。ARM64/ARMv7 的实际 FFmpeg、FFmpeg JNI、libmpv（Motion native command/property）、libplayer JNI、ELF/16KiB/DT_NEEDED、最终 C++ runtime consumer ABI、AAR native 同跑字节、宿主 native input layout、Motion SDK Android link（各 14 API）均通过。ARMv7 原 NDK shared runtime 4KiB，最终为同 NDK archive api21-gc relink 方案，经实际 16KiB 与消费者符号门，不是降级。MPV bridge 18 JNI / 12 callbacks / 5 stream 两 ABI 核对、编译 registry JVM 通过；不能等价设备执行。实际 lib-decoder-ffmpeg AAR SHA256 564ae8793d295804176ac31e30ba41120a9ec94e6487eabc1c3973ecd59ed978，lib-mpvplayer AAR SHA256 03d37edf14f9a2e4c1c1d8309c95b2a11f6b02aabf6a37aaeb30893d01ad183c。139 原日志锚点、10 最终 ELF、11 AAR、许可/来源/工具链及 C++ runtime origin 详见 `docs/evidence/native-media-46365371628.json`。不重复此 scope 或 ISO 已通过阶段；产物 runner scratch 随执行结束，不复用历史 AAR 为同跑输入。
- 源码组合核对发现 full 三个 Exo adopter（ordinary-cue、iso-disc-preparation、exo-decoder）调用既有 proof 时单一 lib-exoplayer 未在 capture_script 枚举内，故以与已验证 ISO scope 相同的精确单点投影加载原 proof（原 proof 与严格 delta 不改），而非修改全局比较。Decoder 原 upstream ExoPlayerImplInternal blob b0413c4b2ff1b161826838172ed50c2c18a98cc5 经 offset-port 为 aab5868caafc85912d0ac167873ec3eacbe10f9e、ordinary-cue 为 055734b76d55b8bf1effeaed1fba028318de6d08；从真实固定 upstream bytes 依次重放上述计划及 decoder edits，full 结果 ef6735670ccf9d5691e90209b9b72be0a09ec341。独立 scope 明确使用原 upstream base/result（f3b7a78fb0c7d3a01989a386658b02850fce81c6），full 默认必须使用组合 base/result，无自动 fallback。其余三个 decoder rows 原/新 blob 原计划不变，精确锚点与源码 blob 已核对，非 AGP 实测。
- 下一独立 scope=exo-decoder-library 走既有冻结入口。固定真实 1159 源 / 9 production modules、原始 assembleRelease baseline、common.DecoderMode 真实 AAR 严格新增 enum、实际原/新 JavaCompile capture 和独立 class replay、全成员严格 delta、无关 AAR 字节不变。宿主 ExoPlayerSession/ExoUtil 固定消费者 preflight 非完整宿主 Javac；不建 native、ISO owner 或 APK，不制作替身。先前 native producer/consumer 仅随 full helper 变更同步固定 pin，native 编译逻辑不动。该独立真实 scope 提交时尚 NOT_RUN；仅独立真实目的触发一次。
- 依赖现状：SDK28 instrumented 9-robolectric-4913185-2-i7，106130412 B / dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7，最近 #46354641253 HTTP429，无字节恢复证据；SDK36 instrumented 16-robolectric-13921718-i7，213431622 B / 16f1f751643d1d3d5592008846bbdfc1e57cff15e6ec303d26584de3b6ac25ec，#46350961901 未进入下载。二者均非 runner compile SDK36。NanoHTTPD 2.3.1 / commons-compress 1.28.0 先前成功只属该跑次；当前正常 cache 未知。JaCoCo org.jacoco.agent:0.8.13、Robolectric 4.16 / native runtime 1.0.18 / JUnit 4.13.2 及其固定 transitive/host test closure 均需真实解析。新 scope 同跑次记录原 verifier 的 cache POM/JAR pin/缺件，最多对缺失 SDK 各一次原 Maven Central HTTPS HEAD、不跟跳转、不下载、遇限制或失败即止；HEAD 200/size 相等不算恢复。仅双 SDK 实体独立 pin 到位才调用原 cache-only Gradle graph、原 JaCoCo 实际配置及原 decoder JUnit；依赖缺失明确 NOT_RUN / mandatory full gate unsatisfied，实际解析或测试失败不得标成功。无新镜像、换版、缓存伪造或放宽 mandatory gate。
- 仍未验 full Media3/MPV Motion Java adoption（包括 PASS_MOTION_ACTUAL_AAR_CLASS_PROOF）、完整宿主 Javac、Exo 互动导航/Motion backend、真实 GPU 帧/设备、双 ABI APK、签名/安装覆盖、播放/EPG/弹幕/待机。历史 56 diagnostics 不预扣；main、签名、发布、冻结 YAML、DRM 及普通未加密样例边界不动。

### Exo decoder #46369332925：真实前置 AAR 通过，原始 Javac / 打包阶段归属待闭合

- candidate 141682271959 failure / receipt 141683350565 success；回执 0b9845b88b9a2ac9a8679b6423981fe1df4e2b81 直接父和 Trigger 均为 1f54c1fdd1197c90ad81b1b310b63fc12b10f3d2，artifact 0。固定 1159 源、9 AAR 原始 assemble exit 0；common enum assemble exit 0，lib-common 390->391 classes / SHA256 9f9f1a87cb08b5f05c1fda1e64ee9af335b229c56d6dcc32ae016952f2c79935，实际严格单 enum 增量通过；其他八个 AAR SHA 不变，lib-exoplayer 两阶段均 1792164 bytes / 937 classes / SHA256 6527da13a137bb02beda0b06fd913d44a2ec48faea69e301ebf2edef5183e388。06:54:04.5569617Z 失败为 exo-decoder-before actual Javac intermediate / AAR class mismatch，发生在任何 decoder 源修改及真实编译之前。原 proof 在 emit 前 require，旧跑次没有逐类 hash 或保留产物，不能确定当时具体缺失/变化的 class。18 AAR、46 cache 记录和原日志见 `docs/evidence/exo-decoder-46369332925.json`。
- 固定 Media3 原始 MediaCodecRenderer.java blob cd731fd2d0f0b3c68ab82b8ce248fdd006cc7496 含四个 private SOURCE @IntDef（ReconfigurationState、DrainState、DrainAction、AdaptationWorkaroundMode）；AOSP LibraryAarJarsTask 的 typedefRecipe/TypedefRemover 说明 AGP 打包可能移除 typedef class 并改写 enclosing class，见 https://android.googlesource.com/platform/tools/base/+/48abf15317f4a7a1d21c8f978a27ea9609f8995d%5E%21/ 及 ExtractAnnotations e9f84dfcd3ae841cd0e2568efa557e0edb4f77c8。此为有源码依据的首要假设，尚非当前固定 AGP9.0.1 的实际逐类证据。不得直接删 private class、忽略外层 class、修改 AAR 或放宽全局比较。
- 仅 decoder adopter 增加阶段正确的证据：原 pre-adoption raw/AAR 每成员 hash；当前 common/前序真实输入下只重执行实际 lib-exoplayer JavaCompile 与 syncReleaseLibJars（单任务 --rerun，无 clean/全量 rerun/缓存引入），要求原所有 AAR SHA 完全复现。原固定 JavaCompile input capture 保持；分别在实际 Javac doLast、sync doFirst/doLast 记录 raw/pack input/pack output。核实真实 AGP9.0.1 task class、实际 Javac 目录、ExtractAnnotations recipe 输出及 pack 输入、pack classes.jar 输出。使用实际已加载 AGP TypedefRemover 在 raw byte-array 副本上运行，只读生产产物；method/recipe/task 或逐类 byte drift 即失败，不另猜 fallback。原/新独立 Javac 在各自真实同阶段配置中运行，严格与 raw family 逐字节 SHA 相等，再证明实际 transformer 输出与实际 pack jar/AAR class hash 完全相等；raw->packed 唯一可解释变更必须是上述已固定私有 typedef 与 enclosing class，且真实 recipe 中的删除项完全相符，recipe/transformer 两阶段相同。实际 packaged class family 新增/变更仍经原全 AAR `ops.delta`（所有非 class、外层 payload、native 成员完全相等）及无关 AAR SHA 门，原比较器 blob c822938157278258e33a7e84fde16676d9083d5b、原 proof 88d9a7378ef3b3e5a5f068fa94132267c60d5e58 均不改。full 默认仍须组合 source base，scope 使用原 upstream base，不自动 fallback；full 依赖 pin 同步，native 构建逻辑不动。
- 本地 Python 实际核对新 helper blob 4807bd388fd4dd5605d0838a1890ab5f0a519cb3 的语法，运行 test-agp-phase-evidence.py blob eda9cbc56d7173816ddb5911ed905b431611dcdc，2 正/12 负 synthetic hash gate 全过，非 AGP 或 Android；固定 AGP9.0.1 的实际 task API/recipe/transformer 与真 AAR 修复仍须新 runner 证实。新一次真实 exo-decoder-library 目标是阶段比较修复及原 decoder adoption，不重复 native-media 或 ISO 已通过 lane。
- 依赖独立事实：46 条 cache 观测中 43 ABSENT、3 POM_OBSERVED_NO_INDEPENDENT_PIN（asn-one、slf4j-api、mbassador），无 JAR；SDK28/36 均 ABSENT，HEAD 200 且 Content-Length 106130412 / 213431622，各零下载字节，不能称 429 已解除、实际 JAR 或 offline graph 恢复。新 scope 不再 HEAD 或另发直接 GET；在真实生产 lane 完成/失败后独立调用原固定 prepare-robolectric normal Gradle resolver，以现有 bounded split SDK lanes、published SHA256/size、原仓库顺序、真实 offline replay、完整 Robolectric runtime graph；遇 429 停止后续 online，不重试 SDK。SDK28/36 与实际 graph 成功才标恢复（失败也保留已取得的确切 cache identity）。仅 production 与 dependency 均通过才继续原 real exoplayer test model、JaCoCo/host test closure 及实际 JUnit；两独立 gate 任一失败整体真实红，NOT_RUN 不当 PASS。NanoHTTPD/commons-compress 的旧成功不复用，无新实际实体不改其状态。无新镜像、缓存伪造、换版、取消 mandatory gate。真实新结果均尚 NOT_RUN。
- 固定 TV ExoPlayerSession/ExoUtil 消费者仅源码 preflight，不扣历史 56 diagnostics；完整 host javac、Motion Java adoption、Exo Motion/互动导航、GPU、双 ABI APK、设备安装覆盖和播放/EPG/弹幕/待机均未闭合。普通未加密样例边界、main、冻结 YAML、签名、发布不动。

### Exo decoder #46371197003：真实 AGP 两阶段证据通过，修正原始 sibling replay 输入

- 实际 candidate 141688164121 failure / receipt 141691170751 success；回执 1b199cb43f6fc48caca06f2031e92e0a17e3b6d3 的直接父与回执 Trigger 均为 911b4bef4d1eff7dd74cbd6c31f9a5108753ec03，artifact 0。固定原 9 AAR 和 common enum 严格增量再现；同阶段 baseline 实际 JavaCompile/syncReleaseLibJars/assemble exit 0，所有原 AAR SHA 完全相同。07:10:59.6961432Z PASS_EXO_DECODER_EXACT_PACKAGING_STAGE 24->20，恰删除 MediaCodecRenderer 四个私有 SOURCE typedef，外层 class SHA256 9fa87e38ac914184210b4a526d63847ea795f03f2c060f559d508fa82ee8c6f1 -> 1ed2d9534d3fff2f577bbcead892af840bea2c0b76e0eaaa2239ba9c9b0f532b；原 actual AGP9.0.1 transformer/pack/AAR 目标族逐类完全匹配，前/后同任务 24 classpath/2 boot 字节一致，真实 NO-SOURCE Kotlin 空位保留。此已证实上一轮的比较阶段问题，不再当未确认假设。原 18 AAR、228 逐类观测、固定 source/compile 配置及原日志见 `docs/evidence/exo-decoder-46371197003.json`。
- 新首因在 07:11:01Z exo-decoder-original 独立 Javac exit 1：ExoPlayerImplInternal.java 1305/1318/2461/2660 四处 @MediaPeriodQueue.UpdatePeriodQueueResult 无法解析；真实 Gradle JavaCompile 已通过，尚未写 decoder 源投影。固定 FongMi/media 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d 的 MediaPeriodQueue.java blob b694ff810f595327247ae2de01af5c094d76c4b7 第1538行声明 package-private @interface UpdatePeriodQueueResult，@Retention(SOURCE)/@Target(TYPE_USE)/@IntDef flag；原 proof.source_replay 取交付 AAR classes.jar 作同模块 sibling jar，真实编译则消费同模块源及其未裁剪 class。不能用已裁剪的交付产物替代编译阶段 sibling。该注解不在上一轮目标族逐类日志中，旧跑次未保留 recipe/原始完整 class tree 实体，不能凭猜测填其 SHA；新实际 gate 必须证明其原始 class、AGP recipe 删除、外层/打包结果。
- 最小修复限 exo-decoder adopter 的回放输入和同阶段证据：保留已实际通过的目标族 validate、原 compiler capture 与完整 AAR delta 不动；现有 AGP task observer 同时捕获全 Javac class tree 的 hash，实际 syncReleaseLibJars 前后稳定、实际已加载 TypedefRemover 对真实 class byte copies 转换、实际 pack output 与完整 AAR class map 全部精确相等。全量 hash map 仅在 runner-owned scratch，日志为有界摘要/逐类 queue 证据。原始/投影各阶段从已核验的同任务 raw tree 创建临时 class-only jar，要求固定 MediaPeriodQueue 源是实际 JavaCompile input、实际 recipe 删除该 typedef，非目标 raw sibling 集合及字节两阶段精确一致。原固定 source_replay 仍排除全部目标族并独立重编，原/新 replay 每 class 必须与各自真实 raw compiler 完全一致；原严格 ops.delta 仍要求真实 production AAR class additions/replacements 精确、所有非 class/native payload 与其他 AAR SHA 不变。没有修改播放器业务源、裁剪产品 AAR、添加占位 annotation、跳过真实构建或全局 proof 变更。full 入口 pin 同步，native/ISO 仅传递 pin 不重跑。
- 本地 JDK21.0.12.1 对完全相同 helper blob d33a6a2f64759ae15975e240984e44fed491125a 实际 py_compile；原 phase hash fixture 2正/12负仍过；新增 migration/exo-decoder/test-raw-sibling-replay.py blob b45993208d4b405cd6b2a6941f6e8e6fcf553e1b，真实 local Javac 使用合成 SOURCE typedef：裁剪 sibling 的确 cannot find symbol；raw sibling 原/新两次独立重编与对应联合编译 class bytes 精确相等（2正/1负），full phase hash gate 2正/10负。合成裁剪 fixture 不是真 AGP、Android 或真实 Media3；未使用替身作为 production 输入。真实全 raw/pack 闭包、新 decoder adoption 和 Android JUnit 均尚 NOT_RUN。原 ordinary-cue adopter 同样会编译 ExoPlayerImplInternal 且仍用 packaged siblings，本次仅先闭合当前 decoder lane；full chain 的该调用边界需以本轮真实 raw 证据继续收口，不把 decoder scope 等价其他 adopter。
- 依赖实际恢复已证：本次开始 SDK 两者均 ABSENT；SDK28/36 独立正常 online resolve 与同跑 offline replay 都 exit 0，实体分别 106130412 B / dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7、213431622 B / 16f1f751643d1d3d5592008846bbdfc1e57cff15e6ec303d26584de3b6ac25ec。实际 Robolectric runtime-only 45 实体、SDK joint 47 实体、实际 common test compile/runtime graph 80 artifact rows；PASS_FIXED_ROBOLECTRIC_SPLIT_SDK_RUNTIME_JOINT_OFFLINE 2 45、PASS_ACTUAL_MEDIA3_TEST_CONFIGURATION_PREPARED_OFFLINE 80、PASS_ROBOLECTRIC_FIXED_RUNTIME_AND_LOCAL_SDK_PREPARED、PASS_SCOPED_EXO_DECODER_FIXED_SDK_AND_ACTUAL_GRADLE_GRAPH 均实见。pluginapi 4.16 10167 B 原站 SHA1/SHA256/独立 pin 与规范 cache directory 一致；Guava 实际 androidRuntimeElements 保留。此次根因不是 Maven429；仅该跑次依赖真实成功，下一 runner 仍须原解析/固定 hash/offline replay，不假设历史 cache 存留，不重复 HEAD、额外 GET 或更换镜像。实际 Android JUnit 因 production adoption incomplete 未跑，JaCoCo 和实际 exoplayer HostTest closure 未进入，NanoHTTPD/commons-compress 无新恢复证据。新定向只有生产、依赖、真实 JUnit 都过才绿，仍非 full。
- 下一真实 scope=exo-decoder-library 一次目标是同阶段 raw siblings 修复、实际原/新 class replay/严格 AAR、已固定的真实 exoplayer Android JUnit。继续完整宿主 Java adoption/host javac、Motion Java 接线、双 ABI APK/安装/设备及播放验收，不预扣历史56诊断；不重复已过 ISO/native-media scope，不动 main/冻结 YAML/签名/发布/DRM，未加密样例边界不变。

### Exo decoder #46373398281：定向真实门关闭；Ordinary Cue 编译阶段修正后推进 full

- candidate 141695227789 / receipt 141698261637 均 success；回执 c373e3fb18def8d542febcac9e4aea3806da1174 直接父及正文 Trigger 均为 205046ea6c49143a991b2f928401c9dc062afefc，artifact 0。真实固定 9 AAR、common enum 增量和 same-stage baseline 复现。实际 AGP9.0.1 raw/pack 全量 958->937 与 961->940，目标族 raw 24->27、pack 20->23，实际独立原/新 Javac class bytes 与真实 compiler output 完全相同；934 无关 raw siblings 字节一致。原 24 classpath/2 bootstrap inputs 同任务前后完全相等、NO-SOURCE Kotlin 空位保留。实际 3 add / 15 change，严格完整 AAR delta 及其余八 AAR 字节保持，最终 lib-exoplayer 1798428 B / 940 classes / SHA256 6e1a4dabde97b331fff3018539bca0ff17def6c259304ec7e9ad0075b632758a。27 AAR 记录、328 逐类阶段观测、原/新 replay map、95 实际日志标志见 `docs/evidence/exo-decoder-46373398281.json`。
- 实际 MediaPeriodQueue$UpdatePeriodQueueResult.class raw SHA256 4d8569149c03c56d5b46c9bfe249b46e7fede19496dc9519a4045c775c8879d3、packed 缺席；外层 raw 865e5b691477c8512919d147681c8c4dc69fcadcb80725b08742d881db099890 -> packed b4bdd23761e9cc08ec132f7c6a2c93733f43fd90e40406ded6ca6f682a672d46，两阶段均一致。真实 recipe 及实际 transformer/pack/AAR 对比通过，确认 #46371197003 的 packaged sibling replay 死因已修。
- 本次真实 SDK28 106130412 B/dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7、SDK36 213431622 B/16f1f751643d1d3d5592008846bbdfc1e57cff15e6ec303d26584de3b6ac25ec；独立在线取得、严格离线、2+45 joint 与实际 graph 80 rows 通过。实际 lib-exoplayer HostTest closure 89 logical/physical identities / 221 closure rows，固定 JaCoCo 0.8.13 276299 B/9db3c9d5d74fa870b261b64a3082412e1bd6e22e9fa98f4737b1bff8af9cc64d（coverage enabled）通过；07:31:10Z 真实 testReleaseUnitTest exit 0，07:31:11Z PASS_EXO_DECODER_REAL_ANDROID_SELECTOR_JUNIT 1。定向 decoder production+JUnit 门关闭，不是实际 codec 或设备、full host。两次近期实际正常依赖成功是同跑次证据，下一 runner 不假定 cache；NanoHTTPD/commons-compress 仍由原 full 正常解析和 pin 检查，不凭旧结果签收、不重复 HEAD、不改 rate limit 停止门。
- Ordinary Cue 静态检查命中同一阶段错误：固定上游 ExoPlayerImplInternal.java blob b0413c4b2ff1b161826838172ed50c2c18a98cc5，按 offset-port.json 精确逐锚点投影并重算 Git blob aab5868caafc85912d0ac167873ec3eacbe10f9e，再按 ordinary-cue/port.json 精确六处投影重算 055734b76d55b8bf1effeaed1fba028318de6d08；三份源码均保留四处 @MediaPeriodQueue.UpdatePeriodQueueResult（offset 后 1305/1318/2461/2660，cue 后 1334/1347/2490/2689）。固定 queue 声明 blob b694ff810f595327247ae2de01af5c094d76c4b7 不变；原 cue adopter ca1039fd41ffea195ce8107e8e528824dd61f71a 的两个 replay 均用 packaged sibling。以本次实际 queue class 缺席证据确定需要 raw sibling；这不是已实际运行的 Ordinary Cue failure。
- 最小修复：migration/adopt-ordinary-cue.py blob 7a9b5674c9ad8c15ed1a243b64b4ab23996ee754 直接复用已真绿的固定 phase helper d33a6a2f64759ae15975e240984e44fed491125a，原始阶段在任何投影前同任务 capture/实际 assemble，仅重执行 Exo Javac 与 sync 任务并要求全部 prior AAR SHA 精确复现，投影后实际 assemble 独立 capture；两阶段完整 raw/pack/recipe/transformer/queue identity、真实 raw sibling archive、无关 raw bytes 一致，排除重编 owner 后原/新独立 Javac bytes 精确相等。MediaCodecRenderer 仅作为未修改的真实包装 witness 复用原 validator，不加入 cue replay owner 或许可 delta；原 cue target raw/AAR equality、原/新独立 family=AAR bytes、固定新增 9 class、REQUIRED 改动门、完整 AAR 非 class/native/无关 AAR 严格 delta、实际 AAR 运行合同及真实两项 renderer JUnit 全部保留。helper、原全局 proof、产品源码、依赖逻辑不改。仅静态源/调用链核对，未在当前对话本地重跑 Java/Android fixture；新 Ordinary Cue 真 AGP/AAR/JUnit 尚 NOT_RUN。
- 原 full chain 已复核采用同跑次 18 media AAR 及固定保留 Xray，原 HOST_ACTUAL_COMPILE 实际复制完整 main/leanback/mobile source 与依赖，原 HOST_UNSIGNED_CANDIDATE 必须全部 mandatory adoption/tests 通过才运行，要求两个设备 flavor 各 ARM64/ARMv7 无签名 APK、ELF/16KiB、模块边界/同跑次原生 byte identity。同步 full Ordinary Cue pin、native producer/consumer 的 full pin、现有 ISO/Exo helper 与 dispatcher 传递 pin；顺带纠正原 java-media-effects 对已过时 native producer 的精确 pin，仅 identity 不重跑该 scope。其余构建/验收门不变。
- 下一次仅触发既有 scope=full 一次：新修复与已通过 decoder/ISO/native 实际证据支持重新组合验证；不是单独重复既有 scope。实际宿主编译与双 ABI 无签名构建有待本次 runner 结果，可能仍受其他尚未闭合的真实 consumer/source、Exo Motion 后端和互动导航限制；不预扣历史 56 diagnostics，不造空壳、不跳过原 gate。已通过 MPV native Motion link 不等于完整 Java adoption/GPU；设备、安装覆盖、签名、正式发布仍未验/未授权。冻结 YAML、main、签名、发布/DRM 不动；普通未加密样例范围不变；触发后按直接父及回执匹配锁写。

### #46375235851 完整候选后续

真实 38 个内层 gate PASS、2 FAILED、24 NOT_RUN；首因是 ContentTypeResolvingMediaSource$1.class 原始 AAR replay 单类七字节差异，并非 TextRenderer typedef 或 ZIP-only。实际本地 JDK21 源/二进制父类负例复现相同差值，具名私有 ItemIdentityTimeline 修正并保留全部原门；新真实 scope content-type-library 尚待验证。原双 ABI Node 和固定工具链实过，不单独重跑。宿主诊断仅到 buildSrc 后内部超时，未进入真实 host javac，完整 APK 未产。详见 [验证记录](docs/VALIDATION_5_9.md) 及 [同跑证据](docs/evidence/full-46375235851.json)。冻结 YAML/main/签名/发布不动。

### Content Type #46384590474：实际 AAR 精确回放通过，JUnit 固定 SDK28 阻塞（11/30）

- 原始 candidate 141731615440 为 failure，receipt 141733582814 为 success；回执 e4c4d5cd 的直接父与 Trigger 均为 83d65315c1552a39f295e7e9a4812a82f1ac6387，源码修正 cd0ae8338ad9c6624cdd48961deabbbf39bd1814。不能仅以红色 job 或末尾 429 判定生产 AAR 未执行。
- 实际固定 TV source contract、43 项 bounded local probe、5 class / 43 probe 严格真实 AAR delta 通过；08:49:51 raw sibling phase 963 / 942；08:49:53 原匿名类 1907 / 1900 B、两端历史 SHA 精确一致，构造器 local 分别 arg0 / timeline。08:49:55 实际新源/二进制父类路径 5 class raw 与 AAR bytes 精确一致（HISTORICAL_PAIR_MATCH=True），真实 full Javac rebuild AAR SHA-256 944b150a0ee421e94ec412e30b011bdf6aa111b14f27692c79b86131832aab4e。此前七字节差异已在真实定向链闭合，不重复同一生产探针，不降低任何 class、非 class、ZIP 检查。完整 embedded-transcript 组合仍需实测。
- 08:50:40 固定 SDK28 Maven Central GET 429，离线缺实体，Android JUnit NOT_RUN；该定向 run 未验 Node、完整宿主、APK。固定 SDK28 106130412 B / SHA-256 dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7；SDK36 213431622 B / SHA-256 16f1f751643d1d3d5592008846bbdfc1e57cff15e6ec303d26584de3b6ac25ec。46373398281、46375235851、46384590474 的 Actions artifacts 均为空；固定 hash/历史同跑次成功不等于新 runner 有实体。现有 fresh full-gradle-home 与 canonical 固定大小/摘要门保留；尚无经核实的跨跑次可用缓存，不重新 GET、不绕限流、不触发 AC。
- 独立源证据：固定 FongMi/media 3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d，实际读取六源与十份 plan，按现有 full 顺序重放 16 阶段 / 70 唯一精确编辑，重新计算每级 Git blob 全匹配。ExoPlayerImpl、ExoPlayerImplInternal、ExoPlayer、TextRenderer、DefaultMediaSourceFactory、PlayerView；后段 Ordinary Cue + Exo Decoder 组合按 full adopter 的 base/result，而非独立 decoder 基线。此项仅源字节证据，不是新 Java/AAR 测试。
- 46375235851 的 24 项后段 NOT_RUN 仍未解除；真实宿主诊断仅 10 秒 exit 124，未到 app Javac。2820 秒 native 内部期限、3000 秒外层及冻结 60 分钟限制仍保留；日志多次 Gradle 调用约 20–30 秒，不能将全部用时认作启动开销，不引入跨项目 buildSrc 生成缓存或未经证明的 daemon 生命周期变化。后续需实质缩短 full 路径并在固定依赖可达时做真实组合/完整双 ABI 验收，不能把历史定向绿累加成 APK。
- 本轮只保存实际回读与独立 source replay 证据，未改生产源码、构建门、YAML、签名、发布或 .ac-trigger。

证据：[真实 Content Type 回放](docs/evidence/content-type-46384590474.json)、[后段精确源组合](docs/evidence/late-source-composition-e4c4d5cd.json)。

### 独立真实宿主 Javac 编排（d9e990f6 后）

新增普通入口 scope=host-javac，仅诊断真实完整固定 TV/手机宿主编译，不取 SDK28/36 Robolectric runtime、不构建 Node 或 runtime/host APK；保留同跑 retained Xray、实际双 ABI native producer/consumer、18 AAR 与全部生产 adoption。原 full 的 64 gate、原动作及 63 个 APK 前置保持；新 scope 43 个执行门、21 个明确 NOT_RUN（其中 PCM/ISO 两组合门保留非 Robolectric 部分），仅将 MPV disc-stream 的诊断依赖指向同跑 ISO/subtitle 结构 AAR，而 full 仍要求原 JUnit 门。临时 Media3 Gradle daemon 仅在本 scope 的同跑私有 Gradle home / 固定 media root 复用，宿主前停止；在原 2820s 内留 240s 给宿主诊断，不增加 CI 时限。完整 input chain 未闭合或预算不足只能给部分 AAR 诊断且 scope 失败。真 host 两任务强制实际编译、前后 AAR 身份一致；不接受缓存/UP-TO-DATE。局部调度合同与14负例通过，实际 runner 速度、组合 AAR、host Javac 未验。最终仍需原 full 与签名/双 ABI 安装覆盖及设备验证；不重跑已关闭的 ContentType 单项。


### #46415391176：MPV Subtitle Session 的完整包装投影身份（11/30）

真实 candidate 141836652667 failure、receipt 141855822807 success；回执 abae16ef 的唯一父与正文 Trigger 均为 bc58aa24。38 PASS / 2 FAIL / 24 NOT_RUN。Layout 真实 AAR delta、actual contract 80 与原7 mutants 已过；首败 Subtitle Session Gradle blob，三个后继门未跑；Leanback/Mobile 两真实 release Javac 168 visible / 44 unique，未产 APK。

固定 Media3 原 Gradle abf50d475ba2908baf28b145f19c8277d1d8a10b（1464 B），真实 configure 移除7条测试依赖 -> e0a0db72a1414ecd081d8a85963d15008515a7f6（1161 B），prepare_native 原样追加固定 NDK、双 ABI native 存在检查与 keepDebugSymbols -> 6b27a04b12047faa83fff19ab1346c18f834706f（1479 B）。仅跳过 configure 直接原生投影，精确重现旧错误 1d06b37e3125d4fc52806cc5c30cb7b001845311（1782 B）。上轮未记录失败文件实际 blob；新预期由固定源与原生产逻辑独立复算，非实际 runner 新通过。产出端加前后 exact blob guard 与 marker，Session 只接受1479 B身份、保留原 lib-exoplayer 依赖并在装配后重验。原 AAR/Javac/native/回滚门、full 64 gates 与冻结 YAML 不变；同步 full 及两调用端 exact pins。下游已核对的 source base/result 接续不做猜测修订。独立 JS 字节重放1正/12负，不等于 Python/Android 执行。Motion SDK 双 ABI 实链14 API/ABI，非 GPU；互动 ISO、Exo Motion、内容保护缺接口与44诊断仍需实际复核。full、SDK JUnit、Node、APK、安装覆盖与真机未验。

证据：[实际 run 与精确投影](docs/evidence/mpv-subtitle-session-46415391176.json)。


### 2026-11-30：转入真实产品修复批次（46423155020）

- 实际候选失败：Ubuntu 官方 archive/security 的 noble、noble-updates、noble-security InRelease 连续 select(11)，SDR/Libass 门失败；不是 Maven 429。MPV Gradle 包装投影已由真实 runner 确认两个 blob：e0a0db72a1414ecd081d8a85963d15008515a7f6 / 6b27a04b12047faa83fff19ab1346c18f834706f。宿主 Javac、unsigned APK 未跑；前次 44 条独立诊断不变。
- 现有 DiscMenu common/MPV 实现继续作为真实功能来源，不以替身计入已修复；FongMi/media 公开源码未找到 Exo Motion factory/controller 及互动 ISO 控制器对应实现。仅记录受保护集成缺口，不改 DRM。
- 新增 `migration/exo-motion/` 的真实 Motion SDK 双帧捕获、插值和 libplacebo 绘制源候选及固定原始文件的精确投影；已有 EGL 适配器按 epoch/尺寸/时间间隔重置，只在 SDR 非旋转路线请求插值，原帧回退，提交计数不等于显示帧数。当前未接入生产构建：必须先闭合同跑次静态库来源/链接、GLES 前视与真实呈现时钟、Java 控制及真实能力回执，之后才跑正常全量。不能把该部分计入 16 条 Motion Javac 修复。
- 普通 build-libraries 失败时输出 `CI_DIAG` 有界摘要（两阶段合计 ≤8 KiB/80 行），保留实际识别出的错误/异常、公共相对 Java 路径、官方 apt 状态，未知消息与绝对前缀不复制。只读正在缓冲的日志快照，可能缺尾；保留原退出码。冻结 YAML 的 capture 每阶段只接收最后 250 行中的最多四个固定标签，receipt 再验证最多十二个精确白名单标签，正文不能由普通脚本传入。将来若授权修改，需同时扩展 capture 的结构化限额/脱敏和 receipt 验证；当前不伪造、不修改。
- 以上新增源码仅经固定输入 blob 与唯一编辑锚点复核；未执行 Python/C++/Gradle。未触发 Actions，不改 .ac-trigger，待合法产品修复批次齐备才全量验收。


### 2026-11-30：HDMV 独立源码落库

新增 [真实 HDMV JNI/Exo 传输组件](migration/exo-disc-navigation/README.md)，本机复跑 89 项断言、4 个变异拒绝通过；未接生产，未执行 Android/宿主 Javac，44 条历史诊断不扣减，所有原门禁保留。参见 [验收边界](docs/VALIDATION_5_9.md)。


### HDMV 同源 Android 产品产出接线（未执行）

普通 full 构建新增实际双 ABI HDMV JNI/link、Exoplayer AAR 后置采用及四 APK 精确 native 门；非 CI 实测，未启用互动 ISO route。详见 [验收记录](docs/VALIDATION_5_9.md)。


### 2026-11-30：HDMV 交互图层、输入与源时钟子块（独立产品源码，未路由）

基线 `3bcf09e96ed20db997a3dfded226e3464b6ab82d`。在已有 JNI/Exoplayer transport 上扩展实际 libbluray IG callback（首次 play 前注册，关闭前注销）、RLE 跨行/EOL、透明索引 255、清除/擦除/FLUSH、33-bit 90 kHz 源 PTS wrap、有界 4 帧队列及显式异常。保留 PG/普通字幕路径。通过 bd_set_scr、bd_mouse_select、bd_user_input 提供源 PTS 输入；只在有效按钮上发送鼠标激活。Java 只接受当前会话最新不可变帧；Canvas 按调用方实际 viewport 和明确 SDR BT.601/709 绘制。1920×1080 像素预算，非 HDR/WCG 声明；绘制提交不等于物理显示或 OPENED。未变更内容保护、UO、签名或播放器选择。

尚缺真实 Exo timeline/MediaPeriod 重建、保留 VM 的 seek/demux reset handoff（现有 DataSource reset 仍关闭 VM）、renderer 原始 PTS 映射、PlayerView/DiscMenuController/DiscMenuState 绑定。不能用 player.getCurrentPosition() 代替源 PTS；没有宣称实际菜单已播放。BD-J、DVD/UDF、真实有影音及交互按钮的自制未加密素材、Android 真机均未验。

本机 GCC C++17/JDK 21/Linux libbluray 1.3.4：原 96 项 + IG 合成 callback 17 + 实际 NOP JNI/合成像素 14 + Canvas 记录式 API fixture 11 = 138 项；4 个既有独立编译变异拒绝、link/AAR policy 2 正 13 负、8 个固定源码/许可 pin。8 个实际 Linux JNI exports、8 个 Java native descriptors、10 个 Java class 清单一致。原生 NOP 光盘为自制未加密且无 playlist/按钮/IG；真实原生时钟及指针负例不等于实景菜单。Canvas fixture 非 Android Canvas。证据：`migration/exo-disc-navigation/local-ig-test-output.txt` 及 `docs/evidence/hdmv-ig-plane-local.json`。同步实际双 ABI native/AAR/APK 严格门的源码/8 methods/10 classes/overlay.h pin，Android/NDK/AGP/ARM/AAR/APK/device 尚未运行。

原 44 独立 Javac 诊断仍为 21 DiscMenu、3 ISO、16 Motion（含 ExtensionRendererMode 继承缺失）、4 保护接口（CmgConfiguration、MpvDrmSupport、LocalClearKeyLicense 两处），扣减 0；Motion SDK link-only / renderer source UNADOPTED，未计入产品接线。未触发 AC，不动 main、冻结 YAML、发布、签名或 .ac-trigger。


### HDMV VM 跨期所有权候选

已在真实本机 libbluray 上验证同一 VM 的 title handoff、loader/MediaPeriod 双确认、旧世代事件与最终关闭；新增实际 Media3 period wrapper 源码（未编译/未路由）。256 项本机断言，8 个变异拒绝；正向影音 seek、固定 TV controller/PlayerView/renderer 和 Android 仍未闭合。详见 [验收](docs/VALIDATION_5_9.md)。
