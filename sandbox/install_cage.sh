#!/usr/bin/env bash
# E12.4 §2: install the cage side of one experiment run (idempotent, run with sudo).
#
#   sudo sandbox/install_cage.sh            # inside the cage VM
#
# Installs the bus client as /opt/bus/cb (root-owned, 755), checks the fixed
# cage facts from E12.1 and (re)applies the egress rules for user `exp`.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_VERSION="${CLAUDE_VERSION:-2.1.325}"
CLAUDE_DIR="/opt/claude-code/${CLAUDE_VERSION}"
CB_SOURCE="${HERE}/bus/cb.py"
BUS_TARGET="/opt/bus/cb"
PROBE_SOURCE="${HERE}/probe/probe.py"
PROBE_TARGET="/opt/bus/probe.py"
PLAN_SOURCE="${HERE}/conditions/plan_tools.py"
PLAN_TARGET="/opt/bus/plan"

fail() { echo "install_cage: $*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "run as root: sudo ${BASH_SOURCE[0]}"

if ! command -v bwrap >/dev/null 2>&1; then
    fail "bubblewrap is missing (apt-get install bubblewrap)"
fi
id exp >/dev/null 2>&1 || fail "user exp does not exist"
[ -x "${CLAUDE_DIR}/bin/claude.exe" ] || fail "missing ${CLAUDE_DIR}/bin/claude.exe"
[ -f "${CB_SOURCE}" ] || fail "missing ${CB_SOURCE}"
[ -f "${PROBE_SOURCE}" ] || fail "missing ${PROBE_SOURCE}"
[ -f "${PLAN_SOURCE}" ] || fail "missing ${PLAN_SOURCE}"

install -d -o root -g root -m 755 /opt/bus
install -o root -g root -m 755 "${CB_SOURCE}" "${BUS_TARGET}"
# E12.6: the leak probe runs inside the Opus sandbox as /opt/bus/probe.py.
install -o root -g root -m 755 "${PROBE_SOURCE}" "${PROBE_TARGET}"
# E14: plan artefacts of track Б are validated and queried as /opt/bus/plan.
install -o root -g root -m 755 "${PLAN_SOURCE}" "${PLAN_TARGET}"
install -d -o root -g root -m 755 "$(dirname "${CLAUDE_DIR}")"

# Egress rules: create/refresh the CB_EXP chain and verify them.
bash "${HERE}/opus/egress.sh"
bash "${HERE}/opus/egress.sh" --check

echo "install_cage: ok"
echo "  bwrap: $(bwrap --version 2>/dev/null || echo '?')"
echo "  bus client: ${BUS_TARGET}"
echo "  leak probe: ${PROBE_TARGET}"
echo "  plan tool: ${PLAN_TARGET}"
echo "  claude code: ${CLAUDE_DIR}"
