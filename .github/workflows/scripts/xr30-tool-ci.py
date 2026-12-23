#!/usr/bin/env python3
"""Select a release-series tools image and the OpenWrt target matrix."""

import json
import re
import sys
from pathlib import Path


def image(release):
    match = re.fullmatch(r"([0-9]{2}\.[0-9]{2})\.[0-9]+", release)
    if not match:
        raise ValueError(f"Expected a stable OpenWrt release, got {release!r}")
    return f"ghcr.io/openwrt/tools:openwrt-{match[1]}"


def matrix(lines, required):
    # dump-target-info.pl sorts targets. As in OpenWrt CI, take one subtarget
    # per target, preferring the XR30 subtarget if the ordering changes.
    targets = {}
    for line in lines:
        if not line.strip():
            continue
        pair = line.split()[0]
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", pair):
            raise ValueError(f"Invalid OpenWrt target: {pair!r}")
        target, subtarget = pair.split("/")
        if pair == required or target not in targets:
            targets[target] = subtarget
    board, sub = required.split("/")
    if targets.get(board) != sub:
        raise ValueError(f"Missing locked target {required}")
    return [{"target": k, "subtarget": v} for k, v in targets.items()]


if __name__ == "__main__":
    lock = json.loads(Path("config/xr30-official/lock.json").read_text())
    if sys.argv[1:] == ["image"]:
        print(image(lock["release"]))
    elif sys.argv[1:] == ["matrix"]:
        print(json.dumps(matrix(sys.stdin, lock["target"]), separators=(",", ":")))
    else:
        sys.exit("Expected image or matrix")
