# 正式版构建及自动验证

新 `release` 首提交 `bdd75f9007ea55ff8f95f08a9a836c921f1ba4cf` 无父提交，树 `2f7e2836ac49b1541a29bffdee71b7015c1500e8` 与已验收 `4944d10` 完全一致。后续仅新增仓库维护、隔离正式打包及独立基线；不改变已验收的产品源码或手机输入。

- `TV automated verification`（tv-ci.yml）：主机策略、原生核心/分享格式的真实主机测试、测试双ABI构建、普通Android核心验收；手动可选择全部28条普通路径。所有包来自同一工作流的新构建，不依赖已过期的历史Actions artifact。
- `TV formal signed release`（tv-release.yml）：生产非debug、原包名、版本598001 / v5.9.8-xray.1；先编译未签名双版，再仅在独立临时签名步骤读取仓库Secrets `ANDROID_KEYSTORE_BASE64` 和 `ANDROID_KEYSTORE_PASSWORD`。证书必须匹配已有正式签名指纹。没有把密钥或密码写进Git。
- 正式包不使用R8压缩/混淆，避免未经验证的压缩策略改变已验收实现。发布前对正式包单独验证双ABI正常入口和实际媒体，另核对同提交自动测试。
- 两个563旧Tag、Release及四个旧APK在发布前独立下载核对；新包先上传草稿，完整下载逐文件验摘要，正式发布后再下载两份新APK验证。不会自动覆盖任何已有Tag/Release。
- `resources/tv598/reference593` 保留精确源码/合成测试工具及输入，不依赖稍后被删除的旧分支；`UPSTREAM_INPUTS.json` 对原始上游和手机版输入有逐文件Git摘要保护。
- 历史测试候选证据、正式包本轮验收、海信实机验证三者分别记录。不以正式签名本身、CI绿色或候选包通过冒充新正式包全功能通过。

正式版第一次编译触发release专用的必要Lint，发现TV回退横幅将mipmap别名指向drawable，原debug构建未报错。正式构建使用原始完全相同PNG字节作为正确mipmap资源，不关闭Lint、不改API26自适应横幅、不改版本/手机。独立参考清单另补齐缺少的旧MPV和文件选择器测试材料。
