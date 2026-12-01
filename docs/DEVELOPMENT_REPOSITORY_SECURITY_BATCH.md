# 2026-12-01：Google Central 镜像、预探测信任回归与原生验收加固

基线：`05373ae6ecaf3a7a06f53a31cf7d561aff58d650`，仅 `dev/fingmi-5.9-clean`。本批是普通脚本实现，不是一次新 full 结果。`.ac-trigger`、冻结工作流、main、依赖版本/实物摘要、签名、发布和内容保护均不改。完整离线输出与身份见 [本批证据](evidence/repository-probe-native-batch.json)；此前供应阻塞记录和 F1 记录仍作为历史证据保留。

## 三次原始日志的区分

| run / candidate | 固定 Wrapper 与 AGP | NanoHTTPD | 后续 |
| --- | --- | --- | --- |
| 46450953707 / 141961042662 | 15:30:36Z Gradle 9.7.1 真启动；15:31:48Z Recovery/Catvod 通过，15:31:57Z AGP offline replay 通过 | 15:32:21Z cold MISS 后正常 online 与 offline 通过；实际 JAR 51211 B、原 SHA256 匹配 | 两 SDK、runtime 图与 buildSrc 曾真实闭合；之后字幕 AAR 在共享截止仅剩约27秒时 exit124，宿主 Javac 未启动 |
| 46464796459 / 142010433053 | 16:42:20Z Wrapper 成功，16:42:29Z `com.android.library:com.android.library.gradle.plugin:9.5.1` 解析失败 | 16:42:52Z offline MISS；16:42:59Z 原 Central POM GET429 | 停后续 online；Node 未编译 |
| 46493123776 / 142110750094 | 19:15:44Z Wrapper 成功，19:15:52Z 同一 marker 解析失败 | 19:16:15Z offline MISS；19:16:22Z 原 Central POM GET429 | 同样前置停止，0 inner full gates；不是124，也没有新宿主或16KiB错误 |

上述失败是 marker 解析失败，不能推断 implementation JAR 已被请求或失败。原 `pluginManagement` 顺序为 Portal、Central、Google；Gradle 的“searched repositories”枚举配置，不是逐仓库 HTTP 轨迹。Google 是否实际收到请求、是否有较早仓库终止搜索，原日志没有证明。新策略使 Google 在插件解析前处于首位，但尚未证明能消除该历史错误。POM HTTP200 不作为 Gradle、JAR、完整传递图或离线闭包验收。

## 已实现的仓库策略

用户本批明确授权 Google-hosted Central 镜像：

`https://maven-central.storage-download.googleapis.com/maven2/`

依据 Google Cloud Java buildpacks 文档中的同 URL；镜像站说明其并非有正式产品支持保证的服务，因此不承诺可达性、完整性或服务 SLA。既有实物独立摘要/坐标/版本、正常 Gradle metadata、variant 图与真实 offline replay 仍是必须条件，不将镜像返回内容直接升格为可信新 pin。

新增 `migration/gradle-repositories.init.gradle`，由 `build-libraries.py` 在原 owned full/host-javac Gradle home 内安装。只允许新建的 `full-gradle-home`，目录0700、文件0600，固定脚本 blob；后续 Node 阶段复核同一文件，不污染 `~/.gradle`，不读取或修改凭据。策略在 `beforeSettings` 中使 `pluginManagement` 和 `dependencyResolutionManagement` 先 Google Maven、再授权 Central mirror；原仓库随后追加。仅把明确的原 `repo.maven.apache.org/maven2/` repository 对象改到镜像，不泛化改写其他站点。

`migration/prepare-gradle-deps.py` 本体维持 `651d634ac0565d781fa525f06d802d52b453c6c1`，不是漏接：其 `prepare_node` / `runtimeWarm` / `prepare_robolectric` 的实际 Gradle 子进程继承原同一个 `GRADLE_USER_HOME`；run-local init.d 同时覆盖独立临时项目、Media3、buildSrc 和宿主。`beforeProject` 仅重定向原 Central 对象，不新增 project repo，不放宽 `FAIL_ON_PROJECT_REPOS`。固定 Gradle 9.7.1/9.1.0 及 distributionSha256Sum 均不变。不是429之后换源重试；从正常解析起采用已授权来源，任何实际429仍沿原全局止损退出。

重要保留边界：`verify_central_pluginapi()` 的原站 `.sha1/.sha256` 独立发布校验未改、未跳过；它仍可能因原站不可达而阻断。这样没有把“独立原站比对”悄悄改成镜像自证。新镜像的真实插件/构件解析、同坐标同字节、完整图与 offline replay 本轮均 NOT_RUN。当前本机没有固定 Gradle/Groovy，仓库策略只做 API 源码审核、安装器真执行与接线契约测试，不声称 Groovy 已执行。

参考：
- Google Cloud：<https://docs.cloud.google.com/docs/buildpacks/java>
- 镜像服务说明：<https://storage-download.googleapis.com/maven-central/index.html>
- Gradle init scripts：<https://docs.gradle.org/current/userguide/init_scripts.html>
- 固定 Gradle `92f0512e7f06d84621afba191f75e265363890cf` 的 RepositoryHandler/DefaultArtifactRepositoryContainer：仓库有序容器；repository action 先配置 URL 再加入容器。已回读相关源码，不采用未核实 API。

## Xray TLS/Hysteria2、TOFU 与换证回归

新增 `tests/test-xray-probe-trust-boundary.py`，真实编译现用 `LibXrayBridge`（`75a28265`）和 `XrayShareLinkSecurity`（`2ee1c193`），产品安全源码和 retained Core v26.7.28 不改。接到原 recovery 的 retained JVM 回归之后，固定测试 blob，失败继续使原门失败；旧四组回归和所有 Android/实体门均保留。新增测试耗时属于原 recovery 前置时间，不提高共享预算。

实际结果：95 项 Java 断言，6 个变异均由真实 Java AssertionError 拒绝。覆盖 TLS 与 HY2 的 API2 方法/参数分流、TLS fingerprint/ALPN/10000ms、HY2 port hopping 首端口、IPv6/SNI、正常验证链接不进入 TOFU、显式 pin/name 不触发自动信任、prepare 不落信任、显式 commit 幂等、已存 pin 保持、A/B 换证拒绝、并存待提交信任冲突、保存失败、非法 fingerprint、错误/缺失 native 返回。所有例子为预先规范化的自有合成输入，只允许 loopback 地址；不创建 socket、不访问第三方目标。

严格边界：真实编译的是上述两份 Java 实现；native invoke、JSON 值容器、pin 存储、normalizer 是明确测试边界。JSON 用 token transport，不是 wire parser 一致性；pin map 不是 AndroidKeyStore；两个 PreparedLink 的顺序竞争不是 Binder/并发压力证明。没有运行原生 Core/JNI、QUIC/HY2 认证、真实证书握手、进程重启存储或 Android UI。Service 真实源 `d9589d2a` 仍在 Core 启动且 generation 有效后调用 commitTrust；本轮只复核该接线，没有冒充 Service/设备执行。

## ABI、ELF 与16KiB

修复 Node AAR guard 的确定性遗漏：旧代码只筛选 `libnode.so`/`libnodebridge.so` 后比集合，额外 `.so` 被忽略。现在检查全部 `.so`，恰为 ARM64/ARMv7 的四个成员；原 ZIP 重复名、CRC、固定 libnode 哈希、JNI symbol、NEEDED 检查不变。

Node bridge 和 retained Xray ELF 统一补充：little-endian、ELF32/64、ARM/AArch64、DYN、LOAD 字段完整、`p_filesz <= p_memsz`、`p_align >= 16384` 且为二次幂、offset/vaddr 对真实 p_align 同余。旧条件会接受0x5000或仅对16KiB同余但不对64KiB同余的合成 LOAD；新负例拒绝。不是发现已发布库损坏，固定产品 SO 哈希不改。

新增 `tests/test-repository-native-guards.py`。本地真实执行安装/回读与拒绝漂移、软硬链接、额外 init 文件、非owned home；检查实际函数调用链。带 `--elf-fixtures` 使用本机 Clang17/lld17 `-nostdlib` 生成两 ABI 的16KiB/4KiB裸共享对象，真实 readelf：两16KiB接受、两4KiB拒绝，共56项检查通过。这些裸 ELF 仅是 verifier fixture，不是 NDK产品、Android加载或APK。

完整 host 脚本 `e48e47e2` 的四APK数量、Leanback/Mobile × ARM64/ARMv7、同跑AAR native字节、strip重放、`zipalign -c -P 16 4`、unsigned与必需门未改。它未执行，本轮没有正式 APK，也没有新增宿主/Javac/对齐结果；历史44条诊断扣减0。

## 当前停点与下一集中 AC

可复跑离线入口：

```sh
python3 tests/test-xray-probe-trust-boundary.py
python3 tests/test-repository-native-guards.py --elf-fixtures
```

本轮无重复 POM 探针、无依赖下载、无 Actions。播放接线审查未提供新的可重复产品缺陷，不凭猜测改 Activity/播放器或重做 F1、HDMV、TLS握手。原 background/native owner/pending请求边界和完整宿主准入保留；测试不是 Android 替身验收。

交回 Sol 后需先核 HEAD/锁，再另行授权触发原集中入口。首先观察 init策略实际加载、Google marker/implementation 与 Nano mirror 正常解析；随后所有实物摘要、原站独立 checksum、SDK/runtime/buildSrc 真 offline replay、字幕AAR、宿主Javac、双ABI封装/ELF/ZIP16KiB原门逐项判断。下载或 Gradle 失败必须保留真实坐标和阶段，不能用本批离线绿替代。真实 Core、Android、签名安装更新和设备播放仍未验。
