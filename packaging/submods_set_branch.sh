#!/usr/bin/env bash

# Switches components to another branch (a new release) and pulls them.
# Without component names, every component changes; with names, only those.
#   ./submods_set_branch.sh <branch>               every component
#   ./submods_set_branch.sh <branch> <submodule>   only these
#   ./submods_set_branch.sh -n <branch>          show the commands, change nothing
# The branch must exist on origin for each component, or nothing changes.
#
# Runs "submods.sh set-branch <args>" (see git-submods/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submods.sh" set-branch "$@"
