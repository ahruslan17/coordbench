#!/bin/sh
# Install the CoordBench host daemon as a systemd *user* unit.
#
# This script only copies the unit into the user unit directory and reloads the
# systemd user manager. It deliberately does not enable or start the unit: the
# daemon is meant to be run on purpose, for example as a transient unit:
#
#   systemd-run --user --unit cb-hostd-dry --working-directory=<checkout> \
#       /usr/bin/python3 sandbox/bus/hostd.py --runs-root <runs-root> --max-runs 1
set -eu

SRC_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
UNIT=cb-hostd.service
DEST_DIR=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user

mkdir -p "$DEST_DIR"
install -m 0644 "$SRC_DIR/$UNIT" "$DEST_DIR/$UNIT"
systemctl --user daemon-reload
echo "installed $DEST_DIR/$UNIT (not enabled, not started)"
