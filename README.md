# FingMi-Xray 5.9.0 clean development

本分支从冻结维护历史 `f03faa5d6e5abb1be87f66eab7e406094790457f` 建立。旧开发分支 `572fb8ecbb8ecd3382c358ebd02691ba633bfadb` 只读参考，不合并其历史或整棵源码。

**当前是自有模块的干净迁移起点，不是可构建的 5.9.0 产品。** 本提交只保留 Xray、TV 待机恢复、必要回归及来源锁。实际产品底树必须完整导入 FongMi/TV 固定 `d3a0b84b24cf6628d72a4dbc2be453875b005536`，不得用 5.6.3 源码更改版本号替代。旧 app、签名目录及所有旧 Actions 入口不进入本分支当前树。

- [固定上游及迁移身份](UPSTREAM.lock.json)
- [5.9.0 依赖与验收记录](docs/DEPENDENCIES_5_9.md)

最终验收：arm64-v8a 与 armeabi-v7a 可安装、兼容更新的 APK；保留上游媒体能力、现有 Xray 导入/分享/播放/直播自动规则、待机网络恢复；正式稳定 Xray Core 与旧链接相容。编译、合成测试与设备实际行为分别记录。不得绕过依赖来源、许可证、签名或此前明确停止的边界；不自动发布，不修改 main、tag 或既有发布。

沿用原 01 文件路径作为唯一 Actions 验收入口：保留手动 workflow_dispatch，仅新分支 `.ac-trigger` 的 push 可自动触发；构建只读，隔离回执只写 `ci/last-run-summary.md`。#46224990312 真 runner 65 路径 staging、恢复/Catvod library 与 JUnit 2/2、16/16、官方精确 NDK28.2/CMake3.22.1 的双 ABI Node AAR 与单一 `ac-run.log` 回执均通过；仅模块验收，非 Android host/APK。01 YAML 冻结。下一阶段沿用固定维护版黄金 Xray JNI/bindings 恢复配方，在隔离 library 入口验证真 AAR、双 ABI 与 Xray Java/JUnit；入口已提交、真实运行未验。Node 原 producer/分发许可、完整媒体及外部 runtime 与宿主签署者一致性、真实播放和覆盖更新仍待闭合。未签名、分发或发布，不打包无授权 AV3A。
