# XR30 firmware for the CMCC XR30 / RAX3000Z Enhanced

[中文](README.md) · [Device profile](docs/xr30/PROFILE.md) · [Development builds](https://github.com/rockyli/openwrt-XR30/actions/workflows/xr30-build.yml) · [Releases](https://github.com/rockyli/openwrt-XR30/releases) · [Hardware test matrix](docs/xr30/TEST-MATRIX.md)

This independently maintained OpenWrt derivative targets the **DDR4/eMMC** XR30. It brings USB tethering, remote management and multi-AP networking tools together in a device-specific build.

**[XR30 25.12.7-r1](https://github.com/rockyli/openwrt-XR30/releases/tag/xr30-25.12.7-r1) · Migrated DDR4/eMMC units only · Development branch `xr30-25.12`**

[OpenWrt 25.12.7](https://lists.openwrt.org/pipermail/openwrt-announce/2026-December/000092.html) includes a critical uhttpd security fix. Restrict access to the web interface on older builds to trusted devices. See the [test matrix](docs/xr30/TEST-MATRIX.md) for validation status.

The first release uses the original Build 24 image. Tested paths cover Build 22 with or without settings and Build 19 with minimal settings retained natively. **One custom application archive lost its settings during upgrade.** The cause remains unknown. Use a wired WAN, local access and an off-device backup. Defer unattended production upgrades.

## Check your device first

|Device state|Guidance|
|---|---|
|XR30 / RAX3000Z Enhanced with DDR4, eMMC and an existing compatible OpenWrt bootloader and layout|Check the [FIT and partition requirements](docs/xr30/PROFILE.md) and verify a 448 MiB production partition and a tested source version|
|Stock firmware, unknown bootloader or unverified layout|Stop here. The development archive does not provide a stock migration procedure|
|NAND, DDR3, other RAX3000M variants or unknown board|Outside the tested scope. Do not flash|

The profile retains the `cmcc,rax3000m` compatibility string. A matching board name alone cannot identify this hardware. Never force an upgrade.

## What the derivative adds

[OpenWrt](https://github.com/openwrt/openwrt) supplies the kernel, mt76 drivers, RAX3000M support, network services and package infrastructure. The XR30 branch adds a device tree and LED mappings, preserves FIT configuration names and checks kernel module ABI compatibility. It also integrates the following packages and defaults.

- **Management** — LuCI HTTPS certificate generation and retention of default credential files, plus Tailscale and TUN. Enroll a new device yourself and check its state and firewall rules before upgrading.
- **USB** — One ML307R, UFI001C, UFI003C or paired iPhone at a time on `cellular`, with IPv6 support on `cellular6`. Wired IPv4 routes take priority by default. There is no automatic Internet health check.
- **Networking** — Full `wpad-mbedtls`, VXLAN and the LuCI protocol UI. Configure roaming, mesh, tunnels and segmentation yourself. Proxy policy and active failover are separate deployments.

## Quick start for an existing compatible installation

1. Check [Releases](https://github.com/rockyli/openwrt-XR30/releases) first. For testing, sign in to GitHub, select a successful [build](https://github.com/rockyli/openwrt-XR30/actions/workflows/xr30-build.yml) and match the commit. Artifacts have a 14-day retention policy. Failed jobs can upload diagnostic files.
2. For r1, download the upgrade ITB, build information ZIP and SHA256SUMS together. Run `sha256sum -c SHA256SUMS`. The ZIP contains build records only. For development builds, extract the entire CI archive. Require `VALIDATION_OK.txt`, no `VALIDATION_PENDING.txt` and a matching `openwrt-commit.txt`. Run `sha256sum -c SHA256SUMS` in the extracted directory. Hardware acceptance is separate.
3. Save a private off-device backup. Verify that `sysupgrade -l` includes your actual TLS credentials and Tailscale state. Arrange local recovery. Check the XR30 `squashfs-sysupgrade.itb` with `sysupgrade -T` on the router, then use LuCI **System → Backup / Flash Firmware**. Keep settings only for a compatible configuration. Clearing settings discards local configuration and remote identity. Never upload the recovery image as a normal upgrade.
4. With fresh settings, use an isolated wired LAN and open [LuCI](https://192.168.10.1/). **The 5 GHz AP starts with a public factory passphrase.** Immediately set a unique Wi-Fi passphrase, an admin password and the correct country. The 2.4 GHz radio starts disabled. Retained upgrades use the existing network configuration.

Some USB modems fail to re-enumerate after warm reboot. Avoid remote upgrades over a sole USB uplink without a recovery path. Router IPv6 connectivity does not guarantee delegated prefixes for clients. See the [user guide in Chinese](docs/xr30/USER-GUIDE.md), [English profile](docs/xr30/PROFILE.md) and [test matrix](docs/xr30/TEST-MATRIX.md).

## Maintenance and attribution

[Support](SUPPORT.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Changes](CHANGELOG.md) · [Roadmap](ROADMAP.md) · [Build and sync](docs/xr30/README.md) · [Release criteria](docs/xr30/RELEASE.md)

Thanks to OpenWrt, LuCI, device and package contributors. See the [original OpenWrt README](README.OpenWrt.md) and [COPYING](COPYING). OpenWrt is distributed under GPL-2.0-only. Component-specific licenses and credits also apply.
