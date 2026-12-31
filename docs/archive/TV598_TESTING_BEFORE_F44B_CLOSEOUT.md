# 历史快照：f44b收口前

下文是当时记录，不是当前状态。最新结果见[当前验收](../TESTING.md)。

# TV 598 测试与交付状态

## 当前新包：f44b60f，正在重新整轮验收

- 32/64位新安装包已经完整编成、签名并核对。分享链接修正和音频输出能力判断都已编入；[精确包记录](../../tv/history/package-f44b-verified.json)。**旧4aa0的27条通过收据只保留作历史，不挪算为新包通过。**
- 分享链接修正后，19组新格式、26组拒绝输入及原44组样例全部通过[离线实跑](../../tv/history/share-format-third.json)。覆盖v2rayN字段与小火箭旧式VMess形状；不是当前iPhone真实导出或真实节点连线通过。
- **新包光碟播放四组已实际通过**：32/64位、EXO/MPV，在原入口完成出画、进度、暂停、继续和退出。MPV设置仍为默认“音频直通：开启”，测试未手动关闭，自动普通解码回退有效。[本轮完整收据](../../tv/history/optical-f44b-default.json)。只覆盖自己制作的无加密AC3单标题光碟，不代表实体音响、所有光碟或完整菜单。旧包手动关掉才通过的[对照](../../tv/history/optical-4aa0-sixth.json)仍保留。
- **MuMu Android12已有上一对4aa0原包的32/64位完整离线设置通过**：检查、明示保存、重开读回、错误不覆盖、清除均过；这是原TV界面，不是空壳初始化。随后代理播放还未开始，测具读中文源文件的编码出错，已修测具。最新f44b正在重新跑，并加三组代表性分享格式与自建节点代理播放。[上一包完整记录](../../tv/history/mumu-android12-native-fifth.json)。独立空壳初始化的不稳定仍保留，不冒充新包已通过。
- 组件版本对照见[DEPENDENCY_VERSIONS](../DEPENDENCY_VERSIONS.md)。Xray-core是**26.11.9**，没有抢先升26.12.22；其余14个原生库每版均与4aa0逐字节相同。
- 海信实际测试由用户自行完成，**不是本代理交付缺口或完成条件**。本代理负责可测包、云端可行验收、真实限制和照着点的清单。

## 当前候选身份

- 产品源码：`f44b60fbdaa4b97630d390d01bfa4e2646b2f1ad`；[构建52924217209](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924217209)成功。
- artifact `18311759133`；ZIP114737610字节；SHA-256 `66c52b0257acadfed91aaa11071c5d3f39c2ba12b235d7588d2ea090872f37ea`。
- 包名 `com.fongmi.android.tv.tv598test`，显示 **FongMi-Xray 598 Test**，598 / 5.9.8-tv-test。与旧正式版、手机版数据分开。
- 每版15个原生库，14个与4aa0完全相同，只重编已审查的当前分享解析桥接库。核心仍26.11.9；没有改密码算法、降低组件版本或放宽证书验证来迁就测试环境。
- 新临时测试签名：`74c1e0c350f063025d765bcf16af8740e05a289834a7e62976aa0249ac2a09b8`。若与旧598 Test签名冲突，仅处理旧测试版；卸载它会清除该测试版数据，不动旧正式版。

| APK | 字节数 | SHA-256 |
| --- | ---: | --- |
| FingMi-Xray-598-test-arm64-v8a.apk | 114999562 | 4fefa9958729986a39c61851d44ff5906d13a4f2915df337fd9e3049fee46f80 |
| FingMi-Xray-598-test-armeabi-v7a.apk | 109207848 | d86eb1fee6c1257466622e29fc22c1f87ccba7ec4281f1289cc4d8f57c52128a |

## 新包整轮验收

原4aa0的27条完整收据在[旧包归档](../../tv/history/regression-4aa0-closed.json)。新包每条都需实际请求、画面/进度、清理及精确安装包身份，不能只看CI绿色或代码静态检查。

<!-- CURRENT_PAIR_TABLE_START -->
| f44b60f同包验收 | 核对状态 | 本轮运行 |
| --- | --- | --- |
| Android11双版普通格式播放 | 待本轮收据核验 | [52924906006](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906006) |
| Android9的32位普通格式播放 | 完整收据核对通过 | [52924906069](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906069) |
| 普通片库选集与顺倒序播放 | 待本轮收据核验 | [52924905991](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924905991) |
| 直播导入与遥控换台 | 待本轮收据核验 | [52924906136](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906136) |
| 同名音轨区分、切换和重开 | 完整收据核对通过 | [52924906238](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906238) |
| 节目表精确行与同日重开 | 待本轮收据核验 | [52924906178](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906178) |
| 跨站同名、慢详情与搜索回覆 | 完整收据核对通过 | [52924906051](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906051) |
| 空页后正常按键重试 | 完整收据核对通过 | [52924906143](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906143) |
| 本机来源、权限与备份还原 | 完整收据核对通过 | [52924906057](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906057) |
| 关闭后台播放后暂停及返回 | 待本轮收据核验 | [52924906066](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906066) |
| 设置保存和二维码窗口关闭 | 待本轮收据核验 | [52924906032](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906032) |
| 待机后网络回覆与有限重试 | 待本轮收据核验 | [52924906306](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906306) |
| 动图、坏图保留、静态替换 | 完整收据核对通过 | [52924906149](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906149) |
| 倍速、字幕偏移和重设 | 待本轮收据核验 | [52924906045](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906045) |
| 字幕选择、关闭、恢复的实际画面 | 待本轮收据核验 | [52924906076](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906076) |
| 短字幕正常退出后续播出字 | 待本轮收据核验 | [52924906203](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906203) |
| 收藏与历史保存、取消、删除 | 完整收据核对通过 | [52924906021](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906021) |
| 第一集自然结束后正确下一集 | 待本轮收据核验 | [52924906005](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906005) |
| 无名直播分别收藏及冷启保留 | 完整收据核对通过 | [52924906154](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906154) |
| 外部正常调用与返回原进度 | 待本轮收据核验 | [52924906129](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906129) |
| 坏来源保留、好来源更换及再拒绝 | 待本轮收据核验 | [52924906036](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906036) |
| 屏幕键盘编辑与英文/注音 | 待本轮收据核验 | [52924906052](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906052) |
| 多层返回、同值筛选和空页恢复 | 待本轮收据核验 | [52924906105](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906105) |
| 播放按钮新增、执行、重开和删除 | 待本轮收据核验 | [52924906043](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906043) |
| 网页遥控与过期播放命令拒绝 | 待本轮收据核验 | [52924906086](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906086) |
| 节目回看模板、实际播放和返回直播 | 待本轮收据核验 | [52924906065](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906065) |
| 隔离环境普通投放协议及原投放画面 | 完整收据核对通过 | [52924906071](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52924906071) |

不是旧包通过自动延续；只有下载并核对本轮完整收据后才改为通过。
<!-- CURRENT_PAIR_TABLE_END -->

## 当前生产核心的主机转发与停止检查

生产源码在原生Linux x86与ARM64分别完成15个目的地对照、错误本地密码拒绝、2个受控DNS答案，以及12轮真实转发/停止（各36次成功请求）。每轮HTTP/SOCKS监听口都关闭，文件描述符与执行线程没有逐轮累积；记录的堆内存约2.7–3.4MiB波动，测试没有额外强制回收。[完整收据](../../tv/history/native-f44b-owned-lifecycle.json)。这是短时间主机实测，不是Android/JNI、真实公网节点或长期没有内存泄漏的保证。

## 旧4aa0及更早证据（不算新f44b通过）

### Xray与环境边界

- 新4aa0包在Google Android9/11已安装并通过首页、返回、后台恢复、唤醒和设置入口；Xray原生初始化仍失败。相同Google环境的563线旧核心与当前核心也都失败，不把工作流成功收集失败算成核心通过。见[当前原包记录](../../tv/history/native-4aa0-current.json)和[旧新同环境对照](../../tv/history/native-4aa0-old-current.json)。
- 隔离自建临时节点已在Windows主机通过正确连接、错误身份和保留地址拒绝；[节点自检](../../tv/history/mumu-fixture-third.json)不是Android代理播放通过。
- Google Android11/9的旧失败完整保留；旧14215在当前官方MuMu15的原旧/新64位核心均返回，未改动的原64位TV包完成离线检查、明确保存、重开和清除。那不是本4aa0包的结果，也不是实际代理联网或海信通过。
- 按用户偏好优先Android12；已取得官方安装命令；首轮在关闭默认设备后执行安装，被拒绝为“player not running”，没有实际开始下载，不能说Android12不兼容。第二轮保留默认设备作安装助手仍被同样拒绝，已保留[记录](../../tv/history/mumu-android12-install-second.json)；继续按实际官方新建设备视窗查看Android12入口，未擅自确认新条款，也未将未安装当成不相容。没有关闭Windows安全功能，也没有接受会员试用、收费或未知条款。
- 补充真实主机运行：[同版本生产核心源码](../../tv/history/native-loopback-first.json)在Linux普通主机及ARM64主机各通过15个地址对照和错误本地密码拒绝。两个合成公网地址确实收到自产内容，13个保留地址被产品核心拒绝，且独立对照证明不是测试服务器恰好不通。全部封闭在本地网络；后续[同源码DNS实测](../../tv/history/native-loopback-dns.json)也在两个主机各完成：解析请求确实经过所选自建节点，合成公网回答能收到内容、私网回答会被拒绝。这里使用受控TCP后备解析服务，并未关闭HTTPS验证；这仍不是Android/JNI、公共解析服务或电视通过。
- 官方Google Android12/12L旧新同环境对照已另行推进；两轮在映像版本核对时停止，没有运行核心。直接读取官方完整映像的元数据后确认：下载包版本14/8与内部属性12/4本来不同，并非CI预装过旧；现分开核对两者，完整映像身份和授权限制不放宽。随后[两套官方12/12L实际对照](../../tv/history/google-android12-native.json)完成：旧、新64位核心都在相同原生入口中断，两套映像均不提供32位ARM；并非新包独有故障。MuMu官方12正常建立入口已真正启动下载，继续等安装和原包验证，不以下载开始冒充通过。标准Linux ARM主机实际没有KVM，不能直接运行需要该加速的Android虚拟机，不能据此说所有ARM环境不可用。
- 原生初始化、32位相容、真正代理播放、一次连接测试、规则整链及物理差异仍单独验证。测试服务器只用本任务的合成节点和自产视频，不用私人节点，不把旧核心换进新包。

## 仍须诚实保留的外部/实机项目

手机真正扫码提交（二维码窗口保持系统防截图保护，未为云端扫码而取消该保护）、投放与USB、真实外部播放器、真实字幕/翻译/弹幕服务、合法明文光碟、中文自选字体、硬解/HDR/音响直通及长期稳定性仍未完成实机验证。MPV对部分缺索引的超长字幕，以及暂停时重选字幕的限制继续保留。普通视频成功不能替代这些项目。

最终交海信时按[一步步清单](../HISENSE_TV_CHECKLIST.md)；当前清单是待测步骤，不表示实际电视已通过。Freestyle仍暂停，旧分支只读，没发Release/Tag或更换旧ZIP。本轮4aa0附源码候选归档已生成并独立核对：[Actions52911216217](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52911216217)，artifact18307572696，333495329字节，SHA-256 `8016bd005219c23dd63a01891f56726c3ffb8bf6548ce7527e9a897c8dc18c73`。其中两个原APK未改动，2773份源码文件逐份匹配4aa0 Git对象；文档为4356c54，明确保留原生/实机缺口，不是全目标完成。旧14215归档仍只作历史。

## 保留的旧证据

- [14215完整验收说明](../TESTING-14215-HISTORY.md)、[26条同包收据清单](../../tv/history/regression-14215-closed.json)。
- 更早失败、对照、原生初始化和组件来源记录保留于`tv/history/`和[转译环境调查](../TV598_TRANSLATION_INVESTIGATION.md)。
- [功能对应表](../FEATURE_PARITY.md)、[组件来源和版本](../TV598-BUILD-INPUTS.md)、[大白话交付说明](../TV598_HANDOFF.md)。

## 同一4aa0包：明文光碟补验与普通投放准备

- 驱动15fb87f、run52914361209、artifact18309820029（SHA256 `1ffd67640c87aabec9f4b564989b79cacd4f51ff98cdff535773d3e81943da2e`）已完整下载、核对大小和ZIP校验。使用FFmpeg测试图/固定音调自己制作60秒未加密M2TS并包为最小UDF单标题，没有下载电影、音乐或受保护光碟。
- 两版原包都从普通外部VIEW进入、真实分段读取ISO并播放。MPV两版的变动画面、进度、暂停/恢复/退出通过；EXO两版确有变动画面和前进时间，但`MEDIA_PAUSE`失败，不能算整项通过。历史见`tv/history/optical-4aa0-first.json`。后续只添加普通控制与现场状态诊断，尚未修改产品或抹掉失败。
- 这个最小用例不代表DVD、多个标题、章节、完整蓝光菜单、BD-J、加密光碟或代理光碟。普通26条验收的通过也不覆盖此次新发现的EXO光碟暂停缺口。
- 普通DLNA投放首轮run52915207883停在测试辅助客户端的SDK目录识别：把`ext12`当成API数字，未到Android产品测试。修正仅选已安装的标准数字平台，仍用同一4aa0包继续真实SSDP/SOAP和原CastActivity；不是用测试程序替代产品入口。首轮证据`tv/history/dlna-4aa0-first.json`保留。

## MuMu12全流程第一次：主机启动失败，非Android12产品失败

run52914078231的artifact18309607134已核对（6298668字节，SHA256 `5ac3544074fe6c82cb78ca9be43e35468daa1a05c7709cbbccab773f61844cdb`）。这次全新默认15助手报告`VERR_NEM_VM_CREATE_FAILED`，未启动Android；UI显示Startup failed，Repair没有点击。测试驱动又把已有ADB工具错误地绑定到默认设备必须就绪，故12入口尚未开始就报`OFFICIAL_INCLUDED_TOOLS_MISSING`。这不是官方工具实际缺档，也不是12/Xray测试失败。

已将“核对工具确实存在”与“默认15是否启动”分开，继续原授权范围的独立12安装；真正产品测试仍必须先取得唯一、启动完成的Android12设备。Windows防护、VBS未因任务关闭，原失败保存在`tv/history/mumu-android12-full-first.json`，也不覆盖上一轮实际看到12下载开始的记录。

## 最新补充：普通投放四组通过，MuMu12已真正启动

- **DLNA：** run52917103342、artifact18309204937，3463858字节，SHA256 `9341badb9d89c6c111e0f46eea8330d96c22f0d637a9a92fe7a27fbd70de186a`。下载/ZIP完整性与两个APK身份逐项匹配当前4aa0；双ABI×EXO/MPV均通过真实SSDP发现、SOAP进入原CastActivity、变动画面/进度、暂停/位置回报/跳转、音量静音、播放时音量键40→33读回、同网址重选、不同内容替换和停止正常返回。完整收据[dlna-ui](../../tv/evidence/4aa0ff4/dlna-ui.json)，历史失败不删除。先前暂停时按键未改变音乐音量，不能直接说成产品音量回报坏了；实体TV暂停按键、手机LAN发现和LastChange事件仍未验。
- **光碟定位：** 原AAC/M2TS测试中EXO两版的系统记录均为`Media button session is null`；普通遥控中键和网页暂停都实际停住，见[第二轮](../../tv/history/optical-4aa0-second.json)。当地同参数FFmpeg复现提示AAC被放成private stream0x06，但当地工具版本不同，不冒充CI字节复现。另建AC3对照，第三轮先停在测试元数据误判（fourcc不是PMT类型），已分别核对`AC-3`注册值及PMT0x81，未动产品。
- **MuMu12：** run52915752432已真正启动官方Android12L（SDK32），原默认15助手已关，两种ARM ABI均提供；旧563线和当前4aa0四组原配DEX/JNI均只到`SEQ_ENTER`，30秒内未返回且没有属于它们的tombstone。正确地阻止后续原包代理验收，不把CI成功收集记录当核心通过，也不在没有证据时断言崩溃。[完整记录](../../tv/history/mumu-android12-native-first.json)。下一轮观察更长并仅收集自有诊断进程状态，Windows安全设置不变。

## MuMu12核心已返回，原包入口继续查证

最新[52917754511](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52917754511)在官方Android12L（SDK32）上，563线旧核心与本4aa0核心、32/64位四组均完整返回初始化、绑定与原生调用。artifact18310712094，8215909字节，SHA256 `5a980812a821ab2d669f29bb59dfbe2e1cc7dfd4d4306c97c0969fa7b58a86d5`；下载/ZIP检查完成，当前29份原DEX与原生库又独立对上4aa0成品。证据见[完整收据](../../tv/history/mumu-android12-native-second.json)。

原4aa0两个TV安装包也安装成功，但后续ADB命令失败，尚未记录普通首页/设置或离线草稿成功。该轮未保存具体失败命令，不猜是产品崩溃；下一轮只补上自身测试命令与阶段日志，产品不变。原30秒未返回记录保留，不推断延长等待就是成功原因。默认15助手已停，未改变安全设置，代理实播仍待验。

光碟另有[第四轮](../../tv/history/optical-4aa0-fourth.json)：使用标准AC3音讯时EXO双版出画/进度/专用暂停键/继续/退出都通过，证实前AAC样本的媒体键问题不能泛称EXO不能暂停。但MPV双版在这份AC3光碟上起播超时，保留失败，继续比较相同自产媒体的直接M2TS/TS入口；原AAC光碟MPV通过不能替代这次失败。
