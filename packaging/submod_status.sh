#!/usr/bin/env bash

# Shows the tracked branch, current branch, commit, local changes and
# ahead/behind of each component.
#   ./submod_status.sh             all components
#   ./submod_status.sh <submodule>   only these
#
# Runs "submod.sh status <args>" (see git-submod/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submod.sh" status "$@"
