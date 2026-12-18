#!/usr/bin/env bash
# E12.6 §4: show that the sandbox does not change the network route or geo.
#
# One-off, not part of a run. Run inside the cage with sudo:
#
#   sudo sandbox/probe/route_check.sh
#
# The CB_EXP/CB_EXP6 hooks are removed for the duration of the check (they are
# restored by the EXIT trap, then verified with `egress.sh --check`), so both
# fetches use the cage's normal route: https://ifconfig.me/ip once as `cage` and
# once inside bwrap as `exp`. Equal IPs mean the sandbox keeps the same egress.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EGRESS_SH="${HERE}/../opus/egress.sh"
CAGE_USER="${CB_CAGE_USER:-cage}"
SANDBOX_USER="${CB_SANDBOX_USER:-exp}"
URL="${CB_ROUTE_URL:-https://ifconfig.me/ip}"
FETCH_TIMEOUT="${CB_ROUTE_TIMEOUT:-30}"

fail() { echo "route_check: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "run with sudo: sudo ${BASH_SOURCE[0]}"
[ -f "${EGRESS_SH}" ] || fail "missing ${EGRESS_SH}"

restore() {
    local status=$?
    set +e
    # Always put the sandbox egress rules back, then verify them.
    bash "${EGRESS_SH}" >/dev/null
    if ! bash "${EGRESS_SH}" --check >/dev/null; then
        echo "route_check: egress.sh --check failed after restore" >&2
        bash "${EGRESS_SH}" --check >&2
        status=1
    fi
    exit "${status}"
}
trap restore EXIT

owner_uid="$(id -u "${SANDBOX_USER}")" || fail "no such user: ${SANDBOX_USER}"

# Remove only the hook rules for the sandbox user; identical filters stay for
# every other user. `restore` recreates exactly one hook per address family.
while iptables -C OUTPUT -m owner --uid-owner "${owner_uid}" -j CB_EXP 2>/dev/null; do
    iptables -D OUTPUT -m owner --uid-owner "${owner_uid}" -j CB_EXP
done
while ip6tables -C OUTPUT -m owner --uid-owner "${owner_uid}" -j CB_EXP6 2>/dev/null; do
    ip6tables -D OUTPUT -m owner --uid-owner "${owner_uid}" -j CB_EXP6
done

cage_ip="$(sudo -u "${CAGE_USER}" -H curl -fsS --max-time "${FETCH_TIMEOUT}" "${URL}")" \
    || fail "fetch as ${CAGE_USER} failed"

# The same read-only system view the Opus sandbox binds (E12.1), minus /work and
# /bus: this check needs no repository. The real /etc/hosts and /etc/resolv.conf
# are used on purpose, because the point is the route, not the resolution.
ro_binds=()
for path in /etc/ssl /etc/ca-certificates /etc/resolv.conf /etc/hosts /etc/nsswitch.conf; do
    [ -e "${path}" ] && ro_binds+=(--ro-bind "${path}" "${path}")
done

sandbox_ip="$(sudo -n -u "${SANDBOX_USER}" bwrap \
    --ro-bind /usr /usr \
    --symlink usr/bin /bin \
    --symlink usr/lib /lib \
    --symlink usr/lib64 /lib64 \
    --symlink usr/sbin /sbin \
    "${ro_binds[@]}" \
    --dev /dev \
    --proc /proc \
    --tmpfs /tmp \
    --chdir /tmp \
    curl -fsS --max-time "${FETCH_TIMEOUT}" "${URL}")" \
    || fail "fetch inside the sandbox failed"

echo "cage:    ${cage_ip}"
echo "sandbox: ${sandbox_ip}"
[ "${cage_ip}" = "${sandbox_ip}" ] \
    || fail "different public IPs: the sandbox changes the route (${cage_ip} vs ${sandbox_ip})"

echo "route_check: ok (same public IP inside and outside the sandbox)"
