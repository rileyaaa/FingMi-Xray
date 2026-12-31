# TV 598 测试与交付状态

## 新正式发布与实际下载（v5.9.8-xray.1）

**正式版已发布**：[GitHub Release](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.8-xray.1)，Tag指向 `9e219d213efa134bcc976bec01043972a7e752cd`。正式源码采用初始完整验收树的TV实现；签名、非debug版本和正确回退横幅是正式构建独立处理。没有升级组件或改手机。包名 `com.fongmi.android.tv`、版本码598001、版本名 `v5.9.8-xray.1`。

| 正式APK | 字节数 | SHA-256 |
| --- | ---: | --- |
| arm64-v8a | 109284113 | `39bceacb67769f0052bcaaf2c3d4f11ae3271458a9e5e4b36c15e4dc5608e9d4` |
| armeabi-v7a | 103492399 | `85198e8598a499de72912a0b835013655677468570d8bbea4080f5fb40b21cc1` |

使用当前仓库Secrets，双版正式公开证书 `ee334ac47b9c7cb99dddf5bab39afb051918769472f52a274b4f1883c262dd4a`。与旧560/563签名不同，用户明确同意；首次不能覆盖旧版，务必先备份再自行决定卸载安装，今后同证书可覆盖更新。正式发布前草稿所有附件完整回读，发布后两份APK再次下载校核；另从公开下载地址匿名重新下载，两份大小、SHA均一致。[正式发布与双包身份收据](../tv/release-evidence/9e219d2/release.json)。560保底两APK及Tag/Release完整保留。

**正式APK独立实测**（官方Android11转译，非海信）：
- 双ABI普通入口、Home、遥控返回、后台/待机唤醒、普通设置持久化和四种QR退出/失效路径，全过。[准确正式包设置收据](../tv/release-evidence/9e219d2/production-settings.json)。
- 32/64位 EXO MP4/HLS/DASH/MKV、MPV MP4/MKV 共12组，真实请求、出画、进度、暂停/继续、退出与清理均通过。[准确正式包媒体收据](../tv/release-evidence/9e219d2/production-media.json)。
- 同一正式源码另生成独立测试包，统一CI 52987503844的host、两架构原生、分享格式及5项 Android（媒体、直播、字幕、光碟、设置）全过：[媒体](../tv/release-evidence/9e219d2/candidate-media.json)、[直播](../tv/release-evidence/9e219d2/candidate-live.json)、[字幕](../tv/release-evidence/9e219d2/candidate-subtitle.json)、[光碟](../tv/release-evidence/9e219d2/candidate-optical.json)、[设置](../tv/release-evidence/9e219d2/candidate-settings.json)、[原生x86](../tv/release-evidence/9e219d2/host-native-x86.json)、[原生ARM64](../tv/release-evidence/9e219d2/host-native-arm64.json)、[分享格式](../tv/release-evidence/9e219d2/host-share.json)。

此前f44b候选原包的27条普通、MuMu12原包Xray/分享和代理生命周期是下述独立历史证据；正式包普通实际运行另过，不把历史所有27条挪算新签名包全部实测。海信真实硬件、所有私有节点/来源/服务、全部竞态及长期稳定性仍未被这些测试代替。

按用户授权，旧Actions历史将清理；本仓库保存完整关键JSON收据，历史编号仅作为方法和身份索引。

## 本轮候选交付：f44b60f，按已核实范围收口

- 同一对32/64位安装包完整编成、签名并核对，**27/27条普通验收的完整收据已核实**，不是借用旧包结果。[当前验收清单](../tv/current-candidate-regression.json)、[精确包身份](../tv/history/package-f44b-verified.json)。
- **Xray原TV双版离线检查、明确保存、重开、清除和各3种代表分享格式通过**。[离线与分享记录](../tv/history/mumu-android12-native-eighth.json)。另有19组新格式、26组拒绝输入、44组旧例的原生主机检查，不冒充真实iPhone导出或所有节点连线。
- **MuMu Android12L双版×两播放器四组原包完整通过**：自建节点真实播放第一台、第二台，换不匹配规则台后直连，再用正常可见按钮暂停、继续、正常返回首页；画面、进度、实际路由以及代理服务/工作线程停止均核实。另四组全新、不启用Xray的三台直连对照完整通过。[第32轮完整收据](../tv/history/mumu-android12-native-seventeenth.json)。没有修改APK或调用产品私有方法来凑通过。
- 通用ADB媒体暂停指令在上述八组都未生效，单独保留为未通过观察；正常成对遥控事件和可见控件通过，不把两件事混在一起。此处未用用户私人节点，也不转发互联网。
- 默认“音频直通：开启”的合法明文、AC3单标题光碟，双版×两播放器四组出画、暂停、继续、退出通过；MPV能力不足时自动普通解码，无需手工救场。[光碟记录](../tv/history/optical-f44b-default.json)。不代表加密光碟、菜单或实体音响实听。
- 环境失败完整保留：Google9/11的原生核心检查仍有限制；某些新建MuMu主机旧/新核心会一起停在初始化，普通重启也不保证修复。[失败对照](../tv/history/mumu-android12-native-sixteenth.json)。第32轮标准Windows2025通过，不据此保证所有主机/海信必过。未关闭安全功能，未改转译库或Go运行时。
- 核心仍**26.11.9**，未提前升26.12.22；普通依赖跟5.9.8基线。播放器私有部件采用有源码的固定替代实现，并非全部上游原件，未为旧扩展方便而降级。[版本对照](DEPENDENCY_VERSIONS.md)。
- 海信实际测试由用户自己完成，**不是主力交付卡点或完成前提**。本次交付是候选测试包，不是正式Release，也不声称所有外部服务、协议变体或实机都已通过。

## 当前候选身份

- 产品源码：`f44b60fbdaa4b97630d390d01bfa4e2646b2f1ad`；构建52924217209（历史CI编号，记录见保留收据）成功。
- artifact `18311759133`；ZIP114737610字节；SHA-256 `66c52b0257acadfed91aaa11071c5d3f39c2ba12b235d7588d2ea090872f37ea`。
- 包名 `com.fongmi.android.tv.tv598test`，显示 **FongMi-Xray 598 Test**，598 / 5.9.8-tv-test。与旧正式版、手机版数据分开。
- 每版15个原生库，14个与4aa0完全相同，只重编已审查的当前分享解析桥接库。核心仍26.11.9；没有改密码算法、降低组件版本或放宽证书验证来迁就测试环境。
- 新临时测试签名：`74c1e0c350f063025d765bcf16af8740e05a289834a7e62976aa0249ac2a09b8`。若与旧598 Test签名冲突，仅处理旧测试版；卸载它会清除该测试版数据，不动旧正式版。

| APK | 字节数 | SHA-256 |
| --- | ---: | --- |
| FingMi-Xray-598-test-arm64-v8a.apk | 114999562 | 4fefa9958729986a39c61851d44ff5906d13a4f2915df337fd9e3049fee46f80 |
| FingMi-Xray-598-test-armeabi-v7a.apk | 109207848 | d86eb1fee6c1257466622e29fc22c1f87ccba7ec4281f1289cc4d8f57c52128a |

## 新包整轮验收：27/27条已核对

原4aa0的27条完整收据在[旧包归档](https://github.com/rileyaaa/FingMi-Xray/blob/9e219d213efa134bcc976bec01043972a7e752cd/tv/history/regression-4aa0-closed.json)。新包每条都需实际请求、画面/进度、清理及精确安装包身份，不能只看CI绿色或代码静态检查。

<!-- CURRENT_PAIR_TABLE_START -->
| f44b60f同包验收 | 核对状态 | 本轮运行 |
| --- | --- | --- |
| Android11双版普通格式播放 | 完整收据核对通过 | [52924906006 收据](../tv/evidence/f44b60f/media.json) |
| Android9的32位普通格式播放 | 完整收据核对通过 | [52924906069 收据](../tv/evidence/f44b60f/media9.json) |
| 普通片库选集与顺倒序播放 | 完整收据核对通过 | [52924905991 收据](../tv/evidence/f44b60f/vod-playback.json) |
| 直播导入与遥控换台 | 完整收据核对通过 | [52924906136 收据](../tv/evidence/f44b60f/live-playback.json) |
| 同名音轨区分、切换和重开 | 完整收据核对通过 | [52924906238 收据](../tv/evidence/f44b60f/track-ui.json) |
| 节目表精确行与同日重开 | 完整收据核对通过 | [52924906178 收据](../tv/evidence/f44b60f/guide-ui.json) |
| 跨站同名、慢详情与搜索回覆 | 完整收据核对通过 | [52924906051 收据](../tv/evidence/f44b60f/catalog-ui.json) |
| 空页后正常按键重试 | 完整收据核对通过 | [52924906143 收据](../tv/evidence/f44b60f/search-retry.json) |
| 本机来源、权限与备份还原 | 完整收据核对通过 | [52924906057 收据](../tv/evidence/f44b60f/storage-ui.json) |
| 关闭后台播放后暂停及返回 | 完整收据核对通过 | [52924906066 收据](../tv/evidence/f44b60f/background-ui.json) |
| 设置保存和二维码窗口关闭 | 完整收据核对通过 | [52924906032 收据](../tv/evidence/f44b60f/settings-ui.json) |
| 待机后网络回覆与有限重试 | 完整收据核对通过 | [52924906306 收据](../tv/evidence/f44b60f/home-recovery.json) |
| 动图、坏图保留、静态替换 | 完整收据核对通过 | [52924906149 收据](../tv/evidence/f44b60f/wallpaper-ui.json) |
| 倍速、字幕偏移和重设 | 完整收据核对通过 | [52924906045 收据](../tv/evidence/f44b60f/controls-ui.json) |
| 字幕选择、关闭、恢复的实际画面 | 完整收据核对通过 | [52924906076 收据](../tv/evidence/f44b60f/subtitle-ui.json) |
| 短字幕正常退出后续播出字 | 完整收据核对通过 | [52924906203 收据](../tv/evidence/f44b60f/subtitle-resume-ui.json) |
| 收藏与历史保存、取消、删除 | 完整收据核对通过 | [52924906021 收据](../tv/evidence/f44b60f/library-ui.json) |
| 第一集自然结束后正确下一集 | 完整收据核对通过 | [52924906005 收据](../tv/evidence/f44b60f/autonext-ui.json) |
| 无名直播分别收藏及冷启保留 | 完整收据核对通过 | [52924906154 收据](../tv/evidence/f44b60f/live-library-ui.json) |
| 外部正常调用与返回原进度 | 完整收据核对通过 | [52924906129 收据](../tv/evidence/f44b60f/external-return-ui.json) |
| 坏来源保留、好来源更换及再拒绝 | 完整收据核对通过 | [52924906036 收据](../tv/evidence/f44b60f/live-source-ui.json) |
| 屏幕键盘编辑与英文/注音 | 完整收据核对通过 | [52924906052 收据](../tv/evidence/f44b60f/keyboard.json) |
| 多层返回、同值筛选和空页恢复 | 完整收据核对通过 | [52924906105 收据](../tv/evidence/f44b60f/folder-ui.json) |
| 播放按钮新增、执行、重开和删除 | 完整收据核对通过 | [52924906043 收据](../tv/evidence/f44b60f/buttons-ui.json) |
| 网页遥控与过期播放命令拒绝 | 完整收据核对通过 | [52924906086 收据](../tv/evidence/f44b60f/remote-ui.json) |
| 节目回看模板、实际播放和返回直播 | 完整收据核对通过 | [52924906065 收据](../tv/evidence/f44b60f/catchup-ui.json) |
| 隔离环境普通投放协议及原投放画面 | 完整收据核对通过 | [52924906071 收据](../tv/evidence/f44b60f/dlna-ui.json) |

不是旧包通过自动延续；只有下载并核对本轮完整收据后才改为通过。
<!-- CURRENT_PAIR_TABLE_END -->

## 当前生产核心的主机转发与停止检查

生产源码在原生Linux x86与ARM64分别完成15个目的地对照、错误本地密码拒绝、2个受控DNS答案，以及12轮真实转发/停止（各36次成功请求）。每轮HTTP/SOCKS监听口都关闭，文件描述符与执行线程没有逐轮累积；记录的堆内存约2.7–3.4MiB波动，测试没有额外强制回收。[完整收据](../tv/history/native-f44b-owned-lifecycle.json)。这是短时间主机实测，不是Android/JNI、真实公网节点或长期没有内存泄漏的保证。

## 原生Xray：不要把不同环境混成一种结果

- 本f44b在Google Android9原32位入口正常，错误草稿及取消通过，随后有效草稿原生检查不可用；Android11原32/64位入口均正常，但原生子进程在转译层分别崩溃，应用主界面保持隔离。[Android9](../tv/history/native-f44b-android9.json)、[Android11](../tv/history/native-f44b-android11.json)。
- 同一Google11环境放入历史560稳定APK旧核心（当时记录中称563旧核心，实际APK摘要已对应560）和当前核心，各带原配调用代码，四组初始化均未通过；不能归结成仅新核心坏了，也不能推断海信一定成功。[精确旧新对照](../tv/history/native-f44b-old-current.json)。
- 官方MuMu Android12L当前f44b**原TV包双版**已从普通入口完成离线检查、明确保存、两次重开、错误不覆盖及清除，并各通过三组代表分享格式。[本包完整收据](../tv/history/mumu-android12-native-eighth.json)。此前4aa0结果、测具编码/尺寸/观察失败分别保留，不借上包或诊断空壳成功算本包通过。本包四组真实代理→直连→可见暂停/继续/正常返回以及工作线程停止均已通过，详见顶部第32轮收据。
- 不降核心、不改Go运行时、不关闭Windows安全功能、不将旧核心塞进新包。MuMu临时CI安装仅用于本项目，系统映像和转译库不随包分发。[环境调查](TV598_TRANSLATION_INVESTIGATION.md)。

## 还没有验证或不能保证什么

- 手机实际扫码提交、实际手机网页外观、实体局域网投放、USB插拔、第三方外部播放器、字幕/翻译/弹幕真实服务、中文自选字体、硬解/HDR/音响直通、长期稳定性都没有被普通视频成功替代。
- 普通投放协议、普通外部调用、遥控接口和合法明文单标题光碟已各有本包云端证据；不扩大到所有手机/来源、完整菜单、BD-J或加密光碟。
- MPV缺少索引的超长MKV字幕从中途打开时可能漏掉早先已开始的句子；暂停时重选短字幕可能要继续到下一句才出字。普通新开和正常退出后短字幕续播已分别通过。
- Xray的手动关闭后进度接续、所有规则/重定向/旧回调竞态变体仍未逐项实测；不能用普通切台通过代替。代表格式的离线通过不是所有真实节点、所有协议都连通；不宣称当前iOS小火箭实际导出、所有订阅、备份包装链接均支持。自签节点需要先核对指纹，不自动信任首次看到的证书。
- 旧自定义认证资料不再跨网站发送；某些依赖该做法的来源可能拒绝，不能为兼容泄露令牌。特殊分段/受控来源走EXO，不宣称MPV同等支持。
- 海信实际测试是用户自己的测试，不列为代理交付缺口。按[一步步清单](HISENSE_TV_CHECKLIST.md)核对，不能把云端结果说成这台电视已经通过。

## 源码、旧证据和边界

- 本包精确源码是f44b60f。最新文档提交可能更新，但文档更新不是重新编译APK。[正式版构建说明](RELEASE_BUILD.md)、[功能逐项表](FEATURE_PARITY.md)、[版本对照](DEPENDENCY_VERSIONS.md)。
- [收口前完整历史快照](https://github.com/rileyaaa/FingMi-Xray/blob/9e219d213efa134bcc976bec01043972a7e752cd/docs/archive/TV598_TESTING_BEFORE_F44B_CLOSEOUT.md)保留逐轮成功、失败与测具修正；[4aa0完整27条](https://github.com/rileyaaa/FingMi-Xray/blob/9e219d213efa134bcc976bec01043972a7e752cd/tv/history/regression-4aa0-closed.json)、[14215历史](https://github.com/rileyaaa/FingMi-Xray/blob/9e219d213efa134bcc976bec01043972a7e752cd/docs/TESTING-14215-HISTORY.md)都不挪作新包通过。
- 候选阶段旧分支和手机输入保持不动、Freestyle暂停、未正式发版；之后用户授权独立release分支正式发版及保留560的仓库收口。手机与Freestyle边界保持。
