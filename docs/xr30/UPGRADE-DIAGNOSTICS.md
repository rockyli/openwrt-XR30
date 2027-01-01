# XR30 升级预检与首启记录

适用于已经迁移 OpenWrt 引导及分区的 XR30 增强版 DDR4 / eMMC，production 为 448 MiB。工具不执行刷写。生产机的自定义归档丢配置事件仍未查明原因，继续暂停其他生产升级。详见[验收矩阵](TEST-MATRIX.md)。

**先区分三段证据。** 正在运行的旧系统负责写入。新系统的首启记录从调用 `mount_root start` 前开始。管理身份和访问能力要等服务启动后另行验证。旧版 Build 19、22、24 可以复制新版独立脚本做预检和管理检查，原镜像没有本次首启观察程序。下面的命令用于测试，旧版实机兼容性待验证。

## 1. 在可信电脑上检查机外备份

先准备本机可回读的独立备份、原版固件、有线 WAN 和现场 LAN 接管方式。应用、订阅和离线安装包单独保管。清空也要备份，并预期原管理密码、SSH 凭据、证书、无线设置和 Tailscale 身份会丢失。先保存同一设备的原节点和证书对照依据。不要把真实归档、身份或完整输出交给公共 CI。

使用 Python 3.9 或更新版本和 `tests/xr30/check-upgrade-archive.py`。只在受控目录内处理已解密的本机副本，限制为本人可读。工具读取完整 gzip 和 tar，不释放文件。它检查 gzip 校验、tar 头和结束块、成员类型与规范化路径，报告压缩字节、tar 字节、普通文件内容总量及数量。它不会验证文件内容是否能被服务使用。

```sh
python3 -B check-upgrade-archive.py --mode native \
  --compare independent-copy.tgz --tailscale-state /etc/tailscale/tailscaled.state \
  --ssh-keys /etc/dropbear/authorized_keys --require /etc/config/dropbear \
  --require /etc/config/uhttpd backup.tgz
```

- `native` 检查原生预备份。实际升级会重新生成归档。清空前可用相同模式检查留在机外的回退备份。`custom` 检查拟交给旧系统的确切归档。不要把两次独立生成的备份当作同一份文件比较。
- `--compare` 逐字节核对同一次归档的独立副本，例如传输后再回读的文件。未提供时，源副本比对为未知。用同一路径或同一文件的硬链接会失败。
- 默认检查 network、wireless、firewall、shadow 和默认 uHTTPd 证书及私钥。自定义路径用 `--cert`、`--key`。按实际启用的管理方式指定 Tailscale 状态、SSH 授权和额外必需文件，例如用 `--require` 逐项要求主机密钥。未指定的可选项不能算通过。
- `--tmp-free` 传入再放一份压缩包前的可用字节数，`--overlay-free` 传入目标可写层的可用字节预算。未知则省略。两者只检查下界，不涵盖文件系统开销、内存峰值或实际落盘结果。没有通用的安全包体上限。
- 工具保守拒绝重复成员、绝对路径、上级目录成员、越界或绝对软链接、硬链接、设备文件及稀疏文件。只处理可信备份。受限格式需要人工核查，不能因此断言原包损坏。

## 2. 在旧系统上预检

使用 `tests/xr30/check-upgrade.sh`，或在已包含诊断包的系统使用 `xr30-check-upgrade`。仅将可信的 sysupgrade ITB 和已核验的归档临时副本放在 `/tmp` 顶层，权限设为 0600。仅用字母、数字、点、下划线和连字符命名，保留 `sysupgrade.*` 给系统使用。先将 `ITB_SHA256` 设为来自可信清单的镜像摘要，按实际计划只选一行。

```sh
sh /tmp/check-upgrade.sh --mode native /tmp/image.itb "$ITB_SHA256" /tmp/sample.tgz
sh /tmp/check-upgrade.sh --mode custom /tmp/image.itb "$ITB_SHA256" /tmp/intended.tgz
sh /tmp/check-upgrade.sh --mode clear /tmp/image.itb "$ITB_SHA256"
```

核对运行时型号和板名、eMMC production 布局、fitrw 的 F2FS 读写挂载、镜像 SHA-256 和原生兼容性。机型和分区检查不能证明内存规格、引导版本或目标镜像内部所有参数。保留时检查本机配置、压缩流及成员列表。原生模式另与当前备份清单比对。空间按已暂存输入后再预留一份压缩包估算。当前空闲量无法代表首次启动时的可用量。

检查仅运行原生 `sysupgrade -T`，清空模式同时传 `-n`，自定义模式也不向测试命令传 `-f`。验证器可能刷新临时的 `sysupgrade.meta` 和 `sysupgrade.ucert`。原生模式另运行 `sysupgrade -l`，它会创建并清理临时清单。不要同时运行备份、升级或其他验证。检查结束后妥善移除本次临时副本，保留机外原件。

两个预检工具的退出码均为 0 表示所选检查通过，1 表示检查失败，2 表示参数错误。逐项复核 UNKNOWN、INFO 和 WARN。未确认的机外回读、管理身份、实际写入和首启结果仍是未知。

## 3. 在目标系统第一次启动后取证

只在包含 `xr30-diagnostics` 和启动观察点的目标固件上适用。**在第一次启动结束后、下一次重启前**，先从可信终端保存汇总，再安装应用或改动配置。可在电脑上执行以下示例，`ROUTER` 指向已核验身份的本机管理地址。

```sh
umask 077
ssh "root@$ROUTER" 'xr30-restore-report --expect keep --ssh --tailscale' > first-boot.txt
```

- 原生保留和自定义保留都用 `--expect keep`。清空时只用 `--expect clear`。不确定时省略参数。意图由维护者提供，工具不会把普通重启或未见归档当作清空证明。
- 按顺序记录挂载调用和返回码、`/sysupgrade.tgz` 与 `/tmp/sysupgrade.tar` 是否出现、各自解包返回码，以及常规服务生成文件之前的管理文件存在情况。只看默认路径的非空普通文件。`--ssh` 和 `--tailscale` 分别要求默认 Dropbear 授权和状态文件。自定义路径需单独核查。即使状态文件存在也可能未登录。
- 最后记录 `mount_root done`、两组原生删除及同步的返回码、归档残留、fitrw 和根 overlay 的读写挂载及 `.fs_state` 是否为 2。初挂载时尚未就绪可能正常。结束时仍未就绪需排查。观察程序不创建写盘探针，不调整解包、清理、重试或回退策略。
- 退出 0 仅代表所选阶段符合预期，1 为可见故障，2 为参数错误，3 为证据不足，例如意图未知、记录不全、清空前提下仍有管理文件。缺失阶段时优先保留已知故障。记录仅驻留本次启动的 `/tmp`，不会跨重启保存。无法进入用户空间、fstools 内部早期处理、写盘中断及断电丢失的记录仍需独立证据。

## 4. 验证管理通道

先用 `xr30-check-management --basic`，保留原节点时加 `--ssh --expect-node-file /tmp/previous-node-id`。完整检查用 `--full`，缺少 curl 将标为未完成。按 [HTTPS 验收说明](HTTPS-ACCEPTANCE.md) 对照身份和证书，从独立客户端新建 SSH、实际登录 LuCI，并复测重启后的持久性。不要为测试开放 WAN 管理端口。
