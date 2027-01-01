#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read a local XR30 sysupgrade tar.gz without extracting it or logging paths."""

import argparse
import gzip
from pathlib import Path, PurePosixPath
import tarfile
import zlib


class Invalid(Exception):
    """Only constant, public error codes may be raised here."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes the offending argument, possibly a private path.
        self.exit(2, "Invalid arguments. See --help.\n")


def router_path(value):
    path = PurePosixPath(value)
    if path.root != "/" or not path.name or ".." in path.parts:
        raise ValueError
    return path.relative_to("/")


def arguments():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("archive", type=Path, help="off-device copy to read back")
    parser.add_argument("--mode", required=True, choices=("native", "custom"),
                        help="native pre-backup or custom archive intended for -f")
    parser.add_argument("--compare", type=Path, help="independent source copy of the same archive")
    parser.add_argument("--tmp-free", type=int, metavar="BYTES", help="free before staging one archive")
    parser.add_argument("--overlay-free", type=int, metavar="BYTES", help="budget for file contents only")
    parser.add_argument("--cert", type=router_path, default="/etc/uhttpd.crt")
    parser.add_argument("--key", type=router_path, default="/etc/uhttpd.key")
    parser.add_argument("--tailscale-state", type=router_path, help="require state and Tailscale UCI config")
    parser.add_argument("--ssh-keys", type=router_path, help="require the active authorized_keys file")
    parser.add_argument("--require", type=router_path, action="append", default=[],
                        help="additional absolute router file path (repeatable)")
    args = parser.parse_args()
    if any(n is not None and n < 0 for n in (args.tmp_free, args.overlay_free)) or args.key == args.cert:
        parser.error("invalid budget or duplicate TLS paths")
    return args


def compare(archive, source):
    if not source.is_file() or archive.samefile(source):
        raise Invalid("INDEPENDENT_SOURCE_COPY_REQUIRED")
    with archive.open("rb") as a, source.open("rb") as b:
        while True:
            block = a.read(65536)
            if block != b.read(65536):
                raise Invalid("SOURCE_COPY_MISMATCH")
            if not block:
                return


def safe_relative_link(path, target):
    if not target or target.startswith("/"):
        return False
    depth = len(path.parent.parts)
    for part in PurePosixPath(target).parts:
        depth += -1 if part == ".." else 1
        if depth < 0:
            return False
    return True


def inspect_archive(archive):
    entries = {}
    files = {}
    with gzip.open(archive, "rb") as data, tarfile.open(fileobj=data, mode="r:") as tar:
        for member in tar:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or (not path.name and not member.isdir()):
                raise Invalid("UNSAFE_MEMBER_PATH")
            if path in entries:
                raise Invalid("DUPLICATE_MEMBER")
            entries[path] = member.isdir()
            if member.size < 0 or (not member.isfile() and member.size):
                raise Invalid("INVALID_MEMBER_SIZE")
            if member.isfile() and not member.issparse():
                files[path] = member.size
            elif member.issym():
                if not safe_relative_link(path, member.linkname):
                    raise Invalid("UNSAFE_SYMLINK")
            elif not member.isdir():
                raise Invalid("UNSUPPORTED_MEMBER")

        # tarfile may stop at a single zero block or a damaged later header.
        # Require both end blocks, then drain gzip to validate its CRC and size.
        data.seek(tar.offset)
        if data.read(1024) != bytes(1024):
            raise Invalid("INVALID_TAR_END")
        for block in iter(lambda: data.read(65536), b""):
            if len(block) % 512 or any(block):
                raise Invalid("INVALID_TAR_TRAILER")
        tar_size = data.tell()
    for path in entries:
        if any(not entries.get(parent, True) for parent in path.parents):
            raise Invalid("NON_DIRECTORY_PARENT")
    print("PASS ARCHIVE_READBACK compressed_bytes=%d tar_bytes=%d file_bytes=%d files=%d members=%d"
          % (archive.stat().st_size, tar_size, sum(files.values()), len(files), len(entries)))
    return files


def check(args):
    print("SCOPE", "NATIVE_PREBACKUP" if args.mode == "native" else "CUSTOM_SUPPLIED_ARCHIVE")
    print("UNKNOWN ACTUAL_WRITE_AND_RESTORE")
    if not args.archive.is_file():
        raise Invalid("ARCHIVE_NOT_FILE")
    if args.compare:
        compare(args.archive, args.compare)
        print("PASS SOURCE_COPY_MATCH")
    else:
        print("UNKNOWN SOURCE_COPY_MATCH")
    files = inspect_archive(args.archive)
    required = {
        "NETWORK": PurePosixPath("etc/config/network"),
        "WIRELESS": PurePosixPath("etc/config/wireless"),
        "FIREWALL": PurePosixPath("etc/config/firewall"),
        "SHADOW": PurePosixPath("etc/shadow"),
        "HTTPS_CERT": args.cert,
        "HTTPS_KEY": args.key,
    }
    if args.tailscale_state:
        required["TAILSCALE_CONFIG"] = PurePosixPath("etc/config/tailscale")
        required["TAILSCALE_STATE"] = args.tailscale_state
    else:
        print("UNKNOWN TAILSCALE_PRESERVATION")
    if args.ssh_keys:
        required["SSH_KEYS"] = args.ssh_keys
    else:
        print("UNKNOWN SSH_KEYS_PRESERVATION")
    for i, path in enumerate(args.require, 1):
        required["EXTRA_%d" % i] = path

    failed = False
    for name, path in required.items():
        if not files.get(path):
            print("FAIL", name + "_MISSING_OR_EMPTY")
            failed = True
    # These are necessary lower bounds, not a peak RAM or allocation estimate.
    for name, available, needed in (
        ("TMP_ARCHIVE", args.tmp_free, args.archive.stat().st_size),
        ("OVERLAY_CONTENTS", args.overlay_free, sum(files.values())),
    ):
        if available is None:
            print("UNKNOWN", name + "_BUDGET")
        elif available < needed:
            print("FAIL", name + "_SPACE_INSUFFICIENT")
            failed = True
        else:
            print("PASS", name + "_LOWER_BOUND")
    print("UNKNOWN PEAK_MEMORY_FILESYSTEM_OVERHEAD_AND_IDENTITY")
    if not failed:
        print("PASS REQUESTED_ARCHIVE_CHECKS_ONLY")
    return int(failed)


if __name__ == "__main__":
    try:
        raise SystemExit(check(arguments()))
    except Invalid as error:
        print("FAIL", error)
    except (gzip.BadGzipFile, EOFError, zlib.error):
        print("FAIL GZIP_CORRUPT_OR_TRUNCATED")
    except (tarfile.TarError, ValueError, OverflowError, RecursionError):
        print("FAIL TAR_CORRUPT_OR_TRUNCATED")
    except OSError:
        print("FAIL ARCHIVE_OR_SOURCE_IO")
    raise SystemExit(1)
