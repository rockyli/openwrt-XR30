#!/usr/bin/env python3
"""Offline tests for the XR30 wireless image check."""

import importlib.util
import tempfile
import unittest
from pathlib import Path


spec = importlib.util.spec_from_file_location(
    "wireless", Path(__file__).with_name("check-xr30-wireless-image.py"))
wireless = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wireless)


class WirelessImage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = self.root / "xr30-installed-packages.manifest"
        self.manifest.write_text(
            "kernel - 6.12.112~0123456789abcdef0123456789abcdef-r1\n"
            "kmod-cfg80211 - 6.12.112.6.18.55-r2\n"
            "kmod-mac80211 - 6.12.112.6.18.55-r2\n"
            "kmod-mt76-core - 6.12.112.2026.03.19~39c960c3-r3\n"
            "kmod-mt76-connac - 6.12.112.2026.03.19~39c960c3-r3\n"
            "kmod-mt7915e - 6.12.112.2026.03.19~39c960c3-r3\n"
            "kmod-mt7981-firmware - 6.12.112.2026.03.19~39c960c3-r3\n"
            "mt7981-wo-firmware - 20260221-r1\n")
        self.modules = self.root / "lib/modules/6.12.112"
        self.modules.mkdir(parents=True)
        for name in ("cfg80211", "mac80211", "mt76", "mt76-connac-lib", "mt7915e"):
            (self.modules / f"{name}.ko").write_bytes(b"fixture")

    def test_expected_modules_and_compression(self):
        wireless.check(self.root, self.manifest)
        for name, suffix in (("mt76", "gz"), ("mac80211", "xz"), ("mt7915e", "zst")):
            (self.modules / f"{name}.ko").rename(self.modules / f"{name}.ko.{suffix}")
        (self.modules / "mt_wifi.ko.bak").write_bytes(b"ignored")
        (self.modules / "mt_wifi_tools.ko").write_bytes(b"unrelated")
        wireless.check(self.root, self.manifest)

    def test_packages_are_required_even_with_modules(self):
        original = self.manifest.read_text()
        for name in ("kmod-cfg80211", "kmod-mac80211", "kmod-mt76-core",
                     "kmod-mt76-connac", "kmod-mt7915e"):
            with self.subTest(package=name):
                self.manifest.write_text(original.replace(name + " - ", name + "-extra - "))
                with self.assertRaisesRegex(ValueError, "Missing wireless driver package: " + name):
                    wireless.check(self.root, self.manifest)

    def test_stale_empty_or_linked_files_cannot_replace_modules(self):
        module = self.modules / "mt7915e.ko"
        old = self.modules.parent / "6.12.111"
        old.mkdir()
        (old / module.name).write_bytes(b"old")
        module.rename(self.modules / "mt7915e.ko.bak")
        module.touch()
        with self.assertRaisesRegex(ValueError, "Missing wireless driver module: mt7915e"):
            wireless.check(self.root, self.manifest)
        module.unlink()
        module.symlink_to(old / module.name)
        with self.assertRaisesRegex(ValueError, "Missing wireless driver module: mt7915e"):
            wireless.check(self.root, self.manifest)

    def test_mixed_driver_stacks(self):
        original = self.manifest.read_text()
        for package in ("mt_wifi", "kmod-mt-wifi"):
            with self.subTest(package=package):
                self.manifest.write_text(original + f"{package} - 1-r1\n")
                with self.assertRaisesRegex(ValueError, "Unexpected wireless driver package"):
                    wireless.check(self.root, self.manifest)
        self.manifest.write_text(original)
        for name in ("mt_wifi.ko", "mt-wifi.ko.zst"):
            with self.subTest(module=name):
                path = self.modules / name
                path.write_bytes(b"fixture")
                with self.assertRaisesRegex(ValueError, "Unexpected wireless driver module"):
                    wireless.check(self.root, self.manifest)
                path.unlink()

    def test_invalid_kernel_directory(self):
        original = self.manifest.read_text()
        self.manifest.write_text(original.replace("6.12.112~", "../outside~"))
        with self.assertRaisesRegex(ValueError, "kernel package version"):
            wireless.check(self.root, self.manifest)
        self.manifest.write_text(original)
        target = self.modules.rename(self.root / "other")
        self.modules.symlink_to(target)
        with self.assertRaisesRegex(ValueError, "real directory"):
            wireless.check(self.root, self.manifest)


if __name__ == "__main__":
    unittest.main()
