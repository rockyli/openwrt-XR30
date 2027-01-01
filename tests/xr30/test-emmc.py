#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline XR30 FIT write-path characterization. No device or image input."""

import gzip
import hashlib
import io
from pathlib import Path
import random
import shutil
import subprocess
import tarfile
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[2] / "package/base-files/files/lib/upgrade"
SECTOR = 512
# Declared fixture geometry, independent of the simulated writer's records.
DATA_START = 128
OFFSET = DATA_START * SECTOR
FIT = b"F" * OFFSET
EMPTY_HEADER = bytes(8 * SECTOR)


def synthetic_archive():
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as archive:
        entry = tarfile.TarInfo("etc/example")
        entry.size = 2048
        archive.addfile(entry, io.BytesIO(random.Random(25).randbytes(entry.size)))
    return gzip.compress(stream.getvalue(), mtime=0)


def reviewed_source():
    """Allow only the two reviewed functions and the stage-2 dispatch excerpt."""
    emmc = (SOURCE / "emmc.sh").read_text()
    stage = (SOURCE / "do_stage2").read_text()
    functions = emmc[emmc.index("emmc_upgrade_fit() {"):emmc.index("emmc_do_upgrade() {")]
    dispatch = stage[stage.index('v "Performing system upgrade..."'):stage.index("sleep 1")]
    source = functions + dispatch
    # Stop BEFORE shell evaluation if any command or boundary has changed.
    if hashlib.sha256(source.encode()).hexdigest() != (
        "cb465a63b7ec73b196584a8fa47911676d27b729da99e32a1f08ae55fc86e63d"
    ):
        raise RuntimeError("Review eMMC functions and stage 2 before updating the fixture")
    return source


# No real I/O here. The shell emits the requested dd arguments and return codes.
# fd 3 avoids sending observations into the original records-out parser.
STUBS = r"""
exec 3>&1
EMMC_KERN_DEV=fixture
IMAGE=synthetic
v() { printf '%s\n' "$1"; }
get_image() { return 0; }
fwtool() {
    printf 'filter_rc %s\n' "$FILTER_RC" >&3
    return "$FILTER_RC"
}
dd() {
    printf 'request %s\n' "$*" >&3
    if [ "$1" = of=fixture ]; then
        printf 'fit_writer_rc %s\n' "$FIT_RC" >&3
        printf '%s records out\n' "$RECORDS" >&2
        return "$FIT_RC"
    fi
    printf 'data_writer_rc %s\n' "$DATA_RC" >&3
    return "$DATA_RC"
}
platform_do_upgrade() {
    emmc_upgrade_fit "$1"
    rc=$?
    printf 'upgrade_rc %s\n' "$rc"
    return "$rc"
}
platform_copy_config() {
    emmc_copy_config
    rc=$?
    printf 'copy_rc %s\n' "$rc"
    return "$rc"
}
"""


class Emmc(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # No system dd, reboot, mount, or upgrade binaries on the script PATH.
        for cmd in ("grep", "cut"):
            (self.root / cmd).symlink_to(shutil.which(cmd))
        self.disk = self.root / "synthetic.bin"

    def exercise(self, *, keep=True, fit_loss=0, data_loss=0, filter_rc=0, fit_rc=0,
                 data_rc=0, records=None, corrupt=False):
        data = synthetic_archive() if keep else EMPTY_HEADER
        image_bytes = len(FIT) - fit_loss
        data_bytes = len(data) - data_loss
        blocks, partial = divmod(image_bytes, SECTOR)
        env = dict(PATH=str(self.root), LC_ALL="C", UPGRADE_BACKUP="sample" if keep else "",
                   RECORDS=records or f"{blocks}+{int(bool(partial))}",
                   FIT_RC=str(fit_rc), DATA_RC=str(data_rc), FILTER_RC=str(filter_rc))
        run = subprocess.run(["/bin/sh", "-c", STUBS + reviewed_source()], env=env,
                             cwd=self.root, capture_output=True, text=True, timeout=5)
        self.assertEqual(run.returncode, 0, run.stderr)
        lines = run.stdout.splitlines()
        self.assertEqual(lines[-1], "Upgrade completed")
        statuses = {line.split()[0]: int(line.split()[1])
                    for line in lines if line.split()[0].endswith("_rc")}
        self.assertEqual(statuses["filter_rc"], filter_rc)
        self.assertEqual(statuses["fit_writer_rc"], fit_rc)
        self.assertEqual(statuses["data_writer_rc"], data_rc)
        self.assertEqual(statuses["upgrade_rc"], 1 if keep else data_rc)
        if keep:
            self.assertEqual(statuses["copy_rc"], data_rc)
        else:
            self.assertNotIn("copy_rc", statuses)
        requests = [line.split()[1:] for line in lines if line.startswith("request ")]
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0], ["of=fixture", "bs=512"])
        next_write = requests[1]
        # /dev/zero here is an argument string matched by the stub, never opened.
        self.assertEqual(next_write[:3], ["if=sample" if keep else "if=/dev/zero",
                                         "of=fixture", "bs=512"])
        self.assertEqual(next_write[4:], [] if keep else ["count=8"])
        self.assertRegex(next_write[3], r"^seek=[0-9]+$")
        actual_offset = int(next_write[3].split("=")[1]) * SECTOR

        # Apply the observed requests to one fresh regular file. Keep nonzero
        # guard regions so an early/late seek or excess clearing is observable.
        initial = b"Z" * (OFFSET + 16 * SECTOR)
        self.assertLessEqual(actual_offset + len(data), len(initial))
        with self.disk.open("xb") as disk:
            disk.write(initial)
            disk.seek(0)
            disk.write(FIT[:image_bytes])
            disk.seek(actual_offset)
            disk.write(data[:data_bytes])
            if corrupt:
                disk.seek(actual_offset)
                disk.write(bytes([data[0] ^ 1]))
        result = self.disk.read_bytes()

        # Test oracle, not code installed in firmware. Never infer success from
        # the final message or apply a blanket failure rule to the helper status.
        checks = {
            "filter_error": statuses["filter_rc"] != 0,
            "image_error": statuses["fit_writer_rc"] != 0,
            "data_error": statuses["data_writer_rc"] != 0,
            "short_image": image_bytes != len(FIT),
            "short_data": data_bytes != len(data),
            "wrong_offset": actual_offset != OFFSET,
            "image_mismatch": result[:OFFSET] != FIT,
            "data_mismatch": result[OFFSET:OFFSET + len(data)] != data,
            "guard_changed": result[OFFSET + len(data):] != initial[OFFSET + len(data):],
        }
        return {name for name, failed in checks.items() if failed}

    def test_keep(self):
        self.assertEqual(self.exercise(), set())

    def test_clear_only_eight_sectors(self):
        self.assertEqual(self.exercise(keep=False), set())

    def test_filter_error_even_with_complete_stream(self):
        self.assertEqual(self.exercise(filter_rc=2), {"filter_error"})

    def test_fit_writer_error_even_with_complete_count(self):
        self.assertEqual(self.exercise(fit_rc=1), {"image_error"})

    def test_partial_last_sector_preserves_seek_but_not_image(self):
        self.assertEqual(self.exercise(fit_loss=1), {"short_image", "image_mismatch"})

    def test_failed_image_causes_early_archive_write(self):
        self.assertEqual(self.exercise(fit_loss=SECTOR, fit_rc=1), {
            "image_error", "short_image", "wrong_offset", "image_mismatch", "data_mismatch"})

    def test_zero_records_causes_clear_at_start(self):
        self.assertEqual(self.exercise(keep=False, fit_loss=len(FIT), fit_rc=1), {
            "image_error", "short_image", "wrong_offset", "image_mismatch", "data_mismatch"})

    def test_bad_record_count_displaces_archive(self):
        self.assertEqual(self.exercise(records="129+0"), {
            "wrong_offset", "data_mismatch", "guard_changed"})

    def test_archive_write_failure(self):
        self.assertEqual(self.exercise(data_loss=SECTOR, data_rc=1), {
            "data_error", "short_data", "data_mismatch"})

    def test_clear_write_failure(self):
        self.assertEqual(self.exercise(keep=False, data_loss=1, data_rc=1), {
            "data_error", "short_data", "data_mismatch"})

    def test_silent_short_archive(self):
        self.assertEqual(self.exercise(data_loss=1), {"short_data", "data_mismatch"})

    def test_silent_corruption_requires_readback(self):
        self.assertEqual(self.exercise(corrupt=True), {"data_mismatch"})


if __name__ == "__main__":
    unittest.main()
