#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Exercise the real preinit and done functions on an isolated, synthetic root."""

import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "package/base-files/files"
FILES = ROOT / "package/utils/xr30-diagnostics/files"
MARKER = "synthetic-private-value"
MOUNTS = ("/dev/fitrw /overlay f2fs rw,relatime 0 0\n"
          "overlayfs:/overlay / overlay rw,relatime 0 0\n")


class Restore(unittest.TestCase):
    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data)
        return path

    def script(self, name, source):
        # Only rewrite paths in temporary copies. Preserve awk's mount comparisons.
        source = re.sub(r'(?<!\S)/(tmp|proc|sysupgrade\.tgz|etc|overlay|usr)(?=/|\s|$)',
                        r'$FIXTURE/\1', source)
        source = source.replace('=/tmp/', '="$FIXTURE"/tmp/')
        source = source.replace('=/usr/', '="$FIXTURE"/usr/')
        source = source.replace('"/rom$observer"', '"$FIXTURE/rom/usr/libexec/xr30-restore-event"')
        source = source.replace("cd /\n", 'cd "$FIXTURE"\n')
        self.assertNotRegex(source, r'(?m)(?:^|\s)/(?:etc|tmp|proc|overlay|sysupgrade\.tgz|usr)\b')
        path = self.write(name, source)
        path.chmod(0o700)
        return path

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.trace = self.root / "tmp/xr30-restore"
        self.write("tmp/sysinfo/model", "XR30\n")
        self.write("tmp/sysinfo/board_name", "cmcc,rax3000m\n")
        self.write("proc/mounts", MOUNTS)
        self.write("proc/cmdline", "")
        self.write("etc/diag.sh", 'set_state() { echo "$1" >> "$FIXTURE/actions"; }\n')
        for file in ("passwd", "group", "shadow"):
            self.write("etc/" + file, "test:x\n")
        (self.root / "overlay").mkdir()
        (self.root / "overlay/.fs_state").symlink_to("1")
        self.event = self.script("usr/libexec/xr30-restore-event", (FILES / "restore-event").read_text())
        self.reporter = self.script("report", (FILES / "restore-report").read_text())
        self.script("preinit", (BASE / "lib/preinit/80_mount_root").read_text())
        self.script("done", (BASE / "etc/init.d/done").read_text())
        self.env = dict(os.environ, FIXTURE=str(self.root))
        self.write("run", """
log() { echo "$1" >> "$FIXTURE/actions"; }
boot_hook_add() { hook=$2; }
boot_run_hook() { log hook; }
sync() { log sync; return "$SYNC"; }
mount_root() {
    log "$1"
    if [ "$1" = start ]; then return "$START_RC"; fi
    if [ "$READY" = 1 ]; then ln -snf 2 "$FIXTURE/overlay/.fs_state"; fi
    return "$DONE_RC"
}
tar() {
    log "$1"
    if [ "$1" = xzf ]; then return "$TGZ"; fi
    return "$TAR_RC"
}
rm() {
    for arg in "$@"; do
        case "$arg" in -f|"$FIXTURE"/*) ;; *) exit 99 ;; esac
    done
    log rm
    if [ "$RETAIN" = 1 ] && [ "$1" = -f ]; then return 5; fi
    command rm "$@"
}
. "$FIXTURE/preinit"
if [ -n "$hook" ]; then
    "$hook"
    log "rc=$?"
fi
. "$FIXTURE/done"
if [ "$FINISH" = 1 ]; then boot; fi
""")

    def boot(self, **options):
        args = dict(START_RC=0, DONE_RC=0, TGZ=0, TAR_RC=0, READY=1,
                    FINISH=1, RETAIN=0, SYNC=0, INITRAMFS=0)
        args.update(options)
        env = dict(self.env, **{k: str(v) for k, v in args.items()})
        result = subprocess.run(["/bin/sh", "run"], cwd=self.root, env=env,
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(MARKER, result.stdout + result.stderr)
        return (self.root / "actions").read_text().splitlines()

    def report(self, code, *args):
        before = self.snapshot()
        result = subprocess.run(["/bin/sh", self.reporter, *args], cwd=self.root, env=self.env,
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(before, self.snapshot())
        self.assertNotIn(MARKER, result.stdout + result.stderr)
        return result.stdout

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.trace.glob("*") if p.is_file()}

    def management(self):
        for path in ("config/network", "config/wireless", "config/firewall", "uhttpd.crt",
                     "uhttpd.key", "dropbear/authorized_keys", "tailscale/tailscaled.state"):
            self.write("etc/" + path, MARKER)

    def test_no_archive(self):
        self.assertEqual(self.boot(), ["start", "hook", "rc=1", "done", "rm", "sync", "rm", "sync", "done"])
        self.assertIn("UNKNOWN INTENT", self.report(3))
        self.assertIn("ARCHIVE_NOT_SEEN", self.report(1, "--expect", "keep"))
        self.assertIn("CLEAR_EXPECTED", self.report(0, "--expect", "clear"))
        self.report(2, "--expect", "clear", "--ssh")

    def test_clear_with_credentials(self):
        self.management()
        self.boot()
        self.assertIn("PREEXISTING_MANAGEMENT_FILES", self.report(3, "--expect", "clear"))

    def test_inconsistent_archive_events(self):
        self.boot()
        for kind in ("tar", "tgz"):
            unexpected = self.trace / kind
            unexpected.write_text("0\n")
            self.assertIn("ARCHIVE_SEQUENCE", self.report(3, "--expect", "clear"))
            unexpected.unlink()

    def test_keep(self):
        self.write("tmp/sysupgrade.tar", MARKER)
        self.management()
        self.boot()
        out = self.report(0, "--expect", "keep", "--ssh", "--tailscale")
        self.assertIn("archive_tgz=0 archive_tar=1", out)
        self.assertIn("unpack_tar_rc=0", out)
        self.assertIn("ready=0", out)
        self.assertIn("ready=1", out)
        self.assertIn("UNEXPECTED_ARCHIVE", self.report(1, "--expect", "clear"))
        self.assertNotIn(MARKER.encode(), b"".join(self.snapshot().values()))

    def test_both_errors_and_cleanup(self):
        self.write("sysupgrade.tgz", MARKER)
        self.write("tmp/sysupgrade.tar", MARKER)
        self.assertEqual(self.boot(TGZ=2, TAR_RC=7), [
            "start", "hook", "xzf", "xf", "rm", "sync", "rc=0", "done", "rm", "sync", "rm", "sync", "done"])
        out = self.report(1, "--expect", "keep")
        self.assertIn("unpack_tgz_rc=2", out)
        self.assertIn("unpack_tar_rc=7", out)
        self.assertFalse((self.root / "sysupgrade.tgz").exists())
        self.assertFalse((self.root / "tmp/sysupgrade.tar").exists())

    def test_missing_before_regeneration(self):
        self.write("sysupgrade.tgz", MARKER)
        self.boot()
        self.management()
        out = self.report(1, "--expect", "keep", "--ssh", "--tailscale")
        for item in ("NETWORK_FILES", "DEFAULT_HTTPS_FILES", "SSH_KEYS", "TAILSCALE_STATE"):
            self.assertIn("FAIL " + item, out)

    def test_overlay_failure_and_retained_file(self):
        self.write("proc/mounts", MOUNTS.replace("f2fs rw", "f2fs ro"))
        self.write("sysupgrade.tgz", MARKER)
        self.boot(START_RC=8, DONE_RC=4, READY=0, RETAIN=1)
        out = self.report(1, "--expect", "keep")
        for item in ("mount_start_rc=8", "mount_done_rc=4", "FAIL MOUNT_LAYOUT",
                     "FAIL OVERLAY_NOT_READY", "FAIL ARCHIVE_CLEANUP", "remaining_tgz=1"):
            self.assertIn(item, out)

    def test_pending_with_successful_mount(self):
        self.boot(READY=0)
        self.assertIn("FAIL OVERLAY_NOT_READY", self.report(1, "--expect", "clear"))

    def test_interrupted_and_malformed(self):
        self.boot(FINISH=0)
        self.assertIn("INCOMPLETE done", self.report(3, "--expect", "clear"))
        for invalid in (MARKER, "0 1 1", "0 1 1 1\n0 1 1 1", "0 1 1 1\n" + MARKER):
            (self.trace / "mounted").write_text(invalid)
            self.assertIn("INCOMPLETE mounted", self.report(3))

    def test_observer_failure_is_nonfatal(self):
        self.event.write_text("#!/bin/sh\necho synthetic-private-value >&2\nexit 4\n")
        self.write("sysupgrade.tgz", MARKER)
        actions = self.boot(SYNC=6)
        self.assertIn("rc=6", actions)
        self.assertIn("xzf", actions)
        self.assertFalse((self.root / "sysupgrade.tgz").exists())
        self.report(3)

    def test_rom_observer_preferred(self):
        self.script("rom/usr/libexec/xr30-restore-event", (FILES / "restore-event").read_text())
        self.event.write_text("#!/bin/sh\nexit 4\n")
        self.boot()
        self.report(0, "--expect", "clear")

    def test_no_observer(self):
        self.event.unlink()
        self.assertIn("rc=1", self.boot())
        self.report(3)

    def test_other_board(self):
        self.write("tmp/sysinfo/model", "different\n")
        self.boot()
        self.assertFalse(self.trace.exists())

    def test_initramfs(self):
        self.boot(INITRAMFS=1)
        self.assertFalse(self.trace.exists())

    def test_existing_symlink(self):
        target = self.write("sensitive", MARKER)
        self.trace.symlink_to(self.root)
        self.boot()
        self.assertEqual(target.read_text(), MARKER)
        self.assertFalse((self.root / "start").exists())
        self.report(3)


if __name__ == "__main__":
    unittest.main()
