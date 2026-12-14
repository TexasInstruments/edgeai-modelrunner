#!/usr/bin/env bash

# Looks for errors in the manifest, .gitmodules and the components.
# Read-only, no network access. Exits with 1 on errors.
#   ./submod_check.sh             all components
#   ./submod_check.sh <submodule>   only these
#
# Runs "submod.sh check <args>" (see git-submod/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submod.sh" check "$@"
