#!/bin/bash
# E12.1: egress rules for the sandboxed user `exp` inside the cage VM.
#
# Run with sudo:  sudo sandbox/opus/egress.sh            (create/refresh rules, idempotent)
# Inspect:        sandbox/opus/egress.sh --rules         (print the intended rules, no root)
# Verify:         sudo sandbox/opus/egress.sh --check    (print current rules, exit 0 only on match)
#
# Only rules matched by ``-m owner --uid-owner <uid of exp>`` are created, deleted or ordered by
# this script. The match is always numeric: ``iptables -S`` prints the uid, never the user name,
# so a name-based grep would never see our own hook.
# The `cage` user's own traffic is never touched: no OUTPUT policy change, no rule without that
# owner match, nothing outside the two chains CB_EXP (IPv4) and CB_EXP6 (IPv6).
set -euo pipefail

OWNER="${CB_OWNER:-exp}"
CHAIN4="CB_EXP"
CHAIN6="CB_EXP6"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EGRESS_TXT="${SCRIPT_DIR}/egress.txt"

# Resolve the owner to a uid once; fall back to a numeric CB_OWNER for tests without `exp`.
resolve_owner_uid() {
  local uid=""
  uid="$(id -u "${OWNER}" 2>/dev/null || true)"
  if [[ -z "${uid}" && "${OWNER}" =~ ^[0-9]+$ ]]; then
    uid="${OWNER}"
  fi
  printf '%s' "${uid}"
}

OWNER_UID="$(resolve_owner_uid)"
# Display label only: `--rules` must also work on a host where `exp` does not exist.
OWNER_LABEL="${OWNER_UID:-${OWNER}}"

# The single hook rule that routes the owner's packets into our chains.
HOOK_SPEC="-m owner --uid-owner ${OWNER_UID} -j ${CHAIN4}"
HOOK_SPEC6="-m owner --uid-owner ${OWNER_UID} -j ${CHAIN6}"

cidrs() {
  grep -vE '^[[:space:]]*(#|$)' "${EGRESS_TXT}"
}

# Machine-readable description of the intended state; used by tests and by humans.
print_rules() {
  local cidr
  echo "chain ${CHAIN4}"
  while read -r cidr; do
    echo "-d ${cidr} -p tcp --dport 443 -j ACCEPT"
  done < <(cidrs)
  echo "-j REJECT"
  echo "chain ${CHAIN6}"
  echo "-j REJECT"
  echo "output-hook ipv4 -m owner --uid-owner ${OWNER_LABEL} -j ${CHAIN4}"
  echo "output-hook ipv6 -m owner --uid-owner ${OWNER_LABEL} -j ${CHAIN6}"
}

require_root() {
  # CB_EGRESS_ALLOW_NONROOT=1 is for the unit tests that use a fake `iptables` on PATH.
  if [[ "${CB_EGRESS_ALLOW_NONROOT:-0}" == "1" ]]; then
    return 0
  fi
  if [[ "$(id -u)" != "0" ]]; then
    echo "egress.sh: must run as root (sudo)" >&2
    exit 1
  fi
}

require_uid() {
  if [[ ! "${OWNER_UID}" =~ ^[0-9]+$ ]]; then
    echo "egress.sh: cannot resolve a numeric uid for owner '${OWNER}'" >&2
    exit 1
  fi
}

count_hooks() {
  local bin="$1" spec="$2" n
  n="$("${bin}" -S OUTPUT | grep -cF -- "${spec}" || true)"
  echo "${n:-0}"
}

apply_chain4() {
  local cidr
  iptables -N "${CHAIN4}" 2>/dev/null || true
  iptables -F "${CHAIN4}"
  while read -r cidr; do
    iptables -A "${CHAIN4}" -d "${cidr}" -p tcp --dport 443 -j ACCEPT
  done < <(cidrs)
  iptables -A "${CHAIN4}" -j REJECT
}

apply_chain6() {
  ip6tables -N "${CHAIN6}" 2>/dev/null || true
  ip6tables -F "${CHAIN6}"
  ip6tables -A "${CHAIN6}" -j REJECT
}

# Keep exactly one hook at the top of OUTPUT; never touch rules of other users.
hook_once() {
  local bin="$1" spec="$2" n
  local -a words=()
  read -r -a words <<< "${spec}"
  n="$(count_hooks "${bin}" "${spec}")"
  while [[ "${n}" -gt 1 ]]; do
    "${bin}" -D OUTPUT "${words[@]}"
    n=$((n - 1))
  done
  if [[ "${n}" -eq 0 ]]; then
    "${bin}" -I OUTPUT 1 "${words[@]}"
  fi
}

do_check() {
  local rc=0 cidr count actual n
  require_uid
  echo "== ipv4 chain ${CHAIN4}"
  iptables -S "${CHAIN4}" || { echo "MISSING ${CHAIN4}"; return 1; }
  echo "== ipv6 chain ${CHAIN6}"
  ip6tables -S "${CHAIN6}" || { echo "MISSING ${CHAIN6}"; return 1; }
  echo "== OUTPUT hooks for uid ${OWNER_UID}"
  iptables -S OUTPUT | grep -F -- "--uid-owner ${OWNER_UID}" || true
  ip6tables -S OUTPUT | grep -F -- "--uid-owner ${OWNER_UID}" || true

  n="$(count_hooks iptables "${HOOK_SPEC}")"
  [[ "${n}" == "1" ]] || { echo "FAIL ipv4 OUTPUT hook count ${n}"; rc=1; }
  n="$(count_hooks ip6tables "${HOOK_SPEC6}")"
  [[ "${n}" == "1" ]] || { echo "FAIL ipv6 OUTPUT hook count ${n}"; rc=1; }

  count=0
  while read -r cidr; do
    if ! iptables -C "${CHAIN4}" -d "${cidr}" -p tcp --dport 443 -j ACCEPT; then
      echo "FAIL missing ACCEPT for ${cidr}"
      rc=1
    fi
    count=$((count + 1))
  done < <(cidrs)
  if ! iptables -C "${CHAIN4}" -j REJECT; then
    echo "FAIL missing REJECT in ${CHAIN4}"
    rc=1
  fi
  count=$((count + 1))

  actual="$(iptables -S "${CHAIN4}" | grep -c '^-A ' || true)"
  if [[ "${actual:-0}" != "${count}" ]]; then
    echo "FAIL ipv4 rule count ${actual:-0} != ${count}"
    rc=1
  fi
  if ! iptables -S "${CHAIN4}" | tail -n 1 | grep -q -- '-j REJECT'; then
    echo "FAIL last ipv4 rule is not REJECT"
    rc=1
  fi
  actual="$(ip6tables -S "${CHAIN6}" | grep -c '^-A ' || true)"
  if [[ "${actual:-0}" != "1" ]]; then
    echo "FAIL ipv6 rule count ${actual:-0} != 1"
    rc=1
  fi
  return "${rc}"
}

do_apply() {
  require_root
  require_uid
  apply_chain4
  apply_chain6
  hook_once iptables "${HOOK_SPEC}"
  hook_once ip6tables "${HOOK_SPEC6}"
  do_check
}

case "${1:-}" in
  --check) do_check ;;
  --rules) print_rules ;;
  "") do_apply ;;
  *)
    echo "usage: $0 [--check|--rules]" >&2
    exit 2
    ;;
esac
