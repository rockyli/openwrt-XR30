#!/usr/bin/env python3
"""Offline tests for tool workflow inputs."""

import runpy
import tempfile
import unittest
from pathlib import Path


ci = runpy.run_path(str(Path(__file__).with_name("xr30-tool-ci.py")))


class ToolCI(unittest.TestCase):
    def test_release_series(self):
        for release, series in (("25.12.7", "25.12"), ("25.12.10", "25.12"), ("24.10.2", "24.10")):
            self.assertEqual(ci["image"](release), f"ghcr.io/openwrt/tools:openwrt-{series}")

    def test_no_fallback_to_latest(self):
        for release in ("main", "latest", "25.12", "25.12.7-rc1", "25.12.7\nother=value"):
            with self.assertRaises(ValueError):
                ci["image"](release)

    def test_one_subtarget_per_family(self):
        rows = ["armvirt/32 arm", "armvirt/64 arm", "mediatek/another arm",
                "mediatek/filogic arm", "mediatek/mt7622 arm"]
        self.assertEqual(ci["matrix"](rows, "mediatek/filogic"), [
            {"target": "mediatek", "subtarget": "filogic"},
            {"target": "armvirt", "subtarget": "32"},
        ])

    def test_incomplete_or_malformed_targets(self):
        for rows in ([], ["mediatek/mt7622 arm"], ["missing-slash"], ["x/$(pwd) arm"]):
            with self.assertRaises(ValueError):
                ci["matrix"](rows, "mediatek/filogic")


class HostLibtool(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.checkout = base / "project" / "openwrt"
        self.lib = self.checkout / "staging_dir/host/lib"
        self.lib.parent.parent.mkdir(parents=True)
        host = base / "prebuilt_tools/staging_dir/host"
        (host / "lib").mkdir(parents=True)
        self.lib.parent.symlink_to(host)
        self.old = "/__w/upstream/upstream/openwrt/staging_dir/host/lib"
        for name, deps in (("gmp", []), ("mpfr", ["gmp"]), ("mpc", ["mpfr", "gmp"])):
            (self.lib / f"lib{name}.a").write_bytes(b"static fixture")
            flags = " ".join(f"{self.old}/lib{dep}.la" for dep in deps)
            (self.lib / f"lib{name}.la").write_text(
                f"libdir='{self.old}'\ndependency_libs=' -L{self.old} {flags} -lm'\n")

    def test_relocate_symlinked_host_and_recheck(self):
        unrelated = self.lib / "other.la"
        unrelated.write_text("libdir='/other'\n")
        self.assertEqual(ci["relocate_host_libs"](self.checkout), 3)
        mpfr = (self.lib / "libmpfr.la").read_text()
        self.assertIn(f"libdir='{self.lib}'", mpfr)
        self.assertIn(f"-L{self.lib} {self.lib}/libgmp.la -lm", mpfr)
        self.assertNotIn(self.old, (self.lib / "libmpc.la").read_text())
        self.assertEqual(unrelated.read_text(), "libdir='/other'\n")
        self.assertEqual(ci["relocate_host_libs"](self.checkout), 0)

    def test_mixed_prefixes(self):
        mpfr = self.lib / "libmpfr.la"
        mpfr.write_text(f"libdir='{self.lib}'\ndependency_libs='{self.old}/libgmp.la'\n")
        ci["relocate_host_libs"](self.checkout)
        self.assertIn(f"dependency_libs='{self.lib}/libgmp.la'", mpfr.read_text())

    def test_missing_dependency_leaves_all_metadata_intact(self):
        (self.lib / "libmpfr.la").unlink()
        with self.assertRaisesRegex(ValueError, "dependency"):
            ci["relocate_host_libs"](self.checkout)
        self.assertIn(self.old, (self.lib / "libgmp.la").read_text())

    def test_static_only(self):
        for path in self.lib.glob("*.la"):
            path.unlink()
        self.assertEqual(ci["relocate_host_libs"](self.checkout), 0)
        (self.lib / "libgmp.a").unlink()
        with self.assertRaisesRegex(ValueError, "archive"):
            ci["relocate_host_libs"](self.checkout)

    def test_no_linked_or_foreign_metadata(self):
        mpc = self.lib / "libmpc.la"
        mpc.write_text("libdir='/foreign/lib'\n")
        with self.assertRaisesRegex(ValueError, "libdir"):
            ci["relocate_host_libs"](self.checkout)
        mpc.unlink()
        mpc.symlink_to("libgmp.la")
        with self.assertRaisesRegex(ValueError, "linked"):
            ci["relocate_host_libs"](self.checkout)


if __name__ == "__main__":
    unittest.main()
