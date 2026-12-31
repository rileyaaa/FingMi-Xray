# 寻找可用转译环境与替代验证

## 当前f44b与Android12L结论（2026-12-31）

- 官方MuMu6.8.24、Android12L SDK32、主ABI x86_64和libnb转译环境中，原f44b双版已完成原编辑器离线检查、保存、重开、清除及三种代表分享格式。[记录](../tv/history/mumu-android12-native-eighth.json)。uname报告aarch64不能当作物理ARM机器。
- 同一对APK在第32轮标准Windows2025上，两种位数×两种播放器四组实际通过两台自建代理播放→不匹配台直连→可见暂停/继续→正常返回首页，服务与实际Java工作线程停止也通过。四组全新无Xray直连对照同样完整通过。[最终完整收据](../tv/history/mumu-android12-native-seventeenth.json)。没有私人节点或互联网转发，没有产品私有方法调用或APK改装。
- 通用ADB媒体暂停键在八组都未生效；改为独立、无权限的测试工具发送正常成对遥控/可见按钮输入后，真实暂停和恢复已核对。不把两种入口混称通过。
- 两次初始启动及后来一次普通冷重启仍出现旧/新核心一起停在初始化、进程活着、无对应崩溃记录；一次普通重启后曾恢复，但不保证稳定修复。相同安装包和已读转译文件摘要不变。[第30轮](../tv/history/mumu-android12-native-fifteenth.json)、[第31轮失败](../tv/history/mumu-android12-native-sixteenth.json)。因此最终通过不能抹掉环境波动，也不保证任何海信或主机必过。
- Google9原生草稿不可用；Google11双版子进程在转译层失败，同环境旧563也未通过，主界面隔离。[Android9](../tv/history/native-f44b-android9.json)、[Android11](../tv/history/native-f44b-android11.json)、[旧新对照](../tv/history/native-f44b-old-current.json)。
- 当前生产源码在Linux x86/ARM64各完成12轮真实转发/停止和目的地/DNS对照，监听口关闭、线程和文件没有逐轮累积；不是Android长期无泄漏保证。[主机收据](../tv/history/native-f44b-owned-lifecycle.json)。
- 所有已观察Windows防护开关保持原状态；没有为了通过关闭安全功能、修改转译库或Go运行时、降低核心、启用Freestyle。官方映像/转译库不随包分发。

## 更早已经确认什么（保留历史，不挪算新包）

- 同一个Google Android11环境，563采用的原旧核心和14215新核心都无法完成原生调用。旧新64位在相同转译层位置停止；旧新32位也都失败。各自原配调用代码与核心逐字节保留，没把旧核心装进新产品。完整证据见 [旧新对照](../tv/history/native-old-current-exact.json)。
- 独立、不含Xray的小程序能加载普通C代码，但同一进程取得的两份CPU能力信息不同。按照原始能力信息执行相关指令，会重现同形转译崩溃。见 [能力对照](../tv/history/native-register-second.json)。这支持当前环境存在共同兼容问题，不是已经排除软件的一切问题。
- 用户以前在MuMu成功，不能被上述结果否定。未取得当年的准确MuMu版本、映像和安装包，也不把Google转译器当成所有模拟器。

## 历史探索路线（保留当时结论，当前结果以上段为准）

1. **换完整、官方提供的环境，产品不换。** 用官方Android15/API35第9版、Android16/API36第7版映像，分别跑相同的旧新原生输入，记录实际支持的位数、初始化结果和崩溃。未提供的32位支持直接记“不支持”，不算成功。记录任务：[52894529503](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52894529503)。Android15和16结果均已核对：旧新64位都失败，两份映像都不支持32位；这两条尝试未找到兼容结果。完整失败均保留。两份较新映像还把出错位置明确指向旧核心的CPU识别函数；新核心在对应位置是相同指令字节，见[地址对照](../tv/history/native-newer-instruction.json)。
2. **原生x86作为分离诊断。** 当前电视版的Java、界面、资源保持原字节，另用相同固定源码重建x86核心，并要求生成的Java绑定类完全匹配，再检查编辑、离线检查、保存、取消与清除。此诊断不运行媒体、不交付给用户，也不计作原ARM安装包或海信通过。记录任务：[52894383702](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52894383702)，首轮诊断包未能安装，失败保留；修正诊断打包存储方式后的 [第二轮52895291411](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52895291411) 已通过普通入口、错误拒绝/取消不保存、有效草稿离线检查、指纹取消/明确确认、保存后两次重开、错误指纹不覆盖、内建清单开关、清除指纹保留规则、全部清除再重开。完整收据见 [独立x86设置诊断](../tv/history/native-x86-draft-second.json)。本机另逐项核对1729个原非原生输入和13个绑定类摘要。仍不代表原ARM包、代理联网或海信通过。

3. **MuMu官方Windows版作为候选。** 云端Windows现有微软虚拟化接口已实际完成创建、设置和删除空测试分区，均成功；这只是可行性条件，不是MuMu或ARM核心通过。[云端收据](../tv/history/windows-emulator-whp.json)。因此不以隐藏的VT标志简单判定“云端不能用”。本项目临时CI使用官方版条款的额外授权已于12月31日确认。官方安装器签名有效，6.8.24已在临时云端CI正常安装，并出现设备窗口。安装只点击已检查且逐像素相同的初始安装按钮，没有点击试用订阅或其他弹窗。完整[安装观察收据](../tv/history/mumu-install-first.json)已保留，继续检查真正的Android连接和原核心，尚不宣称核心通过。不付费、不登录私人账号、不改安全设置、不分发它的映像或转译库。官方现行说明提及Hyper-V驱动，但不能用旧版关闭安全功能的教程套用当前环境。[MuMu官方说明](https://www.mumuplayer.com/help/win/vt-detection-issues.html)；[使用条款](https://www.mumuplayer.com/terms-of-use.html)。

## 较早的MuMu15/旧包64位结果（不挪算当前包）

[52903052276](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52903052276) 的完整[原始结果](../tv/history/mumu-native-third.json)已核验。官方6.8.24默认Android15实际启动并通过ADB确认；原旧/新64位核心均返回。之后未改动的14215原ARM64电视包，从普通界面完成B02–B08全部离线编辑/确认/保存/重开/清除。没有把旧核心装进新产品，也没有改变任何产品原生库。

此环境报x86_64主ABI、libnb.so转译桥；uname报aarch64只是厂商环境呈现，不能据此冒称真ARM硬件。ARMv7不在其支持列表中，未安装也不记通过。Windows安装前后VBS和杀毒等已观测状态一致；实时防护在CI原来就是关闭，未由本任务关闭。

当时计划下一步按用户偏好使用官方Android12/9；该计划现已推进到上段的Android12L结果。Android15这轮只保留为旧包相容对照，不代表当前包或海信；真实节点测速没有被离线成功替代。完整旧失败保留：一次工作流配置被拒、一次Windows来源字节核对被拒，都发生在核心测试前，不当成产品失败。

官方文档说明Google/Google Play部分x86映像提供ARM转译，但这只是能力说明，不承诺本项目核心必能运行。[官方设备定义说明](https://developer.android.com/reference/tools/gradle-api/9.1/com/android/build/api/dsl/ManagedVirtualDevice)

## 下载和授权边界

- 从Google SDK官方目录取完整映像，不从来路不明的仓库抽取Houdini/其他转译库塞进旧系统。
- 已核对新映像与当前Android11使用同一SDK许可文本。CI只使用已有许可状态，不替用户同意新条款；如安装器要求额外同意就停止该项，其他任务继续。
- 映像只在本项目临时CI中用于开发调试，不提交仓库或随安装包发给用户。官方对ARM转译有使用范围说明。[官方ARM转译说明](https://android-developers.googleblog.com/2020/03/run-arm-apps-on-android-emulator.html)
- 不修改Go运行时或安全算法来凑通过，不降低组件版本，不启用Freestyle，也不访问用户设备。

## 何时才能说找到兼容环境

只有原核心初始化实际返回，才继续在该环境安装未改动的正式候选测试包，实跑离线检查和保存等用户入口。单独诊断成功还不是应用整链成功。若某环境仍失败，保留结果，不能以“模拟器能开机”或“架构列表包含ARM”当作项目通过。

## 其他现成云端架构路线

没有把“换成ARM云端主机”当作已经可运行Android。Google的现行问题追踪说明支持ARM64模拟器的ARM宿主为Apple Silicon macOS，Linux/Windows ARM宿主尚不在该支持范围；GitHub现行托管macOS资料则明确其嵌套虚拟化限制。这两项是文档核对，不是本项目实际设备测试，也不是要求用户购买机器。[Google官方问题追踪](https://issuetracker.google.com/issues/386749845)；[GitHub托管运行器说明](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)。优先继续已有Windows路线，不擅自开付费机器、租设备或安装非官方转译库。

另查标准Windows ARM运行器：现有WHP接口返回未提供可用虚拟化能力，未创建测试分区；没有安装软件或改动功能开关。这仅记录现有状态，不把它夸大成所有ARM云端均不可用。[ARM主机只读收据](../tv/history/windows-emulator-arm-preflight.json)。
