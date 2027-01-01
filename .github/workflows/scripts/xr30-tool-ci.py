#!/usr/bin/env python3
"""Select the OpenWrt tools image and matrix, and relocate host metadata."""

import json
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile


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
    # Run the locked platform and the first other family early, without dropping targets.
    ordered = [board] + [name for name in targets if name != board]
    return [{"target": name, "subtarget": targets[name]} for name in ordered]


# Only replace absolute host library paths in libtool's link metadata.
# The host directory is a symlink. OpenWrt uses the logical checkout prefix.
HOST_LIB = re.compile(r"(?:(?<=')|(?<= )|(?<=-L)|(?<=-R))"
                      r"/(?:[A-Za-z0-9_+.@-]+/)*staging_dir/host/lib(?=[/' ]|$)")


def relocate_host_libs(checkout):
    lib = checkout.absolute() / "staging_dir/host/lib"
    if not lib.is_dir() or not re.fullmatch(r"/[a-zA-Z0-9_+.@/-]+", str(lib)):
        raise ValueError("Expected an unquoted OpenWrt host library path")
    for name in ("gmp", "mpfr", "mpc"):
        if not (lib / f"lib{name}.a").is_file():
            raise ValueError(f"Missing host archive lib{name}.a after tools/install")

    changes = {}
    for name in ("gmp", "gmpxx", "mpfr", "mpc", "expat"):
        path = lib / f"lib{name}.la"
        if path.is_symlink():
            raise ValueError(f"Refusing linked metadata {path.name}")
        if not path.exists():
            continue  # Some tools install a static archive without a .la.
        if not path.is_file():
            raise ValueError(f"Unexpected metadata type for {path.name}")
        source = path.read_text()
        lines = []
        for line in source.splitlines(keepends=True):
            if line.startswith(("libdir=", "dependency_libs=", "inherited_linker_flags=")):
                line = HOST_LIB.sub(str(lib), line)
                for dependency in re.findall(r"(/[^' \t]+\.la)(?=[' \t]|$)", line):
                    if "/staging_dir/host/" in dependency:
                        dep = Path(dependency)
                        if dep.parent != lib or not dep.is_file() or dep.is_symlink():
                            raise ValueError(f"Unresolved host dependency in {path.name}")
            lines.append(line)
        updated = "".join(lines)
        if f"libdir='{lib}'" not in updated.splitlines():
            raise ValueError(f"Unexpected libdir in {path.name}")
        if updated != source:
            changes[path] = updated

    # Validate the whole set before replacing any job-local files.
    for path, updated in changes.items():
        with NamedTemporaryFile("w", dir=lib, delete=False) as f:
            f.write(updated)
        replacement = Path(f.name)
        replacement.chmod(path.stat().st_mode & 0o777)
        replacement.replace(path)
    return len(changes)


if __name__ == "__main__":
    lock = json.loads(Path("config/xr30-official/lock.json").read_text())
    if sys.argv[1:] == ["image"]:
        print(image(lock["release"]))
    elif sys.argv[1:] == ["matrix"]:
        print(json.dumps(matrix(sys.stdin, lock["target"]), separators=(",", ":")))
    elif sys.argv[1:] == ["relocate"]:
        changed = relocate_host_libs(Path.cwd())
        print(f"Checked host library dependencies, relocated {changed} libtool files")
    else:
        sys.exit("Expected image, matrix or relocate")
