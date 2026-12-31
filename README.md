# FingMi-Xray · Android TV 5.9.8

基于 [FongMi/TV](https://github.com/FongMi/TV) 官方 5.9.8 公开源码重新构建的电视版，电视端显示 **FongMi-Xray**。本项目只维护 Leanback 的 64 位和 32 位 APK，不维护或发布手机版。

## 下载与安装

- 最新正式版：[v5.9.8-xray.1](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.8-xray.1)（Android 7.0 / API 24 及以上）。
- 64 位：[arm64-v8a APK](https://github.com/rileyaaa/FingMi-Xray/releases/download/v5.9.8-xray.1/FongMi-Xray-TV-v5.9.8-xray.1-arm64-v8a.apk)
- 32 位：[armeabi-v7a APK](https://github.com/rileyaaa/FingMi-Xray/releases/download/v5.9.8-xray.1/FongMi-Xray-TV-v5.9.8-xray.1-armeabi-v7a.apk)
- 保底旧版：[v5.6.0-xray.5](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.6.0-xray.5)。

两个新 APK 只安装一个。不确定位数先试 64 位，不支持再试 32 位。**首次从旧 560/563 换到这次正式版不能直接覆盖安装，签名不同。先在旧版备份重要来源与设置并确认备份可用，再自行卸载旧版安装新版。** 新正式版包名仍是 `com.fongmi.android.tv`，版本号 `598001`；未来采用同一套仓库 Secrets 的正式包才可在版本及设备条件满足时覆盖更新。

如需实机核对，直接照 [海信电视检查清单](docs/HISENSE_TV_CHECKLIST.md) 操作。涉及配置、节点或二维码时，不要把私人内容贴到公开反馈。

## 主要功能

- **按播放会话使用 Xray**：默认直连；在「设置 → Xray」录入分享链接，先离线检查、再明确存储；在点播/直播控制列手动切换当前播放。无 VPN，不代理整个电视、其他应用或普通首页接口。
- **直播自动规则**：可按自订分组或台名匹配（支持中英文逗号、换行和 `*`），可选择内建港澳台别名清单，默认关闭；手动关闭只覆盖当前频道，换台重新判断。回看和普通点播不自动套用直播规则。
- **安全和资源收口**：节点保存与验证分离，异常不覆盖有效设置；自签节点先核对证书指纹。切换播放、取消旧请求、离开页面和不命中规则时收口当前会话的网络资源。普通本地资源保持本地；远程请求不得偷偷回直连。
- **电视待机网络恢复**：独立于 Xray；首页唤醒/回前景后按实际网络结果有限重试，处理失效连接和来源，不常驻保活。
- **普通观看体验**：跟随上游的点播、直播、收藏、历史、搜索、节目表、字幕、倍速等入口；保留我方三代中新增的播放归属、同名音轨和字幕、分集恢复、来源保存与备份、壁纸、屏幕键盘、外部调用及投放等改进。逐项范围与结果见 [功能盘点](docs/FEATURE_PARITY.md)。

项目不提供媒体内容、代理账号或节点。请使用自己有权访问的来源。网络与内容服务本身的地区、认证、延迟及稳定性会影响实际播放效果。

## 组件和已知差异

Xray-core 固定 **26.11.9**。普通依赖按 5.9.8 上游基线，没有为了搬回旧扩展而降级。播放器部分上游私有成品未公开，采用固定源码的公开 Media3 1.11.1 与可重建 MPV 0.41.0 / FFmpeg 8.1.4 等替代实现，详见 [版本对照](docs/DEPENDENCY_VERSIONS.md)。

本版不保留首次看到证书即自动信任、跨网站转送自定义认证资料以及当前播放器后端不支持的直出/插帧等旧做法。MPV 自动检查音频直通能力，必要时普通解码；特殊分段/受控来源可能交 EXO。不是所有真实节点、外部服务、硬件音画、光碟菜单、USB 或长期内存都已验证。[测试与限制](docs/TESTING.md) 有精确范围；云端转译实测不等于海信真机通过。

## 源码及维护

- `app/`、`catvod/`、`gradle/`：原上游与手机输入保持原字节，TV 构建在独立临时目录进行。
- `tv/overrides/`：TV 自订实现及兼容层；`resources/tv598/`：固定可重建组件、来源/版本及独立测试基线。
- `scripts/tv598/`：正式构建与必要测试工具；`.github/workflows/tv-ci.yml`：统一的主机、原生和 Android 验证；`.github/workflows/tv-release.yml`：独立正式签名、实际验证、发布及下载核对。
- `docs/`：当前正式说明，不使用历史 CI 的绿色状态冒充新包实际通过。[构建与签名说明](docs/RELEASE_BUILD.md) 保留重建步骤、来源和公开签名证书；密钥只存在仓库 Secrets，不进代码或安装资料。

历史 560 是 563 模块化恢复的黄金参考，继而经过 590 和 593 适配至 598。不同世代的实现取舍见 [FEATURE_PARITY.md](docs/FEATURE_PARITY.md)，不是将旧上游已移除的代码无条件搬回。

[上游项目及授权](https://github.com/FongMi/TV) · [本项目授权](LICENSE.md)
