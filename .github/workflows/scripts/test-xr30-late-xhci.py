#!/usr/bin/env python3
"""Exercise the opt-in CI image recipe and its final module-list check."""

import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("fit", HERE / "validate-xr30-fit.py")
FIT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(FIT)


class LateXhci(unittest.TestCase):
    def test_only_per_device_squashfs_is_filtered(self):
        recipe = """TARGET_DEVICES := cmcc_xr30 other
ROOTFS_ID/cmcc_xr30 := abc
ROOTFS/squashfs/cmcc_xr30 := root.squashfs+pkg=abc
SQUASHFSOPT := -b 256k
include xr30-late-xhci.mk
all: $(ROOTFS/squashfs/cmcc_xr30) root.squashfs recovery
$(ROOTFS/squashfs/cmcc_xr30) root.squashfs recovery:
\t@echo $@ $(SQUASHFSOPT)
"""
        cmd = ["make", "--no-print-directory", "-f", "-", "all"]
        output = subprocess.run(cmd, cwd=HERE, input=recipe, text=True,
                                capture_output=True, check=True).stdout
        self.assertEqual(output.splitlines(), [
            "root.squashfs+pkg=abc -b 256k -e etc/modules-boot.d/54-usb-xhci-mtk",
            "root.squashfs -b 256k", "recovery -b 256k",
        ])
        invalid = subprocess.run(cmd + ["ROOTFS_ID/other=abc"], cwd=HERE,
                                 input=recipe, text=True, capture_output=True)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertIn("XR30-only", invalid.stderr)

    def test_module_lists(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            early, regular = root / "etc/modules-boot.d", root / "etc/modules.d"
            early.mkdir(parents=True)
            regular.mkdir()
            mtk = regular / "54-usb-xhci-mtk"
            mtk.write_text("xhci-mtk-hcd\n")
            (regular / "usb-net-rndis").write_text("rndis_host\n")
            (regular / "54-usb-xhci-hcd").write_text("xhci-hcd\n")
            (early / "54-usb-xhci-hcd").symlink_to("../modules.d/54-usb-xhci-hcd")
            FIT.check_module_lists(root)
            link = early / mtk.name
            link.symlink_to("../modules.d/" + mtk.name)
            with self.assertRaisesRegex(ValueError, "early boot"):
                FIT.check_module_lists(root)
            link.unlink()
            (early / "duplicate").write_text("xhci_mtk_hcd\n")
            with self.assertRaisesRegex(ValueError, "Alternate"):
                FIT.check_module_lists(root)
            (early / "duplicate").unlink()
            mtk.unlink()
            with self.assertRaises(FileNotFoundError):
                FIT.check_module_lists(root)


if __name__ == "__main__":
    unittest.main()
