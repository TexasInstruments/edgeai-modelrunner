#!/usr/bin/env bash

# Runs the submodules tool in git-submods/ (see its --help) from any folder:
#   ./submods.sh <args>     ->   git-submods/git-submods <args>
# The remotes and the components are git's own: the remotes of this repository
# (git remote -v) and the submodules of .gitmodules. --remote <name> picks a
# remote (default: origin).
#
# The shortcuts next to it run this script:
#   submods_pull.sh         pull
#   submods_push.sh         push
#   submods_update.sh       update
#   submods_status.sh       status
#   submods_check.sh        check

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="${HERE}/git-submods/git-submods"

if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is not installed or not in PATH (needed by ${TOOL})" >&2
    exit 1
fi

exec python3 "${TOOL}" "$@"
