#!/usr/bin/env bash

# Makes a new version from the internal remote: moves each component to the
# newest commit of its tracked branch and commits that here, one commit per
# component. Review the commits, then run submod_push.sh.
#   ./submod_pull.sh             all components
#   ./submod_pull.sh <submodule>   only these
#   ./submod_pull.sh -n          show the commands, change nothing
#
# Runs "submod.sh --remote internal pull <args>" (see git-submod/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submod.sh" --remote internal pull "$@"
