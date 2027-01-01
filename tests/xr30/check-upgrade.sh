#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Standalone check for a running XR30. Run alone, with no simultaneous upgrade.
# No extraction, persistent changes, or upgrade. Never pass -f, even with -T.
set -eu
export LC_ALL=C
root=''
tmp=$root/tmp
block=$root/sys/class/block
proc=$root/proc

usage() {
	echo 'Usage: sh check-upgrade.sh --mode clear|native|custom /tmp/image.itb SHA256 [/tmp/archive.tgz]'
	echo 'clear loses local identity. native needs a sample backup. custom needs the intended archive.'
	echo 'Only checks local evidence. Verify the off-device backup and archive separately.'
}
fail() { echo "FAIL $1" >&2; exit 1; }
bad_args() { usage >&2; exit 2; }
number() {
	case "$1" in ''|*[!0-9]*) fail "$2" ;; esac
}
local_file() {
	case "$1" in
		"$tmp"/*) ;;
		*) fail INPUT_NOT_IN_TMP ;;
	esac
	case "${1#"$tmp"/}" in
		''|*[!a-zA-Z0-9._-]*|sysupgrade.*) fail INPUT_NAME ;;
	esac
	[ -f "$1" ] && [ -r "$1" ] && [ -s "$1" ] && [ ! -L "$1" ] || fail INPUT_NOT_REGULAR
}

[ "${1:-}" != --help ] || { usage; exit 0; }
[ "${1:-}" = --mode ] || bad_args
mode=${2:-}
case "$mode:$#" in
	clear:4) echo 'WARN CLEAR_LOSES_IDENTITY_AND_SETTINGS' ;;
	native:5) echo 'INFO NATIVE_SAMPLE_ONLY actual_archive=unknown' ;;
	custom:5) echo 'INFO CUSTOM_INTENDED_ARCHIVE actual_write=unknown' ;;
	*) bad_args ;;
esac
image=$3
expected=$4
[ "${#expected}" = 64 ] || bad_args
case "$expected" in *[!a-fA-F0-9]*) bad_args ;; esac
local_file "$image"
if [ "$mode" != clear ]; then
	archive=$5
	local_file "$archive"
	[ "$image" != "$archive" ] || fail IDENTICAL_INPUTS
fi

grep -qx 'cmcc,rax3000m' "$tmp/sysinfo/board_name" &&
	grep -qx XR30 "$tmp/sysinfo/model" || fail BOARD
part=$block/mmcblk0p5
grep -qx MMC "$block/mmcblk0/device/type" &&
	grep -qx PARTNAME=production "$part/uevent" &&
	grep -qx 131072 "$part/start" && grep -qx 917504 "$part/size" ||
	fail EMMC_PRODUCTION_LAYOUT
for other in "$block"/mmcblk*p*/uevent; do
	if [ "$other" != "$part/uevent" ] && grep -qx PARTNAME=production "$other"; then
		fail AMBIGUOUS_PRODUCTION
	fi
done
[ -d "$block/fitrw" ] && awk '
	$1 == "/dev/fitrw" && $2 == "/overlay" && $3 == "f2fs" && $4 ~ /^rw(,|$)/ { ok=1 }
	END { exit !ok }
' "$proc/mounts" || fail FITRW_OVERLAY
echo 'PASS XR30_EMMC_448_MIB_FITRW'

actual=$(sha256sum "$image" 2>/dev/null) || fail IMAGE_READ
[ "${actual%% *}" = "$(echo "$expected" | tr A-F a-f)" ] || fail IMAGE_SHA256
echo 'PASS IMAGE_SHA256'
# Native image validation may refresh these two temporary fwtool files.
for file in "$tmp/sysupgrade.meta" "$tmp/sysupgrade.ucert"; do
	[ ! -L "$file" ] && { [ ! -e "$file" ] || [ -f "$file" ]; } || fail IMAGE_SCRATCH
done
if [ "$mode" = clear ]; then
	"$root/sbin/sysupgrade" -T -n "$image" >/dev/null 2>&1 || fail IMAGE_COMPATIBILITY
else
	"$root/sbin/sysupgrade" -T "$image" >/dev/null 2>&1 || fail IMAGE_COMPATIBILITY
fi
echo 'PASS SYSUPGRADE_TEST'

# The image and sample are already in /tmp. Allow for one more compressed
# archive. Neither a future native backup nor the RAM peak is known yet.
image_bytes=$(wc -c 2>/dev/null < "$image" | tr -d ' ')
number "$image_bytes" IMAGE_SIZE
extra=0
if [ "$mode" != clear ]; then
	extra=$(wc -c 2>/dev/null < "$archive" | tr -d ' ')
	number "$extra" ARCHIVE_SIZE
fi
tmp_kib=$(df -k "$tmp" | awk 'END {print $4}')
mem_kib=$(awk '$1=="MemAvailable:" && $3=="kB" {print $2}' "$proc/meminfo")
number "$tmp_kib" TMP_UNKNOWN
number "$mem_kib" MEMORY_UNKNOWN
echo "INFO tmp_free_kib=$tmp_kib available_memory_kib=$mem_kib extra_archive_bytes=$extra"
[ "$tmp_kib" -gt $((extra / 1024)) ] || fail TMP_SPACE
[ "$mem_kib" -gt $((extra / 1024)) ] || fail AVAILABLE_MEMORY
[ $((image_bytes + extra)) -lt $((917504 * 512)) ] || fail PRODUCTION_SPACE
echo 'INFO peak_memory=unknown final_overlay_space=unknown off_device_readback=unknown'
if [ "$mode" = clear ]; then
	echo 'PASS LOCAL_CHECKS_ONLY'
	exit 0
fi

# Do not print listings, UCI values, tool diagnostics or file contents.
# The separate host audit checks member types, contents and expanded size.
gzip -dc "$archive" >/dev/null 2>&1 || fail ARCHIVE_GZIP
members=$(tar -tzf "$archive" 2>/dev/null) || fail ARCHIVE_TAR
if [ "$mode" = native ]; then
	# OpenWrt -l creates and removes this scratch list. Protect existing files.
	list=$tmp/sysupgrade.conffiles
	[ ! -e "$list" ] && [ ! -L "$list" ] || fail NATIVE_LIST_BUSY
	native=$("$root/sbin/sysupgrade" -l 2>/dev/null) || fail NATIVE_LIST
fi

require_item() {
	local path="$1" label="$2" name
	case "$path" in
		/*) ;;
		*) fail "${label}_UNSUPPORTED_PATH" ;;
	esac
	case "$path" in *[!a-zA-Z0-9_./-]*|*/../*|*/./*|*//*) fail "${label}_UNSUPPORTED_PATH" ;; esac
	[ -f "$root$path" ] && [ -s "$root$path" ] || fail "${label}_LOCAL"
	if [ "$mode" = native ]; then
		printf '%s\n' "$native" | grep -Fxq "$path" || fail "${label}_NATIVE_LIST"
	fi
	name=${path#/}
	printf '%s\n' "$members" | grep -Fxq -e "$name" -e "./$name" -e "$path" ||
		fail "${label}_ARCHIVE"
	echo "PASS $label"
}

require_item /etc/config/network NETWORK
require_item /etc/config/firewall FIREWALL
require_item /etc/config/wireless WIRELESS
require_item /etc/shadow SHADOW
if [ -s "$root/etc/config/dropbear" ]; then
	require_item /etc/config/dropbear DROPBEAR_CONFIG
fi
for key in "$root"/etc/dropbear/authorized_keys "$root"/etc/dropbear/dropbear_*_host_key; do
	if [ -s "$key" ]; then require_item "${key#"$root"}" DROPBEAR; fi
done
uci_get() {
	"$root/sbin/uci" -q get "$1" 2>/dev/null || :
}
[ -x "$root/sbin/uci" ] || fail UCI
if [ -n "$(uci_get uhttpd.main.listen_https)" ]; then
	require_item /etc/config/uhttpd HTTPS_CONFIG
	cert=$(uci_get uhttpd.main.cert)
	key=$(uci_get uhttpd.main.key)
	require_item "${cert:-/etc/uhttpd.crt}" HTTPS_CERT
	require_item "${key:-/etc/uhttpd.key}" HTTPS_KEY
else
	echo 'INFO main_https=unknown_or_disabled'
fi
state=$(uci_get tailscale.settings.state_file)
state=${state:-/etc/tailscale/tailscaled.state}
if [ -e "$root$state" ] || [ -d "$root/sys/class/net/tailscale0" ]; then
	require_item /etc/config/tailscale TAILSCALE_CONFIG
	require_item "$state" TAILSCALE_STATE
else
	echo 'INFO tailscale_identity=unknown_or_unenrolled'
fi
echo 'PASS LOCAL_CHECKS_ONLY'
