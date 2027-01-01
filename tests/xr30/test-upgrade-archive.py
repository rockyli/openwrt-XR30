#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline tests for the read-only archive checker. No router data is used."""

import gzip
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest


SCRIPT = Path(__file__).with_name("check-upgrade-archive.py")
MARKER = "private-fixture-marker"
BASE = ["etc/config/network", "etc/config/firewall", "etc/config/wireless",
        "etc/shadow", "etc/uhttpd.crt", "etc/uhttpd.key"]


def fixture(paths=BASE, extra=()):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for path in paths:
            data = MARKER.encode()
            entry = tarfile.TarInfo(path)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
        for path, kind, target in extra:
            entry = tarfile.TarInfo(path)
            entry.type, entry.linkname = kind, target
            tar.addfile(entry)
    return buf.getvalue()


class Archive(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.archive = Path(temp.name) / MARKER
        self.data = gzip.compress(fixture())
        self.archive.write_bytes(self.data)

    def run_check(self, *args, rc=1, mode="custom"):
        before = self.archive.read_bytes()
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "--mode", mode,
                                 *args, str(self.archive)], capture_output=True, text=True)
        self.assertNotIn(MARKER, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.returncode, rc, result.stdout + result.stderr)
        self.assertEqual(before, self.archive.read_bytes())
        return result.stdout

    def test_native_prebackup(self):
        out = self.run_check(rc=0, mode="native")
        self.assertIn("NATIVE_PREBACKUP", out)
        self.assertIn("file_bytes=%d files=6" % (6 * len(MARKER)), out)
        self.assertIn("UNKNOWN SOURCE_COPY_MATCH", out)
        self.assertIn("UNKNOWN TAILSCALE_PRESERVATION", out)
        self.assertIn("UNKNOWN TMP_ARCHIVE_BUDGET", out)
        self.assertIn("UNKNOWN ACTUAL_WRITE_AND_RESTORE", out)

    def test_custom_paths_and_source_copy(self):
        paths = BASE[:-2] + ["local/cert", "local/key", "local/state", "local/ssh",
                             "etc/config/tailscale", "local/" + MARKER]
        self.archive.write_bytes(gzip.compress(fixture(
            paths, [("etc/rc.d/entry", tarfile.SYMTYPE, "../init.d/service")])))
        source = self.archive.with_name("source")
        source.write_bytes(self.archive.read_bytes())
        args = ["--cert", "/local/cert", "--key", "/local/key", "--tailscale-state",
                "/local/state", "--ssh-keys", "/local/ssh", "--require", "/local/" + MARKER]
        out = self.run_check(*args, "--compare", str(source), rc=0)
        self.assertIn("CUSTOM_SUPPLIED_ARCHIVE", out)
        self.assertIn("PASS SOURCE_COPY_MATCH", out)
        source.write_bytes(self.data)
        self.assertIn("SOURCE_COPY_MISMATCH", self.run_check(*args, "--compare", str(source)))
        self.assertIn("INDEPENDENT_SOURCE", self.run_check("--compare", str(self.archive)))

    def test_lower_bounds(self):
        size = len(self.data)
        payload = len(MARKER) * len(BASE)
        self.run_check("--tmp-free", str(size), "--overlay-free", str(payload), rc=0)
        out = self.run_check("--tmp-free", str(size - 1), "--overlay-free", str(payload - 1))
        self.assertIn("FAIL TMP_ARCHIVE_SPACE_INSUFFICIENT", out)
        self.assertIn("FAIL OVERLAY_CONTENTS_SPACE_INSUFFICIENT", out)
        self.run_check("--tmp-free", "-1", rc=2)
        self.run_check("--require", MARKER, rc=2)

    def test_missing_and_empty(self):
        self.archive.write_bytes(gzip.compress(fixture([], [("etc/shadow", tarfile.REGTYPE, "")])))
        out = self.run_check("--tailscale-state", "/local/state", "--ssh-keys", "/local/ssh",
                             "--require", "/" + MARKER)
        for label in ("SHADOW", "WIRELESS", "NETWORK", "FIREWALL", "HTTPS_KEY", "HTTPS_CERT",
                      "SSH_KEYS", "TAILSCALE_STATE", "TAILSCALE_CONFIG", "EXTRA_1"):
            self.assertIn("FAIL " + label + "_MISSING_OR_EMPTY", out)

    def test_gzip_and_tar_corruption(self):
        raw = fixture()
        bad_crc = self.data[:-8] + bytes([self.data[-8] ^ 1]) + self.data[-7:]
        for data in (self.data[:-1], bad_crc, self.data + b"garbage"):
            self.archive.write_bytes(data)
            self.assertIn("FAIL GZIP_", self.run_check())
        for data in (raw[:100], raw[:1024] + b"X" + raw[1025:],
                     raw[:6 * 1024 + 512], raw + raw, raw + bytes(1)):
            self.archive.write_bytes(gzip.compress(data))
            self.assertIn("FAIL", self.run_check())

    def test_ambiguous_and_unsafe_members(self):
        for path, kind, target in [
            ("../" + MARKER, tarfile.REGTYPE, ""),
            ("/" + MARKER, tarfile.REGTYPE, ""),
            ("./etc/shadow", tarfile.REGTYPE, ""),
            ("etc/config", tarfile.SYMTYPE, "other"),
            ("local/link", tarfile.SYMTYPE, "../../" + MARKER),
            ("local/device", tarfile.CHRTYPE, ""),
            ("local/link", tarfile.LNKTYPE, "etc/shadow"),
        ]:
            self.archive.write_bytes(gzip.compress(fixture(extra=[(path, kind, target)])))
            self.assertIn("FAIL", self.run_check())


if __name__ == "__main__":
    unittest.main()
