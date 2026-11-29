# FingMi-Xray 5.9.0 clean development

本分支从冻结维护历史 `f03faa5d6e5abb1be87f66eab7e406094790457f` 建立。旧开发分支 `572fb8ecbb8ecd3382c358ebd02691ba633bfadb` 只读参考，不合并其历史或整棵源码。

**当前是自有模块的干净迁移起点，不是可构建的 5.9.0 产品。** 本提交只保留 Xray、TV 待机恢复、必要回归及来源锁。实际产品底树必须完整导入 FongMi/TV 固定 `d3a0b84b24cf6628d72a4dbc2be453875b005536`，不得用 5.6.3 源码更改版本号替代。旧 app、签名目录及所有旧 Actions 入口不进入本分支当前树。

- [固定上游及迁移身份](UPSTREAM.lock.json)
- [5.9.0 依赖与验收记录](docs/DEPENDENCIES_5_9.md)

最终验收：arm64-v8a 与 armeabi-v7a 可安装、兼容更新的 APK；保留上游媒体能力、现有 Xray 导入/分享/播放/直播自动规则、待机网络恢复；正式稳定 Xray Core 与旧链接相容。编译、合成测试与设备实际行为分别记录。不得绕过依赖来源、许可证、签名或此前明确停止的边界；不自动发布，不修改 main、tag 或既有发布。

沿用原 01 文件路径作为唯一 Actions 验收入口：保留手动 workflow_dispatch，仅新分支 `.ac-trigger` 的 push 可自动触发；构建只读，隔离回执只写 `ci/last-run-summary.md`。#46225866517 真实65路径、Recovery/Catvod JUnit 2/2、16/16、现用 Xray 黄金配套 AAR/双 ABI ELF 与 Xray library/JUnit 3/3、精确工具链 Node 双 ABI AAR、单一 ac-run.log 回执通过，非 APK。01 YAML 冻结。下一批限定302个固定 Media3 source blob（5 Java AAR、原 catalog/Gradle、真实 timeline snapshot）及正式 MPV runtime 只读兼容审计入口已提交，尚未真实运行；不采用官方 runtime、旧 AAR 或无授权 AV3A。最新 #46226339061 在未使用的 AGP application plugin 9.5.1 解析阶段失败，staging 与 Node 精确工具链验证过，媒体/MPV 审计未到入口；真实回执与根因分列记录。已提交 library-only/独立 gate 修订与固定 FFmpeg AV3A 排除源补丁，尚未复跑。完整宿主/媒体 native/安装/覆盖升级/签署身份/许可与真机仍未闭合。
