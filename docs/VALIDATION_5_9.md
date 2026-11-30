# 5.9.0 实测顺序与证据边界

本页为实际验证手册，不是已完成清单。当前基线：定向 #46290554231 真绿；完整宿主 APK、Android 原生 Libass、整包安装覆盖和设备功能未完成。仅 dev/fingmi-5.9-clean；不触碰 main、旧分支、冻结 workflow、签名、发布或凭据。

## 1. 现有 full 候选入口（唯一一次 .ac-trigger）

固定源码/许可与 retained Xray 身份、恢复及 Node、原生依赖和同次 AAR 复现必须保持。普通提交读回后才单独触发 scope=full；自 Trigger 到直接子回执锁定分支。候选 failure 时检查原 job，不以 receipt success 替代。先确认两真实任务 :app:compileLeanbackReleaseJavaWithJavac、:app:compileMobileReleaseJavaWithJavac；失败以 HOST_JAVAC_DIAGNOSTIC/SUMMARY 的实际路径、行号、符号及任务对比旧 130 条，不能预先扣减。新 VOD 接入失败只允许原 AAR 摘要精确恢复做诊断，不准 APK。

所有原必须门及 VOD 新门通过后，现有脚本才会执行 :app:assembleLeanbackRelease、:app:assembleMobileRelease。四个 host split 的真实目标为 leanback-arm64_v8a.apk、leanback-armeabi_v7a.apk、mobile-arm64_v8a.apk、mobile-armeabi_v7a.apk；检查 package com.fongmi.android.tv / versionCode 590 / versionName 5.9.0，按每个 ABI 单独证明所有实际 ELF 及 APK ZIP 16 KiB 对齐、动态依赖、同次 AAR/固定 strip 重放、MPV/Node 运行时模块边界。独立 MPV unsigned runtime validation APK 与 Node AAR 不是 host APK。原签名区不求值；全量候选脚本只在 runner-owned 临时目录验证，不上传、安装或发布。

必须特别记录 HOST_ANDROID_LIBASS_NATIVE_PRODUCER_NOT_CLOSED：当前 Linux JNI 合成双轨通过不代表 Android JNI；现有 full 包装明确要求同次 ARM64/ARMv7 libmedia3ass.so 生产/摘要和 Exoplayer AAR 实际成员匹配。未建立前，即使 javac 通过也不产 host APK。

## 2. 取得合格的本地无签名候选后（只读）

以下命令在拥有同一 SHA256 候选的隔离环境执行；本轮不导出文件，不签名。使用 full 同一固定 Android build-tools/NDK 的绝对路径，APK 指向其中一个实际文件：

~~~sh
sha256sum "$APK"
"$AAPT" dump badging "$APK"
"$ZIPALIGN" -c -P 16 4 "$APK"
"$APKSIGNER" verify "$APK"
unzip -l "$APK"
~~~

apksigner verify 必须为未签名验证失败；同时要求 ZIP 无签名块/META-INF 签名文件且 native 条目未压缩。不能把任意签名错误当作合法 unsigned。对每个实际 ABI 的每个 so，独立解包到 owned 目录，再用固定 llvm-readelf -hW / -lW / -dW 检查 ELF Class、Machine、DYN、LOAD align 和 congruence、DT_NEEDED/SONAME；分别记录 APK SHA、SO SHA、工具版本、完整结果。严禁以 ARM64 结果代替 ARMv7 或以 ZIP 对齐代替 ELF 对齐。

## 3. 真机前置与安装覆盖（目前 NOT_RUN）

仅在另行批准、具备已签名且可合法安装的候选之后进行。unsigned 不可安装。记录测试机 Android 版本、ABI、实际 page size、现装版 package/version 和基准 APK 的证书指纹；签名比较用同一 apksigner verify --print-certs 对基准与待测 APK 的结果。签名/签名轮换授权、版本码和 ABI 不满足时停止；不读取 keystore/密码，不卸载，不用强制降级绕过，不替换生产用户数据。

~~~sh
adb -s "$SERIAL" shell getprop ro.build.version.release
adb -s "$SERIAL" shell getprop ro.product.cpu.abilist
adb -s "$SERIAL" shell getconf PAGE_SIZE
adb -s "$SERIAL" shell pm path com.fongmi.android.tv
adb -s "$SERIAL" shell dumpsys package com.fongmi.android.tv
~~~

分别选 ARM64、确实支持 32 位的 ARMv7 设备及适用 16KiB 真机/模拟器；不能拿 ARM 库冒充 x86。只有同 signer/有效授权和版本条件确认后，测试机才执行 adb -s "$SERIAL" install -r "$APPROVED_SIGNED_APK"，不采用 -d；前后用 package 状态、实际进程、应用界面及保留的合成设置/历史/订阅验证升级。TV 启动命令：adb -s "$SERIAL" shell am start -a android.intent.action.MAIN -c android.intent.category.LEANBACK_LAUNCHER -p com.fongmi.android.tv；mobile 用 android.intent.category.LAUNCHER。仅使用测试配置和合成媒体；不用真实订阅/凭据记录。相同方法单列 runtime 模块签名身份、安装/加载，不以 host 安装替代模块加载。

## 4. 功能矩阵（均须实际记录设备、ABI、输入与可复现判定）

| 组 | 执行与合格判定 |
|---|---|
| 启动/旧数据 | 冷启动、后台回前台、进程重建、原版覆盖更新；合成历史/设置/旧链接保留，无崩溃、无异常权限要求。 |
| Xray 保持当前组合 | 原链接、导入、分享、单一播放和侧请求；合成可控服务验证正常可信 TLS、TOFU 首次 pin、相同证书通过、证书变化拒绝、Hysteria2 实握手；旧链接转换与失败场景分开。新 core 不自动切换，不关闭证书检查。 |
| 恢复/网络 | 播放中待机、唤醒、切 Wi-Fi/断网恢复、切源与并发关闭，确认单恢复、旧会话失效、无重复连接/播放。 |
| Media3/MPV | 分别加载可控本地/HTTP VOD、直播、DASH/HLS、ISO 与支持的导航样本；实际播放、seek、EOS、切解码器与音视频同步。MPV runtime 独立装载及硬件能力，不以 Java 类存在证明。 |
| VOD 预载/片尾 | 起点 0/正值/超过时长，切集/自动续播；播放中增减/清零 ending、原始时长不变，含 offset；网络慢、未知时长、直播、拼接多 period 走已有手动 fallback，比较无缝切换和真实 EOS/seek 行为。新源采用有限单 period clip，未证明拼接无缝裁剪等价。 |
| 字幕/画面/弹幕 | 内嵌与外置 ASS、双字幕手动/自动、预载和旧回调，真实 Android JNI 字形/字体与偏移；视频变换、SDR、音效、弹幕快照、播放器重建/关闭；原 SurfaceFrame fixture 负对照仅 Robolectric。 |
| MPV GPU 输出旧回执 / redirect 分岔（两 ABI 均 NOT_RUN） | ARM64 与实际 ARMv7 分别用合成媒体和可控自动 redirect 测试。先切源且 native 已换 entry 再执行旧命令：旧 entry guard 拒绝，记录实际 driver/context/画面；Java 先取消但 native 尚在旧 entry：独立记录可能成功的竞争；native 先成功而 Java 随后换源/redirect 丢弃旧回执：不提交旧配置，分别在自动 redirect 子项和下一次 app-owned load 稳定后读取实际 current-vo/current-gpu-context、检查真实画面/OSD、播放位置及错误。按实际执行/回执/换源时间、request/load ID、entry/redirect 范围、旧值与目标值记录；自动子项可能仍使用已切换的 native 输出，不能认定恢复，下一 app-owned load 应重放最后确认配置，必须以实际属性和画面证明，错配单列 FAIL/BLOCKED。UI/Future 取消或成功均不能替代实际恢复证据。 |
| ABI 与异常清理 | TV/mobile × 两 ABI 逐个运行；记录 page size、native 加载错误、ANR/崩溃、后台切换/释放后状态；仅留脱敏日志与测试摘要。 |

每项只能标 PASS / FAIL / NOT_RUN / BLOCKED（附输入、实际结果和原因）；不得把 Linux JNI、Robolectric 或库构建称为设备/正式 APK。完整成功后仍需自审产品原范围、许可、签名、覆盖升级及实际设备矩阵，再另行决定发布。

## 5. 固定 SDK 限流处理（46292012191）
固定 SDK28 JAR 17:57:24Z HTTP429，未取得 Retry-After header 或当前服务恢复证据。禁止立即同 URL 重跑、换镜像、导入未验证缓存。现有 full-sdk-cache-only 只使用本 runner 已存在且精确校验的两个 SDK，缺件时仍为失败，不能产 host APK；独立 Android Libass 原生和完整宿主诊断可继续。正常冷却后，新的 full 将用同一实际Gradle项目按SDK独立串行准备、运行时闭包独立解析、最后原 joint offline严格复核；缓存完整则直接 joint offline。每缺件SDK最多一次正常在线解析，429后同次全部在线停止。新 Android libass 必须两ABI真实producer、精确AAR成员、JNI/R8、ABI/ELF/16KiB通过，不能把Linux JNI算Android运行；当前尚待真跑。

## 6. 冷缓存停止条件（46293583044）
实际 NanoHTTPD 2.3.1 POM 429，两个固定SDK无缓存，离线 buildSrc 缺 commons-compress 1.28.0；完整host和Android Libass仍未运行。本轮不再发相同cache-only或探测受限Central。原依赖供应恢复或已明确批准、精确匹配固定坐标/摘要与真实metadata的正式仓库可用证据后，才单次正常full。当前独立新增MPV静态配置检查：无Gradle可本地 `python3 migration/adopt-mpv-config.py --local <candidate-source-root>`，Java8目标19+37项；本地jar fixture不是Android AAR。真实full必须有 HOST_MPV_CONFIG_ADOPTION 的同次实际MPV AAR严格差异、实际jar回归，再按原host/unsigned门执行。需另做固定native MPV与常见静态profile/include、动态profile、字体目录及两种UI实际提示对比；不把静态扫描当作native完整语义。

## 7. 独立 MPV 解码模式（新增必需门，尚未真 runner）
本地 Java8 目标策略 40 项通过，三个固定消费源精确重放，非实际 Android 编译。full 增加 HOST_MPV_DECODER_ADOPTION：实际 Common/MPV AAR、新 class 1/2、原/新真实 Javac 输入与独立 class family 字节复现、其他 AAR/资源/native严格不变及实际 jar 策略回归；不通过不得产 host APK，可恢复本次已验 AAR 做真实诊断。历史130 javac不预扣。依赖恢复以前不发新 AC。
真机需对两 ABI 分别检查：TV 设置持久化与冷启动三模式、播放中 AUTO→HARDWARE→FFMPEG→AUTO、换源/seek/失败恢复、原配置 hwdec 返回、每文件 managed options、实际 hwdec-current/decoder 日志（非只读请求值），无硬解能力时 HARDWARE 失败而非静默软解、AUTO 允许正常回退、FFMPEG 实际软件解码；另测 native Dolby Vision 直接输出限制、静态/动态 profile、设备所支持 codec 与新旧播放行为。保留既有 direct DV 输出策略，不能假设直接输出可软件回退。Exo 解码模式独立待闭合。未验证 APK/安装/覆盖/设备。

## 8. 独立字幕内容读取（新增必需门，尚未真 runner）
本地 JDK 值模型与有界读取20项以及local fixture jar复验通过；可执行 python3 migration/adopt-subtitle-content.py --local <candidate-source-root>，不是 Android 解析器。真实 full 必须 HOST_SUBTITLE_CONTENT_ADOPTION 同次 Common/Exo/MPV AAR严格5/4/1新增、旧class/非class/native及其它15 AAR不变、实际jar合同，然后 HOST_SUBTITLE_CONTENT_ANDROID_JUNIT 5个真实固定 release JUnit全部通过；仍按原SDK/JaCoCo/离线图检查。失败禁止host APK；结构未过可恢复精确同次旧AAR供host javac诊断，历史130不预扣。
之后需分别闭合 Exo Transcript Parser/Session 的真实采样时间/媒体period与代际/预载提升及取消、异步加载和重试、主/副轨offset、MPV实际loader消费与轨道URI映射；源时间和播放器偏移不得双算。另测真实设备外置/内嵌、非UTF8/TTML、字幕格式/图像包边界、Xray现有认证/直连/代理、切集/关闭后的迟到结果。当前仅外置整文件读取源码，不是字幕面板或设备验收。不新发 AC，保持原依赖恢复条件。

## 9. 外置 Transcript Session（新必需门，尚未真实 Android）
本地实际 JDK Java8 目标旧20/新59，10次新合同通过、local jar复验、三个负对照拒绝。`python3 migration/adopt-subtitle-transcript.py --local <candidate-source-root>` 只运行实际纯Java所有权、线程池、偏移和ID逻辑，不编译Android adapter。前置 HOST_SUBTITLE_CONTENT_ADOPTION 的真实 Common/Exo/MPV严格类数更新为6/4/1（共享loader合同），原5个解析JUnit/全部门保留。新增 HOST_SUBTITLE_TRANSCRIPT_ADOPTION 同次实际Exoplayer +10、旧class/nonclass/native/其他17 AAR不变、真实jar59；HOST_SUBTITLE_TRANSCRIPT_ANDROID_JUNIT 五项固定release test XML完整通过。实际同跑尚未执行；真实结构失败仅恢复精确前置AAR供host诊断，完整包仍红。
设备及实际播放器验证：原代理/鉴权/DataSource、主副字幕两独立读取/offset、merged child track id、同URI不同媒体代际、预载提升/取消、面板关闭重开、停播、切轨、IO重试、迟到结果/线程关闭。当前只交付原点0单period非live/dynamic外置文件时间轴；内嵌采样timestamp和period/source所有权、seek/结束/重放、复杂window映射及原生libass实际选轨/显示仍必须闭合，不能凭普通parser factory委托或合成测试宣布完成。MPV setter、完整双ABI APK/真机/覆盖更新继续NOT_RUN。依赖恢复前不发新AC。

## 10. 媒体源格式解析（新增必需门，尚未真实Android）
JDK Java8目标实际43项与source-only jar连续10次通过、三个负控、helper本地执行；`python3 migration/adopt-content-type.py --local <candidate-source-root>`仅实际分类/有界读取/取消检查，Android adapter/测试只有语法解析。full 必须 HOST_CONTENT_TYPE_ADOPTION 同次真实Exoplayer严格+5 class/旧class及nonclass/native与其他17 AAR不变、实际jar43项；HOST_CONTENT_TYPE_ANDROID_JUNIT 五项实际Loader/CompositeMediaSource及合成子源的固定release XML全通过。真实门未跑；失败精确回滚仅诊断，完整包保持红。
后续实际播放验证原HTTP(S)/Xray/auth/TLS、已知格式不新增请求、扩展名未知manifest MIME/内容识别、冲突/错误/Range拒绝/慢响应/重定向/一次性URL，未知正常progressive，支持模块实际HLS/DASH/SS，source取消重建及预载/concat/clip；保原MediaItem/requestMetadata、period UID、字幕会话/offset与真实错误，不以合成子源测试宣称真实播放。原暂停和全部前验收不变；内嵌Transcript、ISO导航、完整host、设备等仍开放。

## 11. 已选内嵌文本采样（新增必需门，尚未真实 Android）
本地 JDK21 Java8目标实际47项、独立产物jar连续5次47项、旧内容20/外置生命周期59项和3负控通过；`python3 migration/adopt-embedded-transcript.py --local <candidate-source-root>` 与helper py_compile通过。只是真实值模型/存储/线程ticket合同，不是 Android Format/period/renderer实际执行。新 HOST_EMBEDDED_TRANSCRIPT_ADOPTION 在前序ContentType同次精确AAR后仅 Common Builder替换1、Exo ExoPlayerImpl/TextRenderer/Session替换3及新增7，全部其他class/nonclass/native/16 AAR不变、实际jar47/20/59。HOST_EMBEDDED_TRANSCRIPT_ANDROID_JUNIT 使用真实TextRenderer/CueEncoder/Decoder/Timeline与合成SampleStream测试正确时钟/实际合并Format、消费中取消、同UID不同sequence拒绝、选轨歧义；并重验既有外置解析/生命周期10项，真实XML全通过才放行。均NOT_RUN，不关coverage、不加依赖，失败精确回滚仅诊断，历史130不减。
实际验证仍须真实Matroska/WebM样本、主副轨/seek/replay/同URI切集、预载晋升、面板开关、裁剪与 signed offset、真实session attach和播放器/TV消费、真实设备；仅当前已选已解码文本且单静态内容period，不支持全文件、未选轨、已跳过历史、legacy/bitmap/replace、多period/live/dynamic/ad、MPV。原生Libass轨道key与overlay时钟另未闭合。无依赖恢复证据，不新发AC，保持冻结YAML/main/签名发布。

## 12. 原生 Libass 实际选轨/period clock/source 归属（后置候选，未真实 Android）
实际本地 JDK21 Java8目标41项、独立 route.jar 连续5次、三负控拒绝（等值group、漏减child offset、不撤销lease），11个本地源码仅额外语法解析；本机 libass9 0.17.3 ctypes 独立11项光栅对照，不是产品JNI。Android/helper全量均未执行。新增 HOST_LIBASS_ROUTE_ADOPTION 在原Embedded同次精确AAR后要求 Exo新增12、替换17、移除旧OwnedState 1（预期严格差异，实际未跑）、其余17 AAR与非class/native/显式import库存不变，实际jar41；失败仅恢复同次旧Exo AAR诊断。HOST_LIBASS_ROUTE_REAL_JNI 要求最终实际AAR类与原同次已验证Linux JNI/固定libass/font的27项路由/光栅合同；HOST_LIBASS_ROUTE_ANDROID_JUNIT 要求实际合并器和adapter/parser配合合成children的4项，加原外置/内容/内嵌14项JUnit复验，旧5项Session历史门原样保留。均NOT_RUN，原SDK/JaCoCo/离线门不降。
本批实际源码仅到 native frame backend/controller接口，固定TV缺 LibassPlayerViewController/SubtitleFontFile，双offset public API、真实Exo snapshot seek/预载/换源、真实Matroska/外置ASS/JNI Android和View叠加/字体样式/普通字幕画面、复杂live/dynamic、完整host/双ABI/16KiB/覆盖/设备仍开；不凭源码或合成fixture宣称通过。原暂停429无可信恢复、不重跑全量，不发AC，不动冻结YAML/main/签名发布，历史130不减。

## 13. 双字幕偏移及帧呈现基础（部分源码候选，未实际 PlayerView）
在已确认 route 后新增 HOST_SUBTITLE_PRESENTATION_ADOPTION：真实 Exo AAR 预期严格新增4 class、替换 ExoPlayer/ExoPlayerImpl/ExoPlayerImplInternal 3 class，其他 class/nonclass/native/17 AAR 和显式 import 库存不变；实际 Exo/Common jar 合同 22+28 项，失败只恢复精确本次前置 AAR 诊断，不能产 host APK。HOST_SUBTITLE_OFFSET_ANDROID_JUNIT 新2项实际 Exo 消息与 legacy reset/RendererHolder 物理预热槽测试，固定 Robolectric/JaCoCo 和 XML/runtime 检查，保留前序所有门。两门 NOT_RUN。JDK21 Java8目标本地 22+28 项与3个负控已直接运行；辅助脚本、Android 类/实际 AAR 未在本地执行，不以预期差异计为实测。可复现命令（完整候选源根）：`python3 migration/adopt-subtitle-presentation.py --local <candidate-source-root>`。
仍需真正闭合 View：在同一 owner/period 切换和布局边界中，两个独立槽各自处理 native null（普通 cue）、native empty（清屏仍拥有槽）、unchanged（仅同一有效 viewport/owner 缓存）；绑定/分离时同时失效 native 与普通画面，不能用普通 cue 替代真实 ASS 强制样式。固定 TV 已有字体文件 face 值与 font parser 候选，无须复制；真实 Libass forced style、字体 file/face、原生样式与普通 SubtitleView 设置及实际 View 绑定仍 NOT_RUN；确认 CPU ARGB 合成的设备时延/内存边界后才能采用，不改变原 renderer clock、MergingMediaPeriod 映射和 extraction 生命周期。本次不修改 MPV，MPV 独立双 offset 仍开放。设备双 ABI/16KiB/安装/覆盖/播放未验。依赖恢复条件不变，不新发 AC，130条历史 javac 不扣减。

## 14. Libass PlayerView 双槽绑定（新增候选，真实 Android 尚未执行）
固定 TV PlaybackActivity 先 setPlayer 后 engine.bindPlayerView；LibassPlayerViewController 使用同一外部 Player 包装对象绑定 View、真实 raw session renderFrames 取已确认 period clock，不在 View 重算 offset/选择。PlayerView.setPlayer 更换时同步 releaseSubtitleBinding；仅抑制主/副 SubtitleView 的原输出子 View、保留普通 cue 缓存；null 允许普通回退、changed empty 仍抑制、unchanged 同槽保留。窗口分离、媒体切换（不比较URI）、seek、实际已选文字 group/index 变化、关闭清除 native 画面/失效旧 View tick；主动清屏调用 clearCuesImmediately 取消普通 bitmap 100ms hold，正常 cue hold 不变。原 secondary output 无 period stamp，已拒绝同一缓存对象的重放，真实旧 renderer 迟到的不同 CueGroup 在同URI/切轨竞态仍须实际验证；不能宣称普通 cue 全链 ownership 已闭合。原 VideoView transform/danmaku/MPV 未改。CPU ARGB 原生槽上限1920x1080，按 untransformed viewport 缩放、storage 取真实 video size，主线程33ms/暂停100ms轮询性能、4K/边界/真实 Surface 叠层均须设备实测。保留原 parser 和原生画面失效时普通回退。
实际宿主新 primary configurator 使用原 SubtitleSetting.applyStyle，与原 secondary configurator 一致；补原 SubtitleView 双参数字号和 bitmap brightness→CanvasSubtitleOutput→SubtitlePainter bitmapPaint（WebView 转发 bitmap 子输出），不更改文本颜色/alpha/bitmap本体。原 native JNI 只有创建时默认family、字体附件与字号/位置，无运行时精确字体文件/face及forced style，因此选中显式字体或forced style时本候选主动使用普通 SubtitleView，不忽略用户设置、不做伪native样式；普通回退并不等效复杂ASS的原生强制样式。另行闭合固定native API、font face/override与光栅/设备才算功能完整。原 setBackendPlayer/ISO 导航等缺口未改，不推断host javac已过。
本地JDK21 Java8实际绑定代际/样式策略40项及3负控通过；固定TV/Media3精确source port重放6项。非Android编译、非实际View执行；可复现纯合同 `python3 migration/adopt-libass-view.py --local <candidate-source-root>`。新 HOST_LIBASS_VIEW_ADOPTION 在上一批 offset 同次 AAR 后，只允许 lib-ui 新增6 class、五个已审源 class family 的独立实际 Javac 全字节重放差异；其他17 AAR、旧非目标class、nonclass/native严格不变，实际UI jar40项，唯一显式import差异预期 LibassPlayerViewController。失败只恢复精确前置UI AAR做诊断，不产host APK。HOST_LIBASS_VIEW_ANDROID_JUNIT 4项实际固定View和真实Exo包装/真实SecondaryTextOutput、合成frame/selection/video-size fixture，复验原danmaku/video各4项；仍固定SDK/JaCoCo/离线图和实际release XML。两门均NOT_RUN；新增测试与Android adapter尚未本地类型编译。全量原暂停条件不变，不发AC、不扣历史130。完整双ABI、16KiB、签名、实装、升级/播放均未验。

## 15. 原生 ASS appearance 精确边界（设置生命周期候选，不是 native override 完成）
固定 libass a6613d25 公开 ass_set_fonts 没有 face index，默认文件路径 index_default=0；ass_add_font 遍历整个 TTC，实际选择按名称/属性，FC_INDEX 只在内部 provider。FULL_STYLE 在 explicit event 被清零，行内 fn/c/alpha 继续覆盖，ass_set_style_overrides/ass_process_force_style 也不是可逆的全行内强制样式。用户选择的 file/index、缺字 fallback、字体实际 byte identity 与 native 生命周期，及 TV CaptionStyleCompat 的 background/window/edge/dp 和明确定位/inline 语义，仍须有受控同源实现与实光栅对照；不把 family alias、默认字体、改色图层当等效。
实际本地 system libass 0.17.3 (libass9 1:0.17.3-1+b1) 21项正反：同名合成矩形/三角 face，provider NONE 的 default file/内存附件按首 face 渲染，反转顺序产生不同精确 raster hash（2522/1323 nonzero coverage）；FULL_STYLE+SIZE/BORDER 普通白对白变绿、定位对白完全相同、行内红不变，关闭覆盖还原、时间边界不变。生成字体无外来字节、临时目录清理。固定产品0.17.5 ABI源码仅审计，实际新产品 JNI/Android 原生/设备未跑。重现：`python3 migration/libass-view/system-font-style-probe.py`（仅 Linux libass 0.17.3 ABI 与本地 fontTools，未增加产品依赖），原 stdout docs/evidence/libass-appearance-system-raster.txt。
实际 Exo 新 appearance 发布：使用 TV.hasFontSelection + getFont + getStyle(font)，保存已选 file/index 和既有 revision 而不新读字体；未解析持久选择不再被视作无字体，强制/明确选字仍走普通回退（不声称复杂 ASS 等效），同一已捕获 style、scale、brightness、两位置用于两槽、旧调度失效、清除选择可回原 native 资格、关闭后拒绝 late 设置。原 SubtitleSetting.applyStyle 字节保持、MPV 不改。身份元数据不证明 Android Typeface 与同路径/同元数据替换的字节一致；现有 ExternalFont 缓存语义保留。精确 host 投影2项已重算；Python host projection 与 Android adapter 类型编译未执行。
本地 `python3 migration/libass-view/verify-appearance.py --local <source-root>` 实际运行精确源，JDK21 Java8严格编译 43/43，独立错误实现4项均真正编译后 AssertionError（5/15/19/32：丢未解析选择、family-only、值相等当旧 ticket、忽略强制）。证据 docs/evidence/libass-appearance-contract.txt，未重复计算上一批40。现有严格 view AAR 门合计候选新增7 class，并从实际ui/common jar跑43；真实 View 测试增加 unresolvedFontPreferenceStaysFallbackUntilCleared、oneAppearancePublicationKeepsBothOrdinaryStylesAndResets，原4+2与8原UI回归全部仍NOT_RUN，fixture 不是产品JNI。无新 AC、无依赖放宽、历史130不扣。见 docs/evidence/libass-appearance-local.json。


### 普通字幕 cue/clear 归属候选（79f2f133 后）
原 fixed TextRenderer 的裸 CueGroup Handler（含 legacy decoder 延迟 drain）不能证明来源；已核对实际 TV renderer factory、BaseRenderer 的 stream/period 赋值边界、MediaPeriodHolder.sampleStreams、ExoPlayerImplInternal.maybeNotifyPlaybackInfoChanged 和 ExoPlayerImpl.handlePlaybackInfo/updatePlaybackInfo。固定五个生产源码锚点与投影逐项核对，View 连接同一代的真实输出，不用 current/latest URI 推测。普通字幕保留，不动 native 字体/样式回退及 MPV。
本地实测 JDK 21.0.12.1、--release 8、-Xlint:all,-options -Werror：OrdinaryCueDispatch + OrdinaryCueDispatchContract 39/39。六独立错误实现真实编译后 exit 1：流值相等、忽略 period、复用 seek generation、用 current 重标、忽略 pending ack、忽略重入 ticket。原始 stdout docs/evidence/ordinary-cue-contract.txt。纯 Java 流/period/cue 合成，证明生产合同，**不是 Android TextRenderer 或 ExoPlayer 端到端证明**。跳过未确认批次按最终有效 snapshot 恢复，不回放中间历史；已确认批次保持实际生产顺序（含空 cue），边界 clear 不与普通 clear 混同。legacy drain 保留生产时 token/offset，真实旧解码器 drain 仍待测。
本轮准备两项实际 renderer fixture，普通 AAR class delta/独立 replay 与实际 classes.jar 合同均 NOT_RUN；Android 编译/fixture NOT_RUN，完整 ExoPlayer 异步确认与设备验收仍 OPEN。先有真实依赖恢复证据再跑；现有 NanoHTTPD 429、离线 Robolectric 9/16、commons-compress 1.28.0 未解除，不重跑全量，不扣历史 javac 130。新两门为 host candidate 必需，原 View/字幕/JNI/ABI 等门全部保留。
本地复现入口：python3 migration/adopt-ordinary-cue.py --local . （入口已编写；本次实际日志来自同字节源直接编译及六次独立 mutant 编译，非完整 helper/Gradle 执行）。证据：docs/evidence/ordinary-cue-local.json。


### MPV 双字幕偏移源候选（29ebdc43 后）
已核固定 TV 双偏移 UI / engine / PlaybackSnapshot 消费，原生两个真实可写 option 与 order 时钟、per-file option 备份恢复、Android producer 已有 command queue / double getter，六 Media3 生产源精确锚点及 blob 投影通过。未编译完整 Android 源、未运行 staged host preflight；不声称实际 libmpv 已受理。
本地实际执行 `python3 migration/adopt-mpv-offset.py --local <candidate-source-root>`，helper py_compile 成功。JDK21.0.12.1 --release 8 -Xlint:all,-options -Werror：MpvSubtitleDelay 与固定 SubtitleOffsets 25/25，包括 (+125,-640)ms → (+0.125,-0.640)s、分别调整/归零、legacy 主槽不改副槽、±300000ms、旧 load snapshot / 最新重应用、实例隔离和显式恢复；模拟生命周期/recording writer，不是真实 MpvPlayer。GCC14.2.0 -std=c11 -O2 -Wall -Wextra -Werror：固定 MPV get_order / pts_to_subtitle / pts_from_subtitle 原函数与最小结构26/26，检验真实指针槽（同ID不等指针）、独立正负时差、换轨槽、速度/播放方向/无PTS；不是 libmpv 链接、不是光栅或音视频播放。本地没有可用 libmpv 实体。5 Java 错误实现各独立编译后预期 AssertionError exit1（副槽取主值、错属性、错单位、scalar 重置副值、static 共享）；3 C 错误实现各独立编译后预期 SIGABRT（共用主槽、反号、ID猜轨）。原 stdout docs/evidence/mpv-offset-contract.txt，完整来源/摘要 docs/evidence/mpv-offset-local.json。只计25+26和8负控，不重复前轮。
同次必需 HOST_MPV_OFFSET_ADOPTION 在原 decoder AAR 后，实际 lib-mpvplayer release 编译、6源 class family 精确重放、2新增 class、其余17 AAR/nonclass/native/非目标类保持，实际 jar 合同与 import inventory 均待执行。真实验收须在依赖恢复后使用同源双ABI产品JNI，取得两属性命令成功回执及原 getPropertyDouble 读回（分别调整、清零、切换 sid/secondary-sid、同URI/异源快速切换、stop/重开、原 PlaybackSnapshot 恢复与 release 后新实例），结合双轨各自带时间标记的样本实际出画核对正负方向及毫秒换算。运行中两次异步写非原子，getter 仅请求值；FILE_LOADED 重应用本实例最新 pair，不修既有事件归属、选轨支持或承诺过渡期间无瞬时偏差。上述 Android/JNI/双轨渲染、APK及设备均 NOT_RUN。原 NanoHTTPD 429/离线 Robolectric 9/16/commons-compress 1.28.0 阻塞无新恢复证据；不发新AC、不扣历史130、不改冻结YAML/签名/发布。


### 最新全量实际首因及恢复条件（07fa76be 后）
独立重读 46293583044 candidate 141442434246 1167行原 log；candidate failure/receipt 141442939589 success、80890ea8 直接父 be640d5f，未见在途跑次。18:10:07 AGP 9.5.1 library marker 解析失败是最早硬错（原因未定），18:10:30 Node cache miss、18:10:37 NanoHTTPD 2.3.1 POM Central 429；18:10:43 固定两 SDK JAR ABSENT，18:10:48 commons-compress 1.28.0 offline buildSrc compileClasspath 无版本。不是产品 Java 编译结果，SDK16/commons 未见本轮 online 429。既有 pin/独立 XML references 与实际历史 SHA 对照、固定 URL、原日志及缓存检查均记录 docs/evidence/dependency-recovery-46293583044.json。没有任何 Maven 请求或新 CI。当前 frozen workflow 未提供跨 runner restore route，旧工件0，本地 cache 缺，不能宣称输入恢复。
恢复只接受同一授权真实 runner 正常 cache/原正式来源，既有 Node 真实离线消费、两个独立固定 SDK及实际 AGP 测试图 joint offline replay、真实 Recovery/Catvod AGP plugin、真实 host buildSrc preflight help；核 Nano jar/POM 与 commons jar/POM 的预期摘要及实际原 metadata，不能仅 jar 存在或下载端成功、不能伪造 cache。若有实际 runner/cache owner，仅需提供原正常 resolver/offline closure 与字节核验证据；若无，则不存在当前冻结约束下可用的人工注入路径，不要求重复触发，待可信正常来源恢复后再用原 scope=full 和原门铃/回执锁。无需现在执行人工步骤。全量/原测试门保持红，不扣历史130。

### ExoPlayer logical/raw image output 独立兼容候选
固定 TV 的 setBackendPlayer(raw Exo) 是真实缺失方法，原 PlayerView 仅支持直接 Exo 的 setImageOutput。九处唯一锚点精确重放两前置 port 和原源码 hash（512f8fc2→9cac5b55）；新增独立主线程真实 image ownership helper，逻辑 Player 其它路径保持。JDK21.0.12.1 --release 8 -encoding UTF-8 -Xlint:all,-options -Werror：直接编译生产 BackendImageBinding 与 Contract，25/25；四独立错误实现重新编译后按预期断言 exit1（raw 值相等、忽略新 owner、旧 detach 清除新 output、失败保留票据）。初版失败注册负控区分度不足，已补 capture 失败 ticket 并重新编译验证最终四项。原始 stdout docs/evidence/backend-image-contract.txt；复现入口 python3 migration/adopt-backend-image.py --local . 已编写，实际本轮是同字节两 Java 源直接编译，不称完整 helper 已运行。
新增 HOST_BACKEND_IMAGE_ADOPTION，严格实际 UI AAR/三新增 class/独立 PlayerView family byte replay、其余17 AAR不变，实际 jar合同、原完整 host compile 后置门保留。实际 Android type compilation、View raw setter/bitmap交付、跨 View真机、同一注册内换媒体 image provenance、ISO wrapper/DiscMenu、整包均未验收。本轮只计25+4，未重复07fa76be MPV测试，不触发全量，不改 main/冻结YAML/签名/发布。


### ISO preparation 独立宿主接口（8f22868a 后）
固定 TV 四处 isIso 真实消费者、Media3 factory 原 branch 与早期 SSAI/外部图像分支已核；生产类复用实际 FileTypes 和 MimeTypes，三锚点固定 Factory ae361cb3→cf5d21b7，原始5f4f23d5与前置 libass route 均经 Git blob 重放。无 MediaItem 改写或 IO、无导航空壳。实际本地 JDK21.0.12.1 --release8 -encoding UTF-8 -Xlint:all,-options -Werror，执行 python3 migration/iso-disc-preparation/local-contract.py migration/iso-disc-preparation，50/50。24 URI/MIME 组合逐项预期+原 factory 决策对照，另缺 local config/换源无残留；固定 FileTypes URI 推断原完整函数+86声明精确重生成，与本地已测 fixture blob一致，保留 Apache 原许可。边界是 test-only java.net.URI/MediaItem，非 Android。6独立负控重新编译后预期AssertionError exit1：只看扩展、只看MIME、忽略外部图像、忽略SSAI、擅自MIME大小写归一、缺local config误接受；首次负控的外部图像断言字符串前缀错误，修正为实际 application/x-image-uri 后全量本地六项通过，生产代码不变。原 stdout docs/evidence/iso-disc-preparation-contract.txt；完整 adoption helper/真实 staged preflight 未运行。
固定 MPV native 真实 discnav 三属性及 VM 分支审阅；实际固定 MpvLoadGeneration.java cbd828ac 与 migration/iso-disc-preparation/MpvMenuGenerationCounterexample.java 同时编译执行。顺序正对照通过，合成 A/B 请求重叠、A START_FILE 迟交时 A=2 B=2，不能分辨；原 stdout docs/evidence/mpv-menu-generation-counterexample.txt。不是 Android/native事件实际调度，不声称真实设备已复现，不更改原 MPV事件路径。固定 producer event.cpp 仅 forward event ID，无 playlist entry identity；仍需 native owner/命令回执/状态事件和 overlay/touch/EOF/close/BD-J 独立证据。三 DiscMenuController/DiscMenuState/IsoNavigationPlayerController 均未实现；isIso只是普通 source route，非 disc capability。
两新 mandatory gate HOST_ISO_DISC_PREPARATION_ADOPTION（ordinary cue后最新已审AAR，UI失败时仅允许精确回退字节的诊断）及 HOST_ISO_DISC_PREPARATION_ANDROID_JUNIT：实际单新增class、Factory family 精确 replay、非目标类及其他17 AAR保持、原固定 Robolectric SDK/真实 DefaultMediaSourceFactory 无IO建源 JUnit；全部未运行。后续需同源两 ABI 真实 producer 使用自制无保护DVD/HDMV样例，分别核菜单可用性、真实命令失败/成功回执、选中/overlay/坐标、换源（含同URI）/关闭/播放状态与事件归属；BD-J 单独核授权运行时。无本地 libmpv 实体、无新原生/Android/APK/设备验收。无依赖恢复证据，不发AC，不扣历史130，不动冻结YAML/main/签名/发布。完整证据 docs/evidence/iso-disc-preparation-local.json。


## MPV lifecycle identity（0db70a6e 后）
固定源审阅证明loadfile command result与START/END共享playlist entry身份，FILE_LOADED需事件线程关联而非读当前属性。精确源投影、生产头和JDK JNI dispatcher的本地合成验证：实际javac21.0.12.1 --release 8 -Xlint:all,-options -Werror；c++14.2.0 -std=c++11 -Wall -Wextra -Werror；JVM -Xcheck:jni。使用经Git blob验证的原MPVLib.java及既有port_mpv_java等价精确重放得到56c62dff，再由新project.py实投影61bb01dc。Android Context/Surface/annotation仅最小test stub；driver.cpp真实通过JVM native方法发合成事件，调用候选头的身份关联和JNI分发，不链接libmpv、不模拟播放器。Java用现有bridge回调、独立owner合同，30/30，7个单变异均重新编译并以AssertionError exit1拒绝。测试入口 python3 migration/mpv-load-identity/local-contract.py <prior-projected-MPVLib.java>，必须提供既有port_mpv_java输出的精确blob 56c62dffb0a3c0e5c7ecd0d0a138df14f87e7693。原输出 migration/mpv-load-identity/local-contract.txt。负控为64位截断、loaded缺ID、END错误取active、overflow不清、忽略entry、忽略request、重复legacy分发。
同URI A/B合成请求仅验证身份合同（不实际读取URI），原生transport成对接入构建源投影但真实Android JNI/双ABI/AAR未跑。owner未进入生产Media3 consumer；不得认定同URI快切已修、真实libmpv callback已复现、菜单/导航/BD-J已可用。下一门：固定无保护自制短媒体实际loadfile两次同URI、记录native命令返回ID及START/LOADED/END时序和错误/stop/close/redirect/overflow；实际串行应用looper绑定、旧回执与排队事件不改新播放状态、同次Android ABI/JNI真实回调、普通播放及双字幕/Xray/待机回归。未证明property snapshot所属，不把导航属性暴露给UI。两处旧full helper hash修正为实际e7197034且守门不变，未实跑。无可信依赖恢复、不发AC、不扣历史javac130，不改冻结YAML、main、签名、标签、发布。


## MPV 消费者 owner 合同（a0c33486 后）
本地完整候选 MpvClient/MpvCommandDispatcher/MpvMediaLoader/MpvEventAdapter、MPVLib、MpvFileEventOwner 实际 javac 21.0.12.1 --release 8 -Xlint:all,-options -Werror；c++14.2.0 -std=c++11 -Wall -Wextra -Werror 构建 JDK JNI 驱动，JVM -Xcheck:jni。Android/Media3 等依赖与宿主状态、native enqueue 仅 test stub；不是 libmpv 真实请求或事件调度。48/48，5个重新编译的独立负控均 AssertionError exit1：错 request、错 entry、无 redirect 范围、无重入守门、无快照守门。覆盖同 URI 不同请求、旧 ACK 失败不影响新请求、早到/重复/未知生命周期、64位ID、嵌套合法重定向/越界与溢出、stop/release、异步失败/同步 enqueue 拒绝、重入、原 seek ACK、原 per-file options 和旧 track 快照拒收。输出 migration/mpv-load-owner/local-contract.txt；入口 python3 migration/mpv-load-owner/local-contract.py <已投影Media3源码根> migration/mpv-load-owner/mpv_file_event.h，精确源码 blob 守门。MpvPlayer/Components 及 native 三文件仅固定原始/前置/结果锚点重放，未实际编译。新增 mandatory HOST_MPV_OWNER_ADOPTION 严格实际 AAR 与 class family proof，未运行；不扣历史 javac130。
本地未找到固定 libmpv 或 Android SDK 输入；真实无保护媒体播放、两ABI回调、原生 redirect 多项列表、STOP实际执行、release后 native 状态、属性快照实际来源、AAR/整包/设备均 NOT_RUN。不得把合成回执当真实 loadfile 或菜单、BD-J、ISO导航验收。其他无身份属性/seek/restart 保留原路径。无可信依赖恢复不触发全量；冻结 YAML/main/签名/发布不动。


## MPV 顺序合同与真 native 待验（aa28b207 后）
环境核对：command -v mpv 无结果，ldconfig -p 无 libmpv，仅见无关 libbluray；/mnt/data、/opt、/usr/local/lib 未找到固定 libmpv 实体，未发现 /usr/include/mpv、Android SDK 或 Gradle 输入。未下载、安装或换不同版本，不视为依赖恢复。原四消费者从 Git blob 固定原始源重放全部逐结果字节相同；MpvEventAdapter 新结果 ef1cb28f，MpvClient a48e1f62、MpvCommandDispatcher b2db839d、MpvMediaLoader 898777b8 不变。使用同一 Java8/JDK21 与 C++ JNI 合成驱动，原48/5再次通过；OrderContract.java 单一定向测试16项、2独立错误实现重新编译并 AssertionError exit1 拒绝：ungated_seek_restart 实际得到旧 [SEEK, RESTART]，unknown_property_refresh 实际刷新宿主。重点是同 URI 请求登记后旧排队事件拒收，B 的早到 SEEK/RESTART 等确切 ACK 才有序交付、未 LOADED 的 RESTART 拒绝、playlist 提前通知不刷新、匹配 REDIRECT 子项仍可正常启动、替换前排队旧 REDIRECT/子项与 stop 后迟到子项全部拒收。只是实际完整 Java 候选的本地合同，Android/Media3/host/command enqueue 为 test stub，playlist 回调为合成通知（不解析实际列表），没有实际读取媒体、native 命令或 UI。保留旧 local-contract.txt，新增 migration/mpv-load-owner/order-contract.txt；原入口不变，HOST_MPV_OWNER_ADOPTION 要求原48/5及新增16/2，实际 AAR gate 未执行。
下一次真实运行证据必须以可追溯固定 f964d149 构建实体及其实际 SHA/构建记录为输入；用自制无保护 PCM WAV 与单/双项本地 M3U，记录真实 mpv_command_node_async reply_userdata/playlist_entry_id、START payload、FILE_LOADED 次序、END payload reason/error/entry/insert ID/count、观察 playlist 的实际通知和读取顺序。至少两次相同 WAV URI 的 replace、正常单/双项 redirect、替换及 stop 时实际原生事件捕获后在应用 looper 迟送；区分 native 本身事件顺序与人为延迟宿主交付。若没有自然出现 property 早于 END 的真实样本，单列未观察到，不把合成顺序当真实；若只有 Linux 固定库运行，不代表 Android JNI/双ABI。另实证旧 seek/restart 不完成新媒体 seek、正常首帧和 repeat/seek/stop，以及 readPosition/track/已登记属性的值来源；原多项列表与菜单导航/BD-J/双ABI APK/真机、覆盖更新保持未验。无可信依赖恢复，不盲跑 AC，不扣历史 javac130，不动冻结 YAML、main、签名、标签、发布。

### Exo decoder policy 独立本地证据（9cf29838 后）

历史 `46279918340` 实际 leanback/mobile javac 中存在 Exo DecoderManager / DecoderMode 缺符号。优先核对的 EndTrimMediaSource / DefaultPositionMediaSource 已由 HOST_VOD_SOURCE_ADOPTION 与 HOST_VOD_SOURCE_ANDROID_JUNIT 覆盖；真实 VOD AAR/JUnit 尚未闭合，本轮不重复修改。固定 TV ExoPlayerEngine 在普通及预载路径调用 wrapper，ISO 跳过尾裁剪，未托管片尾仍由 VodPlaybackController 处理。
本轮本地 JDK21 `--release 8` 编译新增 DecoderMode、DecoderManager、真实完整投影 DecodeTrackSelector、已固定 common enum 和 DecoderContract，Android、Media3 依赖边界由本地 fixture 提供。32 项断言，3 个独立源码负控均重新编译并准确失败；原始输出见 `migration/exo-decoder/local-contract.txt`。另外四个投影的原始 blob 与结果 blob 全部复算匹配，只有 DecodeTrackSelector 在本地实际编译；其他三个完整生产类仅静态投影核对。
新增 `HOST_EXO_DECODER_ADOPTION`：在 ISO preparation 和 MPV common enum 采用成功后，固定源码 preflight、同次 AAR、真实 Javac capture、原始/投影 class family replay、严格差异、其他 17 AAR、两项明确 import 差异；失败只允许恢复确切前一 AAR 用于诊断，不开放 APK。新增 `HOST_EXO_DECODER_ANDROID_JUNIT` 使用固定 Robolectric sdk 28 和现有依赖/Jacoco 门，真实 Media3 类型的同一合同（codec 元数据、player callbacks 仍是 fixture），不是设备或实际 codec 开启测试。两门尚未运行，均为 unsigned candidate 的必需前置；不把本地检查计入历史 130，不发 AC。
仍需固定依赖恢复后真实 AAR、Robolectric、TV leanback/mobile javac，以及 Android 双 ABI 上四档实际解码器名/回切、不可用模式失败、预载/预热与 stop/release/rebuffer/位置的设备验证。原有 FFmpeg 插帧工厂、其他缺符号、MPV 属性原子归属、实际 native 与 APK 验收仍未闭合。

### Motion SDK 同源、时钟及独立链接边界（58efe8ac 后）

固定 TV 两个 motion API 确属未闭合真实宿主消费；不能凭旧 FfmpegVideoRenderer、FFmpeg minterpolate 或历史 SDK export 冒充完整接线。此次只验证独立边界，没有补空壳、修改普通 Exo/MPV 功能或声称消除 host javac 130。
- 固定 motion_clock.h 8b41b4e0 和原作者 test/motion_clock.c c3903f71 实际按 blob 复算一致，用 Debian GCC14.2 C11 -Wall -Wextra -Werror -O2 实际编译并运行原作者 cadence/speed/repeat/seek/target change/invalid test。新增 clock-contract.c 21 个实际 C 断言覆盖 Media3 us 转换、60/120 切换、重复 tick、seek、禁用、异常和 2x；forward seek/换源须显式清空 clock，未证明宿主已经接入。独立编译四个源码变体（raw-pts/backwards-seek/target-change/disabled-rate）均被断言拒绝；最初 target-change 负控恰好落在整 tick，通过增加 epoch 断言修正测试，再全量重做。
- clang17 实际跨目标编译 neutral ELF32 ARM / ELF64 AArch64 fixture，llvm-ar 归档、GNU readelf2.44 读取，2 正例和 manifest 1 正例；错 ABI、缺 API、混 ABI、重复 API、undefined API、重复 manifest、hash 漂移 7 个负例均被拒绝。它们只证明校验器行为，不是同源 motion archive 或 GPU/JNI 产物；实际 sdk-link-contract.c 尚未编译。
- 新独立 SDK 链接诊断（不触发 AC）：固定生产 export 后逐 ABI 真实编译和链接独立 API24 PIE，核源/许可、同次 export manifest/receipt/header/archive、真实14 API定义、ELF16KiB、静态 SDK 与实际动态依赖；探针自身预置无 GPU/invalid phase/失效 output 等真实 SDK 调用断言，仅未来实际设备运行才计。当前固定实体未取得，真实链接与运行 NOT_RUN；新检查无权替代生产门，不向 AAR/APK 注入探针，不自动执行 adb 或下载依赖。原普通 FFmpeg JNI/Media3 渲染代码不改。
- 原日志 141254530943 已独立回读双 ABI archive 安装和 export manifest；本地测试原始输出见 `migration/motion-sdk/local-contract.txt`，具体 SHA/边界见 [evidence/motion-sdk-boundary-local.json](evidence/motion-sdk-boundary-local.json)。仍缺 Java factory/controller、实际 GPU prepared-view 消费/调度/失效、普通与 disabled/unsupported 实际回归、Android AAR/设备及双 ABI 全量宿主；无可信 Gradle 恢复不重跑，不改冻结 YAML、main、签名、发布或原授权边界。


### MPV VideoOutputOption 独立宿主接线（645fc7b0 后）

已核固定 TV 的四个实际消费者与初始化配置，目标为真正调用固定 native GPU 输出命令，不增加播放功能或触碰 Motion 阻断。固定5个 Java 源投影及1个新实体、固定 native command.c 投影；MpvPlayer 整类为精确源码重放，尚未 Android Javac。

- 本地 javac21.0.12.1 --release 8 实编完整 projected MpvClient/MpvCommandDispatcher/MpvFileEventOwner/MpvOptions/MpvGpuOutput 和已有真实 MPVLib Java bridge，运行显式 JNI 属性夹具、命令队列及 Android/Guava/config/依赖夹具，36项正例。独立编译3变体（提前提交、丢已确认配置、允许直通）均在对应断言失败。此处未运行实际 Guava/Android/MpvPlayer/TV 或 libmpv。
- 本地 C11 实编从精确 projected command.c 提取的实际命令体（slice Git blob 1ecbb179df3c3195ff45955d6139abad642fe6c2），MPContext/VO/option/seek 依赖为测试边界；26项，2个独立变体去掉 entry 检查和错误目标检查均在对应断言失败。首次负控因 quoted include 优先命中本地原切片导致误通过，已改成隔离 angle include、重跑正负全套后才记录，未删减断言。无实际 GPU 或 core 编译/设备。
- 新 helper 固定计划/fixture SHA，native 两 ABI 源合同及实际编译后命令名注册字节检查、原 ELF/来源验证；新 AAR adoption 必须真实 class 证据、同跑其它17 AAR不变、原 import 差异门与整包前置。新构建门未运行；原始输出 `migration/mpv-gpu-output/local-contract.txt`，详见 [evidence/mpv-gpu-output-local.json](evidence/mpv-gpu-output-local.json)。仍需真实双 ABI libmpv/JNI、Android AAR/宿主两 flavor javac、普通/直通/不可用及四组合运行切换、Surface/OSD/paused/seek/stop/redirect 生命周期、真实回退和实际媒体位置。Java 属性快照竞态和取消后自动 redirect 状态不算闭合。真实 native 几何委托仍缺，Motion SDK/类缺口不变。历史130 javac 不扣减，未触发 AC、无签名/发布/主枝改动。

### MPV Surface 登记回调 ABA 正反对照（3949ce98 后）

原始完整 MpvSurfaceTarget 与精确投影类实际 javac21.0.12.1 --release 8；Android 类型及 looper/host 为隔离 fixture。原6个正例（正常 holder/texture、release、失败替换、视频/OSD 独立、外部 listener 保留）通过；原7个反例（holder ABA 排队/晚到/同步销毁竞争/移除重入，texture 排队/晚到/同步销毁竞争）准确命中断言。完整投影13/13通过，JDK 编译得到原 class/Host 及两内部 callbacks。原始日志 migration/mpv-surface-target/local-contract.txt。非 Android 真实 callback/JNI/设备回归，也未证明同一登记内所有 Surface 重建时序。

新增 HOST_MPV_SURFACE_TARGET_ADOPTION 强制 gate：固定投影与 fixture blob、同跑 GPU output AAR、重新执行正反合同、真实 Javac capture、原/投影 class family 独立字节重编、严格 AAR delta 及其它17 AAR、import inventory 不变；失败恢复确切前一 AAR 仅作诊断，unsigned candidate 前置不放宽。新 gate 尚未运行。详见 [证据](evidence/mpv-surface-target-local.json)。实际 native 几何委托、满 viewport OSD、实际附着成功及 wid/media/session/frame token 归属、旧回执与取消、两 ABI AAR/TV javac/设备保持未闭合。依赖恢复没有新证据，不重跑全量、不改 frozen YAML、main、签名或发布；历史130、Motion 和 VideoOutputOption 旧验证范围不变。

### MPV Surface 原生附着确认（88c063da 后）

- 本地 C++11（GCC14.2）完整 projected request.cpp/request.h/render.cpp 使用 JDK JNI 头与隔离 libmpv/JNI glue 受控回执，7组通过：非法 ID、入队未确认、匹配 reply type/ID/wid、同对象旧回执/失败保留、即时及排队提交失败、阻塞替换引用生命周期、独立 OSD、shutdown 放弃未完成引用（合并7组）。2独立重编负控（丢真实 wid、内部 ID 代替请求 ID）在对应断言失败。原始输出 migration/mpv-surface-attachment/native-local.txt。
- 本地 javac21.0.12.1 --release 8 完整 projected MpvClient/MpvNativeSurface，MPVLib/Android/Guava/file owner 等隔离夹具，34项通过；提前确认、错 ID、禁止失败后同对象重试三个独立重编变体被拒绝。MPVLib 真实源精确投影，JNI descriptor 待实际 AAR。原始输出 migration/mpv-surface-attachment/java-local.txt。以上不是实际 core、Android JNI、AAR 或设备运行。
- 新 HOST_MPV_SURFACE_ATTACHMENT_ADOPTION 强制 gate 位于 target 后、subtitle content 前，要求同次实际 Javac/AAR 三 family 精确差异/其余17 AAR不变/descriptor 与原 import inventory。native producer 两ABI真实 libplayer JNI symbol 验证及既有门不放宽；均 NOT_RUN。合成 fixture 不算真实 frame；后续必须证明 session/registration/attach/wid/media-entry/frame-token 尺寸完整归属，真正 VO/ANativeWindow acquisition 及提交属性、失败/取消/旧回执、同一对象重绑、Surface 重建及全视口 OSD。不开启未验几何委托。第4节 GPU 旧回执分岔为新增设备验收项，两ABI均未执行。历史130不扣减、依赖仍阻塞、不发 AC。详见 [证据](evidence/mpv-surface-attachment-local.json)。

### MPV attached wid 到 owned frame 提交回执（fd26cce9 后）

本地 GCC14.2 C11 编译固定投影真实 command/Android common/direct VO 函数以及固定 vo.c 三个真实 publication/query/draw-state 函数；42 项通过，独立重编错 entry、直通旧 buffer reuse、reset 后旧 draw 三个变体被断言拒绝。core slice blob 79caefc15fba8c80f949c28e908071bc0f3f7631，VO slice 0519d47266f00c7ca8674030484289dc16a5ab43。配置/VO/window/锁/事件为隔离 fixture；实际 option callback 和事件接线为精确全源投影，未编完整 libmpv。
本地 GCC14.2 C++11/JDK JNI 头实际编译完整新 request.cpp/request.h/render.cpp，28 项通过，去 attachment ID 检查和允许 same-wid ABA 两个独立变体拒绝；隔离 libmpv/JNI reply，不代表设备获取窗口。javac21.0.12.1 --release 8 实编完整 MpvClient/MpvNativeSurface/既有真实 MpvFileEventOwner，43+7 项通过，提前成功、不等 ACK、不撤销 registration 三个独立变体拒绝；MPVLib/Android/Guava 等为隔离 fixture。EventAdapter/Controller/MPVLib 另作实际固定源码精确投影，未实际 Android 编译。原始输出 migration/mpv-owned-frame/local-contract.txt；[结构化证据](evidence/mpv-owned-frame-local.json)。
新 HOST_MPV_OWNED_FRAME_ADOPTION 强制门在 attachment 后、subtitle content 前，要求真实同跑 AAR family replay/唯一新增内部 class/其它17 AAR 和 import inventory 不变；producer 先验证原有 GPU/attachment 输入和合同，再验证新 core/JNI 合同及两个 ABI 真实 binary 注册和 symbol，均尚未执行。不得把 command ACK、PLAYBACK_RESTART、UI state 或旧回执当渲染成功。
设备待验（arm64-v8a/armeabi-v7a 均 NOT_RUN）：实测 GPU/GPU-next 的 Android OpenGL/Vulkan 及实际直通 MediaCodec；分别记录 attach ID/wid/load/entry/token/size/command ACK 与 native owned receipt，draw/submit 失败应无成功；同一对象重绑、A->B->A resize、未知尺寸、failed replace、seek/stop/load/redirect、release/reinit、VO reset、暂停后新 token、OSD 单独销毁及重建。等 JNI handle 或无新直通 buffer 时允许受管回执保持未确认，但普通播放不退化；实际 GPU swap/submit 或 codec release 与 compositor 呈现分开核验，不能从属性推断屏幕已呈现。既有 GPU redirect 双 ABI 矩阵保持原样。几何/满 viewport OSD 委托未启用，尚需真实同 owner 的 geometry/transform-active/receipt 事务、回退、像素及 AAR/host javac。无可信固定依赖恢复，不触发全量 AC，不扣历史130。

### MPV owned geometry / transform-active / viewport OSD（dac52787 后）

本地独立实跑 109 项、8 个独立重编负控：C11 GCC14.2 actual extracted command/common/direct/OSD/vo 函数53项，native-options/active-on-submit/osd-size/cancel-snapshot 四变体失败；core/overlay/vo slice 分别 52e8ac9e9bed3ebd9d1f11f2bafb90a3ec754081 / b47622036f8b97df7b1479c8011a205066fc75db / 0519d47266f00c7ca8674030484289dc16a5ab43。真实 request.cpp/request.h/render.cpp C++11 12项，错命令变体失败；JDK --release 8 完整 MpvClient/NativeSurface/FileOwner/VideoGeometry 31项，去 active 和 token 检查两个变体失败；完整 MpvOsdSurfaceBridge/VideoGeometry 13项，提前 OSD 布局负控失败。实际 C 配置/VO、JNI 回复、Android/Guava/typed backend/layout/looper 为隔离 fixture。原始逐项输出 migration/mpv-owned-geometry/local-contract.txt；可重跑脚本 local-contract.py 已收录，新的打包后全脚本/构建 gate 尚未端到端执行。PlayerView/MpvPlayer/Controller/EventAdapter/MPVLib 及全 core 源码精确投影，非真实 Android 编译。

新增 HOST_MPV_GEOMETRY_ADOPTION 强制门及真实双 ABI core/JNI 注册检查，保留所有 prior gates；未运行。后续实际设备矩阵 arm64-v8a/armeabi-v7a 均 NOT_RUN：
- 四个 GPU 组合 (gpu/gpu-next × Android OpenGL/Vulkan) 与实际 direct MediaCodec，Exo普通与自定义 layout fallback；原 fit/fill/aspect/双轴 zoom/pan 与屏幕裁剪像素正反对照，固定帧截图/位置、字幕与独立 OSD 边界，确认不双重变换。
- 对每次真实 geometry 记录 video/OSD 注册身份、entry/load/attachment/wid、viewport/rect/size/token、command ACK、native active、实际 draw/submit 与 OSD 有效尺寸，区分 OSD 实际 swap 和 compositor present。相同尺寸不同 geometry、A->B->A、OSD 独立重建、pending/失败/直通/未知尺寸、旧 active/property/ACK、换源/redirect/seek/stop/detach/release/reinit、暂停/无新 buffer、非中性 native script 设置/恢复均要验证。失效允许保持 legacy fallback；尚不宣称无瞬时布局/显示竞争或所有情况立即重新委托。
- 实际 lib-common/lib-mpvplayer/lib-ui AAR/byte replay 与 JNI 两 ABI、宿主 leanback/mobile javac/真实 APK，依赖恢复后按原强制门验；不以本地合同抵扣历史130。无可信固定依赖恢复，不触发新 AC；main、旧枝、冻结 YAML、签名、发布均不动。见 [结构化证据](evidence/mpv-owned-geometry-local.json)。

### MPV remote ISO DataSource / cursor（be3cf83e 后）

- 本地 JDK21，实际投影 MpvMediaLoader、MpvCommandDispatcher、MpvClient、MpvFileEventOwner、ProgressiveIsoCache、新 MpvDiscStream（VideoGeometry 仅编译依赖），javac --release 8 -encoding UTF-8 -Xlint:all,-options -Werror。隔离 Android、DataSource/CacheDataSource、MPVLib registry 和 host API，真实自制普通文件及稀疏 8GiB+19 字节文件，完整 local-contract.py 已端到端运行：83 正向，7 个单独改坏的负控均在指定断言失败（namespace、unregister、retire-cursors、false-eof、terminal、late-open、reentrant）。未使用真实 Android、HTTP、disk cache、JNI、libmpv 或光盘 decoder。日志及所有 blob 见 [证据](evidence/mpv-disc-stream-local.json)。
- 既有原生 open/read/seek/size/cancel/close 契约不变，前述为真实 Java transport/owner 代码的本地合同；MpvPlayer 完整固定源投影而非本地 Android 编译。新增 HOST_MPV_DISC_STREAM_ADOPTION 的 2 个真实 AAR、实际 Javac capture 与独立字节回放、精确新增 class 和 proguard.txt 追加、其他 16 AAR 不漂移、JNI 接口描述符及实际宿主编译、R8/unsigned APK、arm64-v8a / armeabi-v7a 全部 NOT_RUN。不得以本地结果代替任何实际门。
- 双 ABI 待验：使用自行制作无保护 ISO（不带 DRM），实际原 headers/auth factory、Range 响应及长度、namespace 不串、真实 JNI direct buffer、64 位 seek/短读/EOF/错误、native BD/DVD 正常识别与读盘；同 URI 换 factory、换台、app-owned load/redirect、stop/late callback/close；限时取消中的 IO 仍由原超时控制，不把 UI/Future/ACK 当作 read 成功。真实 minified APK 中 FindClass MPVLib$Stream 与五个方法可解析且实际运行。保留普通、本地、无 factory、DRM 原路径，菜单、BD-J、edition 映射与真实播放独立验收。两 ABI 未验，不改几何/OSD 合同，不发新 AC，历史 130 仍保留。


### MPV dynamic normalization / 固定 TV 消费（2fc912bf 后）

- 使用固定源文件 MpvAudioFilter.java 与 MpvAudioFilterCommand.java 的精确 Git blob，按 migration/mpv-dynamic-normalization/local-contract.py 离线投影，JDK21.0.12.1 javac --release 8 实跑 11 正、16 拒绝（总 27），另原版编译负控和唯一 Builder class 差异通过；Guava/Android 注解/Util 为本地测试替身，不是实际 Android 依赖或全宿主编译。脚本接受两个固定源文件路径，可选 --system-ffmpeg 仅做本机比较，无下载。
- 系统 FFmpeg 7.1.5-0+deb13u1 实跑自制 40s 8kHz PCM，对照 anull、maxgain=4、maxgain=2 的稳定区 RMS 分别为 0.0070710678 / 0.0282836640 / 0.0141419334；越界 targetrms 与 maxgain 两条负控均失败。非锁定 Android producer，不能当作固定 native MPV 图实际可用或 A/V sync 通过。
- HOST_MPV_DYNAMIC_NORMALIZATION_ADOPTION 尚未执行；依赖恢复后须通过真实同跑 AAR capture/精确 class replay/实际 AAR 合同及原全量各门，再用两 ABI 自制音讯验证普通 PCM 的开关、参数变化、与 EQ/压缩/音量混合、原 graph/command 路径、失败与回退、passthrough、seek/换源/停止、真实音频输出与 A/V sync/lookahead。保留历史130，不将本地结果计为 APK、真实设备或安装更新验收。见 [结构化证据](evidence/mpv-dynamic-normalization-local.json)。无可信依赖恢复，不发 AC。


### MPV subtitle appearance 与 full pin（4e5b3fae 后）

- 130 条旧真实 javac 的逐项索引映射与候选/门在 [证据](evidence/mpv-subtitle-layout-local.json)；只对照，不减少旧统计。两实际入口 guard 原 expected full blob 与当前 full 不符，已同提交更新为新 full 的精确 blob；回读验证身份，非真实 runner/Gradle 运行。未触发 AC。
- 两完整固定 Apache-2.0 Java 源经 Git blob 核验及精确投影，JDK21.0.12.1 --release 8 -encoding UTF-8 -Xlint:all,-options -Werror -proc:none 本地执行80项（54正、26拒绝），原版缺方法 javac 负控及7个独立重新编译的变异失败。首个负控先在旧未配置输出断言拒绝，修正预期 marker 后完整复跑；产品源不变。额外独立本地同输入 class inventory 相等，仅 options 外层、Builder 与 Defaults 三 class 变化。Android/Guava/Util/config writer 是测试替身，未真跑实际 AAR、运行时 JNI、渲染或真机。复现命令 python3 migration/mpv-subtitle-layout/local-contract.py <fixed-MpvSubtitleOptions.java> <fixed-MpvSubtitleOptionDefaults.java>。
- HOST_MPV_SUBTITLE_LAYOUT_ADOPTION 真实 AAR、精确 replay、实际 AAR config writer/Android test-only shims、其它17 AAR及全部原门仍未执行。真实设备需两 ABI 验证主副位置/正负移位、bitmap RGB/alpha、默认/forced/系统样式切换、配置恢复、每文件应用、选轨不变、换源/seek/停止；字体文件/face、真实主副选轨和 MPV 内容 loader 不在此批闭合。依赖恢复未证，不盲跑全量，不动冻结 YAML/main/签名/发布。

### MPV subtitle session 本地合同（482158ef 后）
- 本地 JDK 21.0.12.1、`javac --release 11`，10 份精确 Java 输入（新增 session、投影 controller/applier/accessor、复用 worker/values/interfaces）。39 项检查一次通过，再完整执行三次均通过。覆盖 int64 owner、主副槽独立、实际确认 vs request、主轨重复/错误槽/无 owner 拒绝、主副切换清除顺序/提升、外部 URI 权限与歧义回退、双轨 offset、同 URI 新源、旧 Format retry、忽略中断的延迟 loader、关闭/重开和 START/END。fixture 使用 test-only Android/Media3/native command/property 及注入的 track snapshots；并非 mapper/reader、MpvPlayer 事件或真实 Android/JNI 执行，不宣称独立 mutant 运行。源码及复现证据见 `docs/evidence/mpv-subtitle-session-local.json`；`verify-local.py` 拒绝输入 blob 漂移。
- 新 `HOST_MPV_SUBTITLE_SESSION_ADOPTION` 依赖现有字幕布局、transcript、embedded transcript、owner 门。未来真 lib-exoplayer/lib-mpvplayer 编译、旧/新 class family 独立回放、精确 AAR delta、9 个 TV 方法 descriptor、其他 16 AAR 不变、显式 import inventory 不变；失败仅可还原精确前序 AAR 用于诊断，禁止候选 APK。该门 NOT_RUN，不将本地合同算作真实 AAR/设备，也不抵扣历史 130 条 javac。
- 最新真实全量仍为 #46293583044 failure；固定依赖恢复未证实。本轮不触发 AC、不改 `.ac-trigger` 或冻结 YAML。full script 两个现有 producer/consumer 入口的 exact blob pin 随同更新。设备需重点检查实际 native slot/队列回复、跨源与自主 redirect、文件 URI 规范化、双轨实际渲染/切换、暂停恢复及真实面板重试；双 ABI/APK/安装覆盖仍未验。

### MPV diagnostic log mode（afb649d9 后）
- 本地 JDK 21.0.12.1、javac --release 8，从 pinned rows.json 抽取真正新增字段/方法和三处精确接线语句，置于明确 test-only Java scaffold 中执行；26 项通过，8 个独立语义 mutant 分别按预期断言失败（关闭仍 verbose、未初始化写、跨 player 静态状态、缺 preinit/postinit/FILE_LOADED、释放后写、错线程）。覆盖未设置保留 config、start/stop、重复请求、最新请求/新 native session、释放及跨 player。不算完整 MpvPlayer/Hosts Javac、Android、JNI 或 logcat。两完整源的前序投影链与新 blob 已由 connector 核对。
- 新 HOST_MPV_LOG_MODE_ADOPTION 紧接 HOST_MPV_SUBTITLE_SESSION_ADOPTION；同次实际 lib-mpvplayer assembleRelease、两 class family 原/新独立编译逐字节核对、class inventory 不变、真实 setVerboseLoggingEnabled (Z)V 与三个实际 Host bytecode writer 调用、其余类/nonclass/native 和其他17 AAR 保持原样。失败只回到精确前序 AAR 做诊断，未闭门不得打 APK。实际 gate NOT_RUN，历史130不扣减。full helper 两入口精确 pin 同提交同步，完整依赖/验收门不变。
- 最新真实 full 46293583044 仍失败，无新依赖实体、无新 AC，既有未验 AAR/JNI/双ABI/安装更新/设备全部保留。证据 docs/evidence/mpv-log-mode-local.json。

### MPV deferred seek（da6999be 后）
- 本地 JDK 21.0.12.1 javac --release 8；七份完整 Java 源按 exact Git blob 前/后投影、三份原 mapper/commanded-state/resolver 不变。原版独立复现三处失败：FILE_LOADED 吞 seek、乐观 UI 污染 native clock、提前 ENDED。新候选 36 项通过，4 个独立变异按预期失败（恢复 no-op、错误时钟锚、去掉加载期间 end 延迟、去掉 fail 清理）。初次额外的 drop-duration-clamp mutant 被原 EOF 检查挡住，仍通过，因此排除该等价测试，不计负控。覆盖普通 pending/零位/裁剪/合成直播时钟、同 MediaItem stop/reset 替换与旧 callback、加载失败、初始 start、普通已加载 no-op/队列/暂停及命令拒绝不悬挂。fixture 仅执行七个真实 Java 类、注入 host/native/Android/Guava 等测试替身和手工已接受 FILE_LOADED；未执行真 URI owner/真实命令与设备，也不证明失败后实际位置读回。证据 docs/evidence/mpv-deferred-seek-local.json，复现脚本和输出 migration/mpv-deferred-seek/。
- 新 HOST_MPV_DEFERRED_SEEK_ADOPTION 接在 HOST_MPV_LOG_MODE_ADOPTION 后；同次实际 lib-mpvplayer 编译和独立四 class family 原/新完整字节重放，原 fixture 输出顺序、实际 applyPendingSeekAfterLoad ()V 及 FILE_LOADED bytecode 消费、非目标类/nonclass/native 和其他17 AAR 保持，失败只能回到精确前序 AAR 做诊断，完整 APK 门不放宽。真 AAR/Android/JNI/双 ABI/安装/设备均 NOT_RUN，尤其真实启动/seek restart 顺序及属性事件 provenance 仍未验。历史130不抵扣；本轮不重复依赖诊断、不触发 AC、不改冻结 YAML/签名/发布，full 两现有入口精确 pin 同提交同步。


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
本地 JDK 21.0.12.1 / release17 实编独立 helper 合同 19 项，4 个独立变异均断言拒绝；原 Activity 的精确源码重放通过。新增原 full 宿主投影与合同（非 Android），同步 producer/consumer 原 full pin；真实 Android Activity/Javac、普通无加密 ISO 实际素材播放/菜单 VM/触控、双 ABI 实机、DiscMenuController/DiscMenuState/IsoNavigationPlayerController 及 Motion 仍未闭合。未扣历史56诊断；未触发 AC，SDK28 429 恢复条件不变，未动 DRM、YAML、main、签名及发布。证据：[disc-menu-host-ownership-local.json](evidence/disc-menu-host-ownership-local.json)。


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

本地實編 Java 42/42、C 1025/1025；Java 六個與 C 四個變異全部拒絕。實際 AAR、雙 ABI libmpv、宿主 javac、APK、GPU 幀、真機均 NOT_RUN；新增實際 AAR class-family 與 native binary command/property 門未執行。原驗收門不降級。詳見 [本地證據](evidence/mpv-motion-control-local.json)（根 README 路徑為 docs/evidence/）。

依賴沿用已核實的 46354641253 SDK28 HTTP 429、0 實體 bytes；SDK36 在上次全量缺失且本探針未覆核；NanoHTTPD 2.3.1 曾恢復但無跨 runner 持久實體。無已批准鏡像、不重新 GET、不觸發 AC。46344503765 的 56 條去重 host 診斷不作預扣；Exo ISO 導航 VM/controller、Exo Motion factory/controller、BD-J 真實 runtime 與完整宿主編譯仍未閉合。


### 普通 ISO 独立真实库验证入口（基线 bba86f19）

新增普通脚本固定 `iso-library` scope，沿冻结 YAML 的原 .ac-trigger/父提交校验入口运行；原 full/native-media/其他 scope 与验收门不变。选固定 Media3 manifest 中九个非原生生产模块，1159 文件 / 11719892 bytes；先实际原始 AAR，后既有 IsoUri 严格增量，再实际 factory 路由与 IsoMediaSource edition owner 增量；捕获真实 JavaCompile，独立重编精确类族，禁止无关 AAR/类/非 class payload 漂移。以新 AAR classes.jar 运行纯 Java owner 17 项，不重编产品类。固定原 factory 的三个 ISO-only edits 精确重放；full 的 Libass-aware factory 不变。

本地新测试确用固定产品 owner 源编成 JAR，17/17；不是 AGP AAR。定向真实 AAR、Android runtime、full host、双 ABI APK、真机在此提交均未运行；定向 AC 结果以后续原 job/receipt 为准。本 scope 只作独立生产库编译/类证据，不启动 SDK28/36 instrumented runtime 获取，也不替代原 JUnit、native、host、APK 门。既有 `native-media` scope 同样不直接依赖 SDK28，但不会进入所有后续 Java adoption。

Exo 互动 ISO navigation/BD-J 与 Motion backend 仍缺：固定 FFmpeg renderer 只有实际 Surface 单帧队列和 libplacebo 单帧输出，不能以 MPV SDK link 或空 controller 冒充。可追溯替代为同源 MPV Motion SDK 与既有普通 disc VM 实现的真实接口，须接入 Exo 自己的 frame/clock/owner 与 navigation handoff，保留许可与 ABI 约束。本轮不处理 DRM，不扣历史 56 条宿主诊断。SDK28 延续最后实际 429，无重复探针。详细源身份与边界见 `docs/evidence/iso-library-scope-local.json`。

### ISO library #46361019523：真实 AAR payload 门失败与同源 clean 对照

- 真实 candidate 141655958254 failure / receipt 141657511887 success；回执 e1c9d607 的直接父及 Trigger 均为 56c879b7，artifact 0。固定 Media3 1159 源/11719892 bytes/9 production 模块，原、URI、owner 三次 assemble 均 exit 0；URI 严格 AAR delta 通过，Exo 937→942 classes，实际 JavaCompile 24 classpath/2 bootstrap 前后字节一致，旧/新独立 javac 均 exit 0。05:43:39.7726666Z 在 verify-iso-library.py:239 → adopt-audio-source-port.py:109 的非 class/原生 payload 全量相等门失败，class inventory/byte delta 已过；后续实际 AAR owner JVM17 未运行。原 Exo URI SHA a0ecc650c36b91598b1a2f534b4c90ec47a361218ecd88d9ed6fd72e3b77366a，owner SHA ef9974d96aaf2753f741692fadbd42766b4fb1fddc142538e6a8780d6e9bdd6c。旧 runner 无成员字节留档，不知道具体 entry，不能推断 annotations.zip、目录项、资源或真实回归。
- 本批只修普通 iso-library 验证/产物对照：保留 URI 实际 AAR 字节并绑定 SHA，逐一比较 classes.jar 非 class 及外层 AAR 的真实成员字节，记录增删变名称/大小/SHA/ZIP metadata；变化嵌套 ZIP 额外比较其成员字节和可见 metadata。仅在真实 payload 不同且完整 class/replay/实际编译中间产物门已过时执行一次原 module offline clean + 同源 assemble，重新捕获、独立重编、检查完全一致的 class 字节及其余 AAR SHA；最终仍调用原未修改严格 delta，不允许删/改 AAR 或以 ZIP 布局等价代替 payload 字节相等。若 clean 恢复精确原 payload 才可通过；仍变化即红，供下一步根因修复。不是已确定旧 run 根因。
- 本地真实合成 AAR/ZIP：7 种 payload 对照、1 正2负 snapshot 通过（class-only、META 修改/删除、目录新增、native 修改、内嵌 ZIP 布局及真实内容差异）；helper Git blob d428a71713bb42b0260fac4a416be1bdbcd6045c 与远端创建对象相同，测试 5ff8aaa436d0840bc79f0b91ab2545cde409ef4a。新真实 scope 集成与 clean 分支尚未跑，证据见 evidence/iso-library-46361019523.json。固定源、许可、full/原 delta、冻结 YAML 不动。SDK28 仍以上一次 #46354641253 HTTP429 为准，不是本次首因，无新 GET。MPV Motion 双 ABI native-media 可独立验证原真实 ELF 注册门，但不是 GPU/Java adoption；此次优先完成 ISO 新证据，单次触发后锁定到匹配回执。Exo 导航/Motion、全量、双 APK、签名/覆盖/真机仍未验，不扣历史 56 诊断，不动 main、发布、签名或 DRM。

### ISO library #46362835140：实际目录项根因与原 package 布局复用

- 实际 candidate 141661657103 failure / receipt 141663332867 success；15fcfbf4 的直接父和 Trigger 均为 1042b42f1a44e11c15164696128a182ad1952035，artifact 0。原始、URI、owner AAR 分别 937/937/942 classes，URI 严格门过；增量与同源 clean 的实际 owner AAR SHA256 都为 ef9974d96aaf2753f741692fadbd42766b4fb1fddc142538e6a8780d6e9bdd6c。外层 payload 0 变化，classes.jar 唯一非 class 新增为 androidx/media3/exoplayer/iso/，0 bytes、CRC 00000000、SHA256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855。两次实际 class 差量和独立 Javac 均过（24 classpath/2 bootstrap 前后字节相等），最终 PERSISTENT_DELTA 1/1；不是缓存，真实 AAR owner JVM17 仍未执行。
- 本批选择保留原严格成员比较：将尚未交付的 IsoDiscPreparation.java 移入已存在的 androidx.media3.exoplayer.source.iso，方法体/签名/语义不改；新源码 ac036d0026df065ab343161fd1cda8c9fc70f94a。固定 Media3 原 factory + full Libass-aware factory 两套原始及投影均精确重放，新 result b01057ae799f865125b7ec780663dc9fe202d057 / 9bd89da5464d19285b8d9c2e370c37f95a064a88。真实固定 TV recovery 后 ExoPlayerEngine、PlayerManager 仅改各一条 import（新 blob 591539b00eec1f5a5eaf58b51e0ad14552ed3857 / 8438623589ce64f6eca9589d9f5947c274d1a2c8），四个原调用保留。全量对明确的宿主引用闭包作 fail-closed 核验；实际 relocated class 到位后才在真实 source copy 应用相同 import 投影并统计 inventory，不把旧 FQCN 当别名，不改 staging 固定原树；全量宿主实际编译同样在 ISO gate 成功后做此投影，旧类名未承诺二进制兼容。测试 package 与原 JUnit 用例同步。
- 本地 JDK21 实际编译新旧 helper + test-only Android/MediaItem/FileTypes 与既有 package fixture：非 class 成员严格相等、新 class 正确，旧 package 恰新增原同名零字节目录；路由等价 121 项、public method descriptor 一致、旧 import javac 拒绝。可重跑 python3 migration/iso-disc-preparation/test-package-layout.py，已实跑 Git blob 8f730b4460a9e90f7bb0db5744e56307c48de444；不是 AGP AAR、Android 或实际宿主 javac。原 50 项路由合同与 6 个 mutant 仍保留并接入新 scope，尚未实跑新 package 的该组合同。
- 新 scope 明确核对实际 URI AAR 的既有 source/iso/ 零字节目录及旧 iso/ 缺席；不重复 clean，只实际重编、逐成员 byte evidence、原/新 JavaCompile 独立 replay、原 delta、真实 AAR owner 17 项。无任何目录忽略/白名单/产物后处理/全局门改动。新真实 scope、full host/JUnit、MPV Motion 双 ABI/native/GPU、Exo 互动导航/Motion、APK/签名/安装覆盖及真机均 NOT_RUN；SDK28 最后实证仍 #46354641253 HTTP429，无新 GET、不扣历史56诊断。冻结 YAML/main/签名/发布/DRM 不动。原证据及精确来源见 `evidence/iso-library-46362835140.json`。

### ISO library #46364525489：真实定向闭合；下一独立验收为 native-media

- 真实 candidate 141667007372 success / receipt 141668658278 success；回执 050109d8fc0f560b8e3df133c6ae11ec52d284cd 的直接父与 Trigger 均为 322188b047b2ac6d380e39df8c216bd710c9063a，artifact 0。固定 1159 源、11719892 bytes、9 production AAR；原、URI、owner 三阶段真实 assemble 全部 exit 0，原 URI 严格 delta 通过。新 owner AAR 1797495 bytes、942 classes、SHA256 fd3fb7bbbc659ce96116c60307738c5800ab049f9f63c530a1d2571a614a9e14；实际既有 source/iso/ 目录门通过，owner-relocated 的外层 payload 与 classes.jar 非 class 均为 0 变化。实际 class 新增 5、改变 6，其余不变；真实 JavaCompile 同任务 24 classpath/2 bootstrap 前后字节一致，原/新独立 Javac 与 AGP class family 完全相等。原 50 项路由 fixture 与六个变异拒绝全部通过，实际 AAR classes.jar 的 owner JVM17 全过，非 Android runtime。真实 scope exit 0，不重复已闭合的 ISO 定向或 clean。27 个 AAR 摘要、class 精确 SHA 和原日志锚点见 `evidence/iso-library-46364525489.json`。不将此结果替代 full Libass-aware factory、宿主 javac 或 Android JUnit。
- 下一次独立运行沿原冻结入口的 scope=native-media。目标为 bba86f19 已纳入的 MPV Motion native 源投影、双 ABI 真 libmpv/libplayer、FFmpeg JNI 以及同次 AAR 装配闭合。保持固定 Media3 3c2cbe8a、FongMi/mpv-android 1bf892e3、FongMi/mpv f964d149、FongMi/libplacebo dc98e2fc、NDK 30.0.16248370 / API24 / CMake3.31.5 和已锁定完整 source/license/recipe 清单；现有 native 入口及两个 producer/consumer 脚本不改。逐 ABI 检查实际 PASS_MOTION_NATIVE_BUILT、libplayer JNI symbol 与 libmpv 依赖、PASS_FFMPEG_NATIVE_JNI、ELF/16KiB/DT_NEEDED、C++ runtime 和同一运行 AAR native bytes/class/bridge 证据。Motion SDK 静态 consumer link 为可独立报告的诊断，不等于 Exo renderer。此 scope 不调用 full 的后续 Motion Java adoption（PASS_MOTION_ACTUAL_AAR_CLASS_PROOF）、不获取 SDK28 仪器包、不产 APK、不上传。仅此真实独立目标触发一次并守锁；结果以实际 job/receipt 为准，文档提交时尚 NOT_RUN。
- full Android/JUnit、Exo 互动导航及 Motion backend、MPV 真设备 JNI/renderer 帧、完整 host 双 ABI APK、签名/安装覆盖/设备播放与 EPG/弹幕/待机均仍未闭合；最后 SDK28 实证仍为 #46354641253 HTTP429，未作新 GET，不扣历史56诊断。普通未加密样例边界不变，不触及 DRM、main、冻结 YAML、签名或发布。

### Native media #46365371628：双 ABI 实际构建闭合；后续 Exo Java adoption

- 真 candidate 141669733461 success / receipt 141677202540 success；回执 f6acf16390032612aed9b4f322e4c3c73de55fdf 的直接父与 Trigger 均为 85fca12d63ddf16c8209b058db035fcafe3164af，artifact 0。ARM64/ARMv7 的实际 FFmpeg、FFmpeg JNI、libmpv（Motion native command/property）、libplayer JNI、ELF/16KiB/DT_NEEDED、最终 C++ runtime consumer ABI、AAR native 同跑字节、宿主 native input layout、Motion SDK Android link（各 14 API）均通过。ARMv7 原 NDK shared runtime 4KiB，最终为同 NDK archive api21-gc relink 方案，经实际 16KiB 与消费者符号门，不是降级。MPV bridge 18 JNI / 12 callbacks / 5 stream 两 ABI 核对、编译 registry JVM 通过；不能等价设备执行。实际 lib-decoder-ffmpeg AAR SHA256 564ae8793d295804176ac31e30ba41120a9ec94e6487eabc1c3973ecd59ed978，lib-mpvplayer AAR SHA256 03d37edf14f9a2e4c1c1d8309c95b2a11f6b02aabf6a37aaeb30893d01ad183c。139 原日志锚点、10 最终 ELF、11 AAR、许可/来源/工具链及 C++ runtime origin 详见 `evidence/native-media-46365371628.json`。不重复此 scope 或 ISO 已通过阶段；产物 runner scratch 随执行结束，不复用历史 AAR 为同跑输入。
- 源码组合核对发现 full 三个 Exo adopter（ordinary-cue、iso-disc-preparation、exo-decoder）调用既有 proof 时单一 lib-exoplayer 未在 capture_script 枚举内，故以与已验证 ISO scope 相同的精确单点投影加载原 proof（原 proof 与严格 delta 不改），而非修改全局比较。Decoder 原 upstream ExoPlayerImplInternal blob b0413c4b2ff1b161826838172ed50c2c18a98cc5 经 offset-port 为 aab5868caafc85912d0ac167873ec3eacbe10f9e、ordinary-cue 为 055734b76d55b8bf1effeaed1fba028318de6d08；从真实固定 upstream bytes 依次重放上述计划及 decoder edits，full 结果 ef6735670ccf9d5691e90209b9b72be0a09ec341。独立 scope 明确使用原 upstream base/result（f3b7a78fb0c7d3a01989a386658b02850fce81c6），full 默认必须使用组合 base/result，无自动 fallback。其余三个 decoder rows 原/新 blob 原计划不变，精确锚点与源码 blob 已核对，非 AGP 实测。
- 下一独立 scope=exo-decoder-library 走既有冻结入口。固定真实 1159 源 / 9 production modules、原始 assembleRelease baseline、common.DecoderMode 真实 AAR 严格新增 enum、实际原/新 JavaCompile capture 和独立 class replay、全成员严格 delta、无关 AAR 字节不变。宿主 ExoPlayerSession/ExoUtil 固定消费者 preflight 非完整宿主 Javac；不建 native、ISO owner 或 APK，不制作替身。先前 native producer/consumer 仅随 full helper 变更同步固定 pin，native 编译逻辑不动。该独立真实 scope 提交时尚 NOT_RUN；仅独立真实目的触发一次。
- 依赖现状：SDK28 instrumented 9-robolectric-4913185-2-i7，106130412 B / dbb1c88987b54cef3132695a1b4d2f4851ba06286a6fa7d15772f98fd1f0cdf7，最近 #46354641253 HTTP429，无字节恢复证据；SDK36 instrumented 16-robolectric-13921718-i7，213431622 B / 16f1f751643d1d3d5592008846bbdfc1e57cff15e6ec303d26584de3b6ac25ec，#46350961901 未进入下载。二者均非 runner compile SDK36。NanoHTTPD 2.3.1 / commons-compress 1.28.0 先前成功只属该跑次；当前正常 cache 未知。JaCoCo org.jacoco.agent:0.8.13、Robolectric 4.16 / native runtime 1.0.18 / JUnit 4.13.2 及其固定 transitive/host test closure 均需真实解析。新 scope 同跑次记录原 verifier 的 cache POM/JAR pin/缺件，最多对缺失 SDK 各一次原 Maven Central HTTPS HEAD、不跟跳转、不下载、遇限制或失败即止；HEAD 200/size 相等不算恢复。仅双 SDK 实体独立 pin 到位才调用原 cache-only Gradle graph、原 JaCoCo 实际配置及原 decoder JUnit；依赖缺失明确 NOT_RUN / mandatory full gate unsatisfied，实际解析或测试失败不得标成功。无新镜像、换版、缓存伪造或放宽 mandatory gate。
- 仍未验 full Media3/MPV Motion Java adoption（包括 PASS_MOTION_ACTUAL_AAR_CLASS_PROOF）、完整宿主 Javac、Exo 互动导航/Motion backend、真实 GPU 帧/设备、双 ABI APK、签名/安装覆盖、播放/EPG/弹幕/待机。历史 56 diagnostics 不预扣；main、签名、发布、冻结 YAML、DRM 及普通未加密样例边界不动。
