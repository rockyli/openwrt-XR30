#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Run the router preflight against temporary files and a stub sysupgrade."""
import hashlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("check-upgrade.sh")
ITEMS = [
    "/etc/config/network", "/etc/config/firewall", "/etc/config/wireless",
    "/etc/shadow", "/etc/config/uhttpd", "/etc/config/dropbear",
    "/etc/dropbear/authorized_keys",
    "/etc/dropbear/dropbear_ed25519_host_key", "/etc/uhttpd.crt",
    "/etc/custom.key", "/etc/config/tailscale", "/etc/custom.state",
]
PRIVATE = "synthetic-private-marker"


class Preflight(unittest.TestCase):
    def write(self, name, data, executable=False):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        if executable:
            path.chmod(0o700)
        return path

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = self.write("tmp/firmware.itb", "synthetic image")
        self.checksum = hashlib.sha256(self.image.read_bytes()).hexdigest()
        self.archive = self.root / "tmp/sample.tgz"
        self.calls = self.root / "calls"
        source = SCRIPT.read_text()
        self.assertEqual(source.count("root=''"), 1)
        self.assertNotIn("/sbin/sysupgrade", source.replace("$root/sbin/sysupgrade", ""))
        self.script = self.write("check.sh", source.replace("root=''", 'root=$FIXTURE'))
        self.write("sbin/sysupgrade", """#!/bin/sh
echo "$*" >> calls
echo synthetic-private-marker >&2
case "$1:$#" in
  -T:3) test "$2" = -n && test "$3" = "$FIXTURE/tmp/firmware.itb" && test ! -e reject ;;
  -T:2) test "$2" = "$FIXTURE/tmp/firmware.itb" && test ! -e reject ;;
  -l:1) cat native ;;
  *) exit 99 ;;
esac
""", True)
        self.write("sbin/uci", """#!/bin/sh
case "$3" in
  uhttpd.main.listen_https) echo enabled ;;
  uhttpd.main.key) echo /etc/custom.key ;;
  tailscale.settings.state_file) echo /etc/custom.state ;;
  *) exit 1 ;;
esac
""", True)
        self.write("sbin/df", "#!/bin/sh\necho tmpfs 99999 1 $(cat available) 1% /tmp\n", True)
        if not shutil.which("sha256sum"):
            self.write("sbin/sha256sum", "#!/bin/sh\nexec shasum -a 256 \"$@\"\n", True)
        self.write("available", "99998")
        self.write("tmp/sysinfo/model", "XR30\n")
        self.write("tmp/sysinfo/board_name", "cmcc,rax3000m\n")
        self.write("sys/class/block/mmcblk0/device/type", "MMC\n")
        self.write("sys/class/block/mmcblk0p5/start", "131072\n")
        self.write("sys/class/block/mmcblk0p5/size", "917504\n")
        self.write("sys/class/block/mmcblk0p5/uevent", "PARTNAME=production\n")
        self.write("sys/class/block/fitrw/size", "123\n")
        self.write("proc/mounts", "/dev/fitrw /overlay f2fs rw,relatime 0 0\n")
        self.write("proc/meminfo", "MemAvailable: 90000 kB\n")
        self.write("tmp/sysupgrade.tgz", PRIVATE)
        self.write("native", "\n".join(ITEMS) + "\n")
        for item in ITEMS:
            self.write(item.lstrip("/"), PRIVATE)
        self.make_archive(ITEMS)

    def make_archive(self, items):
        with tarfile.open(self.archive, "w:gz") as archive:
            for item in items:
                info = tarfile.TarInfo("." + item)
                info.size = len(PRIVATE)
                archive.addfile(info, io.BytesIO(PRIVATE.encode()))

    def check(self, mode, code, message, *, args=None):
        if args is None:
            args = [self.image, self.checksum]
            if mode != "clear":
                args.append(self.archive)
        proc = subprocess.run(
            ["/bin/sh", self.script, "--mode", mode, *args],
            cwd=self.root, timeout=10, text=True, stderr=subprocess.STDOUT,
            stdout=subprocess.PIPE,
            env={"FIXTURE": str(self.root), "PATH": f"{self.root}/sbin:{os.environ['PATH']}"},
        )
        self.assertEqual(proc.returncode, code, proc.stdout)
        self.assertIn(message, proc.stdout)
        self.assertNotIn(PRIVATE, proc.stdout)
        self.assertNotIn("custom.state", proc.stdout)
        self.assertEqual((self.root / "tmp/sysupgrade.tgz").read_text(), PRIVATE)
        if self.calls.exists():
            for call in self.calls.read_text().splitlines():
                self.assertIn(call, ["-l", f"-T {self.image}", f"-T -n {self.image}"])

    def test_modes(self):
        self.check("clear", 0, "CLEAR_LOSES_IDENTITY")
        self.check("native", 0, "NATIVE_SAMPLE_ONLY")
        self.check("custom", 0, "CUSTOM_INTENDED_ARCHIVE")
        self.assertEqual(self.calls.read_text().splitlines(),
                         [f"-T -n {self.image}", f"-T {self.image}", "-l", f"-T {self.image}"])

    def test_arguments(self):
        self.check("clear", 2, "Usage", args=[self.image, self.checksum, self.archive])
        self.check("custom", 2, "Usage", args=[self.image, self.checksum])
        self.check("clear", 1, "INPUT_NAME", args=[self.image.parent / "$(touch BAD)", self.checksum])
        self.assertFalse((self.root / "BAD").exists())
        self.check("clear", 1, "INPUT_NOT_IN_TMP", args=["-F", self.checksum])
        alias = self.root / "tmp/link"
        alias.symlink_to(self.image)
        self.check("clear", 1, "INPUT_NOT_REGULAR", args=[alias, self.checksum])
        self.check("clear", 1, "IMAGE_SHA256", args=[self.image, "a" * 64])
        self.assertFalse(self.calls.exists())

    def test_layout(self):
        for file, invalid, expected in [
            ("tmp/sysinfo/model", "Other", "BOARD"),
            ("tmp/sysinfo/board_name", "Other", "BOARD"),
            ("sys/class/block/mmcblk0/device/type", "SD", "EMMC"),
            ("sys/class/block/mmcblk0p5/start", "0", "EMMC"),
            ("sys/class/block/mmcblk0p5/size", "8192", "EMMC"),
            ("sys/class/block/mmcblk0p5/uevent", "PARTNAME=other", "EMMC"),
            ("proc/mounts", "/dev/fitrw /overlay f2fs ro 0 0", "FITRW"),
        ]:
            with self.subTest(file=file):
                old = (self.root / file).read_text()
                self.write(file, invalid)
                self.check("clear", 1, expected)
                self.write(file, old)
        self.write("sys/class/block/mmcblk0p4/uevent", "PARTNAME=production\n")
        self.check("clear", 1, "AMBIGUOUS_PRODUCTION")
        self.assertFalse(self.calls.exists())

    def test_fwtool_scratch(self):
        (self.root / "tmp/sysupgrade.meta").symlink_to(self.archive)
        self.check("clear", 1, "IMAGE_SCRATCH")
        self.assertFalse(self.calls.exists())

    def test_bad_image(self):
        self.write("reject", "")
        self.check("native", 1, "IMAGE_COMPATIBILITY")

    def test_no_space(self):
        self.write("available", "0")
        self.check("custom", 1, "TMP_SPACE")
        self.write("available", "100")
        self.write("proc/meminfo", "MemAvailable: 0 kB\n")
        self.check("native", 1, "AVAILABLE_MEMORY")
        self.write("proc/meminfo", "")
        self.check("native", 1, "MEMORY_UNKNOWN")

    def test_bad_archive(self):
        self.archive.write_bytes(self.archive.read_bytes()[:-9])
        self.check("custom", 1, "ARCHIVE_GZIP")

    def test_management(self):
        for item, label in [
            ("/etc/shadow", "SHADOW"),
            ("/etc/custom.state", "TAILSCALE_STATE"),
            ("/etc/config/tailscale", "TAILSCALE_CONFIG"),
            ("/etc/config/uhttpd", "HTTPS_CONFIG"),
            ("/etc/custom.key", "HTTPS_KEY"),
            ("/etc/config/dropbear", "DROPBEAR_CONFIG"),
            ("/etc/dropbear/authorized_keys", "DROPBEAR"),
        ]:
            with self.subTest(item=item):
                self.make_archive([path for path in ITEMS if path != item])
                self.check("custom", 1, label + "_ARCHIVE")

    def test_unenrolled_and_active(self):
        (self.root / "etc/custom.state").unlink()
        self.check("custom", 0, "unknown_or_unenrolled")
        (self.root / "sys/class/net/tailscale0").mkdir(parents=True)
        self.check("custom", 1, "TAILSCALE_STATE_LOCAL")

    def test_native_list(self):
        self.write("native", "\n".join(ITEMS[:-1]))
        self.check("native", 1, "TAILSCALE_STATE_NATIVE_LIST")
        self.write("tmp/sysupgrade.conffiles", PRIVATE)
        self.check("native", 1, "NATIVE_LIST_BUSY")
        self.check("custom", 0, "LOCAL_CHECKS_ONLY")


if __name__ == "__main__":
    unittest.main()
