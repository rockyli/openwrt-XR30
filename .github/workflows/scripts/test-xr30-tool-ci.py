#!/usr/bin/env python3
"""Offline tests for tool workflow inputs."""

import runpy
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
            {"target": "armvirt", "subtarget": "32"},
            {"target": "mediatek", "subtarget": "filogic"},
        ])

    def test_incomplete_or_malformed_targets(self):
        for rows in ([], ["mediatek/mt7622 arm"], ["missing-slash"], ["x/$(pwd) arm"]):
            with self.assertRaises(ValueError):
                ci["matrix"](rows, "mediatek/filogic")


if __name__ == "__main__":
    unittest.main()
