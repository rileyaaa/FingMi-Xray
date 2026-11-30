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
