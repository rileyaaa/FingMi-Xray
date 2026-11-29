# FingMi-Xray 5.9.0 clean development

本分支从冻结维护历史 `f03faa5d6e5abb1be87f66eab7e406094790457f` 建立。旧开发分支 `572fb8ecbb8ecd3382c358ebd02691ba633bfadb` 只读参考，不合并其历史或整棵源码。

**当前是自有模块的干净迁移起点，不是可构建的 5.9.0 产品。** 本提交只保留 Xray、TV 待机恢复、必要回归及来源锁。实际产品底树必须完整导入 FongMi/TV 固定 `d3a0b84b24cf6628d72a4dbc2be453875b005536`，不得用 5.6.3 源码更改版本号替代。旧 app、签名目录及所有旧 Actions 入口不进入本分支当前树。

- [固定上游及迁移身份](UPSTREAM.lock.json)
- [5.9.0 依赖与验收记录](docs/DEPENDENCIES_5_9.md)

最终验收：arm64-v8a 与 armeabi-v7a 可安装、兼容更新的 APK；保留上游媒体能力、现有 Xray 导入/分享/播放/直播自动规则、待机网络恢复；正式稳定 Xray Core 与旧链接相容。编译、合成测试与设备实际行为分别记录。不得绕过依赖来源、许可证、签名或此前明确停止的边界；不自动发布，不修改 main、tag 或既有发布。

沿用原 01 文件路径作为唯一 Actions 验收入口：保留手动 workflow_dispatch，仅新分支 `.ac-trigger` 的 push 可自动触发；构建只读，隔离回执只写 `ci/last-run-summary.md`。#46223481613 已证 marker push 与脱敏回执、真实恢复/catvod library 构建和恢复 JUnit 2/2；Catvod 定向 JUnit 被 Maven 429 阻断、Node 双 ABI 替代工具链诊断 AAR 已过但精确工具链未过。已提交 Catvod 隔离依赖修订，真实执行待验；Xray 宿主和 #114 精确来源重放已独立核对，合并计划尚未落地。没有远端产品源码导入、完整 APK、签名、上传或发布；保留黄金版配套 Xray bindings/JNI、完整媒体及原有安全/功能门槛；详情见依赖记录。
