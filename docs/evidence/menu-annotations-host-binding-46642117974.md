# FingMi-36：菜单注解严格采纳与共享宿主状态绑定

日期：2026-12-01。基线 `983bb3929e0126002df6fd6d5c0fa3577e835a33`，仅 `dev/fingmi-5.9-clean`。本批没有修改 `.ac-trigger`，没有触发 Actions；本记录不是新 CI 回执，不取代 `ci/last-run-summary.md`。

## 已有真实证据

Run `46642117974` / candidate `142623681979` failure，receipt `142649746494` success。回执提交 `983bb3929e0126002df6fd6d5c0fa3577e835a33` 的直接父及正文 Trigger 都是 `8aea899436d5dd024dccb40461fab66d26604a41`。

原 candidate 日志 L8388/L8412/L8426：`lib-common-menu` 在实际 `:lib-common:assembleRelease` 后，唯一非 class 差异为 `annotations.zip`，严格负载门拒绝并回滚。前后 SHA-256：

- before：`14233a3ca848ee82e44876a37fe93fcbdab5ffafac034d8dba70b785119e7458`
- after：`c8b588614003a73bcc53b5bb83f728c6533ae4fb945aa5f8147e192653a8f51d`

L8430–8643 的 Leanback/Mobile release Javac 均实际执行，L8506/L8643 各报告 26 errors。菜单采用未通过，后续 HDMV transport 采用未运行；没有宿主 APK。当前仍以这两个 26 为最后实际结果，不按预计修复数扣减。

## 普通模块实现

### 1. 注解采纳：固定输入、逐成员、源码推导

新增 `migration/mpv-disc-menu-state/annotations.py`，接入现有 `adopt-mpv-disc-menu-state.py` 的 `lib-common` 实际采用阶段。固定输入是原 `Player.java` blob `68cef5bf4661a43a1b3a710294d674c56c98b61a` 与既有 `common-rows.json` 投影结果 `7279c0929b484ddbdba277c96563d989e3f050f6`。既有产品投影新增 `EVENT_DISC_MENU_STATE_CHANGED = 33`，并把 `Player.Event` 的 33 个既有值扩为 34 个；本批没有删除该 typedef 或注解。

新验证器从原 XML 和固定源码的事件枚举构造期望变化，不把候选 inventory 直接当作期望值。它要求两份嵌套 ZIP 恰好匹配真实失败日志中的摘要，并与实际 AAR snapshot 绑定；严格检查 ZIP 成员、大小、路径、类型、重复项和 XML 结构；所有原包和所有原注解保留。仅允许 `Player.Events.contains`、`containsAny` 参数和 `get` 返回值的三处 `IntDef` 列表追加上述新事件。其他 XML 字节、其他嵌套成员负载必须原样不变。

验证后，由原 snapshot 和独立固定的 after 摘要构成唯一期望 payload；仍调用原 `adopt-audio-source-port.py` 的 `delta`，不修改该共享门，不删除 payload 项、不忽略 `annotations.zip`、不允许候选自证其他变化。前后 AAR 原始摘要日志、独立 class family 重编、其他类/原生/资源检查和失败回滚全部保留。代码不改写 AAR，不关闭注解提取，不用旧 ZIP 覆盖新注解。

**证据限度：本批没有取得上一 runner 的完整嵌套 ZIP/XML，也没有执行新的 AGP 构建。真实成员名及两个摘要已证；三处 XML 的精确变更是固定源码推导的待验证契约，不宣称已读到真实 XML 或实际采纳已经通过。实际输出若不符合此精确契约仍然失败，不能据此新增忽略规则。**

### 2. Leanback/Mobile 共享宿主菜单状态同步

新增 `migration/mpv-disc-menu-state/host-binding.py`，在现有真实 `PlaybackActivity` 菜单投影之后执行，以投影后全文 blob `6aaa2cbbd4ebc0a98857c6c1d527b718e07d51e8` 和唯一编辑锚点约束。

修复首次注册监听器不发布当前状态、同 player 恢复绑定直接返回留下旧状态的问题。首次绑定和同实例重新绑定均读取当前状态；拒绝 null/失效 owner；读取前、读取后、发布后检查 player/listener 所有权，防止 getter 或 UI 回调重入后把旧源状态或播放结束更新写入新会话；原解除绑定先清所有权再移除监听器的顺序保留。该代码由两 flavor 共用的实际宿主入口消费，不是另建播放器或替代受保护接口。

## 本地实际验证

命令：

```sh
python3 -m py_compile migration/mpv-disc-menu-state/annotations.py migration/mpv-disc-menu-state/host-binding.py migration/adopt-mpv-disc-menu-state.py tests/test_menu_annotation_adoption.py
python3 tests/test_menu_annotation_adoption.py
```

Python 语法检查通过。ZIP/XML 合成样例 3 个正向检查、18 个负控通过：旧值缺失、新值错误、其他注解或包修改、消费者缺失、额外/重复/越界 ZIP 项、DTD、重复源码及未核定源码均拒绝。

从固定 `host-row.json` 提取实际共享宿主绑定方法，以真实 `DiscMenuState.java` 配合显式 JVM 测试替身编译运行：30 项断言通过；旧实现、缺初次同步、缺重新绑定同步、缺读取后 owner 检查四组对照均拒绝；二次应用和重复编辑锚点两负控拒绝。使用 `javac --release 8 -Xlint:all,-options -Werror`，每次编译 30 秒、运行 15 秒上限。

原始终端输出见同目录 `menu-annotations-host-binding-local.txt`，SHA-256 `681f94fb7eaa074fa26b0677e8e26ce06a307b82c8161e9312bda13e09ce6751`。测试文件 Git blob `d7f8df9cd806a52448794ec295fa668151d7ad48`。

这些是本地 ZIP/XML 和提取方法的 JVM 回归，不是实际 Android API、整个 Activity、两个完整宿主 Javac、真实 AAR、NDK/双 ABI、GPU、设备或 APK 证据。未执行项均 NOT_RUN。

## 精确身份同步与不变边界

生产入口新增两个 helper pin；更新 full-candidate 的菜单 helper pin、native producer 的菜单/full pin、native consumer 的 full pin，以及既有 transport / build-libraries 的传递摘要。除菜单采用和共享宿主状态绑定外，这些上层脚本只允许摘要替换，不变更构建门、调度、预算、下载策略或验收范围。

核心 blob：annotations `b90a88bc0dba0ecb3f44906d733857d64604e17a`；host-binding `d2bad9149d44c5497b0b77d26c05cb292e5d9e46`；adoption `211a93ce485ab3a44e840ee97b120dd64a140d5c`；full `d1a55b056e7f50d885b10d49904fb74ae4a89c29`。

main、冻结 YAML、Xray 实现与固定资产、签名、Tag、Release、Portable、`.ac-trigger` 不变；不新建分支、不发 CI、不变更回执。新测试只提供可复核的本地执行入口，不改冻结工作流。

## 剩余真实硬阻塞与构建判断

1. 菜单 common/mpv/ui 的实际同跑 AAR 采用仍需真实验证。本次 common 合成验证不能证明 mpv/ui 后续采用或完整宿主成功；`DiscMenuController` / `DiscMenuState` 的历史缺符号不能提前算消除。
2. 普通未加密 ISO 的 `androidx.media3.exoplayer.iso` / `IsoNavigationPlayerController` 等宿主接线仍未闭合。已存在的 HDMV transport 不自动等于完整控制器与真实 route；本批没有添加空壳、删调用或修改播放器选择来掩盖它。
3. 四条保护相关诊断独立保留：`CmgConfiguration`、`MpvDrmSupport`、`LocalClearKeyLicense` 两处。未实现、复制或修改这些接口及 DRM、授权密钥、受保护光盘访问、BD-J/AACS 或规避内容保护逻辑。
4. ARM64/ARMv7 宿主 APK、最终 APK ABI/ELF/16 KiB、安装/更新与设备行为仍未验。

结论：本批是可审查、可复跑的普通模块代码交付，不是完整构建通过。不具备宣告全量 APK 闭合的条件；本批不得触发 CI。后续只有在另获执行授权后，才可用原真实入口检验精确注解契约和宿主结果，不能把上述局部绿代替完整构建或保护接口缺失。
