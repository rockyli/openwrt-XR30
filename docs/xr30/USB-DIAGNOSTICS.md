# XR30 USB 蜂窝上联诊断

`xr30-check-usb` 在包含新版 `xr30-diagnostics` 与 `xr30-ml307r` 的路由器上运行。它只读本机状态，默认不发送外网探测，不会重命名网卡、改选路、重启设备或复位 Hub。插棒后若网络还在初始化，请保留首次结果，稍后再运行一次。

```sh
xr30-check-usb
xr30-check-usb --wait 15
xr30-check-usb --probe
```

- `--wait N` 对枚举、驱动和网卡命名最多再查 N 次，间隔 1 秒，范围 0 到 30。网卡就绪后立即检查取址，不等待运营商完成联网。
- `--probe` 对已取址且已确认蜂窝出口路由的每个地址族发起一次 ICMP 回显，IPv4 使用 `1.1.1.1`，IPv6 使用 `2606:4700:4700::1111`。会产生少量流量。使用固定数字地址，不依赖 DNS。
- 退出 0 表示本次所选检查未发现阻断项，默认不证明公网可用。1 表示检测到当前故障，2 表示用法错误，3 表示证据不足或状态变化。

## 按输出顺序判断

| 输出或字段 | 解读 |
| --- | --- |
| `NO_SUPPORTED_USB` | 当前 USB 树未见支持的候选。Hub 或普通 USB 网卡本身不能证明已识别上网棒。 |
| `NO_MATCHING_DRIVER` / `DRIVER_WAIT_TIMEOUT` | 已见候选描述符，仍未绑定符合规则的驱动。超时指本次观察窗口结束。 |
| `HISTORY RNDIS_TIMEOUT_SEEN` | 当前内核日志曾出现 RNDIS 初始化或探测错误 -110。可能属于此前插拔或其他设备，不能证明当前故障也由此引起。 |
| `APPLE_USB_UNCONFIRMED` | Apple USB 标识只表示候选，须绑定 ipheth 才能确认为可用的共享网络接口。 |
| `NO_NETDEV` / `NAME_MISMATCH` | 匹配的 USB 功能未注册网卡，或已注册但名称与 cellular 配置不同。新装用 cell0，保留配置可能用 ml307r0。 |
| `MULTIPLE_MATCHING_NETDEVS` | 有多张匹配的网卡，跳过主动检测。一个控制接口和一个数据接口共用一张网卡时只计一次。 |
| `NO_DHCPV4_LEASE` / `IPV4_DEVICE_MISMATCH` | cellular 尚无有效 IPv4 租约，或实际三层设备不符合预期。 |
| `selected` / `bound_route` | 路由器本机对测试目标的常规选路与指定蜂窝网卡的选路。other 可能是有线或其他路径，不能据此推断下挂客户端经过 PSG 的选路。 |
| `IPV6_GLOBAL_ADDRESS` / `IPV6_PD_PRESENT` / `IPV6_NO_PD` | 分开查看 cellular6 的全局单播地址与前缀委派。缺少 PD 不影响 IPv4。取得前缀后仍需验证 LAN 发布及客户端实际出口。 |
| `CELLULAR_ECHO` / `NO_ECHO_REPLY` / `PROBE_UNCONFIRMED` | 检测到绑定蜂窝接口的响应、未收到响应或无法确认结果。ICMP 可能被过滤，另验 DNS 和 HTTPS。 |

诊断与冷启动、热插拔、cellular6 共用设备匹配规则。两款 UFI 的标识可能相同，报告只标为 ufi，具体型号与 APN 应由测试者另记。只有在实际设备、指定出口、接口索引均可核对时才采信响应。绑定告警、拔插和路由变化都可能使结果无效。出现 `USB_CHANGED` 时等设备稳定后复测。

在确认可恢复的专用环境按直插、Hub、冷启动、软重启和热插拔分别记录。先保存默认检查，再按需启用主动探测，并分别复查有线和 Wi-Fi 终端。不向公共仓库提交原始地址、序列号、凭据或完整日志。
