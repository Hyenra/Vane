#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
make -C "${REPO_DIR}/native/osd" >/dev/null
export PYTHONPATH="${REPO_DIR}/src:${PYTHONPATH:-}"
export VANE_OSD_BIN="${REPO_DIR}/native/osd/vane-osd"
exec python3 -m vane.app "$@"
