# 14215旧候选验收归档，不能算新4aa0通过

# TV 598 测试与交付状态

> 更新中：已发现并修正“输入网址”和“域名解析后地址”的限制不一致；同版本原生核心已重新编过，正在重打双版APK。下面14215的实测属于旧候选，不能算新包通过。公开依赖没有降版，Java调用代码保持逐字节一致；新原生库会有新校验值。

**当前新候选为14215，不是旧0940。** 普通直播换到坏来源时会提前丢掉旧地址的问题已改为验证成功才换；整包编译与host检查通过，新的32/64位测试包已下载并核对。同一对新包的普通整轮验收已核对26条通过：原22条，另补资料夹/筛选、播放按钮、网页遥控、节目回看各一条；原生Xray与外部/实机缺口仍保留，不称全功能稳定包。

## 当前候选身份

- 产品源码：`14215a25eda186ed9de44b018a9e2aa6288cff9e`；[构建52887307926](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52887307926) 成功；[host检查52887308041](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52887308041) 成功。
- artifact `18297887171`；ZIP 114717050字节；SHA-256 `16347dc724000dcec66e73d57d8347b1431211bc4c8a7361209a366e487fa76f`。
- 包名 `com.fongmi.android.tv.tv598test`，显示 **FongMi-Xray 598 Test**；598 / 5.9.8-tv-test，不覆盖旧正式版或其数据。
- 两版各15个原生库与0940逐字节相同，组件没有因本次修复降级。构建材料已在新分支保存，可校验还原，不依赖14天临时产物。
- 测试签名：`ca914c347243084b6392d2a80a3cec6fbcad892537d1d3f95ff0b51c136b5a3b`。与旧测试包签名不同；冲突时仅卸载以前的 **598 Test**，不要卸载旧正式版。

| APK | 字节数 | SHA-256 |
| --- | ---: | --- |
| FingMi-Xray-598-test-armeabi-v7a.apk | 109191464 | 50d7c568dc7952d8999e81a262f38727c4620e235df70e99adb2cba5d2cb3312 |
| FingMi-Xray-598-test-arm64-v8a.apk | 114983178 | 32ef1e21f6ede12a17366b0502c9cb1a87283a580389cd5253a7c73146416d1d |

## 新包整轮验收

26条已完整通过，包括追加的节目回看模板与实际回播，不拿原先节目表列表成功代替播放成功。

当前清单 `tv/history/regression-14215-closed.json`，每条只在取得实测收据、核对确切APK、完整结果与清理后才能改通过。新包从零计数，不借旧包结果。原22条包括：Android11/9播放、点播选集、直播换台、音轨、节目表、同名目录与慢回覆、空页重试、本机来源与备份、后台关闭、设置与QR窗口、待机恢复、壁纸、控制面板、字幕、短字幕续播、收藏历史、自然下一集、无名直播收藏、外部VIEW返回、坏直播来源保留、键盘。

另补资料夹双层返回、同值筛选别名、空列表后重新筛选恢复（已过），以及播放按钮新增、执行、重开、删除和网页遥控当前播放身份（均已通过）；直播换源也追加成功换源对照，不能只验证失败保留。

新包双ABI普通界面已完整通过四种坏来源保留、后来成功更换好来源、再遇503错误仍保留新选择；每一步重开后的实际频道请求、画面和进度都已核对。范围不扩展到原生插件或代理来源。新轮同样不使用产品内部测试后门，也不把静态/host检查当成Android成功。

<!-- HISTORICAL_14215_TABLE_START -->
| 14215同包普通验收 | 核对状态 | 实测记录 |
| --- | --- | --- |
| Android11双版普通格式播放 | 完整通过 | [52888125793](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125793) |
| Android9的32位普通格式播放 | 完整通过 | [52888125695](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125695) |
| 普通片库选集与顺倒序播放 | 完整通过 | [52888125701](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125701) |
| 直播导入与遥控换台 | 完整通过 | [52888125761](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125761) |
| 同名音轨区分、切换和重开 | 完整通过 | [52889728559](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52889728559) |
| 节目表精确行与同日重开 | 完整通过 | [52888125714](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125714) |
| 跨站同名、慢详情与搜索回覆 | 完整通过 | [52888125762](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125762) |
| 空页后正常按键重试 | 完整通过 | [52888125745](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125745) |
| 本机来源、权限与备份还原 | 完整通过 | [52888125859](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125859) |
| 关闭后台播放后暂停及返回 | 完整通过 | [52888125683](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125683) |
| 设置保存和二维码窗口关闭 | 完整通过 | [52888125737](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125737) |
| 待机后网络回覆与有限重试 | 完整通过 | [52888125760](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125760) |
| 动图、坏图保留、静态替换 | 完整通过 | [52888125869](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125869) |
| 倍速、字幕偏移和重设 | 完整通过 | [52888125650](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125650) |
| 字幕选择、关闭、恢复的实际画面 | 完整通过 | [52888125726](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125726) |
| 短字幕正常退出后续播出字 | 完整通过 | [52888125927](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125927) |
| 收藏与历史保存、取消、删除 | 完整通过 | [52888125686](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125686) |
| 第一集自然结束后正确下一集 | 完整通过 | [52888125807](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125807) |
| 无名直播分别收藏及冷启保留 | 完整通过 | [52888125653](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125653) |
| 外部正常调用与返回原进度 | 完整通过 | [52888125698](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125698) |
| 坏来源保留、好来源更换及再拒绝 | 完整通过 | [52888656596](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888656596) |
| 屏幕键盘编辑与英文/注音 | 完整通过 | [52888125704](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888125704) |
| 多层返回、同值筛选和空页恢复 | 完整通过 | [52888656621](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52888656621) |
| 播放按钮新增、执行、重开和删除 | 完整通过 | [52894133400](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52894133400) |
| 网页遥控与过期播放命令拒绝 | 完整通过 | [52895057379](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52895057379) |
| 节目回看模板、实际播放和返回直播 | 完整通过 | [52896667778](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52896667778) |

**本轮已核对 26/26 条完整收据。** 每条只覆盖表内说明，不是所有功能变体或海信实机通过。
<!-- HISTORICAL_14215_TABLE_END -->

播放按钮以正常菜单新增并保存精确指令，退出/重开后执行；实际进度与变动画面证明续播，再检查暂停和删除后的重开。网页遥控通过成品自带的公开接口控制实际播放，旧播放身份命令被拒绝且不能改变新片。两项均双ABI、EXO/MPV四组；没有改成内部调用或预先注入设置。它们不代表任意Lua、自动启动事件、手机网页显示或QR传送均通过。首两轮按钮/首轮遥控的失败记录保留于 `tv/history/`；测试读时钟改为实际播放器进度后重测，不拿只会偶尔更新的系统进度锚点当连续时钟，也未降低画面或进度要求。

追加节目回看已在32/64位与EXO/MPV四组完整通过：普通节目表点过去节目，服务器收到精确开始/结束/时长/UTC参数且原查询值保留，回播有实际变动画面和进度；点当前节目后回到原直播网址且继续真播放。只覆盖自制普通M3U/HTTP素材，不代表受保护STRM、代理来源、跨日期或真实供应商均过。

## 保留的旧证据与限制

旧0940有21条已核对通过，但另一个普通坏来源路径在双ABI失败，故不作最终包。旧清单保留于 `tv/history/regression-0940-closed.json`，21份完整收据在 `tv/evidence/0940/`，详情见[0940历史实测记录](archive/TV598_TESTING_PRE_14215.md)。不得删除失败、回填成通过或转借给本包。

MPV中途打开缺少字幕索引的MKV，先前开始且持续很久的一句可能漏掉；暂停切短字幕轨可能需要继续到下一句。双字幕、中文/自选字体和真实翻译服务未验收。

Google环境的失败继续保留：同一14215包在Android11双版、Android9的32位有效离线检查时工作进程失败，主画面存活，见 `tv/history/native-14215-current.json`。较新Google15/16也失败，独立原生x86对照是诊断，不混作原ARM通过。

**新增可用的64位对照：官方MuMu 6.8.24 / Android15，运行 [52903052276](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52903052276)。** 旧563采用的原64位核心与14215原64位核心均实际返回；之后同一个未改动14215原ARM64 TV包，从普通入口通过B02–B08：错误拒绝/取消不保存、有效离线检查、明确指纹确认、保存重开、错误指纹不覆盖、内建清单开关、清指纹保留规则、全部清除再重开。完整[收据](../tv/history/mumu-native-third.json)与本机独立64份DEX/4份原核心/原APK校验保留。安装前后已运行的Windows安全状态一致。

这不是代理联网、播放、测速或海信通过，也不是当年那套MuMu全环境。当前MuMu15不声明ARMv7支持，所以32位明确未过。按用户新方向继续优先查官方Android12/9较贴近电视的环境，不把15作为硬件代表；原Google失败不删除，26条普通同包验收也不改数。

手机真实扫码上传、USB、投放、第三方外部播放器/字幕/弹幕服务、合法明文光碟、硬解/HDR/杜比/直通、音画质量与长期稳定性保留未测，不能用普通MP4出画代替。

## 交付边界

[海信一步步清单](HISENSE_TV_CHECKLIST.md) 暂为草稿，最终以同一包验收结果更新。自订功能与重写决定见[FEATURE_PARITY](FEATURE_PARITY.md)，公开依赖按上游，无为省事降级；非公开播放器部件用可重建公开实现，不冒称全部原版等价。

旧分支只读、手机输入不改、Freestyle暂停，无Release/Tag/旧ZIP替换。测试片仅自制图形和固定测试音，不含歌曲或外部影视；Android9官方映像只在本项目授权CI临时使用，不入库、不分发。

## 563所采用旧核心与14215原生输入对照

[完整收据](../tv/history/native-old-current-exact.json)，CI [52893212319](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52893212319)。563只读构建脚本固定的v5.6.0-xray.5原包与14215原包，各自DEX及JNI保持原字节，以同一无权限诊断入口在同一API30转译映像调用。四份输入完整摘要、原DEX、JNI均再次对照实际下载核对。旧新32位均在原生调用发生SIGSEGV；旧新64位均SIGILL，五个libc/转译层位置与构建标识一致。都未返回原生版本调用，不记核心通过。

结合独立C程序的能力信息矛盾与同形转译崩溃，支持这是当前Google转译环境的共同兼容问题，而非只有新版才出现。但这不是原563全包、当年的MuMu或海信测试；也不证明所有新版逻辑正确或唯一根因已定。没有降级组件、混搭新旧调用代码或修改Go/映像来凑通过。

## 相容转译环境续查

见 [转译环境与替代验证](TV598_TRANSLATION_INVESTIGATION.md)。官方Android15/16完整映像对照和原生x86设置界面诊断均另列，不汇入26条原ARM成品通过，也不覆盖旧失败。
