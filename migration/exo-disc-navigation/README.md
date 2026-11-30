# FingMi disc-navigation component: independently verified source, NOT adopted

Base repository: `rileyaaa/FingMi-Xray`
Allowed branch: `dev/fingmi-5.9-clean`
Read-back base: `aa246b2df8c05f6d3f5bc5bbc37baf20f5093328`

## Delivery status

The original Pro session produced this component locally but lacked commit actions.
This follow-up lands the source, tests and notices on the allowed development branch.
The original evidence files describe that earlier local-only session. All production
source and test code are byte-identical to the verified local source bundle; the
same offline test suite was rerun in the follow-up (89 assertions and four
independent mutation rejections). No production entrypoint, workflow, or trigger
is changed. See `docs/evidence/exo-disc-navigation-source-landing.json` in the
repository for the follow-up evidence.

This bundle is a real, independently compiled **HDMV native-session / JNI /
Exo DataSource transport component**. It is **not** the requested completed
`IsoNavigationPlayerController`, and must not be described as closing the last
21 DiscMenu or 3 interactive-ISO Javac diagnostics. It is intentionally not
silently installed in place of the existing ordinary IsoMediaSource.

## Implemented source

- `native/disc_jni.cpp`: actual public libbluray calls, independent handle registry,
  reference-counted in-flight ownership, serialized native operations, bounded
  reads, retired-handle rejection, and idempotent closing. No decode/render player
  is created. Menu-call/key acceptance is not a claim that a menu was displayed.
- `java/HdmvNavigationSession.java`: actual JNI owner, UTF-8 local paths,
  atomic retirement, interruption-aware idle wait, true native event pairs and
  overflow-safe presentation-time conversion.
- `java/M2tsPacketReader.java`: incremental 192-to-188 byte framing with exact
  payload preservation, invalid-sync rejection, and partial-packet rejection.
- `java/HdmvNavigationDataSource.java`: explicit one-shot Exo transport owner,
  real BaseDataSource transfer lifecycle, event delivery, terminal error latch,
  and an explicit demux-reset exception for upstream seek/discontinuity/stop.

No key material, decryption support, content-protection alteration, UO override,
external player switch, old AAR, or binary payload is included.

## Actually tested here

Run from this directory:

```sh
python3 tests/run_local.py
```

Requirements: an existing local JDK 11+ (tested 21.0.12.1), a C++17 compiler
(tested GCC 14.2.0), and the existing Linux `libbluray.so.2` (tested 1.3.4).
The command does not download anything, access GitHub, or invoke Actions.

Actual results: 70 session/JNI/framing assertions + 19 DataSource assertions;
four independently compiled mutations are rejected. The normal native component
is real JNI linked to the installed libbluray, not a fake native implementation.

The local test uses a **public ABI declaration excerpt** from pinned libbluray
1.4.1, because the container has the runtime library but not its developer header.
That excerpt contains no mock function implementation. The test binary is linked
to **Linux libbluray 1.3.4**, not the required Android libbluray 1.4.1.

The exact fixed upstream `BaseDataSource.java` is compiled and Git-blob checked.
Other Android/Media3/Guava types in `tests/api-fixtures` are **test-only API
fixtures**. This is not an Android SDK/AGP/AAR compilation.

`tests/author_disc.py` authors its own unencrypted BDMV index/MovieObject with a
legal HDMV NOP instruction. It contains **no movie playlist or copyrighted media**.
The real VM produces title events; the later real no-playlist read error is
expected and checked, not treated as successful playback. Packet-conversion
checks separately use locally generated synthetic M2TS packets.

## Product gaps: still open

1. **Same-run Android producer and strict packaging**: bind the existing pinned
   libbluray 1.4.1 prefix and complete upstream headers, compile this JNI for both
   Android ABIs, resolve exact transitive dependencies, and extend the existing
   same-run AAR/native inventory with source/license/hash proofs. No candidate
   Android library was built or packed here. Existing ABI/ELF/16 KiB gates stay.
2. **Exo control and timeline handoff**: the fixed TV expects
   `androidx.media3.exoplayer.iso.IsoNavigationPlayerController`. It still needs
   actual event-to-player timeline/period resets, seek/retry semantics, clock
   feedback, current-source generation binding and correct media ownership.
   The transport deliberately rejects arbitrary byte seeks instead of pretending
   they are equivalent to a navigation-VM seek. It must not be installed as a
   drop-in stock progressive source before this handoff is implemented.
3. **Menus and shared state**: connect actual HDMV overlay callbacks and presentation
   to the view, then publish the existing common DiscMenuState and open completion
   only from the correct current native session. The current component does not
   claim visible-menu, pointer, subtitle, end-trim, or A/V playback correctness.
4. **BD-J**: author runtime sources are publicly available, so it is incorrect to
   say there is no legal source. A compatible same-source 1.4.1/OpenJDK runtime,
   verified payloads, actual host-signed runtime module, VM lifecycle and Exo/native
   integration still need binding. This component rejects BD-J activation rather
   than returning a fabricated ready status.
5. **DVD and all product verification**: DVD navigation, actual UDF ISO reads,
   actual audiovisual fixtures, full Android host compilation, device input/menu
   rendering, both ARM APKs, install/update and signature checks are not tested.

No deduction is made from the last actual 44 independent host diagnostics.
The last run's apt failure does not prove any host Javac result.

## Files and provenance

`local-evidence.json` and `local-test-output.txt` record this session's actual tests.
`SOURCE-NOTICE.md` lists source identities and licenses. `SHA256SUMS` records the
text bundle. `repository-additions.patch` adds the component/evidence only; it does
not edit existing source, workflow, pins, triggers, signing or protected-content
code. Landing its files does **not** activate this component or complete integration.


### 2026-11-30：HDMV 同跑次 Android 产出与真实 Exoplayer AAR 接线（尚未运行）

以 4e1ef72c 为基线，新增普通构建 `migration/build-android-disc.py`（c47cd4ddb93bcc1e6781f2dde22c131777f59d8a）。直接使用既有固定 producer 的 libbluray 1.4.1/嵌套 libudfread 1.2.0、真实完整安装标头、固定 NDK r30/API24 与实际同次 ARM64/ARMv7 prefix，不取旧 AAR/额外二进制。pkg-config 仅可解析已审定静态库与 NDK 系统库；两 ABI 分别真编 C++17 JNI、链接 16 KiB、精确 SONAME/5 JNI exports、版本化 API24 与原已审 C++ runtime 导入，记录静态库/头/许可/对象/产物 SHA256。任一 ABI 失败不提供成对结果；保持先前独立诊断。后置 `HOST_EXO_HDMV_TRANSPORT_ADOPTION` 在原 common/MPV 菜单与 Android libass 门后真实 AGP 重编 lib-exoplayer，精确检查 7 新 class、5 native descriptor、两 .so、有限 NOTICE/许可资源与 R8 规则，旧 class/资源/native 保持，失败回滚。最终四 APK 原 ABI/ELF/16KiB/无签名/实际字节门增加 libfingmi_disc.so。同步原 full/scoped 图与 pin；不启用新播放器或替换现有普通 ISO，不涉及保护。

实际本机新验证：新 cancel() 仅退休原生会话，不在控制线程操作 loader 缓冲/transfer；使用自制未加密 NOP BDMV 及 Linux 1.3.4 真 JNI，跨线程取消 7 项，完整回归 96 项及原 4 个编译变异均通过。新 helper 本机 2 正/13 负 link/严格 AAR 增量策略测试通过；真实本机编译 Java 7 类和 javap 5 descriptor 精确吻合，仍使用明确的测试 API fixtures。历史 local-evidence.json 不再由回归覆盖。Android NDK/Gradle、目标 native/AAR/宿主/APK/设备均未执行；未完成实际 IsoNavigationPlayerController、overlay、时间戳/seek/period/重开、BD-J、DVD/UDF 播放；44 条历史宿主诊断不扣减。当前新门只是实际产品构建和传输采用源码，不宣称 Exo 交互导航已经可用。未改冻结 YAML、.ac-trigger、DRM、签名或发布。


### 2026-11-30：HDMV 交互图层、输入与源时钟子块（独立产品源码，未路由）

基线 `3bcf09e96ed20db997a3dfded226e3464b6ab82d`。在已有 JNI/Exoplayer transport 上扩展实际 libbluray IG callback（首次 play 前注册，关闭前注销）、RLE 跨行/EOL、透明索引 255、清除/擦除/FLUSH、33-bit 90 kHz 源 PTS wrap、有界 4 帧队列及显式异常。保留 PG/普通字幕路径。通过 bd_set_scr、bd_mouse_select、bd_user_input 提供源 PTS 输入；只在有效按钮上发送鼠标激活。Java 只接受当前会话最新不可变帧；Canvas 按调用方实际 viewport 和明确 SDR BT.601/709 绘制。1920×1080 像素预算，非 HDR/WCG 声明；绘制提交不等于物理显示或 OPENED。未变更内容保护、UO、签名或播放器选择。

尚缺真实 Exo timeline/MediaPeriod 重建、保留 VM 的 seek/demux reset handoff（现有 DataSource reset 仍关闭 VM）、renderer 原始 PTS 映射、PlayerView/DiscMenuController/DiscMenuState 绑定。不能用 player.getCurrentPosition() 代替源 PTS；没有宣称实际菜单已播放。BD-J、DVD/UDF、真实有影音及交互按钮的自制未加密素材、Android 真机均未验。

本机 GCC C++17/JDK 21/Linux libbluray 1.3.4：原 96 项 + IG 合成 callback 17 + 实际 NOP JNI/合成像素 14 + Canvas 记录式 API fixture 11 = 138 项；4 个既有独立编译变异拒绝、link/AAR policy 2 正 13 负、8 个固定源码/许可 pin。8 个实际 Linux JNI exports、8 个 Java native descriptors、10 个 Java class 清单一致。原生 NOP 光盘为自制未加密且无 playlist/按钮/IG；真实原生时钟及指针负例不等于实景菜单。Canvas fixture 非 Android Canvas。证据：`migration/exo-disc-navigation/local-ig-test-output.txt` 及 `docs/evidence/hdmv-ig-plane-local.json`。同步实际双 ABI native/AAR/APK 严格门的源码/8 methods/10 classes/overlay.h pin，Android/NDK/AGP/ARM/AAR/APK/device 尚未运行。

原 44 独立 Javac 诊断仍为 21 DiscMenu、3 ISO、16 Motion（含 ExtensionRendererMode 继承缺失）、4 保护接口（CmgConfiguration、MpvDrmSupport、LocalClearKeyLicense 两处），扣减 0；Motion SDK link-only / renderer source UNADOPTED，未计入产品接线。未触发 AC，不动 main、冻结 YAML、发布、签名或 .ac-trigger。


### 2026-11-30：HDMV VM / demux 世代所有权（实际本机 title handoff，Android 未运行）

基线 61b1fa2a167add0d012ef6971d708db364b1a17c。沿既有 transport 和 JNI 增加 HdmvNavigationOwner：一个 VM、一个有效 loader、精确 Transition token，只有旧 DataSource 完成 transfer-end/close 且 MediaPeriod release 已确认才可重新取得；未打开 loader 以 CAS 完成退役。普通事件经 owner 的 consumer executor 二次身份核验，退役事件/命令/已发布 IG frame 不可进入新世代。真正自然 title 变化及已有数据的 playlist/reset 触发 handoff；初始无数据的零字节 reset 不反复重建；带数据的歧义 reset 显式失败，不丢数据冒充成功。失败或最终停止关闭 VM，重建不重新执行 bd_play。重建时清理旧 pending IG presentation（保留 VM 工作平面，须等新 flush，不声称菜单立即可见）。显式 playlist-time seek 先退役旧 period，再调用既有固定 checked-seek patch；Android 强引用 bd_seek_time_checked；本机旧库缺该 API 明确 DISC_CHECKED_SEEK_API_UNAVAILABLE，未采用模糊旧 bd_seek_time 返回值，拒绝 seek 后关闭 owner。

新增 HdmvPeriodMediaSource 源码采用固定 Media3 WrappingMediaSource/ProgressiveMediaSource/TsExtractor、每代独立 TimestampAdjuster、zero-position 新期、releasePeriod/loader close 双确认、禁止旧 byte-offset retry。只接显式已授权、本地无 DRM/广告/外置字幕/剪裁等附加配置的独立候选；未替换任何既有普通 ISO/DRM/播放器路由。sourcePtsForRendererTime 反算实际该 extractor 的 timestamp offset，HdmvSourceClock 处理量化及 33-bit wrap；未绑定实际 renderer stream identity 或物理显示时点。没有 Android SDK/AGP 或真实 Media3 运行环境，wrapper 两个 class 只做固定 API 源码核对，未用 stub 编译。动态 playlist timeline 时长/位置信息、真实 Exo controller 错误与重建调度（避免将 transition 当普通播放失败）、播放器/PlayerView/DiscMenuController/DiscMenuState、renderer generation 与可见菜单回执仍待完成；真实 AV/IG ISO/UDF、正向 playlist seek、BD-J/DVD 未验证。

实际本机 GCC/JDK 21/Linux libbluray 1.3.4：原 138 + 新 ownership 69 + clock 49 = 256 断言；8 独立编译变异拒绝（既有4、新4：仅 loader close 即允许、迟到事件放行、错误关闭 retained VM、去除 title handoff）。自制未加密 NOP BDMV 实际 First Play title 65535 → bd_menu_call 接受 → Top Menu title 0，旧期释放后同一 VM 不重新吐 title，真实无 playlist read failure 明确终止，24 次关闭循环超过 native registry 容量。该素材无影音、按钮或菜单像素，故非正向影音 seek/实际 Android 播放。合成歧义 reset 和 clock 数学另列。实际 Linux JNI 10 exports/10 Java descriptors、14 本机 class、11 source/notice pins；Android 条件 host object 中 checked-seek 为强未定义引用（不是 NDK/link 验收）；link/AAR policy 2正13负。目标 Android gate 同步精确 16 class / 10 methods，原双 ABI/ELF/16KiB/C++/许可/AAR/APK 门不降低、不触发。证据：migration/exo-disc-navigation/local-period-test-output.txt 与 docs/evidence/hdmv-period-ownership-local.json。原 44 Javac（21 DiscMenu、3 ISO、16 Motion、4 其他保护接口）不扣减；Motion 单独处理；不修改内容保护、main、签名、发布、冻结 YAML/.ac-trigger。

### 2026-12-01: HDMV exceptional release ownership (source candidate)

On base aa8e3c10b30f4c56467460d45e56ec67a25e0f64, the exact BaseDataSource fixture/source e5d7fd4e779e1f6729012ef8b1ffd56ac41f9224 calls transfer listeners before clearing dataSpec. The old transport unconditionally acknowledged loader close in finally, even after a listener threw. With a pending transition and the period acknowledgement, this could authorize another transport despite a failed release. A successful close still follows the same two-ack handoff; a RuntimeException/Error from transfer-end now closes the VM via the existing owner failure path without acknowledging success, preserves the original exception, and disallows a stale transition. Actual HdmvPeriodMediaSource child creation/createPeriod/release failures also abort the owner instead of treating a failed creation or release as a released period. No new route, native/API/class inventory, protection behavior or player switch. Existing authored unencrypted NOP JNI contract extended for both acknowledgement orders, original exception identity, no retry, stale transition rejection; one independent mutation reintroduces failed-close acknowledgement. Java/native/Android tests NOT_RUN in this connector-only revision; static exact text/pin verification only. Historical test evidence is unchanged. The actual wrapper still needs the target Android/AGP compile and controller/render integration.

### 2026-12-01: exceptional HDMV release actual local regression and initializing-listener fix

基线 `04ab136c68de6fed1ab92a3666d5af381644cb5c`。仅通过 GitHub 连接器取得固定文本，实际本机逐一核对 27 个 Git blob（含原 BaseDataSource、原 NOP 作者、JNI、三份许可）。JDK 21.0.12.1/GCC 14.2/Linux x86-64/实际 libbluray 1.3.4；同现有 run_local.py 的 C++17/Javac --release 11/-Xlint:all/-Werror、Java -Xcheck:jni，实际三个既有入口 DataSource 19、取消 7、Period 77，共103断言；6 个独立编译的 Java 变异均 exit1 和原预期诊断，包括 ack-failed-transfer-end / stale events / loader-only / retained VM。只运行定向子集，不声称本次完整 run_local.py、全部 AAR policy/IG/clock/JNI inventory 或 Android wrapper 已验。原历史 NOT_RUN 标注保留，以上实际结果补充本轮的已验证子集。

独立新复现：transferInitializing listener 在 loader 上被 latch 暂停，控制端提出 seek 后释放；原 04ab 的实际 stdout `INIT_FAULT periodFirst=false type=IllegalStateException ownerClosed=false ready=true start=0 end=0`，随后 AssertionError: failed initialization cannot authorize rebuild (exit1)。两次早先独立启动因 shell locale 的 UTF-8 路径未通过，明确不计此缺陷；用与定向 harness 一致的 C.UTF-8 才取得上述真实复现。最小生产修正把初始化的 RuntimeException/Error 接到已有 owner.failed 路径，与原 transfer-end 的异常清理共用 private helper，保留原异常并抑制清理异常；正常取消仍保留 token。无 native/JNI ABI/class inventory、受保护内容、播放器路由或原验证门变化。两种 ack 次序 x 正常取消/RuntimeException/Error，40 新断言，实际新 Period 117 + DataSource 19 + cancellation 7 =143；原6变异及新增 ignore-initializing-failure 真独立编译后 exit1，预期 failed initialization cannot authorize rebuild。实际新 DataSource blob `1d37ec2377cb1b985fc6f3683706883e0969d152`，Period contract `19367f4da967c9bcd20d6615eec872728e46b6bd` 与落库文本完全一致；既有完整 runner 加第10项变异（本机实际只跑其中7项）及准确父基线，同步原 Android helper/full/producer/consumer pin。证据见 `docs/evidence/hdmv-exceptional-release-local.json`，保留原 256/8 历史记录，不相加签收。

本机无可用 Gradle/Android SDK/NDK/adb/sdkmanager/aapt2/ndk-build，标准 Gradle/Maven cache 不存在；未取得固定 Android build graph；Linux checked-seek API absent，实际负例 DISC_CHECKED_SEEK_API_UNAVAILABLE，Android 条件 host object 强未定义引用非 Android 链接。实际 HdmvPeriodMediaSource wrapper 本轮未编译，不写 stub；真实宿主、双 ABI APK/ELF/16KiB、签名证书、设备、正向 AV/IG/ISO seek、controller/renderer 集成未验证，历史44 Javac 不扣减。AGP 9.5.1 未证根因与 Central 429 分列，最早台北 03:00 低成本探针窗口不变；本轮未请求 Maven、未触发任何 AC，冻结 YAML/.ac-trigger 不改，main/发布/签名/内容保护不动。
