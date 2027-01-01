#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the shipped matcher and diagnostics against a private synthetic USB tree."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
MATCHER = ROOT / "package/network/config/xr30-ml307r/files/name-device"
CHECK = ROOT / "package/utils/xr30-diagnostics/files/check-usb"


class USB(unittest.TestCase):
    def write(self, path, data, executable=False):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        if executable:
            path.chmod(0o700)

    def stub(self, name, body):
        self.write(self.bin / name, "#!/bin/sh\n" + body + "\n", True)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.usb = self.root / "usb"
        self.net = self.root / "net"
        self.bin = self.root / "bin"
        for folder in (self.usb, self.net, self.bin):
            folder.mkdir()
        self.matcher = self.bin / "matcher"
        self.write(self.matcher, MATCHER.read_text(), True)
        self.script = self.root / "check"
        code = CHECK.read_text().replace("/usr/libexec/xr30-name-ml307r", '"$FIXTURE/bin/matcher"')
        code = code.replace("/sys/class/net", '"$FIXTURE/net"').replace("/sys/bus/usb/devices", '"$FIXTURE/usb"')
        self.assertNotIn("/sys/", code)
        self.write(self.script, code)
        # No system network commands are visible inside this PATH.
        for tool in ("awk", "readlink", "grep"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.stub("uci", '''[ "$*" = "-q get network.cellular.device" ] || exit 9
echo "$TARGET"''')
        self.stub("sleep", 'echo sleep >> calls')
        self.stub("dmesg", 'echo "$LOG"')
        self.stub("ifstatus", '''[ "$1" != cellular6 ] || [ "$NO6" != 1 ] || exit 1
echo "$1"''')
        self.stub("jsonfilter", '''read -r interface
[ "$1" = -e ] || exit 9
case "$interface:$2" in
    cellular:@.proto) echo dhcp ;;
    *:@.up) echo true ;;
    cellular:@.l3_device) echo "${DEV4:-$TARGET}" ;;
    cellular6:@.l3_device) echo "${DEV6:-$TARGET}" ;;
    "cellular:@['ipv4-address'][0].address") [ "$NO4" = 1 ] || echo 192.0.2.11 ;;
    "cellular6:@['ipv6-address'][*].address") echo "${V6:-2001:db8::1}" ;;
    "cellular6:@['ipv6-prefix'][0].address") [ "$PD" = 1 ] && echo 2001:db8:1:: ;;
    *) exit 9 ;;
esac''')
        self.stub("ip", '''echo "ip $*" >> calls
[ "$2 $3" = "route get" ] || exit 9
if [ "$#" = 4 ]; then
    echo "private-route dev ${DEFAULT:-wired}"
elif [ "$#" = 6 ] && [ "$5 $6" = "oif $TARGET" ]; then
    echo "private-route dev ${BOUND:-$TARGET}"
else
    exit 9
fi''')
        self.stub("ping", '''echo "ping $*" >> calls
[ "$WARN" != 1 ] || echo private-bind-warning >&2
[ "$REPLUG" != 1 ] || echo 99 > "$FIXTURE/net/$TARGET/ifindex"
exit "${ECHO_RC:-0}"''')

    def modem(self, kind="18d1:d001", label="HandsomeMod Device", driver="cdc_ether",
              name="cell0", port="1-1.3"):
        path = self.usb / port
        fn = self.usb / (port + ":1.0")
        fn.symlink_to(path / "function")
        (path / "function").mkdir(parents=True)
        for key, value in zip(("idVendor", "idProduct", "product"), [*kind.split(":"), label]):
            self.write(path / key, value + "\n")
        if driver:
            (fn / "driver").symlink_to("/drivers/" + driver)
        if name:
            nic = fn / "net" / name
            self.write(nic / "ifindex", "41\n")
            (nic / "device").symlink_to(fn.resolve())
            (self.net / name).symlink_to(nic.resolve())

    def run_check(self, *args, rc=0, **kwargs):
        calls = self.root / "calls"
        calls.write_text("")
        env = dict(PATH=str(self.bin), FIXTURE=str(self.root), TARGET="cell0")
        env.update(kwargs)
        result = subprocess.run(["/bin/sh", self.script, *args], env=env, cwd=self.root,
                                text=True, capture_output=True, timeout=5)
        self.calls = calls.read_text()
        self.assertEqual(result.returncode, rc, result.stdout + result.stderr + self.calls)
        self.assertNotIn("private-", result.stdout + result.stderr)
        self.assertNotIn("192.0.2.", result.stdout + result.stderr)
        self.assertNotIn("2001:db8:", result.stdout + result.stderr)
        self.assertNotIn("link set", self.calls)
        if "--probe" not in args:
            self.assertNotIn("ping ", self.calls)
        return result.stdout

    def test_absent_and_historical_timeout(self):
        out = self.run_check(rc=1, LOG="rndis_host private-detail: RNDIS init failed, -110")
        self.assertIn("NO_SUPPORTED_USB", out)
        self.assertIn("HISTORY RNDIS_TIMEOUT_SEEN", out)
        self.assertEqual(self.calls, "")

    def test_unbound_and_timeout(self):
        self.modem(driver=None, name=None)
        self.assertIn("NO_MATCHING_DRIVER", self.run_check(rc=1))
        self.assertIn("DRIVER_WAIT_TIMEOUT", self.run_check("--wait", "2", rc=1))
        self.assertEqual(self.calls, "sleep\nsleep\n")

    def test_function_without_nic(self):
        self.modem(name=None)
        self.assertIn("NO_NETDEV", self.run_check(rc=1))

    def test_name_mismatch_never_renames(self):
        self.modem(name="usb0")
        self.assertIn("NAME_MISMATCH", self.run_check("--probe", rc=1))
        self.assertEqual(self.calls, "")

    def test_unrelated_adapters_and_wrong_label(self):
        self.modem(kind="1234:5678", name="usb0", label="private-adapter")
        self.modem(port="1-2", label="HandsomeMod Device ")
        self.assertIn("NO_SUPPORTED_USB", self.run_check("--probe", rc=1))
        self.assertEqual(self.calls, "")

    def test_ml307r_retained(self):
        self.modem(kind="2ecc:3012", label="private-label", name="ml307r0", port="1-1")
        out = self.run_check("--probe", TARGET="ml307r0", NO6="1")
        self.assertIn("usb=ml307r driver=cdc_ether", out)
        self.assertIn("CELLULAR6_DOWN_OR_ABSENT", out)
        self.assertIn("ping -4 -I ml307r0 ", self.calls)

    def test_iphone(self):
        self.modem(kind="05ac:1234", label="private-phone", driver="ipheth")
        self.assertIn("usb=apple driver=ipheth", self.run_check())

    def test_apple_without_ipheth(self):
        self.modem(kind="05ac:1234", label="private-accessory")
        self.assertIn("APPLE_USB_UNCONFIRMED", self.run_check("--probe", rc=3))
        self.assertEqual(self.calls, "")

    def test_control_and_data_functions_with_one_nic(self):
        self.modem()
        companion = self.usb / "1-1.3:1.1"
        companion.symlink_to(self.usb / "1-1.3/data")
        (self.usb / "1-1.3/data").mkdir()
        (companion / "driver").symlink_to("/drivers/cdc_ether")
        self.assertIn("PASS DHCPV4_ADDRESS", self.run_check())
        # Now enumerate the companion before the NIC-bearing function.
        (self.usb / "1-1.3:1.0").rename(self.usb / "1-1.3:1.2")
        self.assertIn("PASS DHCPV4_ADDRESS", self.run_check())

    def test_two_modems_not_probed(self):
        self.modem()
        self.modem(port="1-2", name="usb0")
        self.assertIn("MULTIPLE_MATCHING_NETDEVS", self.run_check("--probe", rc=3))
        self.assertEqual(self.calls, "")

    def test_address_and_prefix_are_independent(self):
        self.modem(driver="rndis_host")
        out = self.run_check(NO4="1", rc=1)
        self.assertIn("NO_DHCPV4_LEASE", out)
        self.assertIn("IPV6_GLOBAL_ADDRESS", out)
        self.assertIn("IPV6_NO_PD", out)
        out = self.run_check(PD="1", V6="fe80::1")
        self.assertIn("IPV6_PD_PRESENT", out)
        self.assertIn("IPV6_NO_GLOBAL_ADDRESS", out)

    def test_dual_uplink_strict_probes(self):
        self.modem()
        out = self.run_check("--probe")
        self.assertIn("ipv4 selected=other bound_route=cellular", out)
        self.assertIn("PASS IPV4_CELLULAR_ECHO", out)
        self.assertIn("PASS IPV6_CELLULAR_ECHO", out)
        probes = [s for s in self.calls.splitlines() if s.startswith("ping ")]
        self.assertEqual(probes, ["ping -4 -I cell0 -c 1 -W 3 -w 4 1.1.1.1",
                                  "ping -6 -I cell0 -c 1 -W 3 -w 4 2606:4700:4700::1111"])
        out = self.run_check("--probe", BOUND="wired", rc=3)
        self.assertIn("NO_CONFIRMED_BOUND_ROUTE", out)
        self.assertNotIn("ping ", self.calls)
        out = self.run_check("--probe", DEV4="wired", DEV6="wired", rc=1)
        self.assertIn("IPV4_DEVICE_MISMATCH", out)
        self.assertIn("IPV6_DEVICE_MISMATCH", out)
        self.assertNotIn("ping ", self.calls)

    def test_no_reply_or_failed_binding(self):
        self.modem()
        out = self.run_check("--probe", ECHO_RC="1", rc=3)
        self.assertIn("PASS DHCPV4_ADDRESS", out)
        self.assertIn("NO_ECHO_REPLY", out)
        out = self.run_check("--probe", WARN="1", rc=3)
        self.assertIn("PROBE_UNCONFIRMED", out)
        self.assertNotIn("CELLULAR_ECHO", out)
        out = self.run_check("--probe", REPLUG="1", rc=3)
        self.assertIn("USB_CHANGED", out)
        self.assertNotIn("CELLULAR_ECHO", out)

    def test_bad_arguments(self):
        for args in (("--wait", "31"), ("--wait",), ("--ping",)):
            self.run_check(*args, rc=2)
        self.run_check("--probe", TARGET="wired", rc=3)
        self.assertEqual(self.calls, "")


if __name__ == "__main__":
    unittest.main()
