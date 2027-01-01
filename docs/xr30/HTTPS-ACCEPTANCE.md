# XR30 HTTPS release acceptance

**Full hardware matrix pending.** The [first release criteria](RELEASE.md)
apply only to the original Build 24 upgrade image on migrated XR30 units.
The rows below describe that image. See the [device records](TEST-MATRIX.md)
for the failed custom archive and the separate controlled upgrades. Local regression tests and
CI image checks are not evidence of a completed flash, boot or upgrade test.
Do not mark a release accepted solely because `uhttpd status` says running or
`VALIDATION_OK.txt` exists. Retain this completed matrix with each release's
source/feed revisions, config and image SHA256, using sanitized results.

## Cause and native behavior

The reported affected image had a TLS runtime and HTTPS configuration but no
certificate, private key or px5g. Installing `px5g-mbedtls` and restarting
uhttpd generated credentials and restored port 443. Earlier upgrades may have
retained certificates from official firmware; that history is unconfirmed.

Source checked in this repository:

- `config/xr30.config` selected LuCI without an explicit certificate generator.
  The seed generator deliberately discards the official installed-package list.
- `package/network/services/uhttpd/files/uhttpd.init` uses px5g (or an openssl
  executable fallback) when either configured credential is missing or empty.
  It adds TLS listeners only when the library and both credential files exist.
  A nonempty existing pair is retained; invalid/expired nonempty credentials
  are not automatically repaired by this mechanism.
- `include/package-pack.mk` only adds files present at build time to APK's
  `conffiles_static`; `package/base-files/files/sbin/sysupgrade` reads that list
  and the native `keep.d`/`sysupgrade.conf` lists. Merely declaring generated
  credentials as package conffiles does not cover this APK path.

The fix selects native HTTPS dependencies and adds default credentials to
uhttpd's `keep.d` list. It does not change the init logic, UCI defaults, network
rules, OpenClash, Tailscale, Sidecar or TSGuard. The generator is not resident.
No shared certificate/private key belongs in firmware or public test artifacts.

## Required path matrix

Use an intended test device with a verified recovery path. Do not rerun the
original bootloader/GPT migration installer for normal sysupgrade testing.
Use an exact candidate image, verify SHA256 and run `sysupgrade -T` before each
upgrade. The following operations are manual; no test script flashes a device.

The official source below means official OpenWrt on an already verified
OpenWrt bootloader and partition layout. Never use this upgrade matrix to
flash a device running vendor stock firmware.

| Source → candidate | Keep settings | Expected credentials | Result |
| --- | --- | --- | --- |
| Clean install directly into candidate, without official-system initialization | No | New unique pair generated at first normal boot | PENDING |
| Official OpenWrt → candidate | Yes | Existing pair retained if included in source backup list | PENDING |
| Official OpenWrt → candidate | No | New pair generated | PENDING |
| Previous XR30 firmware → candidate | Yes | Existing pair retained if included in source backup list | Native Build 19 minimal and Build 22 retained the pair. Build 19 tested to the login form. One separate custom migration lost settings. |
| Previous XR30 firmware → candidate | No | New pair generated | Build 22 → 24 passed with new credentials and LAN browser login. |
| Fixed candidate → subsequent fixed build | Yes | Existing pair retained by native keep list | Build 22 → 24 retained the pair through reboot. Independent Tailnet login confirmed. Same run as the native Build 22 row. |

For every row: record source/destination commit, image SHA256, retention choice,
first-boot health, LAN access, reboot health and credential retained/regenerated
result. Check `ubus call system board` reports the intended build and squashfs;
initramfs recovery is not a persistent-system acceptance result. Perform the
initial checks **before** installing Sidecar or other deployment components.

## Preserve settings: check the source before upgrading

This change cannot retroactively fix an older system's backup selection. On the
source device, inspect (do not publish the full list or credential hashes):

```sh
sysupgrade -l | grep -E '^/etc/uhttpd\.(crt|key)$'
```

Both default paths must appear if they exist and retention is intended. If
either is absent, add explicit entries on that source system before upgrading:

```sh
touch /etc/sysupgrade.conf
for path in /etc/uhttpd.crt /etc/uhttpd.key; do
    grep -qxF "$path" /etc/sysupgrade.conf || printf '%s\n' "$path" >> /etc/sysupgrade.conf
done
sysupgrade -l | grep -E '^/etc/uhttpd\.(crt|key)$'
```

For custom UCI certificate/key paths, inspect `uci get uhttpd.main.cert` and
`uci get uhttpd.main.key`, and add those actual paths instead. Keep credentials
and their private backup outside this public repository. Compare local SHA256
of the two files before/after retained upgrades and reboots; record only
"unchanged" in public results. With settings discarded, do not restore an old
configuration backup: the pair should be newly generated. A retained config
that intentionally disables HTTPS is retained too; this fix does not override it.

## Health and access checks

Copy the current `tests/xr30/check-management-https.sh` to the router's `/tmp`.
Images with `xr30-diagnostics` also provide `xr30-check-management` with the
same options. See the [preflight and first-boot procedure](UPGRADE-DIAGNOSTICS.md).
The original Build 24 artifact predates these options. Run the read-only
checks after normal startup, before installing PSG or extra packages. Copy
the script again after reboot and repeat the checks for this device.

```sh
sh /tmp/check-management-https.sh --basic
sh /tmp/check-management-https.sh --basic --ssh --tailscale
sh /tmp/check-management-https.sh --full
```

- **Basic** runs with the stock #24 tools. It checks native uhttpd, the TLS
  library and generator, UCI HTTPS settings, readable nonempty certificate
  and key files, and TCP listeners on ports 80 and 443 (IPv4 and configured
  IPv6) via `/proc/net/tcp*`. It skips the TLS handshake and HTTP response.
  Nonempty files can still be corrupt, expired or mismatched.
- **Full** (the default) adds a loopback HTTPS HEAD request using curl with a
  five-second connection timeout and a 15-second total timeout. Probe 0 is
  loopback. Additional `https://.../` arguments are probed in order starting
  at 1. Supply only addresses you control, without credentials. The report
  omits URLs. Only 2xx and 3xx pass. No redirects are followed. If curl is
  missing, save the local results before installing **only** curl from the
  matching feed and rerunning. Never install px5g to make a candidate pass.
- **`--ssh`** checks for an IPv4 TCP listener on the default port 22. Verify
  server identity and authentication separately with a new SSH connection.
- **`--tailscale`** checks autostart and the local daemon's `BackendState`
  and `Self.Online`. Use this on an enrolled node. If autostart is disabled,
  the check is incomplete. A logged-out, stopped or offline node fails.
  Unavailable or transitional status is inconclusive. Running alone cannot
  establish that the old identity survived.

For a retained upgrade, privately save the old `Self.ID` from `tailscale
status --json` off-device before upgrading. Copy only that single line to a
root-only temporary file after boot. Do not supply a daemon state file,
authentication key or JSON dump. Require the identity match with

```sh
sh /tmp/check-management-https.sh --basic --ssh --expect-node-file /tmp/previous-node-id
```

This enables the Tailscale checks and treats disabled autostart or a different
ID as a failure. A missing reference or unobservable ID leaves the check
incomplete. Remove the temporary reference after testing. Keep private IDs,
host keys and fingerprints out of public reports.

| Exit | Meaning |
| --- | --- |
| 0 | Selected checks passed. `MANAGEMENT_HTTPS_BASIC_OK` excludes the HTTPS request. `MANAGEMENT_HTTPS_OK` includes it. |
| 1 | At least one observed fault, even if another check was skipped. Review the individual `FAIL` lines. |
| 2 | Usage error, including an extra URL in basic mode. |
| 3 | Incomplete evidence for a requested check, including missing curl in full mode. Review the `SKIP` lines and rerun. |

For default-image acceptance, both IPv4 and IPv6 port checks must PASS; an IPv6
SKIP is not a pass. A loopback success does not establish external reachability
or prove that the LuCI login page renders correctly. From a LAN client, open the
HTTPS LuCI page (fresh/private browser window) and run:

```sh
curl -q --noproxy '*' -kI --connect-timeout 5 --max-time 15 https://192.168.10.1/
```

Use the actual LAN address when settings were retained. Confirm HTTP/80 too.
A self-signed-certificate warning is expected and differs from connection
refused. `-k` tests TLS service availability, not certificate trust/identity.

Before restoring optional applications, use a **different Tailnet client**
to verify the expected node and SSH host key, open a fresh SSH session,
compare the HTTPS certificate fingerprint against a trusted local reference
and log in to LuCI to confirm the status page. Use the existing firewall and
Tailnet policy. Keep WAN management ports closed. Repeat after reboot and
again after deploying any optional applications. Record external results
separately, including any checks that could not be performed.

## Missing credential recovery and preservation

On a disposable test installation only, securely save both files outside the
public repository, then test: both absent, certificate absent, key absent, and
one file empty. Restart native uhttpd after each case. It must regenerate a
usable pair and pass the health check without installing packages or Sidecar.
Removing either half can replace **both** files; this is native behavior.

With a valid nonempty pair, restart uhttpd and reboot normally; neither file's
hash should change. Confirm the same for retained sysupgrade using the matrix
above. Missing/corrupt/expired credentials are different cases: the init script
does not validate and replace a nonempty pair, so record HTTPS request errors
and investigate without silently rotating user-provided credentials.

Build 24 also passed isolated tests for absent and empty credential files.
The full live-service recovery tests, browser checks on every path and
application regression suite remain open. A settings-discarding upgrade
does not test first installation. The first release excludes these claims.

## Release gate

This checklist tracks the full gate. The scoped first release leaves
unverified items open and preserves the original CI evidence.

- [ ] Exact candidate config and installed-package manifest include the HTTPS dependencies.
- [ ] `https-image-check.log` passes; firmware contains no generated credentials.
- [ ] All required path-matrix rows have real-device results.
- [ ] Fresh first boot and reboot pass HTTP/HTTPS IPv4 and IPv6 checks.
- [ ] LAN browser and HTTPS response verified independently of Sidecar.
- [ ] External Tailnet HTTPS access and application regression checks pass.
- [ ] Missing-file recovery and retained-pair tests pass.
- [ ] Source backup lists and retained/discarded upgrade results are recorded.
- [ ] Review sanitized results before release; never upload keys or private backups.

The workflow leaves `HTTPS_HARDWARE_PENDING.txt` in every candidate artifact.
Only completed device evidence can close this manual release gate; CI must not
replace pending hardware results with a simulated pass.
