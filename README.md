# XR30 固件 · CMCC XR30 / RAX3000Z 增强版

[English](README.en.md) · [安装前必读](docs/xr30/USER-GUIDE.md) · [开发构建](https://github.com/rockyli/openwrt-XR30/actions/workflows/xr30-build.yml) · [发布页](https://github.com/rockyli/openwrt-XR30/releases) · [实测矩阵](docs/xr30/TEST-MATRIX.md)

个人维护的 OpenWrt 衍生固件，面向使用 **DDR4 和 eMMC** 的 XR30。适合需要在有线和 USB 蜂窝之间切换、通过 Tailscale 管理设备，或用两台 AP 做网络实验的用户。

**[XR30 25.12.7-r1](https://github.com/rockyli/openwrt-XR30/releases/tag/xr30-25.12.7-r1) · 首版仅供已迁移的 DDR4/eMMC 设备 · 开发分支 `xr30-25.12`**

[OpenWrt 25.12.7 公告](https://lists.openwrt.org/pipermail/openwrt-announce/2026-December/000092.html)列出了 uhttpd 的严重安全修复。运行旧版的设备应限制管理页面仅对可信终端开放。新基线的验收进度见[测试矩阵](docs/xr30/TEST-MATRIX.md)。

首版沿用 Build 24 原始镜像。已测 Build 22 清空或原生保留升级、Build 19 精简配置原生保留。**一次自定义业务包升级丢失配置，原因未明。** 请使用有线 WAN、准备机外备份和现场接管，暂缓无人值守生产升级。详见[首版标准](docs/xr30/RELEASE.md)。

## 先确定设备

|当前设备|适用范围|
|---|---|
|XR30 / RAX3000Z 增强版，DDR4、eMMC，已完成兼容的 OpenWrt 引导与分区迁移|先核对 [FIT 与分区要求](docs/xr30/PROFILE.md)，再核对 448 MiB production 分区及来源版本|
|仍在运行原厂系统，或不确定引导和分区|停在设备识别。开发包不提供原厂直刷流程|
|NAND、DDR3、其他 RAX3000M 或不明变体|没有本项目对应实机依据，请勿套刷|

镜像沿用 `cmcc,rax3000m` 兼容标识。仅凭这个字符串无法确认机型。不要强制刷写。

## 与上游的关系

[OpenWrt](https://github.com/openwrt/openwrt) 提供内核、mt76 无线驱动、RAX3000M 支持、网络服务和软件包体系。XR30 分支维护以下设备适配、选包、默认值和检查流程。项目不代表 OpenWrt 官方。

|使用场景|本项目提供|需自行处理|
|---|---|---|
|启动与升级|XR30 设备树和红白 LED，保留原 FIT 名称，核对内核模块 ABI|原厂迁移、设备专属备份和回退准备|
|管理|LuCI HTTPS 证书生成依赖、默认凭据文件保留、Tailscale 核心与 TUN|首次注册、访问策略、核对升级备份|
|USB 上网|ML307R、UFI001C、UFI003C、已配对的 iPhone 共用 `cellular`，支持 `cellular6`|单次一台，验证公网和前缀委派。有线优先，未配置健康探测|
|无线与组网|完整 `wpad-mbedtls`、VXLAN 和 LuCI 协议界面|手动配置漫游、Mesh、隧道和隔离。个人代理与自动主备另行部署|

## 首次使用

1. 在 [发布页](https://github.com/rockyli/openwrt-XR30/releases) 查看正式版本。测试人员可登录 GitHub 打开 [开发构建](https://github.com/rockyli/openwrt-XR30/actions/workflows/xr30-build.yml)，选择成功的精确提交。制品保留期设置为 14 天，过期后不要用其他版本替代。
2. 按[用户指南](docs/xr30/USER-GUIDE.md)检查 SHA-256、设备兼容性、备份和本地恢复路径。常规升级只选 XR30 的 `squashfs-sysupgrade.itb`。失败任务也可能附带诊断文件。
3. 全新配置请在隔离环境中从 LAN 访问 [LuCI](https://192.168.10.1/)。**5 GHz 默认开启且出厂口令公开**，立即设置管理密码、独有无线口令和实际使用地区。2.4 GHz 默认关闭。保留升级沿用已有配置。

只有 USB 上联时，软重启后上网棒可能没有重新枚举，远程管理会随之中断。无独立恢复手段请暂停远程升级。蜂窝自身有 IPv6 地址也不代表下挂设备获得公网前缀。详见[已知问题及排查](docs/xr30/USER-GUIDE.md)和[验收边界](docs/xr30/TEST-MATRIX.md)。

## 维护与参与

[问题反馈与兼容性报告](SUPPORT.md) · [安全报告](SECURITY.md) · [参与贡献](CONTRIBUTING.md) · [变更记录](CHANGELOG.md) · [路线图](ROADMAP.md) · [构建与上游同步](docs/xr30/README.md) · [发布条件](docs/xr30/RELEASE.md)

感谢 OpenWrt、LuCI、各软件包和设备支持贡献者。[上游原始说明](README.OpenWrt.md)保留在仓库内。项目沿用 [COPYING](COPYING) 中的 GPL-2.0-only 条款，其他组件另有各自许可证和作者声明。
