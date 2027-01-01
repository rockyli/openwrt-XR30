# XR30 变更记录

[开发构建](https://github.com/rockyli/openwrt-XR30/actions/workflows/xr30-build.yml)按运行编号列出。编号和日期描述开发历史，正式发布另见 [Releases](https://github.com/rockyli/openwrt-XR30/releases)。[实测矩阵](docs/xr30/TEST-MATRIX.md)单独记录设备结果。

## 未发布

- 自动工具检查跟随 XR30 的版本锁定文件。此 CI 调整晚于 Build 24，不改变首版镜像。

## [xr30-25.12.7-r1](https://github.com/rockyli/openwrt-XR30/releases/tag/xr30-25.12.7-r1) · 2027-01-01

- 首次限定范围发布。沿用 [Build 24](https://github.com/rockyli/openwrt-XR30/actions/runs/51122029441) 的原始 sysupgrade 镜像。仅适用于已迁移的 DDR4/eMMC 增强版。已验证的来源、配置丢失事件和 USB 限制见[首版标准](docs/xr30/RELEASE.md)和[测试矩阵](docs/xr30/TEST-MATRIX.md)。

- 同步 [OpenWrt 25.12.7](https://lists.openwrt.org/pipermail/openwrt-announce/2026-December/000092.html) 的安全修复和 Filogic 软件源。保留 XR30 的 HTTPS 凭据备份规则，更新 `uhttpd` 和 `wifi-scripts` 定制包修订号，CI 增加版本一致性检查。
- 补充设备识别、升级与反馈指南，统一发布清单和按场景验收的格式。
- 开发流水线增加目标 rootfs 的 mt76 包与模块名核对，并补充设备镜像配方变化时的 PR 回归检查。Build 24 完整构建通过。

## 开发里程碑

|构建日期|开发运行 / 源码|本项目变化|
|---|---|---|
|2026-12-12|[#22](https://github.com/rockyli/openwrt-XR30/actions/runs/48915333580) · [38ebb56](https://github.com/rockyli/openwrt-XR30/commit/38ebb56)|改用完整 wpad-mbedtls，核对实际镜像中的实现。网络和无线默认值延续|
|2026-12-01|#20 [99cbcdb](https://github.com/rockyli/openwrt-XR30/commit/99cbcdb) · #21 [846b3f5](https://github.com/rockyli/openwrt-XR30/commit/846b3f5)|加入 VXLAN 内核与协议支持，再加入 LuCI 配置入口|
|2026-12-01|#19 [15876d8](https://github.com/rockyli/openwrt-XR30/commit/15876d8)|[iPhone USB 个人热点接入](https://github.com/rockyli/openwrt-XR30/commit/07608b7)、配对及检查|
|2026-11-29|#18 [e5b5f82](https://github.com/rockyli/openwrt-XR30/commit/e5b5f82)|预装 Tailscale 核心与 TUN，支持保留配置后的管理恢复|
|2026-11-26 至 27|#16 [dc8d647](https://github.com/rockyli/openwrt-XR30/commit/dc8d647) · #17 [5921e90](https://github.com/rockyli/openwrt-XR30/commit/5921e90)|独立蜂窝 IPv6 和测试，扩展特定 UFI 的 CDC Ethernet 匹配|
|2026-11-24|#14 [67512a9](https://github.com/rockyli/openwrt-XR30/commit/67512a9) · #15 [4b4d87b](https://github.com/rockyli/openwrt-XR30/commit/4b4d87b)|ML307R、RNDIS 共用上联及全新配置的无线默认值|

2026 年 9–10 月从官方 25.12.5 建立设备配置与 FIT 校验，修复 [HTTPS 初始化及凭据保留](https://github.com/rockyli/openwrt-XR30/pull/1)，再[合并 25.12.6](https://github.com/rockyli/openwrt-XR30/commit/9d6daf9)并[同步 ABI 基线](https://github.com/rockyli/openwrt-XR30/commit/f6d79ce)。
