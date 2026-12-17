#!/usr/bin/env python3
"""Inspect the XR30 rootfs for the expected mt76 stack without loading any modules."""

import argparse
import re
from pathlib import Path


REQUIRED = {
    "kmod-cfg80211": "cfg80211",
    "kmod-mac80211": "mac80211",
    "kmod-mt76-core": "mt76",
    "kmod-mt76-connac": "mt76-connac-lib",
    "kmod-mt7915e": "mt7915e",
}
MODULE = re.compile(r"(.+)\.ko(?:\.(?:gz|xz|zst))?")


def check(rootfs, manifest):
    # xr30-build.yml formats the device's apk list --manifest as "name - version".
    packages = dict(line.split(" - ", 1) for line in manifest.read_text().splitlines() if line)
    for package in packages:
        if package.replace("_", "-") in ("mt-wifi", "kmod-mt-wifi"):
            raise ValueError(f"Unexpected wireless driver package: {package}")
    for package in REQUIRED:
        if package not in packages:
            raise ValueError(f"Missing wireless driver package: {package}")

    # Only modules for this APK kernel can satisfy the check. The ABI job checks
    # the full kernel version (including vermagic) against the release lock.
    version = packages.get("kernel", "").partition("~")[0]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version):
        raise ValueError("Missing or invalid kernel package version")
    directory = rootfs
    for part in ("lib", "modules", version):
        directory /= part
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f"Expected a real directory in the image: {directory}")

    modules = set()
    for path in directory.rglob("*.ko*"):
        match = MODULE.fullmatch(path.name)
        if not match or (not path.is_symlink() and not path.is_file()):
            continue
        name = match.group(1).replace("_", "-")
        if name == "mt-wifi":
            raise ValueError(f"Unexpected wireless driver module: {path.name}")
        if not path.is_symlink() and path.stat().st_size:
            modules.add(name)
    for name in REQUIRED.values():
        if name not in modules:
            raise ValueError(f"Missing wireless driver module: {name}.ko for {version}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rootfs", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    try:
        check(args.rootfs, args.manifest)
    except (OSError, ValueError) as error:
        raise SystemExit(f"XR30 wireless image check failed: {error}") from error
    print("WIRELESS_IMAGE_OK: mt76 package and module names checked; hardware testing pending")
