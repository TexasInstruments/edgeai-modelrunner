#!/usr/bin/env bash

# Updates this repository and all its components to the latest version on the
# public remote (github), whichever remote this clone was made from:
#   ./submod_update.sh             pull this repository, then update the components
#   ./submod_update.sh --no-pull   only update the components to the commits this
#                                      repository records (e.g. after checking out a tag)
# Stops without changing anything if a component has local changes or commits.
#
# Runs "submod.sh --remote public update <args>" (see git-submod/README.md).

set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "${HERE}/submod.sh" --remote public update "$@"
