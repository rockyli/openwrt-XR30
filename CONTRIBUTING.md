# 参与 XR30 开发

测试兼容性、补写复现步骤或纠正说明，都可以帮助其他用户。反馈请看[支持说明](SUPPORT.md)，涉及未公开漏洞或敏感信息请先看[安全报告](SECURITY.md)。

## 准备改动

1. 先查[现有问题](https://github.com/rockyli/openwrt-XR30/issues)、[待合并改动](https://github.com/rockyli/openwrt-XR30/pulls)及相关上游代码和讨论。涉及启动链、分区或网络默认值时，建议先说明受影响的设备和恢复路径。
2. 从 `xr30-25.12` 创建功能分支，向本仓库的 `xr30-25.12` 提交 PR。`main` 和 `openwrt-25.12` 用于跟踪上游。参阅[分支和同步说明](docs/xr30/README.md)。
3. 沿用已有代码风格。把通用改动与 XR30 专用配置分开，把修复与增强分开。每个提交说明动机、变化和验证方法，附相关来源。
4. 遵守 [COPYING](COPYING) 和逐文件许可，保留原作者及版权声明。仅提交有权分享的内容。说明 AI 辅助的范围及人工复核方式，提交者对结果负责。需要签署时仅由本人确认并签署，不替他人添加 `Signed-off-by`。

## 给评审者的证据

- 说明改动前后的表现、适用机型及升级影响。修复尽量附一个原来失败、修复后通过的用例。文档改动检查链接与示例即可。
- 在项目根目录运行与改动相关的检查。例如使用 Python 3 和 GNU Make 执行 `python3 .github/workflows/scripts/test-xr30-image-recipes.py` 检查 FIT 配方。更多用例见[回归检查](.github/workflows/xr30-https-tests.yml)和[固件构建流程](.github/workflows/xr30-build.yml)。
- 分开写明自动化测试、实际硬件结果和未测范围。涉及升级时分别记录保留配置与全新配置的结果。若无法安全复测，请注明原因。无需为提交报告冒险刷机。
- 提交前检查 `git diff --cached` 与 `git status --short`，清理无关改动，按[隐私要求](SECURITY.md)复核文档、日志和附件。

## 通用改进与上游

通用修复请注明对应组件、上游版本及原版复现情况。可独立复用的工具或测试可单独维护。拟向 OpenWrt、LuCI 或软件包仓库贡献时，先核对目标仓库最新的分支、许可、签署和 AI 使用及披露要求，再准备独立的英文补丁及回归证据。可从 [OpenWrt 提交指引](https://openwrt.org/submitting-patches)查起。本仓库的 PR 仅在此处评审，向上游提交需另行安排。
