#!/bin/sh
# Read-only device check. Run after normal boot; no restart or configuration edits.
# Never log local node metadata or include it in process arguments.
set +x
failed=0
incomplete=0
mode=full
ssh=0
tailscale=0
expected_file=
pass() { printf 'PASS %s\n' "$*"; }
fail() { printf 'FAIL %s\n' "$*"; failed=1; }
unknown() { printf 'SKIP %s\n' "$*"; incomplete=1; }

usage() {
	echo "Usage: sh $0 [--basic|--full] [--ssh] [--tailscale] [--expect-node-file FILE] [https://... ...]"
	echo 'Default full mode requires curl. Basic checks local services and files only.'
	echo 'Optional SSH checks TCP/22. FILE holds the previous private Self.ID for comparison.'
}

while [ "$#" -gt 0 ]; do
	case "$1" in
		--help) usage; exit 0 ;;
		--basic) mode=basic ;;
		--full) mode=full ;;
		--ssh) ssh=1 ;;
		--tailscale) tailscale=1 ;;
		--expect-node-file)
			case "$2" in ''|--*) usage >&2; exit 2 ;; esac
			expected_file=$2
			tailscale=1
			shift
			;;
		*) break ;;
	esac
	shift
done
for url in "$@"; do
	case "$mode:$url" in full:https://?*) ;; *) usage >&2; exit 2 ;; esac
done

if /etc/init.d/uhttpd status >/dev/null 2>&1; then
	pass UHTTPD_RUNNING
else
	fail UHTTPD_NOT_RUNNING
fi

if [ -s /lib/libustream-ssl.so ]; then
	pass TLS_LIBRARY_PRESENT
else
	fail TLS_LIBRARY_MISSING
fi

# These are the exact executable paths used by the native init script.
if [ -x /usr/sbin/px5g ]; then
	pass CERT_GENERATOR_PX5G
elif [ -x /usr/bin/openssl ]; then
	fail PX5G_MISSING_OPENSSL_FALLBACK_AVAILABLE
else
	fail CERT_GENERATOR_MISSING
fi

if ! command -v uci >/dev/null 2>&1; then
	unknown UCI_MISSING
	cert=/etc/uhttpd.crt
	key=/etc/uhttpd.key
else
	cert=$(uci -q get uhttpd.main.cert)
	key=$(uci -q get uhttpd.main.key)
	cert=${cert:-/etc/uhttpd.crt}
	key=${key:-/etc/uhttpd.key}
	if [ -n "$(uci -q get uhttpd.main.listen_https)" ]; then
		pass HTTPS_CONFIGURED
	else
		fail HTTPS_LISTEN_CONFIG_MISSING
	fi
fi
if [ -f "$cert" ] && [ -s "$cert" ] && [ -r "$cert" ]; then pass CERT_PRESENT; else fail CERT_MISSING_OR_EMPTY; fi
if [ -f "$key" ] && [ -s "$key" ] && [ -r "$key" ]; then pass KEY_PRESENT; else fail KEY_MISSING_OR_EMPTY; fi

# /proc avoids requiring ss or kmod-inet-diag just for this check. Match the
# local port and TCP LISTEN state, not established or remote-port connections.
check_listener() {
	local table="$1" port="$2" label="$3"
	if [ ! -r "$table" ] || ! command -v awk >/dev/null 2>&1; then
		unknown "${label}_UNOBSERVABLE"
	elif awk -v port="$port" '
		$4 == "0A" { split($2, address, ":"); if (toupper(address[2]) == port) found=1 }
		END { exit !found }
	' "$table"; then
		pass "${label}_LISTENING"
	else
		fail "${label}_NOT_LISTENING"
	fi
}
check_listener /proc/net/tcp 0050 HTTP80_IPV4
check_listener /proc/net/tcp 01BB HTTPS443_IPV4
# Default XR30 configuration enables IPv6. An intentionally disabled listener
# is reported as skipped, and is not evidence of passing the default-image test.
if uci -q get uhttpd.main.listen_https 2>/dev/null | grep -q '\[::\]:443'; then
	check_listener /proc/net/tcp6 01BB HTTPS443_IPV6
else
	echo 'SKIP HTTPS443_IPV6_NOT_CONFIGURED'
fi
if uci -q get uhttpd.main.listen_http 2>/dev/null | grep -q '\[::\]:80'; then
	check_listener /proc/net/tcp6 0050 HTTP80_IPV6
fi

if [ "$ssh" = 1 ]; then
	check_listener /proc/net/tcp 0016 SSH22_IPV4
fi

check_tailscale() {
	local status backend online node expected
	if [ ! -x /etc/init.d/tailscale ] || ! command -v tailscale >/dev/null 2>&1; then
		unknown TAILSCALE_UNAVAILABLE
		return
	fi
	if /etc/init.d/tailscale enabled >/dev/null 2>&1; then
		pass TAILSCALE_AUTOSTART_ENABLED
	elif [ -n "$expected_file" ]; then
		fail TAILSCALE_AUTOSTART_DISABLED
	else
		unknown TAILSCALE_AUTOSTART_DISABLED
		return
	fi
	if ! command -v jsonfilter >/dev/null 2>&1 ||
	   ! status=$(tailscale status --json --peers=false 2>/dev/null); then
		unknown TAILSCALE_STATUS_UNAVAILABLE
		return
	fi
	backend=$(printf '%s\n' "$status" | jsonfilter -e '@.BackendState' 2>/dev/null)
	case "$backend" in
		Running) pass TAILSCALE_RUNNING ;;
		NeedsLogin|NeedsMachineAuth|Stopped) fail TAILSCALE_NOT_RUNNING; return ;;
		*) unknown TAILSCALE_STATE_UNCONFIRMED; return ;;
	esac
	online=$(printf '%s\n' "$status" | jsonfilter -e '@.Self.Online' 2>/dev/null)
	case "$online" in
		true) pass TAILSCALE_ONLINE ;;
		false) fail TAILSCALE_OFFLINE ;;
		*) unknown TAILSCALE_ONLINE_UNCONFIRMED ;;
	esac
	if [ -z "$expected_file" ]; then
		echo 'SKIP TAILSCALE_ID_NOT_REQUESTED'
		return
	fi
	node=$(printf '%s\n' "$status" | jsonfilter -e '@.Self.ID' 2>/dev/null)
	expected=
	if [ -f "$expected_file" ] && [ -r "$expected_file" ]; then
		IFS= read -r expected 2>/dev/null < "$expected_file"
	fi
	if [ -z "$node" ] || [ -z "$expected" ]; then
		unknown TAILSCALE_ID_UNCONFIRMED
	elif [ "$node" = "$expected" ]; then
		pass TAILSCALE_ID_MATCH
	else
		fail TAILSCALE_ID_MISMATCH
	fi
}
if [ "$tailscale" = 1 ]; then
	check_tailscale
fi

check_response() {
	local url="$1" index="$2" code rc
	# -q must come first. No redirects, proxies or URL expansion. Only report
	# the probe number because a management URL can contain a private address.
	code=$(curl -q --noproxy '*' -k --globoff -s -I -o /dev/null -w '%{http_code}' \
		--connect-timeout 5 --max-time 15 "$url" 2>/dev/null)
	rc=$?
	if [ "$rc" -ne 0 ]; then
		fail "HTTPS_REQUEST_FAILED curl_exit=$rc probe=$index"
	else
		case "$code" in
			2[0-9][0-9]|3[0-9][0-9]) pass "HTTPS_RESPONSE code=$code probe=$index" ;;
			*) fail "HTTPS_RESPONSE_UNEXPECTED code=$code probe=$index" ;;
		esac
	fi
}

if [ "$mode" = basic ]; then
	echo 'SKIP HTTPS_RESPONSE_BASIC_MODE'
elif command -v curl >/dev/null 2>&1; then
	check_response https://127.0.0.1/ 0
	index=0
	for url in "$@"; do
		index=$((index + 1))
		check_response "$url" "$index"
	done
else
	unknown TEST_DEPENDENCY_CURL_MISSING
	echo 'SKIP HTTPS_RESPONSE_UNTESTED'
fi
echo 'SKIP EXTERNAL_LOGIN_AND_CERTIFICATE_IDENTITY_REQUIRE_CLIENT'

if [ "$failed" -ne 0 ]; then
	echo 'MANAGEMENT_HTTPS_FAILED'
	exit 1
fi
if [ "$incomplete" -ne 0 ]; then
	echo 'MANAGEMENT_HTTPS_INCOMPLETE'
	exit 3
fi
if [ "$mode" = basic ]; then
	echo 'MANAGEMENT_HTTPS_BASIC_OK'
else
	echo 'MANAGEMENT_HTTPS_OK (external LAN/Tailnet access still requires client testing)'
fi
