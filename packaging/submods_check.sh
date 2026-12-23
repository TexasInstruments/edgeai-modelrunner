#!/usr/bin/env bash

# Looks for errors in .gitmodules, the remotes and the components.
# Read-only, no network access. Exits with 1 on errors.
#   ./submods_check.sh             all components
#   ./submods_check.sh <submodule>   only these
#
# Runs "submods.sh check <args>" (see git-submods/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submods.sh" check "$@"
