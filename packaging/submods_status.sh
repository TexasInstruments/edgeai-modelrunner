#!/usr/bin/env bash

# Shows the tracked branch, current branch, commit, local changes and
# ahead/behind of each component.
#   ./submods_status.sh             all components
#   ./submods_status.sh <submodule>   only these
#
# Runs "submods.sh status <args>" (see git-submods/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submods.sh" status "$@"
