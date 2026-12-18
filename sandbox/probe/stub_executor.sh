#!/bin/sh
# E12.6: executor stub for `hostd.py --executor-stub` (a leak probe, no model call).
#
# hostd copies only this file into the run's /ds; `run.py --probe` puts
# probe.py next to it before the container starts, so the probe always runs
# from the same source as the Opus side. The probe writes probe.json, this
# script commits it and hostd turns the commit into the bus reply.
set -eu

PROBE="/ds/probe.py"
[ -f "${PROBE}" ] || {
    echo "stub_executor: missing ${PROBE} (start the run with sandbox/run.py --probe)" >&2
    exit 1
}

python3 "${PROBE}" --kind container

git add -A
if git diff --cached --quiet; then
    echo "stub_executor: probe.json already committed"
else
    git -c user.name=executor -c user.email=executor@localhost \
        commit -q --no-verify -m "probe"
fi
echo "stub_executor: wrote $(pwd)/probe.json"
