# 正式版构建及自动验证

新 `release` 首提交 `bdd75f9007ea55ff8f95f08a9a836c921f1ba4cf` 无父提交，树 `2f7e2836ac49b1541a29bffdee71b7015c1500e8` 与已验收 `4944d10` 完全一致。后续仅新增仓库维护、隔离正式打包及独立基线；不改变已验收的产品源码或手机输入。

- `TV automated verification`（tv-ci.yml）：主机策略、原生核心/分享格式的真实主机测试、测试双ABI构建、普通Android核心验收；手动可选择全部28条普通路径。所有包来自同一工作流的新构建，不依赖已过期的历史Actions artifact。
- `TV formal signed release`（tv-release.yml）：生产非debug、原包名、版本598001 / v5.9.8-xray.1；先编译未签名双版，再仅在独立临时签名步骤读取仓库Secrets `ANDROID_KEYSTORE_BASE64` 和 `ANDROID_KEYSTORE_PASSWORD`。证书必须匹配本轮已核对、用户明确指定为今后正式签名的当前Secrets证书。没有把密钥或密码写进Git。
- 正式包不使用R8压缩/混淆，避免未经验证的压缩策略改变已验收实现。发布前对正式包单独验证双ABI正常入口和实际媒体，另核对同提交自动测试。
- 用户最终指定保留的560旧Tag、Release及两个旧APK在发布前独立下载核对；新包先上传草稿，完整下载逐文件验摘要，正式发布后再下载两份新APK验证。不会自动覆盖任何已有Tag/Release。
- `resources/tv598/reference593` 保留精确源码/合成测试工具及输入，不依赖稍后被删除的旧分支；`UPSTREAM_INPUTS.json` 对原始上游和手机版输入有逐文件Git摘要保护。
- 历史测试候选证据、正式包本轮验收、海信实机验证三者分别记录。不以正式签名本身、CI绿色或候选包通过冒充新正式包全功能通过。

正式版第一次编译触发release专用的必要Lint，发现TV回退横幅将mipmap别名指向drawable，原debug构建未报错。正式构建使用原始完全相同PNG字节作为正确mipmap资源，不关闭Lint、不改API26自适应横幅、不改版本/手机。独立参考清单另补齐缺少的旧MPV和文件选择器测试材料。

## 用户确认的旧版与签名

用户长期使用的稳定回退为 **v5.6.0-xray.5**，而非563。已实际下载两份旧APK，源Tag `f9db9a8`（仅README初始提交，原源码遗失），Release ID378882577，包名 `com.fongmi.android.tv` / versionCode56005；证书SHA256 `87a69437762cc258404b6020007fe2f3a0afb5086b38febf5febeb4cfcc57b20`。两版563的四份实际APK证书是 `3cd86f4fdf6044e7e60307624bf0d8c892dfd83b81ce21748504fcbba28763c2`。当前仓库Secrets的公开证书（已实际读取并核对）为 `ee334ac47b9c7cb99dddf5bab39afb051918769472f52a274b4f1883c262dd4a`。三个不同。用户明确了解并同意今后沿用现有Secrets正式签名，接受旧560/563不能直接覆盖安装。必须在旧软件中先备份所需设置、核实备份可用，之后自行卸载旧App再安装；以后同证书的正式版本可覆盖更新。仓库当前树没有 signing 目录，不提交或发送任何密钥值。

560是563模组化重建时的黄金参考，主要自订能力为仅当前播放的Xray与TV待机网络恢复；二者已有三代功能映射与当前验收。本轮历史旧/新核心对照所用固定旧APK实为此560 Release（由SHA `b5ac0519…`、`cacc7a90…`确认）；保留历史文件的原标签，澄清实际输入而不改已取得证据。未声称从只剩APK的560恢复全部不可见原始源码。

## 实际发布结果

- 正式Release 505524896，Tag `v5.9.8-xray.1`，产品提交 `9e219d213efa134bcc976bec01043972a7e752cd`；[下载](https://github.com/rileyaaa/FingMi-Xray/releases/tag/v5.9.8-xray.1)。
- 同一对正式签名APK的实际双架构入口、设置/QR与12组媒体全部核对；同源统一测试与源级主机测试亦通过。草稿所有附件下载核对、正式APK下载及匿名公网再下载均通过；[正式身份、SHA与收据](../tv/release-evidence/9e219d2/release.json)。
- 当前正式发布的两个APK不再变动；后续文档精简是新提交，不冒称重新构建该Tag。未来发布新版本应先修改正式版本/保护清单和显式发布请求，不会自动替换现有Tag。

## 仓库收口完成

最终默认且唯一分支 `release`，保留 `v5.6.0-xray.5`（长期稳定回退）和 `v5.9.8-xray.1` 两个原Tag/Release。按用户确认的三条前提，精简后二次统一CI 52992314890的10项作业全部通过；实际删除5条多余分支、3个旧Release、3个旧Tag、1031条已完成Actions记录。一次性清理任务在清理时仍运行，按用户例外保留自己的记录。详情见[完整清理收据](../tv/release-evidence/9e219d2/repository-cleanup-receipt.json)。删除其他分支及Tag后，560两份原APK由匿名公网再下载及SHA核对均正常，[收据](../tv/release-evidence/9e219d2/post-cleanup-560.json)。新正式版原APK与Tag未被改动。

当前活跃工作流只保留 `tv-ci.yml` 与 `tv-release.yml`；临时一次性收口入口已移除。普通推送执行主机/原生/分享及5条代表Android路径，手动完整模式选择全部28条；旧候选27条及本次正式原包真实收据已在仓库JSON留存，不依赖旧Actions页面。清理不表示删除所有Git对象或擦除旧公开提交的历史内容。
