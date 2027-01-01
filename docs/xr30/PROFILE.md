# XR30 personal firmware profile

This initial profile changes the runtime model to exactly `XR30` and creates
the build target `cmcc_xr30`. It reuses the existing RAX3000M hardware description,
packages, partition handling and upgrade implementation. It is a personal
firmware customization, not yet an independent upstream device port.

The base DTS includes the RAX3000M DTS and overrides the model and LEDs. Runtime
`compatible`, `board_name` and image `supported_devices` remain
`cmcc,rax3000m`. This is intentional: changing the compatibility identity would
also require a separately verified migration and board-script integration.
The existing RAX3000M profile remains available and unchanged.

Keep `config-1` and the original `mt7981b-cmcc-rax3000m-emmc` FIT overlay
configuration name: the installed OpenWrt eMMC bootloader selects them by name.
Both inherited storage overlays are retained to avoid narrowing the existing
RAX3000M compatibility metadata. XR30 hardware testing currently covers only
the DDR4/eMMC variant. No new BL2, FIP or GPT artifacts are advertised by this
profile; it uses the already installed bootloader and partition table.

## Build

The seed combines the pinned official `config/xr30-official/config.buildinfo`
with `config/xr30.config`: Filogic, XR30, LuCI, squashfs, initramfs,
448 MiB rootfs partition setting, and a `25.12.7-XR30` version suffix.
`CONFIG_IMAGEOPT=y` is required for Kconfig to retain the custom version
options. The runtime version uses `XR30`, while OpenWrt normalizes the version
portion of image filenames to lowercase (`25.12.7-xr30`).
The separate manual `XR30 - Build development firmware` workflow builds its
exact triggering commit, verifies pinned feeds, and preserves revision records,
expanded configuration, package outputs and checksums. The official baseline
workflow continues to build its fixed upstream source independently.

Builds can also be requested over SSH by pushing a new lightweight tag with
the prefix `xr30-ci-` at the exact development commit to test. For example,
create `xr30-ci-YYYYMMDD-NN` at the selected commit and push that tag explicitly.
Use a new tag for each request; never move a previous build tag. Ordinary branch
pushes do not trigger this XR30 workflow. These CI tags are not release tags and
do not match the repository's `v*` release workflow.

To cancel a specific XR30 development build over SSH, push a new lightweight
tag `xr30-cancel-RUN_ID` at a commit containing `xr30-cancel.yml`, substituting
the numeric Actions run ID. The control job checks the repository and workflow
before requesting cancellation. It uses an ephemeral GitHub token with Actions
write permission only in that job; the firmware build retains read-only access.
Cancellation tags do not trigger firmware builds or releases.

The inherited generic package and kernel workflows skip pushes to
`xr30-25.12`; their pull-request checks and other branch rules are unchanged.
The dedicated XR30 workflow still requires a CI tag or manual dispatch.

The automatic host tools and toolchain checks also run when the official
release lock changes. Both test the triggering commit. The [shared resolver](../../.github/workflows/xr30-tool-baseline.yml)
checks the lock against the release snapshots and XR30 seed. It selects the
matching OpenWrt series image (for example, 25.12.7 uses
`ghcr.io/openwrt/tools:openwrt-25.12`) and records the digest used by that run.
An invalid release or missing image stops the workflow before the builds start.

Linux checks use these prebuilt tools. The clean Linux and macOS host builds
compile tools from source. The cross-toolchain matrix takes one subtarget per
OpenWrt target and requires the locked XR30 platform. These checks do not
publish images or supply binaries to the dedicated XR30 firmware workflow.

The [Filogic](https://github.com/rockyli/openwrt-XR30/actions/runs/51210222229/job/158174914610)
and [AT91](https://github.com/rockyli/openwrt-XR30/actions/runs/51210222229/job/158174914544)
jobs both showed a moved MPFR archive followed by an unresolved GMP path
from the upstream checkout. Refreshing the host tools stamps leaves those
absolute libtool paths intact. After `tools/install`, the cross build checks
the host math archives and [relocates their link metadata](../../.github/workflows/scripts/xr30-tool-ci.py)
in the disposable container. It preserves the logical checkout path through
the host directory symlink. The locked platform comes first in the matrix.
Each target must keep GDB enabled, build the toolchain and run the installed
cross debugger with `--version`. Track those jobs separately from firmware CI.

Both XR30 image recipes are reassigned after `DEVICE_DTS` is overridden.
The inherited RAX3000M recipes use immediate Make assignments, so changing
`DEVICE_DTS` alone leaves their FIT commands pointing at the RAX3000M DTB.
CI evaluates both profiles' actual Make definitions before building and then
checks the model in the resulting FIT images after applying the eMMC overlay.

CI checks both FIT files for the runtime model, red/white LEDs, compatibility identity and
bootloader-selected eMMC configuration. A successful build is not hardware
validation. Treat outputs as candidates until the physical tests below pass.
The 448 MiB setting is specific to the recorded production partition layout;
the unchanged compatibility string cannot distinguish all RAX3000M variants.

## Official kernel module compatibility

The build now targets the official 25.12.7 Filogic kernel module repository.
The [release lock](../../config/xr30-official/lock.json) records the official
source commit, kernel version/release/ABI, architecture and build timestamp.
It also records the published SHA256 checksums of the official build metadata;
config, feeds and version snapshots are kept alongside it. The official
[config.buildinfo](https://downloads.openwrt.org/releases/25.12.7/targets/mediatek/filogic/config.buildinfo)
and
[profiles.json](https://downloads.openwrt.org/releases/25.12.7/targets/mediatek/filogic/profiles.json)
are the sources of these settings. Upgrading the release requires reviewing and
updating the lock and snapshots together, not just changing the repository URL.

Generate the configuration with:

```sh
python3 .github/workflows/scripts/xr30-official-abi.py seed
make defconfig
python3 .github/workflows/scripts/xr30-official-abi.py config
```

The generator retains official build/kernel options, including `ALL_KMODS`,
`ALL_NONSHARED`, `BUILDBOT`, per-device rootfs and disabled `KERNEL_KALLSYMS`.
It replaces the official device list and installed userspace selections with
the XR30 seed. Only the XR30 image is produced. SDK, ImageBuilder and toolchain
archive outputs are disabled; the underlying tools are built from the pinned
source. The official build timestamp is retained. XR30 model, LED definitions,
LAN defaults and version display remain customized.

The XR30 image includes the pinned OpenWrt Tailscale package, its CA bundle
and `kmod-tun` for remote management after a settings-preserving upgrade.
All available kernel module packages are selected for compilation.
`kmod-inet-diag`, `kmod-nft-tproxy`, OpenClash and the Tailscale and OpenClash
LuCI applications are optional. The base image uses standard dnsmasq.
Attended Sysupgrade is not preinstalled: the public service does not know the
custom XR30 profile, regardless of kernel ABI compatibility.

CI checks source files affecting the kernel/toolchain against the locked
release, validates the expanded configuration, then configures the real kernel
and stops before image generation if its ABI differs from the official value.
It preserves the actual Linux config and mismatch report for diagnosis. No
vermagic override or forced dependency installation is used.

After building, CI checks `profiles.json`, the installed kernel, the official
kmod feed URL and the remote management files in the XR30 rootfs. It also
simulates package installation against the signed official APK indexes using a
copy of the rootfs. The hardware acceptance check below covers first boot.

Candidate `59746ec748a5` booted and reported XR30, but its minimal kernel config
had a different ABI and no matching module feed. Merely adding the official
feed to that older firmware cannot fix it. Candidate `209520e8ff3f` takes the
interim approach of embedding selected modules; it does not implement official
ABI alignment. Upgrade to a successfully validated build from this new route
before using the official module feed. Do not mix modules across incompatible
candidates. Keep the matching packages artifact with each firmware as a record;
locally built APKs have separate signing trust from the official repository.

### Tailscale after a settings-preserving upgrade

On the old firmware, record the node's `Self.ID` from `tailscale status --json`
and check that the service is enabled. Confirm the private upgrade backup
contains the active state file (default `/etc/tailscale/tailscaled.state`) and
existing Tailnet management firewall rules. Use `sysupgrade -l` to check the
backup list. If UCI sets `tailscale.settings.state_file` outside the package's
preserved directory, add the actual path to `/etc/sysupgrade.conf` before
creating the backup. Keep each node's credentials in its own private backup.

On first boot, procd starts the packaged daemon with the restored settings.
Before running PSG, confirm the original `Self.ID` is online, then open a
fresh SSH connection and log in to LuCI over HTTPS from an independent tailnet
client. Exercise wired-only and cellular-only uplinks. Record time to recovery
from reboot. A new installation requires enrollment by its owner.

## Default LAN and DHCP

With a fresh configuration, LAN uses `192.168.10.1/24` (network
`192.168.10.0/24`, netmask `255.255.255.0`). Connect a computer configured to
obtain its address and DNS automatically to a LAN port; after normal boot it
should receive an address from `192.168.10.100` through `192.168.10.249`, with
a 12-hour lease. The router provides the default gateway and DNS service at
`192.168.10.1`. The WAN port does not serve DHCP.

The seed explicitly includes dnsmasq and uses OpenWrt's built-in
`TARGET_DEFAULT_LAN_IP_FROM_PREINIT` mechanism to generate the LAN address.
Preinit/failsafe therefore also uses `192.168.10.1`; automatic DHCP access is
the normal-boot behavior, not a failsafe guarantee. Standard dnsmasq LAN pool
settings remain unchanged. A DHCP lease does not itself guarantee Internet
access; WAN connectivity must be configured separately.

An upgrade that preserves settings retains existing LAN and DHCP settings.
These defaults take effect on a fresh installation or when configuration is
reset. Builds already running use their original source commit and do not
incorporate this change.

## HTTPS management and release acceptance

The XR30 seed explicitly installs native uhttpd, its ubus module, the mbedTLS
ustream backend and `px5g-mbedtls`, alongside LuCI. The generator runs only when
the native uhttpd startup needs a certificate/key; there is no new daemon or
custom certificate-generation script. No certificate or private key is baked
into the image. This removes the dependency on credentials left by an earlier
official firmware installation.

On a clean installation, the 25.12.7 uhttpd defaults select P-384 for new
EC keys. During a settings-preserving upgrade, verify the existing certificate
fingerprint before and after the upgrade. Keep the original key private.

The uhttpd package installs a native `keep.d` entry for the default generated
certificate and private key. This is needed because this APK build records only
files present during packaging in `conffiles_static`. Custom certificate paths
still require owner-managed `/etc/sysupgrade.conf` entries. An old source image
may lack the keep entry: inspect its backup list **before** upgrading, even if
the destination is fixed.

CI checks the actual device rootfs and ships a read-only health check plus the
[HTTPS release acceptance matrix](HTTPS-ACCEPTANCE.md). `curl` is a test-device
dependency, not an extra firmware package. Image checks cannot prove first boot,
LAN/Tailnet reachability or sysupgrade behavior; every release must complete the
hardware matrix independently of Sidecar installation.

## USB cellular uplink

The XR30 image matches the ML307R on `2ecc:3012` with `cdc_ether`.
For the UFI001C and UFI003C it requires `18d1:d001`, the exact product
string `HandsomeMod Device`, and either `rndis_host` (RNDIS) or `cdc_ether`
(CDC Ethernet). For iPhone USB Personal Hotspot the matcher requires the
Apple vendor ID `05ac` and a network interface bound to `ipheth`. Boot discovery,
hotplug naming and retained cellular6 setup all use this matcher. Attach one
cellular uplink at a time, directly or via a USB hub. The net hotplug handler
names the matching network device `cell0`. A scan before netifd starts also
checks network devices present at power-on. The `cellular`
interface requests IPv4, gateway and DNS via DHCP and joins the default
masquerading WAN zone. Its route metric of 100 gives a connected default wired
WAN (metric 0) priority. This uses kernel routes, without Internet health probes.
Existing user-defined `cellular` settings take precedence on a retained upgrade.
The previous factory binding to `ml307r0` applies to every supported device.
If a temporary DHCP client such as `ufi_test` or `iphone_test` still uses the
USB network device, remove that test interface before upgrading so the factory
client can acquire the lease.

On hardware, test a clean boot with the wired WAN disconnected. From a LAN
client, log into LuCI over HTTPS, then check that `ifstatus cellular` reports
an address, default route and DNS. Test Internet access and DNS from the LAN
client, detach and reattach the modem, and repeat after a cold boot with the
modem attached. With both uplinks connected, verify wired routing takes
priority. Swap modems and check that each receives its own lease on `cellular`.
A UFI without a working SIM can still grant a local DHCP lease. Verify mobile
Internet separately with an active data SIM.

### Pair an iPhone for USB Personal Hotspot

On the iPhone, enable cellular data and **Personal Hotspot → Allow Others to
Join**. Unlock the phone, connect it to the XR30 with a data-capable USB cable
and approve **Trust This Computer** when prompted. The firmware includes
`usbmuxd` for pairing and `ipheth` for the network connection. On the XR30,
run `idevicepair validate` to check the pairing. If pairing is needed, run
`idevicepair pair`, approve the prompt on the phone and repeat validation.
[Apple USB Personal Hotspot instructions](https://support.apple.com/en-us/111785)

Check `ifstatus cellular` for the expected `l3_device` and IPv4 lease.
Before a settings-preserving upgrade, check `sysupgrade -l` for the pairing
records under `/etc/lockdown/` on the paired XR30. Keep the records in that
router's private backup. First pairing, locked-phone reconnect, XR30 reboot
and mobile Internet access still require an iPhone hardware test.

### Cellular IPv6

A clean installation configures `cellular6` as an independent DHCPv6 client
on the same USB data device. It accepts SLAAC, tries IA_NA, and requests PD
without a prefix-length hint. It uses the cellular uplink firewall zone and
the standard IPv6 allowances in the stock WAN rules. The client uses advertised
routers and keeps source-specific routes. Its RA default routes have a metric
offset of 4096 so wired routes win for otherwise equivalent sources and paths.
IPv4 keeps its own DHCP lease when the modem offers IPv4 only.

After a retained upgrade, the hotplug handlers check the actual USB device,
UCI configuration and netifd interfaces. An existing DHCPv6 client keeps its
name and settings. If the bearer has no client and its uplink zone is
unambiguous, netifd receives a runtime `cellular6` interface. A reserved
interface name, disabled configuration, ambiguous client ownership or
unsuitable firewall zone suppresses automatic setup. To manage the client
explicitly, define a DHCPv6 interface in UCI on the same bearer, or set
`auto=0` on that interface to keep it disabled.

Read `ubus call network.interface dump` and the matching DHCPv6 interface's
`status`. Match its `l3_device` to `cellular`. For PSG, report the usable
address and default route separately from the delegated `ipv6-prefix` and
the LAN's `ipv6-prefix-assignment`. Verify reachability from the router
and both LAN and Wi-Fi clients. Record the actual egress when wired WAN is
also connected. With retained static/extended prefixes, verify IA_PD before
reporting PD. The per-modem acceptance checks are in [the XR30 test list](TODO.md).

## VXLAN

The image includes `vxlan` for netifd, `kmod-vxlan` for the kernel and
`luci-proto-vxlan` for the web interface. On each endpoint, open
**Network > Interfaces > Add new interface** and select **VXLAN (RFC7348)**
for an IPv4 underlay, or configure the tunnel in `/etc/config/network`.
Set the VNI, peer addresses, bridge membership and firewall policy for the
site. Installing the packages alone leaves the tunnel unconfigured.

## Wireless defaults

On a clean installation the integrated 5 GHz radio starts a LAN access point
using the existing default SSID (normally `OpenWrt`), WPA2-PSK/CCMP and the
public factory passphrase. It starts with country `CN`, primary channel 36
and 80 MHz bandwidth. Set the applicable country in LuCI when moving the router.
The 2.4 GHz radio starts disabled and can be configured manually as a station.
Existing wireless settings take precedence during a retained upgrade.

## LEDs and buttons

The DDR4/eMMC XR30 (RAX3000Z enhanced version) uses a white projection LED on
GPIO34 and a red LED on GPIO35, both active low. The XR30 DTS removes the
inherited RAX3000M green/blue LED nodes on GPIO9/GPIO12, retains the red LED,
and adds `white:status`. Boot/failsafe uses red; running/upgrade uses white.
These are Linux status indicators; this change does not alter bootloader LEDs.

The user verified both LED channels by temporary on/off tests while running
the official RAX3000M firmware. RESET on GPIO1 reported press/release events
with its destructive actions temporarily replaced by logging. Actual factory
reset behavior was not tested, and the user restored the original handlers.
The physical Mesh button produced no event in that test. At the user's request,
further Mesh investigation is deferred and its inherited GPIO0/BTN_9/EV_SW
definition is unchanged. It is not presented as a working WPS button.

## Validation status and remaining work

The [first release](RELEASE.md) uses Build 24 on migrated DDR4/eMMC units only.
See the [test matrix](TEST-MATRIX.md) for upgrade paths, USB failures and recovery limits.

The [development build #22 matrix](TEST-MATRIX.md) records two settings-preserving
upgrades and limited SAE mesh and roaming tests. See [release criteria](RELEASE.md)
for the remaining work. The development workflow now also checks mt76 package
names and module files in the device rootfs. This check cannot determine which
driver is loaded or establish the security of a running device.

### Historical checks on early images

Before this change, the user reports normal WAN/LAN and dual-band Wi-Fi on the
official RAX3000M image. LED electrical behavior and RESET events are confirmed
as described above. Candidate `59746ec748a5` has now booted on the DDR4/eMMC
device and reported model `XR30` with board compatibility `cmcc,rax3000m`.
Boot/status indication in the updated XR30 image, actual
factory reset, and Mesh behavior were unverified on that early candidate. These results do not
establish that subsequent XR30 builds work or that application installation
has been validated after the kernel module change.

For each candidate, check the checksum and run `sysupgrade -T` on the intended
device before considering a normal system upgrade. Confirm the target device's
layout and recovery path first. Record cold boot, model display, every Ethernet
port, both Wi-Fi bands, LEDs, reset, upgrade and rollback results.

Future upstream work requires confirmed manufacturer/product identity,
documented hardware differences and complete installation/recovery/test notes.
Do not present this display customization as upstream-ready device support.
