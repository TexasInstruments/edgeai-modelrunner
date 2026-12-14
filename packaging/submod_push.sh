#!/usr/bin/env bash

# Pushes each component, then this repository, to the internal remote.
# Never force-pushes.
#   ./submod_push.sh             everything
#   ./submod_push.sh <submodule>   only these components (and this repository)
#   ./submod_push.sh -n          show the push commands, push nothing
#
# Runs "submod.sh --remote internal push <args>" (see git-submod/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submod.sh" --remote internal push "$@"
