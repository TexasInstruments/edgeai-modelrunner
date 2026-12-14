#!/usr/bin/env bash

# Publishes a release to the public remote (github): pushes each component, then
# this repository, with the commits this repository records.
#   ./submod_release.sh             push everything
#   ./submod_release.sh -n          show the push commands, push nothing
#   ./submod_release.sh <submodule>   push only these components (and this repository)
# Stops before pushing anything if a commit is not on the internal remote yet, or
# a component is on a branch other than its tracked branch. Never force-pushes.
#
# Runs "submod.sh --remote public push <args>" (see git-submod/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submod.sh" --remote public push "$@"
